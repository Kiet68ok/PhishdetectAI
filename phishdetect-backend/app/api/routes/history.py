from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_client_ip, get_current_user
from app.core.database import get_db
from app.models.enums import ResultLabel, ScanType
from app.models.scan import ScanHistory
from app.models.shap import ShapExplanation
from app.models.user import User
from app.schemas.scan import BulkDeleteRequest, ScanHistoryItemOut, ScanHistoryPage
from app.services.audit_service import write_audit_log
from app.services.result_service import stored_score

router = APIRouter(prefix="/api/history", tags=["history"])


def validate_dates(start_date, end_date):
    start_date = start_date.replace(tzinfo=timezone.utc) if start_date and start_date.tzinfo is None else start_date
    end_date = end_date.replace(tzinfo=timezone.utc) if end_date and end_date.tzinfo is None else end_date
    if start_date and end_date and start_date > end_date:
        raise HTTPException(422, "Start date must be on or before end date.")
    return start_date, end_date


def _preview(text: str, length: int = 120) -> str:
    return text if len(text) <= length else text[:length] + "..."


def validate_keyword(keyword: str | None) -> None:
    if keyword is not None and "\x00" in keyword:
        raise HTTPException(422, "Search keyword must not contain null bytes.")


@router.get("", response_model=ScanHistoryPage)
async def list_my_history(
    scan_type: ScanType | None = None,
    result_label: ResultLabel | None = None,
    start_date: datetime | None = None,
    end_date: datetime | None = None,
    keyword: str | None = Query(None, max_length=200),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    start_date, end_date = validate_dates(start_date, end_date)
    validate_keyword(keyword)
    conditions = [ScanHistory.user_id == current_user.id]
    if scan_type:
        conditions.append(ScanHistory.scan_type == scan_type)
    if result_label:
        conditions.append(ScanHistory.result_label == result_label)
    if start_date:
        conditions.append(ScanHistory.created_at >= start_date)
    if end_date:
        conditions.append(ScanHistory.created_at <= end_date)
    if keyword:
        # Trong LIKE, "%" và "_" là ký tự đại diện. Escape chúng để tìm "%" là tìm đúng ký tự "%",
        # không phải "khớp mọi thứ".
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


@router.delete("/{scan_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_scan(
    scan_id: UUID,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    scan = await db.get(ScanHistory, scan_id)
    if scan is None or scan.user_id != current_user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Scan not found")

    await db.execute(delete(ScanHistory).where(ScanHistory.id == scan_id))
    await write_audit_log(
        db, actor_user_id=current_user.id, action="scan_history_delete",
        resource_type="scan_history", resource_id=str(scan_id), client_ip=get_client_ip(request),
    )
    await db.commit()


@router.post("/bulk-delete", status_code=status.HTTP_204_NO_CONTENT)
async def bulk_delete_scans(
    payload: BulkDeleteRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    stmt = select(ScanHistory.id).where(
        ScanHistory.id.in_(payload.scan_ids), ScanHistory.user_id == current_user.id
    )
    owned_ids = [row[0] for row in (await db.execute(stmt)).all()]
    if not owned_ids:
        return

    await db.execute(delete(ScanHistory).where(ScanHistory.id.in_(owned_ids)))
    await write_audit_log(
        db, actor_user_id=current_user.id, action="scan_history_bulk_delete",
        resource_type="scan_history", client_ip=get_client_ip(request),
        metadata={"deleted_count": len(owned_ids)},
    )
    await db.commit()
