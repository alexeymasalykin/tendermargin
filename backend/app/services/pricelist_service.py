from __future__ import annotations

import asyncio
import logging
import re
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional

from fastapi import HTTPException, UploadFile
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models.material import Material
from app.models.pricelist import MappingTask, PricelistMatch, PricelistUpload, SupplierPriceLibrary
from app.schemas.pricelist import (
    PricelistMapStatus,
    PricelistMatchOut,
    PricelistMatchPartial,
    PricelistStructure,
    PricelistUploadOut,
    PricelistUploadResult,
)

# Ensure repo root is on sys.path so `core.*` imports resolve when running from `backend/`
_REPO_ROOT = str(Path(__file__).resolve().parents[3])
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

logger = logging.getLogger(__name__)

ALLOWED_PRICELIST_EXTENSIONS = {".xlsx", ".xls", ".pdf"}
PREVIEW_ROWS_LIMIT = 8
MAPPING_BATCH_SIZE = 12

# Strong references to running background tasks so GC cannot collect them mid-flight
_BACKGROUND_TASKS: set[asyncio.Task] = set()
_PROJECT_WRITE_LOCKS: dict[uuid.UUID, asyncio.Lock] = {}


def _get_project_lock(project_id: uuid.UUID) -> asyncio.Lock:
    lock = _PROJECT_WRITE_LOCKS.get(project_id)
    if lock is None:
        lock = asyncio.Lock()
        _PROJECT_WRITE_LOCKS[project_id] = lock
    return lock


async def _reconcile_selected_matches(
    project_id: uuid.UUID,
    material_ids: list[uuid.UUID],
    db: AsyncSession,
    preferred_by_material: dict[uuid.UUID, uuid.UUID] | None = None,
) -> None:
    """Ensure exactly one optimal match is marked is_selected=True per material.

    Rules:
    - Active candidates are matches with status in ("accepted", "manual") and supplier_price is not None.
    - If preferred_by_material specifies an active match, it wins.
    - Otherwise, if a currently selected match is manual & active, keep it.
    - Otherwise, select the cheapest active match.
    - If no active matches exist, select the first available match (so single-supplier UI remains clean).
    """
    if not material_ids:
        return

    res = await db.execute(
        select(PricelistMatch)
        .where(
            PricelistMatch.project_id == project_id,
            PricelistMatch.material_id.in_(material_ids),
        )
        .order_by(
            PricelistMatch.supplier_price.asc().nullslast(),
            PricelistMatch.updated_at.desc(),
        )
    )
    by_mat: dict[uuid.UUID, list[PricelistMatch]] = {}
    for m in res.scalars().all():
        by_mat.setdefault(m.material_id, []).append(m)

    preferred = preferred_by_material or {}
    for mat_id, candidates in by_mat.items():
        active = [
            c for c in candidates
            if c.status in ("accepted", "manual") and c.supplier_price is not None
        ]
        winner: Optional[PricelistMatch] = None
        pref_id = preferred.get(mat_id)
        if pref_id is not None:
            winner = next((c for c in active if c.id == pref_id), None)

        if winner is None and active:
            manual_sel = next((c for c in active if c.is_selected and c.status == "manual"), None)
            winner = manual_sel if manual_sel is not None else active[0]
        elif winner is None and candidates:
            winner = candidates[0]

        for c in candidates:
            c.is_selected = winner is not None and c.id == winner.id


def _validate_pricelist_file(filename: str) -> None:
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_PRICELIST_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid extension '{ext}'. Allowed: .xlsx, .xls, .pdf",
        )


def _normalize_material_name(name: str) -> str:
    """Normalize material name for library lookup: lowercase, collapse whitespace."""
    s = name.lower().strip()
    return re.sub(r"\s+", " ", s)


def _clamp_structure_values(
    header_row: int,
    name_col: int,
    price_col: int,
    unit_col: int | None,
    vat_included: bool,
    vat_rate: float,
) -> dict:
    safe_unit = unit_col if (unit_col is not None and unit_col >= 0) else None
    return {
        "header_row": max(0, int(header_row)),
        "name_col": max(0, int(name_col)),
        "price_col": max(0, int(price_col)),
        "unit_col": safe_unit,
        "vat_included": bool(vat_included),
        "vat_rate": max(0.0, min(100.0, float(vat_rate))),
    }


