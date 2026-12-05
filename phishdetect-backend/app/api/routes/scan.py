import hashlib
import math
import time
from datetime import datetime, timezone
from uuid import UUID
from typing import Literal
from email import policy
from email.parser import BytesParser

from fastapi import APIRouter, Depends, HTTPException, Request, status, UploadFile, File, Form
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_client_ip, get_optional_user
from app.api.rate_limit import enforce_scan_rate_limit
from app.core.database import get_db
from app.core.config import settings
from app.core.security import create_guest_scan_view_token, decode_token
from app.models.enums import DetectionMethod, ResultLabel, RiskLevel, ScanSource, ScanType, ShapStatus
from app.models.feedback import UserFeedback
from app.models.scan import ScanHistory
from app.models.shap import ShapExplanation
from app.models.user import User
from app.schemas.scan import (
    EmailScanRequest, GuestScanViewOut, GuestScanViewRequest,
    ScanResultOut, ShapExplanationOut, URLScanRequest,
)
from app.services import c3_service, url_model_service, urlnet_model_service
from app.services.cache_service import get_cached_url_result, set_cached_url_result
from app.services.urlnet_cache_service import get_cached_urlnet_result, set_cached_urlnet_result
from app.services.result_service import stored_score

router = APIRouter(prefix="/api", tags=["scan"])


@router.get("/url-engine")
async def url_engine():
    if settings.URL_PROVIDER == "urlnet":
        return await urlnet_model_service.connection_status()
    return await url_model_service.connection_status()


@router.get("/email-engine")
async def email_engine():
    return await c3_service.connection_status()


def _elapsed_ms(start: float) -> int:
    """Số mili-giây từ lúc start, làm tròn lên để tránh hiển thị 0 ms."""
    return max(1, math.ceil((time.perf_counter() - start) * 1000))


def _client_source(request: Request) -> ScanSource:
    raw = request.headers.get("x-client-source", "web").lower()
    return ScanSource(raw) if raw in ScanSource._value2member_map_ else ScanSource.web


async def _record_scan(
    db: AsyncSession,
    *,
    user: User | None,
    scan_type: ScanType,
    source: ScanSource,
    input_data: str,
    result_label: ResultLabel,
    confidence_score: float,
    risk_level: RiskLevel,
    detection_method: DetectionMethod,
    model_version: str | None,
    client_ip: str | None,
    processing_time_ms: int,
) -> ScanHistory:
    scan = ScanHistory(
        user_id=user.id if user else None,
        scan_type=scan_type,
        source=source,
        input_data=input_data,
        input_hash=hashlib.sha256(input_data.encode("utf-8")).hexdigest(),
        result_label=result_label,
        confidence_score=confidence_score,
        risk_level=risk_level,
        detection_method=detection_method,
        model_version=model_version,
        client_ip=client_ip,
        processing_time_ms=processing_time_ms,
    )
    db.add(scan)
    await db.flush()
    return scan


async def _init_shap_row(db: AsyncSession, scan_id: UUID, *, immediate: dict) -> ShapStatus:
    row = ShapExplanation(
        scan_id=scan_id,
        status=ShapStatus.completed,
        explainer_type=immediate["explainer_type"],
        explanation_data=immediate,
        completed_at=datetime.now(timezone.utc),
    )
    db.add(row)
    return ShapStatus.completed


