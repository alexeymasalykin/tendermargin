"""Contractor work pricelist upload, structure detection, and AI mapping to smeta work items."""
from __future__ import annotations

import asyncio
import logging
import shutil
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

from fastapi import HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models.contractor import ContractorPrice, ContractorPriceLibrary
from app.models.pricelist import MappingTask
from app.models.project import Project
from app.models.smeta import SmetaItem
from app.schemas.pricelist import (
    PricelistMapStatus,
    PricelistMatchPartial,
    PricelistStructure,
    PricelistUploadResult,
)
from app.services.pricelist_service import (
    MAPPING_BATCH_SIZE,
    PREVIEW_ROWS_LIMIT,
    _clamp_structure_values,
    _resolve_core_structure,
)

# Ensure repo root is on sys.path so `core.*` imports resolve when running from `backend/`
_REPO_ROOT = str(Path(__file__).resolve().parents[3])
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

logger = logging.getLogger(__name__)

ALLOWED_EXTENSIONS = {".xlsx", ".xls", ".pdf"}

# Strong references to running background tasks so GC cannot collect them mid-flight
_BACKGROUND_TASKS: set[asyncio.Task] = set()


def _validate_file(filename: str) -> None:
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid extension '{ext}'. Allowed: .xlsx, .xls, .pdf",
        )


def _latest_contractor_file(project_id: uuid.UUID) -> Path | None:
    upload_dir = Path(settings.upload_dir) / str(project_id) / "contractor_pricelist"
    if not upload_dir.exists():
        return None
    files = sorted(upload_dir.glob("*"), key=lambda f: f.stat().st_mtime, reverse=True)
    return files[0] if files else None


async def export_works_rfq_excel(
    project_id: uuid.UUID, db: AsyncSession
) -> bytes:
    """Export clean contractor work-rates RFQ template without customer ceiling prices."""
    from core.rfq_excel import RfqWorkRow, build_works_rfq_excel

    proj = (
        await db.execute(select(Project).where(Project.id == project_id))
    ).scalar_one_or_none()
    works = (
        await db.execute(
            select(SmetaItem)
            .where(
                SmetaItem.project_id == project_id,
                SmetaItem.item_type == "work",
            )
            .order_by(SmetaItem.number)
        )
    ).scalars().all()

    if not works:
        raise HTTPException(
            status_code=400,
            detail="В смете не найдено работ. Сначала загрузите смету.",
        )

    rows = [
        RfqWorkRow(
            smeta_item_id=str(w.id),
            section=w.section or "",
            code=w.code or "",
            name=w.name,
            unit=w.unit or "",
            quantity=float(w.quantity),
        )
        for w in works
    ]
    return build_works_rfq_excel(
        project_name=proj.name if proj else "Тендер",
        project_id=str(project_id),
        works=rows,
    )


