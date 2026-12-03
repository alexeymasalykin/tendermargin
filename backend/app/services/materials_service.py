from __future__ import annotations

import io
import sys
import uuid
from pathlib import Path
from typing import List

from fastapi import HTTPException
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.material import Material
from app.models.pricelist import PricelistMatch
from app.models.project import Project
from app.schemas.materials import MaterialOut

_REPO_ROOT = str(Path(__file__).resolve().parents[3])
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)


async def list_materials(
    project_id: uuid.UUID, db: AsyncSession
) -> List[MaterialOut]:
    result = await db.execute(
        select(Material, PricelistMatch)
        .outerjoin(
            PricelistMatch,
            (PricelistMatch.material_id == Material.id)
            & (PricelistMatch.project_id == project_id)
            & (PricelistMatch.status.in_(("accepted", "manual")))
            & (PricelistMatch.supplier_price.is_not(None)),
        )
        .where(Material.project_id == project_id)
        .order_by(
            Material.name,
            PricelistMatch.is_selected.desc().nullslast(),
            PricelistMatch.supplier_price.asc().nullslast(),
            PricelistMatch.updated_at.desc().nullslast(),
        )
    )
    rows = result.all()

    seen_ids: set[uuid.UUID] = set()
    materials = []
    for mat, match in rows:
        if mat.id in seen_ids:
            continue
        seen_ids.add(mat.id)
        sp = float(match.supplier_price) if match and match.supplier_price is not None else None
        supplier_total = float(mat.quantity) * sp if sp is not None else None
        materials.append(
            MaterialOut(
                id=mat.id,
                name=mat.name,
                unit=mat.unit,
                quantity=float(mat.quantity),
                smeta_total=float(mat.smeta_total),
                supplier_price=sp,
                supplier_total=supplier_total,
            )
        )
    return materials


async def export_materials_excel(
    project_id: uuid.UUID, db: AsyncSession
) -> bytes:
    materials = await list_materials(project_id, db)

    wb = Workbook()
    ws = wb.active
    ws.title = "Материалы"

    header_fill = PatternFill("solid", fgColor="2563EB")
    headers = ["№", "Наименование", "Ед.изм.", "Объём", "Цена поставщика", "Сумма"]
    for col, header in enumerate(headers, start=1):
        cell = ws.cell(row=1, column=col, value=header)
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal="center")

    for idx, mat in enumerate(materials, start=1):
        ws.append([
            idx, mat.name, mat.unit, float(mat.quantity),
            mat.supplier_price, mat.supplier_total,
        ])

    ws.column_dimensions["A"].width = 5
    ws.column_dimensions["B"].width = 45
    ws.column_dimensions["C"].width = 10
    ws.column_dimensions["D"].width = 12
    ws.column_dimensions["E"].width = 18
    ws.column_dimensions["F"].width = 18

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


async def export_materials_rfq_excel(
    project_id: uuid.UUID, db: AsyncSession
) -> bytes:
    """Export clean supplier RFQ template without customer ceiling prices."""
    from core.rfq_excel import RfqMaterialRow, build_materials_rfq_excel

    proj = (
        await db.execute(select(Project).where(Project.id == project_id))
    ).scalar_one_or_none()
    mats = (
        await db.execute(
            select(Material)
            .where(Material.project_id == project_id)
            .order_by(Material.name)
        )
    ).scalars().all()

    if not mats:
        raise HTTPException(
            status_code=400,
            detail="В проекте нет материалов. Сначала загрузите смету.",
        )

    rows = [
        RfqMaterialRow(
            material_id=str(m.id),
            name=m.name,
            unit=m.unit or "",
            quantity=float(m.quantity),
        )
        for m in mats
    ]
    return build_materials_rfq_excel(
        project_name=proj.name if proj else "Тендер",
        project_id=str(project_id),
        materials=rows,
    )
