import logging
import secrets
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse, RedirectResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_client_ip, get_current_user
from app.core.config import settings
from app.core.database import get_db
from app.core.security import decode_token, verify_password
from app.models.auth_identity import AuthIdentity
from app.models.enums import UserStatus
from app.models.user import User
from app.services import google_oauth as oauth
from app.services.auth_session import issue_session
from app.services.audit_service import write_audit_log
from app.services.google_accounts import active_link_user, resolve_identity

router = APIRouter(prefix="/api/auth/google", tags=["auth"])
PRIVATE_HEADERS = {"Cache-Control": "no-store", "Pragma": "no-cache", "Referrer-Policy": "no-referrer"}
logger = logging.getLogger("phishdetect.oauth")


class StartRequest(BaseModel):
    next: Literal["/", "/profile"] = "/"


class LinkRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=1024)


def set_cookie(response, name, value, ttl):
    response.set_cookie(name, value, max_age=ttl, httponly=True, samesite="lax",
                        secure=oauth.origin().startswith("https://"), path=oauth.COOKIE_PATH)


def clear_cookies(response):
    for name in (oauth.BROWSER_COOKIE, oauth.COMPLETE_COOKIE):
        response.delete_cookie(name, path=oauth.COOKIE_PATH, httponly=True, samesite="lax",
                               secure=oauth.origin().startswith("https://"))


@router.get("/status")
async def google_status():
    return JSONResponse({"enabled": oauth.configured()}, headers=PRIVATE_HEADERS)


async def start_response(request, next_path, link=None):
    browser = secrets.token_urlsafe(32)
    try:
        url = await oauth.start_transaction(browser, next_path, link)
    except oauth.OAuthFailure:
        raise HTTPException(503, "Không thể bắt đầu đăng nhập Google. Vui lòng thử lại.") from None
    response = JSONResponse({"authorization_url": url}, headers=PRIVATE_HEADERS)
    set_cookie(response, oauth.BROWSER_COOKIE, browser, settings.GOOGLE_OAUTH_TTL_SECONDS)
    response.delete_cookie(oauth.COMPLETE_COOKIE, path=oauth.COOKIE_PATH)
    return response


@router.post("/start")
async def google_start(payload: StartRequest, request: Request):
    oauth.require_configured()
    oauth.check_origin(request)
    await oauth.rate_limit(request, "start")
    return await start_response(request, payload.next)


@router.post("/link/start")
async def google_link_start(payload: LinkRequest, request: Request, user: User = Depends(get_current_user)):
    oauth.require_configured()
    oauth.check_origin(request)
    await oauth.rate_limit(request, "link")
    if not verify_password(payload.current_password, user.password_hash):
        raise HTTPException(400, "Mật khẩu hiện tại không đúng hoặc tài khoản không dùng mật khẩu.")
    claims = decode_token(request.headers["authorization"].split(" ", 1)[1])
    # The JWT may expire while bcrypt checks the password after the auth dependency.
    # Let the existing client refresh/retry instead of dereferencing a missing payload.
    if not claims or not isinstance(claims.get("sid"), str):
        raise HTTPException(401, "Phiên đăng nhập đã hết hạn. Vui lòng thử lại.")
    return await start_response(request, "/profile", {"uid": str(user.id), "sid": claims["sid"]})


@router.get("/linked")
async def google_linked(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    identity = (await db.execute(select(AuthIdentity.id).where(AuthIdentity.user_id == user.id,
                    AuthIdentity.provider == "google"))).first()
    return JSONResponse({"linked": identity is not None, "has_password": user.has_password,
                         "enabled": oauth.configured()}, headers=PRIVATE_HEADERS)


@router.get("/callback")
async def google_callback(request: Request, db: AsyncSession = Depends(get_db)):
    oauth.require_configured()
    await oauth.rate_limit(request, "callback")
    browser = request.cookies.get(oauth.BROWSER_COOKIE, "")
    try:
        transaction = await oauth.consume_ticket("state", request.query_params.get("state", ""), browser)
        if request.query_params.get("error"):
            raise oauth.OAuthFailure("cancelled" if request.query_params["error"] == "access_denied" else "provider_failed")
        identity = await oauth.exchange_identity(request.query_params.get("code", ""), transaction)
        user = await resolve_identity(db, identity, transaction["link"])
        ticket = await oauth.store_ticket("complete", browser, {"uid": str(user.id),
            "next": transaction["next"], "link": transaction["link"]}, 60)
        await write_audit_log(db, actor_user_id=user.id,
            action="google_link" if transaction["link"] else "google_identity_verified",
            resource_type="user", resource_id=str(user.id), client_ip=get_client_ip(request))
        await db.commit()
        response = RedirectResponse(oauth.origin() + "/auth/google/complete", status_code=303, headers=PRIVATE_HEADERS)
        set_cookie(response, oauth.COMPLETE_COOKIE, ticket, 60)
        return response
    except oauth.OAuthFailure as exc:
        logger.warning("Google OAuth callback rejected: code=%s", exc.code)
        await db.rollback()
        response = RedirectResponse(oauth.origin() + "/auth/google/complete?error=" + exc.code,
                                    status_code=303, headers=PRIVATE_HEADERS)
        # A stale callback from tab A must not delete the newer flow in tab B.
        # Consumed state cannot be replayed; temporary cookies expire on their own.
        return response


@router.post("/complete")
async def google_complete(request: Request, db: AsyncSession = Depends(get_db)):
    oauth.require_configured()
    oauth.check_origin(request)
    await oauth.rate_limit(request, "complete")
    try:
        data = await oauth.consume_ticket("complete", request.cookies.get(oauth.COMPLETE_COOKIE, ""),
                                          request.cookies.get(oauth.BROWSER_COOKIE, ""))
        if data["link"]:
            await active_link_user(db, data["link"])
            response = JSONResponse({"linked": True, "next": "/profile"}, headers=PRIVATE_HEADERS)
        else:
            user = await db.get(User, UUID(data["uid"]), with_for_update=True, populate_existing=True)
            if not user or user.status != UserStatus.active:
                raise oauth.OAuthFailure("account_unavailable")
            tokens = await issue_session(db, user, request, action="google_login")
            response = JSONResponse({**tokens.model_dump(), "next": data["next"], "linked": False}, headers=PRIVATE_HEADERS)
    except oauth.OAuthFailure as exc:
        await db.rollback()
        # A delayed failure must not erase cookies belonging to a newer transaction.
        return JSONResponse({"detail": "Phiên Google không còn hiệu lực. Vui lòng bắt đầu lại.", "code": exc.code},
                            status_code=400, headers=PRIVATE_HEADERS)
    clear_cookies(response)
    return response