@router.post("/check-url", response_model=ScanResultOut)
async def check_url(
    payload: URLScanRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User | None = Depends(get_optional_user),
    _rate_limit: None = Depends(enforce_scan_rate_limit),
):
    start = time.perf_counter()
    client_ip = get_client_ip(request)
    source = _client_source(request)
    analysis = None

    if settings.URL_PROVIDER == "urlnet":
        cached = await get_cached_urlnet_result(payload.url)
        if cached:
            label = ResultLabel(cached["label"])
            confidence = cached["confidence"]
            risk = RiskLevel(cached["risk_level"])
            method, model_version = DetectionMethod.cache, cached.get("model_version")
            analysis = cached["analysis"]
            shap_payload = {"explainer_type": "urlnet_decision", "schema_version": 1,
                            "analysis": analysis, "served_from_cache": True}
        else:
            url_prediction = await urlnet_model_service.predict_url(payload.url)
            label = ResultLabel.phishing if url_prediction["flagged"] else ResultLabel.safe
            risk = RiskLevel.high if url_prediction["flagged"] else RiskLevel.low
            confidence = url_prediction["sigmoid_score"]
            method = DetectionMethod.ml
            model_version = f"urlnet:{url_prediction['model']}:{url_prediction['model_revision']}"
            analysis = urlnet_model_service.public_analysis(url_prediction)
            shap_payload = {"explainer_type": "urlnet_decision", "schema_version": 1, "analysis": analysis}
            await set_cached_urlnet_result(payload.url, {"label": label.value, "confidence": confidence,
                "risk_level": risk.value, "model_version": model_version, "analysis": analysis})
    else:
        cached = await get_cached_url_result(payload.url)
        if cached:
            label = ResultLabel(cached["label"])
            confidence = cached["confidence"]
            risk = RiskLevel(cached["risk_level"])
            method, model_version = DetectionMethod.cache, cached.get("model_version")
            # Reuse the original model output and TreeSHAP factors on a cache hit.
            analysis = cached.get("analysis")
            shap_payload = cached["explanation"]
            shap_payload["served_from_cache"] = True
        else:
            url_prediction = await url_model_service.predict_url(payload.url)
            label = ResultLabel.phishing if url_prediction["is_phishing"] else ResultLabel.safe
            risk = RiskLevel.high if url_prediction["is_phishing"] else RiskLevel.low
            confidence = url_prediction["risk_score"]
            method = DetectionMethod.ml
            model_version = f"c3-url:{url_prediction['details']['model_revision']}"
            analysis = url_model_service.public_analysis(url_prediction)
            details = url_prediction["details"]
            shap_payload = {"explainer_type": "url_xgboost_treeshap", "schema_version": 1,
                "analysis": {**analysis, "features": details["features"]},
                "top_factors": details["top_factors"], "base_value": details["base_value"]}
            await set_cached_url_result(payload.url, {"label": label.value, "confidence": confidence,
                "risk_level": risk.value, "model_version": model_version, "analysis": analysis, "explanation": shap_payload})
        analysis = {
            **(analysis or {}),
            "top_factors": shap_payload.get("top_factors", []),
            "base_value": shap_payload.get("base_value"),
        }

    processing_time_ms = _elapsed_ms(start)

    scan = await _record_scan(
        db, user=current_user, scan_type=ScanType.url, source=source, input_data=payload.url,
        result_label=label, confidence_score=confidence, risk_level=risk,
        detection_method=method, model_version=model_version, client_ip=client_ip,
        processing_time_ms=processing_time_ms,
    )
    shap_status = await _init_shap_row(db, scan.id, immediate=shap_payload)
    await db.commit()

    return ScanResultOut(
        scan_id=scan.id, scan_type=ScanType.url, result_label=label, confidence_score=confidence,
        risk_level=risk, detection_method=method, model_version=model_version,
        processing_time_ms=processing_time_ms, created_at=scan.created_at, shap_status=shap_status,
        can_feedback=current_user is not None, analysis=analysis, input_data=payload.url,
    )


@router.post("/v1/scan")
async def scan_url_v1(payload: URLScanRequest, request: Request,
    db: AsyncSession = Depends(get_db), current_user: User | None = Depends(get_optional_user),
    _rate_limit: None = Depends(enforce_scan_rate_limit)):
    result = await check_url(payload, request, db, current_user, None)
    details = dict(result.analysis or {})
    explanation = await db.get(ShapExplanation, result.scan_id)
    explanation_data = explanation.explanation_data if explanation else None
    if isinstance(explanation_data, dict) and explanation_data.get("explainer_type") == "url_xgboost_treeshap":
        details["top_factors"] = explanation_data.get("top_factors", [])
        details["base_value"] = explanation_data.get("base_value")
    is_phishing = result.result_label == ResultLabel.phishing
    response = {"url": payload.url, "is_phishing": is_phishing,
        "risk_score": result.confidence_score, "scan_id": result.scan_id, "result_label": result.result_label,
        "model_version": result.model_version,
        "details": details}
    if current_user is None and _client_source(request) == ScanSource.extension:
        response["guest_share_token"] = create_guest_scan_view_token(result.scan_id)
    return response


