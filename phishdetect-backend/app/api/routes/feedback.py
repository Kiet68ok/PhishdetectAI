from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_client_ip, get_current_user, require_admin
from app.core.database import get_db
from app.models.enums import FeedbackStatus
from app.models.feedback import UserFeedback
from app.models.scan import ScanHistory
from app.models.user import User
from app.schemas.feedback import FeedbackCreate, FeedbackOut, FeedbackStatusUpdate
from app.services.audit_service import write_audit_log

router = APIRouter(prefix="/api/feedback", tags=["feedback"])


@router.post("", response_model=FeedbackOut, status_code=status.HTTP_201_CREATED)
async def submit_feedback(
    payload: FeedbackCreate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    # Serialize submissions for this scan, including requests from two tabs.
    # A plain check-then-insert allowed duplicate feedback under concurrency.
    scan = (await db.execute(select(ScanHistory).where(ScanHistory.id == payload.scan_id).with_for_update())).scalar_one_or_none()
    if scan is None or scan.user_id != current_user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Scan not found")

    # Mỗi người chỉ báo cáo 1 lần cho 1 lượt quét, tránh danh sách admin bị trùng lặp.
    existing = await db.execute(
        select(UserFeedback.id).where(
            UserFeedback.scan_id == payload.scan_id, UserFeedback.user_id == current_user.id
        )
    )
    if existing.first() is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "You have already reported this scan.")

    feedback = UserFeedback(
        scan_id=payload.scan_id,
        user_id=current_user.id,
        feedback_type=payload.feedback_type,
        comment=payload.comment,
        status=FeedbackStatus.new,
    )
    db.add(feedback)
    await db.flush()

    await write_audit_log(
        db, actor_user_id=current_user.id, action="feedback_submit",
        resource_type="user_feedback", resource_id=str(feedback.id), client_ip=get_client_ip(request),
    )
    await db.commit()
    await db.refresh(feedback)
    return feedback


@router.get("/mine", response_model=list[FeedbackOut])
async def list_my_feedback(db: AsyncSession = Depends(get_db), current_user: User = Depends(get_current_user)):
    stmt = (
        select(UserFeedback)
        .where(UserFeedback.user_id == current_user.id)
        .order_by(UserFeedback.created_at.desc())
    )
    return (await db.execute(stmt)).scalars().all()


# ---- Admin (UC27 / UC28) ----------------------------------------------


@router.get("/admin", response_model=list[FeedbackOut], dependencies=[Depends(require_admin)])
async def list_all_feedback(
    status_filter: FeedbackStatus | None = Query(None, alias="status"),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(UserFeedback).order_by(UserFeedback.created_at.desc())
    if status_filter:
        stmt = stmt.where(UserFeedback.status == status_filter)
    return (await db.execute(stmt)).scalars().all()


@router.put("/admin/{feedback_id}", response_model=FeedbackOut)
async def update_feedback_status(
    feedback_id: UUID,
    payload: FeedbackStatusUpdate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    feedback = await db.get(UserFeedback, feedback_id)
    if feedback is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Feedback not found")

    feedback.status = payload.status
    feedback.reviewed_by = admin.id
    # Omitted preserves the existing note; an explicit blank/null clears it.
    if "resolution_note" in payload.model_fields_set:
        feedback.resolution_note = payload.resolution_note
    if payload.status == FeedbackStatus.resolved:
        feedback.resolved_at = datetime.now(timezone.utc)
    else:
        feedback.resolved_at = None

    await write_audit_log(
        db, actor_user_id=admin.id, action="feedback_status_update",
        resource_type="user_feedback", resource_id=str(feedback_id), client_ip=get_client_ip(request),
        metadata={"new_status": payload.status.value},
    )
    await db.commit()
    await db.refresh(feedback)
    return feedback