async def upload_contractor_pricelist(
    project_id: uuid.UUID,
    upload: UploadFile,
    db: AsyncSession,
    user_id: uuid.UUID | None = None,
) -> PricelistUploadResult:
    _validate_file(upload.filename or "")
    content = await upload.read()

    max_size = settings.max_upload_size_mb * 1024 * 1024
    if len(content) > max_size:
        raise HTTPException(
            status_code=413,
            detail=f"File too large. Maximum size: {settings.max_upload_size_mb}MB",
        )

    rfq_parsed = None
    if (upload.filename or "").lower().endswith(".xlsx"):
        from core.rfq_excel import KIND_MATERIALS, KIND_WORKS, parse_rfq_excel

        rfq_parsed = await asyncio.to_thread(parse_rfq_excel, content)
        if rfq_parsed is not None:
            if rfq_parsed.kind == KIND_MATERIALS:
                raise HTTPException(
                    status_code=400,
                    detail="Этот файл — запрос КП на материалы. Загрузите его в раздел «Прайсы поставщиков».",
                )
            if rfq_parsed.kind != KIND_WORKS:
                rfq_parsed = None
            elif rfq_parsed.project_id is not None and rfq_parsed.project_id != project_id:
                raise HTTPException(
                    status_code=400,
                    detail="Эта ведомость работ сформирована для другого проекта.",
                )

    upload_dir = Path(settings.upload_dir) / str(project_id) / "contractor_pricelist"
    if upload_dir.exists():
        shutil.rmtree(upload_dir)
    upload_dir.mkdir(parents=True, exist_ok=True)

    upload_id = uuid.uuid4()
    safe_name = Path(upload.filename or "contractor_pricelist.xlsx").name
    file_path = upload_dir / f"{upload_id}_{safe_name}"
    file_path.write_bytes(content)

    if rfq_parsed is None:
        return PricelistUploadResult(upload_id=upload_id, filename=safe_name)

    # Instant round-trip import of filled works RFQ template (no LLM required)
    cp_rows = (
        await db.execute(
            select(ContractorPrice).where(ContractorPrice.project_id == project_id)
        )
    ).scalars().all()
    cp_by_item_id = {cp.smeta_item_id: cp for cp in cp_rows}

    library: dict[str, ContractorPriceLibrary] = {}
    if user_id is not None:
        lib_res = await db.execute(
            select(ContractorPriceLibrary).where(ContractorPriceLibrary.user_id == user_id)
        )
        library = {e.fsnb_code: e for e in lib_res.scalars().all()}

    imported_count = 0
    now = datetime.now(timezone.utc)
    for item in rfq_parsed.items:
        if item.price is None:
            continue
        cp = cp_by_item_id.get(item.entity_id)
        if cp is None:
            continue
        cp.price = item.price
        cp.updated_at = now
        imported_count += 1

        if user_id is not None and cp.fsnb_code:
            lib_entry = library.get(cp.fsnb_code)
            if lib_entry is not None:
                lib_entry.price = item.price
                lib_entry.updated_at = now
            else:
                new_lib = ContractorPriceLibrary(
                    user_id=user_id,
                    fsnb_code=cp.fsnb_code,
                    name=cp.name,
                    unit=cp.unit or "",
                    price=item.price,
                )
                db.add(new_lib)
                library[cp.fsnb_code] = new_lib

    await db.commit()
    return PricelistUploadResult(
        upload_id=upload_id,
        filename=safe_name,
        is_rfq_template=True,
        imported_count=imported_count,
    )


async def detect_contractor_structure(
    project_id: uuid.UUID,
) -> PricelistStructure:
    latest = _latest_contractor_file(project_id)
    if latest is None:
        raise HTTPException(status_code=400, detail="No contractor pricelist uploaded")

    file_path = str(latest)
    structure_data: dict = {}
    preview_rows: list[list[str]] = []

    try:
        from core.pricelist_mapper import (
            detect_structure as core_detect,
            read_pricelist_preview,
        )

        preview_rows = await asyncio.to_thread(
            read_pricelist_preview, file_path, PREVIEW_ROWS_LIMIT
        )
        detected = await asyncio.to_thread(core_detect, file_path)
        structure_data = detected if isinstance(detected, dict) else vars(detected)
    except ImportError:
        logger.warning("core.pricelist_mapper not available, returning default structure")
    except Exception as exc:
        logger.error("Contractor structure detection failed: %s", exc, exc_info=True)

    raw_unit = structure_data.get("unit_col")
    raw_vat_rate = structure_data.get("vat_rate")
    clamped = _clamp_structure_values(
        header_row=int(structure_data.get("header_row", 0) or 0),
        name_col=int(structure_data.get("name_col", 0) or 0),
        price_col=int(structure_data["price_col"]) if structure_data.get("price_col") is not None else 1,
        unit_col=int(raw_unit) if raw_unit is not None else None,
        vat_included=bool(structure_data.get("vat_included", True)),
        vat_rate=float(raw_vat_rate) if raw_vat_rate is not None else 20.0,
    )
    header_row = clamped["header_row"]
    name_col = clamped["name_col"]
    price_col = clamped["price_col"]
    unit_col = clamped["unit_col"]

    raw_columns: list[str] = []
    if 0 <= header_row < len(preview_rows):
        raw_columns = preview_rows[header_row]

    return PricelistStructure(
        header_row=header_row,
        name_col=name_col,
        price_col=price_col,
        unit_col=unit_col,
        vat_included=clamped["vat_included"],
        vat_rate=clamped["vat_rate"],
        preview_rows=preview_rows,
        name_column=raw_columns[name_col] if 0 <= name_col < len(raw_columns) else None,
        unit_column=(
            raw_columns[unit_col]
            if unit_col is not None and 0 <= unit_col < len(raw_columns)
            else None
        ),
        price_column=raw_columns[price_col] if 0 <= price_col < len(raw_columns) else None,
        raw_columns=raw_columns,
        extra=clamped,
    )