def _resolve_core_structure(structure: PricelistStructure) -> dict:
    """Resolve 0-based column/row indices from PricelistStructure, supporting legacy `extra`."""
    ex = structure.extra or {}
    fields_set = structure.model_fields_set

    header_row = structure.header_row if "header_row" in fields_set else int(ex.get("header_row", structure.header_row) or 0)
    name_col = structure.name_col if "name_col" in fields_set else int(ex.get("name_col", structure.name_col) or 0)
    price_col = structure.price_col if "price_col" in fields_set else int(
        ex.get("price_col") if ex.get("price_col") is not None else structure.price_col
    )
    if "unit_col" in fields_set:
        unit_col = structure.unit_col
    elif "unit_col" in ex:
        unit_col = int(ex["unit_col"]) if ex["unit_col"] is not None else None
    else:
        unit_col = structure.unit_col
    vat_included = structure.vat_included if "vat_included" in fields_set else bool(ex.get("vat_included", structure.vat_included))
    raw_vat = ex.get("vat_rate") if "vat_rate" not in fields_set and "vat_rate" in ex else structure.vat_rate
    vat_rate = float(raw_vat) if raw_vat is not None else 20.0

    return _clamp_structure_values(
        header_row=header_row,
        name_col=name_col,
        price_col=price_col,
        unit_col=unit_col,
        vat_included=vat_included,
        vat_rate=vat_rate,
    )


async def _get_upload_or_latest(
    project_id: uuid.UUID,
    db: AsyncSession,
    upload_id: Optional[uuid.UUID] = None,
) -> Optional[PricelistUpload]:
    stmt = select(PricelistUpload).where(PricelistUpload.project_id == project_id)
    if upload_id is not None:
        stmt = stmt.where(PricelistUpload.id == upload_id)
    else:
        stmt = stmt.order_by(PricelistUpload.created_at.desc()).limit(1)
    res = await db.execute(stmt)
    return res.scalar_one_or_none()