def _shareable_analysis(scan: ScanHistory, explanation: ShapExplanation | None) -> dict | None:
    if explanation is None or not isinstance(explanation.explanation_data, dict):
        return None
    analysis = explanation.explanation_data.get("analysis")
    if not isinstance(analysis, dict):
        return None
    if scan.scan_type == ScanType.url:
        if analysis.get("provider") == "urlnet":
            allowed = {
                "provider", "score_kind", "scope", "calibrated", "fetches_url", "model", "model_revision",
                "note", "url", "flagged", "raw_margin", "decision_threshold", "risk_score", "threshold",
                "score_type", "limits", "scheme",
            }
            return {key: analysis[key] for key in allowed if key in analysis} or None
        allowed = {
            "provider", "score_kind", "scope", "threshold", "calibrated",
            "model", "model_revision", "note", "explanation_units",
        }
        shared = {key: analysis[key] for key in allowed if key in analysis}
        factors = explanation.explanation_data.get("top_factors")
        if isinstance(factors, list):
            shared["top_factors"] = [
                factor for factor in factors
                if isinstance(factor, dict)
                and isinstance(factor.get("feature"), str)
                and isinstance(factor.get("shap_value"), (int, float))
            ]
        return shared or None
    allowed = {
        "provider", "zone", "label", "score", "p_stage1", "p_stage2",
        "decided_by", "flag_alpha_1pct", "flag_alpha_0.1pct", "has_url",
        "has_header", "n_urls", "meta", "score_kind",
    }
    shared = {key: analysis[key] for key in allowed if key in analysis}
    return shared or None


@router.post("/guest-scan/view", response_model=GuestScanViewOut)
async def view_guest_scan(
    payload: GuestScanViewRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
    _rate_limit: None = Depends(enforce_scan_rate_limit),
):
    claims = decode_token(payload.token)
    if not claims or claims.get("purpose") != "guest_scan_view":
        raise HTTPException(status.HTTP_404_NOT_FOUND, "This shared scan link is invalid or expired.")
    try:
        scan_id = UUID(claims["sub"])
    except (KeyError, TypeError, ValueError):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "This shared scan link is invalid or expired.") from None
    scan = await db.get(ScanHistory, scan_id)
    if scan is None or scan.user_id is not None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "This shared scan link is invalid or expired.")
    explanation = await db.get(ShapExplanation, scan_id)
    snapshot = explanation.explanation_data if explanation else None
    analysis = snapshot.get("analysis") if isinstance(snapshot, dict) else None
    return GuestScanViewOut(
        scan_id=scan.id, scan_type=scan.scan_type, result_label=scan.result_label,
        confidence_score=stored_score(scan, analysis), risk_level=scan.risk_level,
        detection_method=scan.detection_method, model_version=scan.model_version,
        processing_time_ms=scan.processing_time_ms, created_at=scan.created_at,
        analysis=_shareable_analysis(scan, explanation),
    )


@router.post("/check-email", response_model=ScanResultOut)
async def check_email(
    payload: EmailScanRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User | None = Depends(get_optional_user),
    _rate_limit: None = Depends(enforce_scan_rate_limit),
):
    start = time.perf_counter()
    if payload.raw and len(payload.raw.encode("utf-8")) > settings.C3_MAX_EML_BYTES:
        raise HTTPException(413, "Email exceeds the 5 MB limit.")
    prediction = await c3_service.predict_email(model=payload.model or settings.C3_MODEL,
        subject=payload.subject, body=payload.body, sender=payload.sender, raw=payload.raw)
    submitted = payload.raw or f"From: {payload.sender}\nSubject: {payload.subject}\n\n{payload.body}"
    return await _record_c3(db, request, current_user, prediction, submitted, start)


async def _record_c3(db, request, user, prediction, submitted, start):
    result = prediction["result"]
    label = (ResultLabel.safe, ResultLabel.suspicious, ResultLabel.malicious)[result["zone"]]
    risk = (RiskLevel.low, RiskLevel.medium, RiskLevel.high)[result["zone"]]
    summary = c3_service.decision_summary(prediction)
    response_analysis = dict(summary)
    source = _client_source(request)
    explanation = result.get("explain")
    if source == ScanSource.extension and isinstance(explanation, dict):
        response_analysis["explain"] = {
            key: explanation[key]
            for key in ("channels", "text_terms", "url_factors")
            if key in explanation
        }
    version = f"c3:{prediction['meta']['model']}:{settings.C3_MODEL_REVISION}"
    scan = await _record_scan(db, user=user, scan_type=ScanType.email, source=source,
        input_data=submitted, result_label=label, confidence_score=result["score"], risk_level=risk,
        detection_method=DetectionMethod.ml, model_version=version, client_ip=get_client_ip(request),
        processing_time_ms=_elapsed_ms(start))
    # JSONB snapshot preserves exactly this decision, including stage scores and
    # channel explanations. Reopening history never reruns today's model.
    has_explanation = result.get("explain") is not None
    shap_status = ShapStatus.completed if has_explanation else ShapStatus.failed
    db.add(ShapExplanation(scan_id=scan.id, status=shap_status, explainer_type="c3_channels_v1",
        explanation_data={"schema_version": 1, "analysis": summary,
                          "c3_explanation": result.get("explain"), "top_factors": []},
        error_message=None if has_explanation else "C3-Phish did not return explanation data.",
        completed_at=datetime.now(timezone.utc)))
    await db.commit()
    return ScanResultOut(scan_id=scan.id, scan_type=ScanType.email, result_label=label,
        confidence_score=result["score"], risk_level=risk, detection_method=DetectionMethod.ml,
        model_version=version, processing_time_ms=scan.processing_time_ms, created_at=scan.created_at,
        shap_status=shap_status, can_feedback=user is not None, analysis=response_analysis,
        input_data=None if user is None and source == ScanSource.extension else submitted,
        guest_share_token=create_guest_scan_view_token(scan.id)
        if user is None and _client_source(request) == ScanSource.extension else None)


