from datetime import datetime, timedelta, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_admin
from app.core.database import get_db
from app.models.audit import AuditLog
from app.models.enums import DetectionMethod, FeedbackStatus, ResultLabel, ScanType, ScanSource
from app.models.feedback import UserFeedback
from app.models.scan import ScanHistory
from app.models.shap import ShapExplanation
from app.services.result_service import stored_score
from app.schemas.admin import AdminStatsOut, AuditLogOut
from app.schemas.scan import ScanHistoryItemOut, ScanHistoryPage
from app.api.routes.history import _preview, validate_dates, validate_keyword

router = APIRouter(prefix="/api/admin", tags=["admin"], dependencies=[Depends(require_admin)])


@router.get("/stats", response_model=AdminStatsOut)
async def get_admin_stats(db: AsyncSession = Depends(get_db)):
    """Aggregate all stored scan results in the last 24 hours."""
    since = datetime.now(timezone.utc) - timedelta(hours=24)

    total_24h = (
        await db.execute(select(func.count()).select_from(ScanHistory).where(ScanHistory.created_at >= since))
    ).scalar_one()

    phishing_24h = (
        await db.execute(
            select(func.count()).select_from(ScanHistory).where(
                ScanHistory.created_at >= since, ScanHistory.result_label == ResultLabel.phishing
            )
        )
    ).scalar_one()

    cache_24h = (
        await db.execute(
            select(func.count()).select_from(ScanHistory).where(
                ScanHistory.created_at >= since, ScanHistory.detection_method == DetectionMethod.cache
            )
        )
    ).scalar_one()

    # Chỉ quét URL mới có cache, nên tỉ lệ cache hit phải chia cho số lượt quét URL
    # (chia cho tổng cả email sẽ làm tỉ lệ thấp sai lệch).
    url_scans_24h = (
        await db.execute(
            select(func.count()).select_from(ScanHistory).where(
                ScanHistory.created_at >= since, ScanHistory.scan_type == ScanType.url
            )
        )
    ).scalar_one()

    avg_latency = (
        await db.execute(
            select(func.avg(ScanHistory.processing_time_ms)).where(ScanHistory.created_at >= since)
        )
    ).scalar_one()

    pending_feedback = (
        await db.execute(
            select(func.count()).select_from(UserFeedback).where(UserFeedback.status == FeedbackStatus.new)
        )
    ).scalar_one()

    verdict_rows = (await db.execute(select(ScanHistory.result_label, func.count()).where(ScanHistory.created_at >= since).group_by(ScanHistory.result_label))).all()
    method_rows = (await db.execute(select(ScanHistory.detection_method, func.count()).where(ScanHistory.created_at >= since).group_by(ScanHistory.detection_method))).all()
    verdict_counts = {label.value: count for label, count in verdict_rows}
    harmful = verdict_counts.get("phishing", 0) + verdict_counts.get("malicious", 0)
    return AdminStatsOut(
        scans_last_24h=total_24h,
        phishing_detected_rate_pct=round((phishing_24h / total_24h * 100), 2) if total_24h else 0.0,
        cache_hit_ratio_pct=round((cache_24h / url_scans_24h * 100), 2) if url_scans_24h else 0.0,
        mean_processing_time_ms=round(float(avg_latency), 2) if avg_latency else 0.0,
        pending_feedback_count=pending_feedback,
        harmful_detected_rate_pct=round(harmful / total_24h * 100, 2) if total_24h else 0,
        verdict_counts=verdict_counts,
        method_counts={method.value: count for method, count in method_rows},
    )


@router.get("/scan-history", response_model=ScanHistoryPage)
async def list_global_scan_history(
    scan_type: ScanType | None = None,
    result_label: ResultLabel | None = None,
    user_id: UUID | None = None,
    source: ScanSource | None = None,
    start_date: datetime | None = None,
    end_date: datetime | None = None,
    keyword: str | None = Query(None, max_length=200),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
):
    """UC24/UC25: global (all-account) scan history, admin only."""
    start_date, end_date = validate_dates(start_date, end_date)
    validate_keyword(keyword)
    conditions = []
    if scan_type:
        conditions.append(ScanHistory.scan_type == scan_type)
    if result_label:
        conditions.append(ScanHistory.result_label == result_label)
    if user_id:
        conditions.append(ScanHistory.user_id == user_id)
    if source:
        conditions.append(ScanHistory.source == source)
    if start_date:
        conditions.append(ScanHistory.created_at >= start_date)
    if end_date:
        conditions.append(ScanHistory.created_at <= end_date)
    if keyword:
        escaped = keyword.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        conditions.append(ScanHistory.input_data.ilike(f"%{escaped}%", escape="\\"))

    count_stmt = select(func.count()).select_from(ScanHistory).where(*conditions)
    total = (await db.execute(count_stmt)).scalar_one()

    stmt = (
        select(ScanHistory, ShapExplanation.explanation_data["analysis"])
        .outerjoin(ShapExplanation, ShapExplanation.scan_id == ScanHistory.id)
        .where(*conditions)
        .order_by(ScanHistory.created_at.desc(), ScanHistory.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    rows = (await db.execute(stmt)).all()
    items = [
        ScanHistoryItemOut(
            id=r.id, scan_type=r.scan_type, source=r.source.value, result_label=r.result_label,
            confidence_score=stored_score(r, analysis), risk_level=r.risk_level,
            detection_method=r.detection_method, processing_time_ms=r.processing_time_ms,
            created_at=r.created_at, input_preview=_preview(r.input_data), model_version=r.model_version,
        )
        for r, analysis in rows
    ]
    return ScanHistoryPage(items=items, total=total, page=page, page_size=page_size)


@router.get("/scan-history/{scan_id}")
async def get_global_scan_detail(scan_id: UUID, db: AsyncSession = Depends(get_db)):
    """UC26: full raw record — including input_data. Pair with
    GET /api/explain/{scan_id} for the SHAP payload."""
    scan = await db.get(ScanHistory, scan_id)
    if scan is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Scan not found")
    shap = await db.get(ShapExplanation, scan_id)
    analysis = (shap.explanation_data or {}).get("analysis") if shap else None
    return {
        "id": scan.id, "user_id": scan.user_id, "scan_type": scan.scan_type, "source": scan.source,
        "input_data": scan.input_data, "result_label": scan.result_label,
        "confidence_score": stored_score(scan, analysis), "risk_level": scan.risk_level,
        "detection_method": scan.detection_method, "model_version": scan.model_version,
        "client_ip": scan.client_ip, "processing_time_ms": scan.processing_time_ms,
        "created_at": scan.created_at,
    }


@router.get("/audit-logs", response_model=list[AuditLogOut])
async def list_audit_logs(
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
):
    """UC30."""
    stmt = (
        select(AuditLog)
        .order_by(AuditLog.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    rows = (await db.execute(stmt)).scalars().all()
    return [
        AuditLogOut(
            id=r.id, actor_user_id=str(r.actor_user_id) if r.actor_user_id else None, action=r.action,
            resource_type=r.resource_type, resource_id=r.resource_id, outcome=r.outcome,
            client_ip=str(r.client_ip) if r.client_ip else None, created_at=r.created_at,
            metadata_json=r.metadata_json,
        )
        for r in rows
    ]