async def _run_contractor_mapping_task(
    task_id: uuid.UUID,
    project_id: uuid.UUID,
    structure: PricelistStructure,
    user_id: uuid.UUID,
) -> None:
    from app.database import AsyncSessionLocal

    async with AsyncSessionLocal() as db:
        task_res = await db.execute(select(MappingTask).where(MappingTask.id == task_id))
        task = task_res.scalar_one_or_none()
        if task is None:
            return

        try:
            si_result = await db.execute(
                select(SmetaItem)
                .where(
                    SmetaItem.project_id == project_id,
                    SmetaItem.item_type == "work",
                )
                .order_by(SmetaItem.number)
            )
            smeta_items = si_result.scalars().all()
            task.total = len(smeta_items)
            await db.commit()

            if not smeta_items:
                task.status = "failed"
                task.error = "В смете не найдено работ. Сначала загрузите смету."
                task.updated_at = datetime.now(timezone.utc)
                await db.commit()
                return

            latest_file = _latest_contractor_file(project_id)
            if latest_file is None:
                task.status = "failed"
                task.error = "Файл прайса подрядчика не найден"
                task.updated_at = datetime.now(timezone.utc)
                await db.commit()
                return
            initial_file_path = latest_file

            # Library lookup: check cached work prices by FSNB code
            lib_result = await db.execute(
                select(ContractorPriceLibrary).where(ContractorPriceLibrary.user_id == user_id)
            )
            library = {e.fsnb_code: e for e in lib_result.scalars().all()}

            cached: dict[int, dict] = {}
            items_for_llm: list[tuple[int, SmetaItem]] = []

            for i, si in enumerate(smeta_items):
                lib_entry = library.get(si.code) if si.code else None
                if lib_entry and lib_entry.price is not None:
                    cached[i] = {
                        "supplier_name": lib_entry.name,
                        "supplier_price": float(lib_entry.price),
                        "confidence": 1.0,
                        "unit_mismatch": False,
                    }
                else:
                    items_for_llm.append((i, si))

            if cached:
                task.progress = len(cached)
                await db.commit()

            try:
                from core.pricelist_mapper import (
                    PricelistStructure as CoreStructure,
                    WorkItem,
                    map_works,
                    read_pricelist_data,
                )

                resolved = _resolve_core_structure(structure)
                core_structure = CoreStructure(
                    header_row=resolved["header_row"],
                    name_col=resolved["name_col"],
                    price_col=resolved["price_col"],
                    unit_col=resolved["unit_col"],
                    vat_included=resolved["vat_included"],
                    vat_rate=resolved["vat_rate"],
                )

                pricelist_items = await asyncio.to_thread(
                    read_pricelist_data, str(initial_file_path), core_structure
                )

                work_rows = [
                    WorkItem(
                        index=orig_idx,
                        name=si.name,
                        unit=si.unit or "",
                        quantity=float(si.quantity),
                        ceiling_price=float(si.total_price),
                        code=si.code or "",
                    )
                    for orig_idx, si in items_for_llm
                ]

                matches_raw = []
                if work_rows and pricelist_items:
                    done_count = len(cached)
                    for batch_start in range(0, len(work_rows), MAPPING_BATCH_SIZE):
                        chunk = work_rows[batch_start : batch_start + MAPPING_BATCH_SIZE]
                        chunk_matches = await asyncio.to_thread(
                            map_works, chunk, pricelist_items, MAPPING_BATCH_SIZE
                        )
                        matches_raw.extend(chunk_matches)
                        done_count += len(chunk)
                        task.progress = min(done_count, len(smeta_items))
                        task.updated_at = datetime.now(timezone.utc)
                        await db.commit()

                best_by_item: dict[int, dict] = {}
                for mm in matches_raw:
                    idx = mm.material_index
                    entry = {
                        "supplier_name": mm.supplier_name or None,
                        "supplier_price": mm.supplier_price if mm.pricelist_index is not None else None,
                        "confidence": mm.confidence,
                        "unit_mismatch": mm.unit_mismatch,
                    }
                    if idx not in best_by_item or mm.confidence > best_by_item[idx]["confidence"]:
                        best_by_item[idx] = entry

                best_by_item.update(cached)

                matches_dicts = [
                    best_by_item.get(
                        i,
                        {
                            "supplier_name": None,
                            "supplier_price": None,
                            "confidence": 0.0,
                            "unit_mismatch": False,
                        },
                    )
                    for i in range(len(smeta_items))
                ]
            except ImportError as imp_err:
                logger.error("core.pricelist_mapper import failed: %s", imp_err)
                task.status = "failed"
                task.error = f"Модуль маппинга не найден: {imp_err}"
                task.updated_at = datetime.now(timezone.utc)
                await db.commit()
                return

            # Guard against race with a newer upload or newer mapping task
            latest_task_res = await db.execute(
                select(MappingTask.id)
                .where(
                    MappingTask.project_id == project_id,
                    MappingTask.task_type == "contractor",
                )
                .order_by(MappingTask.created_at.desc())
                .limit(1)
            )
            latest_task_id = latest_task_res.scalar_one_or_none()

            if not initial_file_path.exists() or latest_task_id != task_id:
                task.status = "failed"
                task.error = "Superseded by a newer upload or mapping task"
                task.updated_at = datetime.now(timezone.utc)
                await db.commit()
                return

            # Pre-load existing ContractorPrice rows for this project
            cp_res = await db.execute(
                select(ContractorPrice).where(ContractorPrice.project_id == project_id)
            )
            cp_by_item_id = {cp.smeta_item_id: cp for cp in cp_res.scalars().all()}

            partials: list[dict] = []
            for si, match in zip(smeta_items, matches_dicts):
                confidence = min(1.0, max(0.0, float(match.get("confidence", 0))))
                price = match.get("supplier_price")
                unit_mismatch = bool(match.get("unit_mismatch", False))

                # Auto-fill ContractorPrice only when units match and confidence >= 0.5
                if price is not None and confidence >= 0.5 and not unit_mismatch:
                    cp = cp_by_item_id.get(si.id)
                    if cp is not None:
                        cp.price = price
                        cp.updated_at = datetime.now(timezone.utc)

                        # Sync only high-confidence matches into user's contractor library
                        if cp.fsnb_code and confidence >= 0.85:
                            lib_entry = library.get(cp.fsnb_code)
                            if lib_entry:
                                lib_entry.price = price
                                lib_entry.updated_at = datetime.now(timezone.utc)
                            else:
                                new_lib = ContractorPriceLibrary(
                                    user_id=user_id,
                                    fsnb_code=cp.fsnb_code,
                                    name=si.name,
                                    unit=si.unit or "",
                                    price=price,
                                )
                                db.add(new_lib)
                                library[cp.fsnb_code] = new_lib

                status = (
                    "accepted"
                    if confidence >= 0.85 and price is not None and not unit_mismatch
                    else "pending"
                )
                partials.append(
                    PricelistMatchPartial(
                        material_name=si.name,
                        supplier_name=match.get("supplier_name"),
                        supplier_price=price,
                        confidence=confidence,
                        status=status,
                        unit_mismatch=unit_mismatch,
                    ).model_dump()
                )

            task.matches_json = partials
            task.progress = len(smeta_items)
            task.status = "completed"
            task.updated_at = datetime.now(timezone.utc)
            await db.commit()

        except Exception as exc:
            logger.exception("Contractor mapping task %s failed: %s", task_id, exc)
            try:
                await db.rollback()
                err_res = await db.execute(select(MappingTask).where(MappingTask.id == task_id))
                err_task = err_res.scalar_one_or_none()
                if err_task is not None:
                    err_task.status = "failed"
                    err_task.error = str(exc)
                    err_task.updated_at = datetime.now(timezone.utc)
                    await db.commit()
            except Exception:
                logger.exception("Failed to persist contractor mapping failure state")