@router.post("/check-email-eml", response_model=ScanResultOut)
async def check_email_eml(request: Request, file: UploadFile = File(...),
    model: Literal["c3-ft", "c3"] | None = Form(None), db: AsyncSession = Depends(get_db),
    current_user: User | None = Depends(get_optional_user),
    _rate_limit: None = Depends(enforce_scan_rate_limit)):
    start = time.perf_counter()
    try:
        raw = await file.read(settings.C3_MAX_EML_BYTES + 1)
    finally:
        await file.close()
    if not raw.strip():
        raise HTTPException(422, "Choose a non-empty .eml file.")
    if len(raw) > settings.C3_MAX_EML_BYTES:
        raise HTTPException(413, "Email exceeds the 5 MB limit.")
    prediction = await c3_service.predict_email(model=model or settings.C3_MODEL, eml=raw)
    # Keep an envelope summary, not encoded attachments or binary file content.
    message = BytesParser(policy=policy.default).parsebytes(raw, headersonly=True)
    submitted = (f"From: {str(message.get('From', ''))[:998]}\nSubject: {str(message.get('Subject', ''))[:998]}"
                 f"\n\n[EML upload: {len(raw)} bytes; SHA-256: {hashlib.sha256(raw).hexdigest()}]"
                 "\nOriginal file and attachments are not retained.")
    return await _record_c3(db, request, current_user, prediction, submitted.replace("\x00", ""), start)


async def _get_owned_scan(db: AsyncSession, scan_id: UUID, current_user: User | None) -> ScanHistory:
    scan = await db.get(ScanHistory, scan_id)
    if scan is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Scan not found")
    is_owner = current_user is not None and scan.user_id == current_user.id
    is_admin = current_user is not None and current_user.role.value == "admin"
    if not (is_owner or is_admin):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You do not have access to this scan")
    return scan


@router.get("/scan/{scan_id}", response_model=ScanResultOut)
async def get_scan_result(
    scan_id: UUID, db: AsyncSession = Depends(get_db), current_user: User | None = Depends(get_optional_user)
):
    scan = await _get_owned_scan(db, scan_id, current_user)
    shap = await db.get(ShapExplanation, scan_id)
    analysis = (shap.explanation_data or {}).get("analysis") if shap else None
    is_owner = current_user is not None and scan.user_id == current_user.id


    has_feedback = False
    if is_owner:
        feedback_row = await db.execute(
            select(UserFeedback.id).where(UserFeedback.scan_id == scan.id, UserFeedback.user_id == current_user.id)
        )
        has_feedback = feedback_row.first() is not None

    return ScanResultOut(
        scan_id=scan.id, scan_type=scan.scan_type, result_label=scan.result_label,
        confidence_score=stored_score(scan, analysis), risk_level=scan.risk_level,
        detection_method=scan.detection_method, model_version=scan.model_version,
        processing_time_ms=scan.processing_time_ms, created_at=scan.created_at,
        shap_status=shap.status if shap else ShapStatus.pending,
        input_data=scan.input_data,
        can_feedback=is_owner,
        has_feedback=has_feedback,
        analysis=analysis,
    )


@router.get("/explain/{scan_id}", response_model=ShapExplanationOut)
async def get_explanation(
    scan_id: UUID, db: AsyncSession = Depends(get_db), current_user: User | None = Depends(get_optional_user)
):
    await _get_owned_scan(db, scan_id, current_user)  # ownership/404 check
    shap = await db.get(ShapExplanation, scan_id)
    if shap is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Explanation not found")
    return shap