async def upload_pricelist(
    project_id: uuid.UUID,
    upload: UploadFile,
    db: AsyncSession,
    supplier_label: Optional[str] = None,
    user_id: Optional[uuid.UUID] = None,
) -> PricelistUploadResult:
    _validate_pricelist_file(upload.filename or "")
    content = await upload.read()

    max_size = settings.max_upload_size_mb * 1024 * 1024
    if len(content) > max_size:
        raise HTTPException(
            status_code=413,
            detail=f"File too large. Maximum size: {settings.max_upload_size_mb}MB",
        )

    # Check if this is a TenderMargin RFQ template for instant zero-LLM import
    rfq_parsed = None
    if (upload.filename or "").lower().endswith(".xlsx"):
        from core.rfq_excel import KIND_MATERIALS, KIND_WORKS, parse_rfq_excel

        rfq_parsed = await asyncio.to_thread(parse_rfq_excel, content)
        if rfq_parsed is not None:
            if rfq_parsed.kind == KIND_WORKS:
                raise HTTPException(
                    status_code=400,
                    detail="Этот файл — ведомость работ подрядчика. Загрузите его в раздел «Расценки подрядчика».",
                )
            if rfq_parsed.kind != KIND_MATERIALS:
                rfq_parsed = None
            elif rfq_parsed.project_id is not None and rfq_parsed.project_id != project_id:
                raise HTTPException(
                    status_code=400,
                    detail="Этот шаблон КП сформирован для другого проекта.",
                )

    upload_id = uuid.uuid4()
    upload_dir = Path(settings.upload_dir) / str(project_id) / "pricelist"
    upload_dir.mkdir(parents=True, exist_ok=True)
    safe_name = Path(upload.filename or "pricelist.xlsx").name
    file_path = upload_dir / f"{upload_id}_{safe_name}"
    file_path.write_bytes(content)

    label = (supplier_label or "").strip()[:255] or Path(safe_name).stem[:255]

    pl_upload = PricelistUpload(
        id=upload_id,
        project_id=project_id,
        filename=safe_name,
        supplier_label=label,
        file_path=str(file_path),
    )
    db.add(pl_upload)

    if rfq_parsed is None:
        await db.commit()
        await db.refresh(pl_upload)
        return PricelistUploadResult(
            upload_id=pl_upload.id,
            filename=pl_upload.filename,
            supplier_label=pl_upload.supplier_label,
        )

    # Instant round-trip import of filled RFQ template (no LLM required)
    source_tag = f"rfq:{label}"[:255]
    async with _get_project_lock(project_id):
        await db.flush()
        mats = (
            await db.execute(select(Material).where(Material.project_id == project_id))
        ).scalars().all()

        parsed_by_id = {it.entity_id: it for it in rfq_parsed.items}
        imported_count = 0
        affected_mat_ids: list[uuid.UUID] = []
        library_entries: list[tuple[str, str, str, float]] = []

        for mat in mats:
            parsed_item = parsed_by_id.get(mat.id)
            price = parsed_item.price if parsed_item is not None else None
            note = parsed_item.note if parsed_item is not None else ""
            status = "accepted" if price is not None else "pending"
            if price is not None:
                imported_count += 1
                library_entries.append((
                    _normalize_material_name(mat.name),
                    note or mat.name,
                    mat.unit or "",
                    float(price),
                ))

            db.add(
                PricelistMatch(
                    project_id=project_id,
                    pricelist_upload_id=pl_upload.id,
                    material_id=mat.id,
                    supplier_name=note or mat.name,
                    supplier_price=price,
                    confidence=1.0 if price is not None else 0.0,
                    status=status,
                    unit_mismatch=False,
                    is_selected=False,
                )
            )
            affected_mat_ids.append(mat.id)

        await db.flush()
        await _reconcile_selected_matches(project_id, affected_mat_ids, db)

        if user_id is not None and library_entries:
            lib_rows = (
                await db.execute(
                    select(SupplierPriceLibrary).where(SupplierPriceLibrary.user_id == user_id)
                )
            ).scalars().all()
            lib_by_key = {(e.normalized_name, e.unit): e for e in lib_rows}
            now = datetime.now(timezone.utc)

            for norm_name, s_name, unit, price in library_entries:
                ex = lib_by_key.get((norm_name, unit))
                if ex is not None:
                    ex.supplier_name = s_name
                    ex.price = price
                    ex.source = source_tag
                    ex.updated_at = now
                else:
                    new_lib = SupplierPriceLibrary(
                        user_id=user_id,
                        normalized_name=norm_name,
                        supplier_name=s_name,
                        unit=unit,
                        price=price,
                        source=source_tag,
                    )
                    db.add(new_lib)
                    lib_by_key[(norm_name, unit)] = new_lib

        await db.commit()
        await db.refresh(pl_upload)

    return PricelistUploadResult(
        upload_id=pl_upload.id,
        filename=pl_upload.filename,
        supplier_label=pl_upload.supplier_label,
        is_rfq_template=True,
        imported_count=imported_count,
    )


async def list_pricelist_uploads(
    project_id: uuid.UUID, db: AsyncSession
) -> List[PricelistUploadOut]:
    res = await db.execute(
        select(
            PricelistUpload,
            func.count(PricelistMatch.id).label("match_count"),
        )
        .outerjoin(
            PricelistMatch,
            PricelistMatch.pricelist_upload_id == PricelistUpload.id,
        )
        .where(PricelistUpload.project_id == project_id)
        .group_by(PricelistUpload.id)
        .order_by(PricelistUpload.created_at.desc())
    )
    return [
        PricelistUploadOut(
            id=u.id,
            filename=u.filename,
            supplier_label=u.supplier_label or Path(u.filename).stem,
            match_count=int(cnt),
            created_at=u.created_at,
        )
        for u, cnt in res.all()
    ]


async def delete_pricelist_upload(
    project_id: uuid.UUID,
    upload_id: uuid.UUID,
    db: AsyncSession,
) -> None:
    pl_upload = await _get_upload_or_latest(project_id, db, upload_id=upload_id)
    if pl_upload is None:
        raise HTTPException(status_code=404, detail="Pricelist upload not found")

    # Find materials whose selected match belonged to this upload
    affected_res = await db.execute(
        select(PricelistMatch.material_id).where(
            PricelistMatch.project_id == project_id,
            PricelistMatch.pricelist_upload_id == upload_id,
            PricelistMatch.is_selected.is_(True),
        )
    )
    affected_material_ids = [row[0] for row in affected_res.all()]

    file_path = Path(pl_upload.file_path)
    await db.execute(
        delete(PricelistMatch).where(
            PricelistMatch.project_id == project_id,
            PricelistMatch.pricelist_upload_id == upload_id,
        )
    )
    await db.delete(pl_upload)
    await db.flush()

    # Re-select cheapest active match from remaining uploads for affected materials
    if affected_material_ids:
        await _reconcile_selected_matches(project_id, affected_material_ids, db)

    await db.commit()

    try:
        if file_path.exists():
            file_path.unlink()
    except OSError:
        logger.warning("Could not remove deleted pricelist file %s", file_path)


