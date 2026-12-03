from __future__ import annotations

import asyncio
import logging
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

from fastapi import HTTPException, UploadFile
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models.contractor import ContractorPrice, ContractorPriceLibrary
from app.models.material import Material
from app.models.pricelist import PricelistMatch, PricelistUpload
from app.models.smeta import SmetaItem, SmetaUpload

_REPO_ROOT = Path(__file__).resolve().parents[3]
if (_REPO_ROOT / "core").is_dir() and str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from core.parser_excel import parse_excel  # noqa: E402
from core.materials import aggregate_materials, _normalize_name, _normalize_unit  # noqa: E402

try:
    from core.parser_pdf import parse_pdf  # type: ignore[import-not-found]
except ImportError:
    parse_pdf = None  # type: ignore

logger = logging.getLogger(__name__)

ALLOWED_EXTENSIONS = {".xlsx", ".xls"}
MAGIC_SIGNATURES = {
    b"\x50\x4b\x03\x04": "xlsx/xls zip-based",
    b"\xd0\xcf\x11\xe0": "xls legacy",
}


def _validate_file(filename: str, content: bytes) -> None:
    ext = Path(filename).suffix.lower()
    if ext == ".pdf":
        raise HTTPException(
            status_code=400,
            detail="Формат PDF пока не поддерживается. Загрузите Excel-смету (.xlsx или .xls).",
        )
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid extension '{ext}'. Allowed: {', '.join(sorted(ALLOWED_EXTENSIONS))}",
        )
    if not any(content.startswith(sig) for sig in MAGIC_SIGNATURES):
        raise HTTPException(
            status_code=400,
            detail="File content does not match a valid Excel format (magic bytes check failed)",
        )


async def _cascade_delete_smeta(project_id: uuid.UUID, db: AsyncSession) -> None:
    await db.execute(delete(PricelistMatch).where(PricelistMatch.project_id == project_id))
    await db.execute(delete(PricelistUpload).where(PricelistUpload.project_id == project_id))
    await db.execute(delete(ContractorPrice).where(ContractorPrice.project_id == project_id))
    await db.execute(delete(SmetaItem).where(SmetaItem.project_id == project_id))
    await db.execute(delete(Material).where(Material.project_id == project_id))
    await db.execute(delete(SmetaUpload).where(SmetaUpload.project_id == project_id))


async def process_smeta_upload(
    project_id: uuid.UUID,
    user_id: uuid.UUID,
    upload: UploadFile,
    db: AsyncSession,
) -> dict:
    """Upload and save file, return upload_id. Parsing happens in background."""
    content = await upload.read()

    max_size = settings.max_upload_size_mb * 1024 * 1024
    if len(content) > max_size:
        raise HTTPException(
            status_code=413,
            detail=f"File too large. Maximum size: {settings.max_upload_size_mb}MB",
        )

    _validate_file(upload.filename or "", content)

    await _cascade_delete_smeta(project_id, db)

    upload_dir = Path(settings.upload_dir) / str(project_id)
    upload_dir.mkdir(parents=True, exist_ok=True)
    safe_filename = Path(upload.filename).name if upload.filename else "smeta"
    upload_id = uuid.uuid4()
    file_path = upload_dir / f"{upload_id}_{safe_filename}"
    file_path.write_bytes(content)

    smeta_upload = SmetaUpload(
        id=upload_id,
        project_id=project_id,
        filename=safe_filename,
        file_path=str(file_path),
        parse_status="pending",
        parse_error=None,
    )
    db.add(smeta_upload)
    await db.commit()
    await db.refresh(smeta_upload)

    return {
        "upload_id": str(smeta_upload.id),
        "filename": safe_filename,
        "file_path": str(file_path),
        "status": smeta_upload.parse_status,
    }


async def get_smeta_status(project_id: uuid.UUID, db: AsyncSession) -> dict:
    """Return latest smeta upload parse status and item summary for a project."""
    upload_res = await db.execute(
        select(SmetaUpload)
        .where(SmetaUpload.project_id == project_id)
        .order_by(SmetaUpload.created_at.desc())
        .limit(1)
    )
    smeta_upload = upload_res.scalar_one_or_none()
    if smeta_upload is None:
        return {
            "status": "none",
            "upload_id": None,
            "filename": None,
            "item_count": 0,
            "total_sum": 0.0,
            "error": None,
        }

    stats_res = await db.execute(
        select(func.count(SmetaItem.id), func.coalesce(func.sum(SmetaItem.total_price), 0))
        .where(SmetaItem.project_id == project_id)
    )
    item_count, total_sum = stats_res.one()

    return {
        "status": smeta_upload.parse_status,
        "upload_id": str(smeta_upload.id),
        "filename": smeta_upload.filename,
        "item_count": int(item_count or 0),
        "total_sum": float(total_sum or 0),
        "error": smeta_upload.parse_error,
    }