async def start_contractor_mapping_task(
    project_id: uuid.UUID,
    structure: PricelistStructure,
    user_id: uuid.UUID,
    db: AsyncSession,
) -> str:
    task = MappingTask(
        project_id=project_id,
        task_type="contractor",
        status="running",
        progress=0,
        total=0,
        matches_json=[],
    )
    db.add(task)
    await db.commit()
    await db.refresh(task)

    bg_task = asyncio.create_task(
        _run_contractor_mapping_task(task.id, project_id, structure, user_id)
    )
    _BACKGROUND_TASKS.add(bg_task)
    bg_task.add_done_callback(_BACKGROUND_TASKS.discard)
    return str(task.id)


async def get_contractor_task_status(
    project_id: uuid.UUID,
    task_id: str,
    db: AsyncSession,
) -> PricelistMapStatus:
    try:
        tid = uuid.UUID(task_id)
    except ValueError:
        raise HTTPException(status_code=404, detail="Task not found")

    result = await db.execute(
        select(MappingTask).where(
            MappingTask.id == tid,
            MappingTask.project_id == project_id,
            MappingTask.task_type == "contractor",
        )
    )
    task = result.scalar_one_or_none()
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")

    matches = [PricelistMatchPartial(**m) for m in (task.matches_json or [])]
    return PricelistMapStatus(
        status=task.status,
        progress=task.progress,
        total=task.total,
        matches=matches,
        error=task.error,
    )