async def detect_structure(
    project_id: uuid.UUID,
    db: AsyncSession,
    upload_id: Optional[uuid.UUID] = None,
) -> PricelistStructure:
    pl_upload = await _get_upload_or_latest(project_id, db, upload_id=upload_id)
    if pl_upload is None:
        raise HTTPException(status_code=400, detail="No pricelist uploaded for this project")

    structure_data: dict = {}
    preview_rows: list[list[str]] = []

    try:
        from core.pricelist_mapper import (
            detect_structure as core_detect,
            read_pricelist_preview,
        )

        preview_rows = await asyncio.to_thread(
            read_pricelist_preview, pl_upload.file_path, PREVIEW_ROWS_LIMIT
        )
        detected = await asyncio.to_thread(core_detect, pl_upload.file_path)
        structure_data = detected if isinstance(detected, dict) else vars(detected)
    except ImportError:
        logger.warning("core.pricelist_mapper not available, returning default structure")
    except Exception as exc:
        logger.error("Failed to detect pricelist structure: %s", exc, exc_info=True)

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
    vat_included = clamped["vat_included"]
    vat_rate = clamped["vat_rate"]

    raw_columns: list[str] = []
    if 0 <= header_row < len(preview_rows):
        raw_columns = preview_rows[header_row]

    persisted = {
        "header_row": header_row,
        "name_col": name_col,
        "price_col": price_col,
        "unit_col": unit_col,
        "vat_included": vat_included,
        "vat_rate": vat_rate,
    }
    pl_upload.structure_json = persisted
    await db.commit()

    return PricelistStructure(
        header_row=header_row,
        name_col=name_col,
        price_col=price_col,
        unit_col=unit_col,
        vat_included=vat_included,
        vat_rate=vat_rate,
        preview_rows=preview_rows,
        name_column=raw_columns[name_col] if 0 <= name_col < len(raw_columns) else None,
        unit_column=(
            raw_columns[unit_col]
            if unit_col is not None and 0 <= unit_col < len(raw_columns)
            else None
        ),
        price_column=raw_columns[price_col] if 0 <= price_col < len(raw_columns) else None,
        raw_columns=raw_columns,
        extra=persisted,
    )