async def parse_smeta_background(
    project_id: uuid.UUID,
    user_id: uuid.UUID,
    upload_id: uuid.UUID,
    file_path: str,
) -> None:
    """Parse uploaded smeta file in background. Creates its own DB session."""
    from app.database import AsyncSessionLocal

    async with AsyncSessionLocal() as db:
        try:
            result = await db.execute(
                select(SmetaUpload).where(SmetaUpload.id == upload_id)
            )
            smeta_upload = result.scalar_one_or_none()
            if smeta_upload is None:
                logger.error("SmetaUpload %s not found for background parse", upload_id)
                return

            smeta_upload.parse_status = "processing"
            smeta_upload.parse_error = None
            await db.commit()

            ext = Path(file_path).suffix.lower()
            if ext == ".pdf":
                if parse_pdf is None:
                    raise ValueError("Формат PDF пока не поддерживается. Загрузите Excel-смету (.xlsx или .xls).")
                parse_result = await asyncio.to_thread(parse_pdf, file_path)
            else:
                parse_result = await asyncio.to_thread(parse_excel, file_path)

            material_rows = await asyncio.to_thread(aggregate_materials, parse_result.items)

            # Re-verify that this upload was not superseded by a newer upload during parsing
            fresh_res = await db.execute(
                select(SmetaUpload).where(SmetaUpload.id == upload_id)
            )
            smeta_upload = fresh_res.scalar_one_or_none()
            if smeta_upload is None:
                logger.info("SmetaUpload %s was superseded during parsing; discarding stale result", upload_id)
                return

            materials_to_add = []
            for mat in material_rows:
                material = Material(
                    project_id=project_id,
                    name=mat.name,
                    unit=mat.unit or "",
                    quantity=float(mat.quantity or 0),
                    smeta_total=float(mat.smeta_total or 0),
                    codes=mat.codes or [],
                )
                materials_to_add.append(material)
            db.add_all(materials_to_add)
            await db.flush()

            mat_lookup: dict[tuple[str, str], uuid.UUID] = {
                (_normalize_name(m.name), (m.unit or "").lower().strip()): m.id
                for m in materials_to_add
            }

            items_to_add = []
            for item in parse_result.items:
                raw_unit = item.unit or ""
                raw_qty = float(item.quantity or 0)
                norm_unit, norm_qty = _normalize_unit(raw_unit, raw_qty)
                item_type = item.item_type or "unknown"
                linked_mat_id = (
                    mat_lookup.get((_normalize_name(item.name), norm_unit.lower().strip()))
                    if item_type in ("material", "equipment")
                    else None
                )
                smeta_item = SmetaItem(
                    project_id=project_id,
                    material_id=linked_mat_id,
                    number=item.number,
                    code=item.code or "",
                    name=item.name,
                    unit=norm_unit,
                    quantity=norm_qty,
                    unit_price=float(item.total_price / norm_qty) if norm_qty else 0,
                    total_price=float(item.total_price or 0),
                    item_type=item_type,
                    section=item.section or "",
                )
                items_to_add.append(smeta_item)

            db.add_all(items_to_add)
            await db.flush()

            smeta_upload.parse_status = "completed"
            smeta_upload.parse_error = None
            smeta_upload.parsed_at = datetime.now(timezone.utc)

            work_items = [i for i in items_to_add if i.item_type == "work"]
            if work_items:
                fsnb_codes = [i.code for i in work_items if i.code]
                library_result = await db.execute(
                    select(ContractorPriceLibrary).where(
                        ContractorPriceLibrary.user_id == user_id,
                        ContractorPriceLibrary.fsnb_code.in_(fsnb_codes),
                    )
                )
                library_map: dict[str, ContractorPriceLibrary] = {
                    lib.fsnb_code: lib for lib in library_result.scalars().all()
                }
                contractor_prices = []
                for item in work_items:
                    lib_entry = library_map.get(item.code or "")
                    contractor_prices.append(
                        ContractorPrice(
                            project_id=project_id,
                            smeta_item_id=item.id,
                            fsnb_code=item.code or "",
                            name=item.name,
                            unit=item.unit or "",
                            price=lib_entry.price if lib_entry else None,
                        )
                    )
                db.add_all(contractor_prices)

            await db.commit()
            logger.info("Parsed smeta %s: %d items", upload_id, len(items_to_add))

        except Exception as e:
            logger.error("Background smeta parse failed for %s: %s", upload_id, e, exc_info=True)
            await db.rollback()
            try:
                err_res = await db.execute(
                    select(SmetaUpload).where(SmetaUpload.id == upload_id)
                )
                failed_upload = err_res.scalar_one_or_none()
                if failed_upload is not None:
                    failed_upload.parse_status = "failed"
                    failed_upload.parse_error = str(e)[:1000]
                    await db.commit()
            except Exception:
                logger.error("Failed to persist parse_status=failed for %s", upload_id, exc_info=True)
                await db.rollback()