async def _run_mapping_task(
    task_id: uuid.UUID,
    project_id: uuid.UUID,
    structure: PricelistStructure,
    user_id: uuid.UUID,
    upload_id: Optional[uuid.UUID] = None,
) -> None:
    from app.database import AsyncSessionLocal

    async with AsyncSessionLocal() as db:
        task_res = await db.execute(select(MappingTask).where(MappingTask.id == task_id))
        task = task_res.scalar_one_or_none()
        if task is None:
            return

        try:
            mat_result = await db.execute(
                select(Material).where(Material.project_id == project_id)
            )
            materials = mat_result.scalars().all()

            pl_upload = await _get_upload_or_latest(project_id, db, upload_id=upload_id)
            if pl_upload is None:
                raise ValueError("No pricelist upload found")
            target_upload_id = pl_upload.id

            task.total = len(materials)
            await db.commit()

            # Check if this is the first pricelist with matches in the project;
            # for additional supplier pricelists we want fresh matching against the new file
            # rather than shadowing it with cached library prices from an earlier supplier.
            other_matches_res = await db.execute(
                select(PricelistMatch.id)
                .where(
                    PricelistMatch.project_id == project_id,
                    (PricelistMatch.pricelist_upload_id != target_upload_id)
                    | (PricelistMatch.pricelist_upload_id.is_(None)),
                )
                .limit(1)
            )
            has_other_suppliers = other_matches_res.scalar_one_or_none() is not None

            cached_matches: dict[int, dict] = {}
            materials_for_llm: list[tuple[int, Material]] = []

            if not has_other_suppliers:
                lib_result = await db.execute(
                    select(SupplierPriceLibrary).where(SupplierPriceLibrary.user_id == user_id)
                )
                library = {(e.normalized_name, e.unit): e for e in lib_result.scalars().all()}
                for i, mat in enumerate(materials):
                    norm = _normalize_material_name(mat.name)
                    lib_entry = library.get((norm, mat.unit or ""))
                    if lib_entry:
                        cached_matches[i] = {
                            "supplier_name": lib_entry.supplier_name,
                            "supplier_price": float(lib_entry.price),
                            "confidence": 1.0,
                            "unit_mismatch": False,
                        }
                    else:
                        materials_for_llm.append((i, mat))
            else:
                materials_for_llm = list(enumerate(materials))

            if cached_matches:
                task.progress = len(cached_matches)
                await db.commit()

            try:
                from core.materials import MaterialRow
                from core.pricelist_mapper import (
                    PricelistStructure as CoreStructure,
                    map_materials,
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

                pl_upload.structure_json = resolved
                await db.commit()

                pricelist_items = await asyncio.to_thread(
                    read_pricelist_data, pl_upload.file_path, core_structure
                )

                material_rows = [
                    MaterialRow(
                        index=orig_idx,
                        name=m.name,
                        unit=m.unit or "",
                        quantity=float(m.quantity),
                        smeta_total=float(m.smeta_total),
                        codes=m.codes or [],
                    )
                    for orig_idx, m in materials_for_llm
                ]

                matches_raw = []
                if material_rows and pricelist_items:
                    done_count = len(cached_matches)
                    for batch_start in range(0, len(material_rows), MAPPING_BATCH_SIZE):
                        chunk = material_rows[batch_start : batch_start + MAPPING_BATCH_SIZE]
                        chunk_matches = await asyncio.to_thread(
                            map_materials, chunk, pricelist_items, MAPPING_BATCH_SIZE
                        )
                        matches_raw.extend(chunk_matches)
                        done_count += len(chunk)
                        task.progress = min(done_count, len(materials))
                        task.updated_at = datetime.now(timezone.utc)
                        await db.commit()

                best_by_material: dict[int, dict] = {}
                for mm in matches_raw:
                    idx = mm.material_index
                    entry = {
                        "supplier_name": mm.supplier_name or None,
                        "supplier_price": mm.supplier_price if mm.pricelist_index is not None else None,
                        "confidence": mm.confidence,
                        "unit_mismatch": mm.unit_mismatch,
                    }
                    if idx not in best_by_material or mm.confidence > best_by_material[idx]["confidence"]:
                        best_by_material[idx] = entry

                best_by_material.update(cached_matches)

                matches_dicts = [
                    best_by_material.get(
                        i,
                        {
                            "supplier_name": None,
                            "supplier_price": None,
                            "confidence": 0.0,
                            "unit_mismatch": False,
                        },
                    )
                    for i in range(len(materials))
                ]
            except ImportError:
                matches_dicts = [
                    {
                        "supplier_name": None,
                        "supplier_price": None,
                        "confidence": 0.0,
                        "unit_mismatch": False,
                    }
                    for _ in materials
                ]

            # Serialize match writes per project to prevent concurrent multi-supplier selection races
            async with _get_project_lock(project_id):
                still_exists = await _get_upload_or_latest(project_id, db, upload_id=target_upload_id)
                if still_exists is None:
                    task.status = "failed"
                    task.error = "Pricelist upload was deleted during mapping"
                    task.updated_at = datetime.now(timezone.utc)
                    await db.commit()
                    return

                # Delete only previous matches for THIS upload, preserving other suppliers
                await db.execute(
                    delete(PricelistMatch).where(
                        PricelistMatch.project_id == project_id,
                        PricelistMatch.pricelist_upload_id == target_upload_id,
                    )
                )

                partials: list[dict] = []
                for mat, match in zip(materials, matches_dicts):
                    confidence = float(match.get("confidence", 0))
                    supplier_price = match.get("supplier_price")
                    unit_mismatch = bool(match.get("unit_mismatch", False))
                    status = (
                        "accepted"
                        if confidence >= 0.85 and supplier_price is not None and not unit_mismatch
                        else "pending"
                    )

                    pm = PricelistMatch(
                        project_id=project_id,
                        pricelist_upload_id=target_upload_id,
                        material_id=mat.id,
                        supplier_name=match.get("supplier_name"),
                        supplier_price=supplier_price,
                        confidence=confidence,
                        status=status,
                        unit_mismatch=unit_mismatch,
                        is_selected=False,
                    )
                    db.add(pm)

                    partials.append(
                        PricelistMatchPartial(
                            material_name=mat.name,
                            supplier_name=match.get("supplier_name"),
                            supplier_price=supplier_price,
                            confidence=confidence,
                            status=status,
                            unit_mismatch=unit_mismatch,
                        ).model_dump()
                    )

                await db.flush()
                await _reconcile_selected_matches(
                    project_id, [m.id for m in materials], db
                )

                task.matches_json = partials
                task.progress = len(materials)
                task.status = "completed"
                task.updated_at = datetime.now(timezone.utc)
                await db.commit()

        except Exception as exc:
            logger.exception("Mapping task %s failed: %s", task_id, exc)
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
                logger.exception("Failed to persist mapping task failure state")


async def start_mapping_task(
    project_id: uuid.UUID,
    structure: PricelistStructure,
    user_id: uuid.UUID,
    db: AsyncSession,
    upload_id: Optional[uuid.UUID] = None,
) -> str:
    task = MappingTask(
        project_id=project_id,
        task_type="supplier",
        status="running",
        progress=0,
        total=0,
        matches_json=[],
    )
    db.add(task)
    await db.commit()
    await db.refresh(task)

    bg_task = asyncio.create_task(
        _run_mapping_task(task.id, project_id, structure, user_id, upload_id=upload_id)
    )
    _BACKGROUND_TASKS.add(bg_task)
    bg_task.add_done_callback(_BACKGROUND_TASKS.discard)
    return str(task.id)


async def get_task_status(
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
            MappingTask.task_type == "supplier",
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


async def list_pricelist_matches(
    project_id: uuid.UUID, db: AsyncSession
) -> List[PricelistMatchOut]:
    result = await db.execute(
        select(PricelistMatch, Material.name, Material.unit, PricelistUpload.supplier_label, PricelistUpload.filename)
        .join(Material, PricelistMatch.material_id == Material.id)
        .outerjoin(PricelistUpload, PricelistMatch.pricelist_upload_id == PricelistUpload.id)
        .where(PricelistMatch.project_id == project_id)
        .order_by(
            Material.name.asc(),
            PricelistMatch.is_selected.desc(),
            PricelistMatch.supplier_price.asc().nullslast(),
            PricelistMatch.updated_at.desc(),
        )
    )
    return [
        PricelistMatchOut(
            id=m.id,
            material_id=m.material_id,
            pricelist_upload_id=m.pricelist_upload_id,
            supplier_label=s_label or (Path(fname).stem if fname else ""),
            material_name=name,
            material_unit=unit or "",
            supplier_name=m.supplier_name,
            supplier_price=float(m.supplier_price) if m.supplier_price is not None else None,
            confidence=float(m.confidence) if m.confidence is not None else None,
            status=m.status,
            unit_mismatch=bool(m.unit_mismatch),
            is_selected=bool(m.is_selected),
            updated_at=m.updated_at,
        )
        for m, name, unit, s_label, fname in result.all()
    ]


async def select_pricelist_match(
    project_id: uuid.UUID,
    match_id: uuid.UUID,
    db: AsyncSession,
) -> PricelistMatchOut:
    res = await db.execute(
        select(PricelistMatch, Material.name, Material.unit, PricelistUpload.supplier_label, PricelistUpload.filename)
        .join(Material, PricelistMatch.material_id == Material.id)
        .outerjoin(PricelistUpload, PricelistMatch.pricelist_upload_id == PricelistUpload.id)
        .where(
            PricelistMatch.id == match_id,
            PricelistMatch.project_id == project_id,
        )
    )
    row = res.one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Match not found")

    target_match, mat_name, mat_unit, s_label, fname = row
    if target_match.supplier_price is None:
        raise HTTPException(status_code=400, detail="Cannot select a match without a price")

    if target_match.status in ("pending", "rejected"):
        target_match.status = "accepted"
    target_match.updated_at = datetime.now(timezone.utc)

    await _reconcile_selected_matches(
        project_id,
        [target_match.material_id],
        db,
        preferred_by_material={target_match.material_id: target_match.id},
    )

    await db.commit()
    await db.refresh(target_match)

    return PricelistMatchOut(
        id=target_match.id,
        material_id=target_match.material_id,
        pricelist_upload_id=target_match.pricelist_upload_id,
        supplier_label=s_label or (Path(fname).stem if fname else ""),
        material_name=mat_name,
        material_unit=mat_unit or "",
        supplier_name=target_match.supplier_name,
        supplier_price=float(target_match.supplier_price) if target_match.supplier_price is not None else None,
        confidence=float(target_match.confidence) if target_match.confidence is not None else None,
        status=target_match.status,
        unit_mismatch=bool(target_match.unit_mismatch),
        is_selected=bool(target_match.is_selected),
        updated_at=target_match.updated_at,
    )


async def update_matches(
    project_id: uuid.UUID,
    updates: List[dict],
    user_id: uuid.UUID,
    db: AsyncSession,
) -> List[PricelistMatchOut]:
    result = await db.execute(
        select(PricelistMatch).where(PricelistMatch.project_id == project_id)
    )
    all_matches = result.scalars().all()
    matches_map = {str(m.id): m for m in all_matches}

    mat_result = await db.execute(
        select(Material).where(Material.project_id == project_id)
    )
    materials_by_id = {m.id: m for m in mat_result.scalars().all()}

    up_result = await db.execute(
        select(PricelistUpload).where(PricelistUpload.project_id == project_id)
    )
    uploads_by_id = {u.id: u for u in up_result.scalars().all()}

    updated: list[PricelistMatch] = []
    library_entries: list[tuple[str, str, str, float, str]] = []
    preferred_by_mat: dict[uuid.UUID, uuid.UUID] = {}
    affected_mat_ids: list[uuid.UUID] = []

    for upd in updates:
        match = matches_map.get(str(upd["id"]))
        if match is None:
            raise HTTPException(
                status_code=404, detail=f"Match {upd['id']} not found"
            )

        clear_price = bool(upd.get("clear_price", False))
        new_status = upd.get("status")
        new_price = upd.get("supplier_price")

        if clear_price or (new_status == "rejected" and new_price is None):
            match.supplier_price = None
        elif new_price is not None:
            match.supplier_price = new_price

        if new_status is not None:
            match.status = new_status

        match.updated_at = datetime.now(timezone.utc)
        updated.append(match)
        affected_mat_ids.append(match.material_id)

        if match.status in ("accepted", "manual") and match.supplier_price is not None:
            preferred_by_mat[match.material_id] = match.id
            mat = materials_by_id.get(match.material_id)
            if mat:
                library_entries.append((
                    _normalize_material_name(mat.name),
                    match.supplier_name or mat.name,
                    mat.unit or "",
                    float(match.supplier_price),
                    "manual" if match.status == "manual" else "pricelist",
                ))

    await db.flush()
    await _reconcile_selected_matches(
        project_id, affected_mat_ids, db, preferred_by_material=preferred_by_mat
    )

    for norm_name, supplier_name, unit, price, source in library_entries:
        existing = await db.execute(
            select(SupplierPriceLibrary).where(
                SupplierPriceLibrary.user_id == user_id,
                SupplierPriceLibrary.normalized_name == norm_name,
                SupplierPriceLibrary.unit == unit,
            )
        )
        lib_entry = existing.scalar_one_or_none()
        if lib_entry:
            lib_entry.supplier_name = supplier_name
            lib_entry.price = price
            lib_entry.source = source
            lib_entry.updated_at = datetime.now(timezone.utc)
        else:
            db.add(SupplierPriceLibrary(
                user_id=user_id,
                normalized_name=norm_name,
                supplier_name=supplier_name,
                unit=unit,
                price=price,
                source=source,
            ))

    await db.commit()

    out: list[PricelistMatchOut] = []
    for m in updated:
        mat = materials_by_id.get(m.material_id)
        up = uploads_by_id.get(m.pricelist_upload_id) if m.pricelist_upload_id else None
        out.append(
            PricelistMatchOut(
                id=m.id,
                material_id=m.material_id,
                pricelist_upload_id=m.pricelist_upload_id,
                supplier_label=(up.supplier_label or Path(up.filename).stem) if up else "",
                material_name=mat.name if mat else "",
                material_unit=(mat.unit or "") if mat else "",
                supplier_name=m.supplier_name,
                supplier_price=float(m.supplier_price) if m.supplier_price is not None else None,
                confidence=float(m.confidence) if m.confidence is not None else None,
                status=m.status,
                unit_mismatch=bool(m.unit_mismatch),
                is_selected=bool(m.is_selected),
                updated_at=m.updated_at,
            )
        )
    return out
