from __future__ import annotations

import io
import re
import uuid
from typing import List

from fastapi import HTTPException
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.contractor import ContractorPrice
from app.models.material import Material
from app.models.pricelist import PricelistMatch
from app.models.smeta import SmetaItem
from app.schemas.margin import MarginItem, MarginResult

MIN_PROFIT_PCT = 0.05
ACTIVE_MATCH_STATUSES = ("accepted", "manual")


def _norm_key(name: str, unit: str) -> tuple[str, str]:
    clean_name = re.sub(r"\s+", " ", (name or "").lower().strip())
    return clean_name, (unit or "").lower().strip()


def _item_status(margin_pct: float) -> str:
    if margin_pct < 0:
        return "loss"
    if margin_pct < 5:
        return "red"
    if margin_pct < 15:
        return "yellow"
    return "green"


async def calculate_margin(
    project_id: uuid.UUID, db: AsyncSession
) -> MarginResult:
    result = await db.execute(
        select(SmetaItem, ContractorPrice)
        .outerjoin(
            ContractorPrice,
            (ContractorPrice.smeta_item_id == SmetaItem.id)
            & (ContractorPrice.project_id == project_id),
        )
        .where(SmetaItem.project_id == project_id)
        .order_by(SmetaItem.number)
    )
    rows = result.all()

    if not rows:
        raise HTTPException(
            status_code=400,
            detail="No smeta data found. Upload a smeta first.",
        )

    # Load confirmed/manual supplier prices linked to materials
    match_res = await db.execute(
        select(PricelistMatch, Material)
        .join(Material, PricelistMatch.material_id == Material.id)
        .where(
            PricelistMatch.project_id == project_id,
            PricelistMatch.status.in_(ACTIVE_MATCH_STATUSES),
            PricelistMatch.supplier_price.is_not(None),
        )
        .order_by(PricelistMatch.updated_at.desc())
    )
    price_by_material_id: dict[uuid.UUID, float] = {}
    price_by_name_unit: dict[tuple[str, str], float] = {}
    for match, mat in match_res.all():
        sp = float(match.supplier_price)  # type: ignore[arg-type]
        if mat.id not in price_by_material_id:
            price_by_material_id[mat.id] = sp
        key = _norm_key(mat.name, mat.unit or "")
        if key not in price_by_name_unit:
            price_by_name_unit[key] = sp

    items: List[MarginItem] = []
    total_ceiling = 0.0
    total_cost = 0.0
    positive_ceiling = 0.0
    priced_ceiling = 0.0
    unpriced_count = 0
    has_any_price = False

    work_ceiling = 0.0
    work_cost = 0.0
    material_ceiling = 0.0
    material_cost = 0.0

    for si, cp in rows:
        ceiling = float(si.total_price)
        qty = float(si.quantity)
        item_type = si.item_type or "unknown"

        has_price = False
        cost = ceiling

        if item_type in ("material", "equipment"):
            supplier_unit_price = None
            if si.material_id is not None:
                supplier_unit_price = price_by_material_id.get(si.material_id)
            if supplier_unit_price is None:
                supplier_unit_price = price_by_name_unit.get(
                    _norm_key(si.name, si.unit or "")
                )

            if supplier_unit_price is not None:
                cost = supplier_unit_price * qty
                has_price = True
            elif cp is not None and cp.price is not None:
                cost = float(cp.price) * qty
                has_price = True
        else:
            if cp is not None and cp.price is not None:
                cost = float(cp.price) * qty
                has_price = True

        if ceiling > 0:
            positive_ceiling += ceiling

        if has_price:
            has_any_price = True
            if ceiling > 0:
                priced_ceiling += ceiling
        elif ceiling > 0:
            unpriced_count += 1

        margin = ceiling - cost
        margin_pct = (margin / ceiling * 100) if ceiling > 0 else 0.0

        items.append(
            MarginItem(
                name=si.name,
                code=si.code or "",
                item_type=item_type,
                unit=si.unit or "",
                quantity=qty,
                ceiling_price=round(ceiling, 2),
                cost_price=round(cost, 2),
                margin=round(margin, 2),
                margin_pct=round(margin_pct, 2),
                status=_item_status(margin_pct),
                has_price=has_price,
            )
        )
        total_ceiling += ceiling
        total_cost += cost

        if item_type == "work":
            work_ceiling += ceiling
            work_cost += cost
        elif item_type in ("material", "equipment"):
            material_ceiling += ceiling
            material_cost += cost

    if not has_any_price:
        raise HTTPException(
            status_code=400,
            detail="No contractor or supplier prices set. Fill at least one contractor or supplier price.",
        )

    total_margin = total_ceiling - total_cost
    margin_pct_total = (
        (total_margin / total_ceiling * 100) if total_ceiling > 0 else 0.0
    )
    min_profit = total_ceiling * MIN_PROFIT_PCT
    floor_price = total_cost + min_profit
    max_discount_pct = (
        ((total_ceiling - floor_price) / total_ceiling * 100)
        if total_ceiling > 0
        else 0.0
    )
    coverage_pct = (
        min(100.0, max(0.0, priced_ceiling / positive_ceiling * 100))
        if positive_ceiling > 0
        else 0.0
    )

    return MarginResult(
        total_ceiling=round(total_ceiling, 2),
        total_cost=round(total_cost, 2),
        total_margin=round(total_margin, 2),
        margin_pct=round(margin_pct_total, 2),
        min_profit=round(min_profit, 2),
        max_discount_pct=round(max_discount_pct, 2),
        floor_price=round(floor_price, 2),
        priced_ceiling=round(priced_ceiling, 2),
        coverage_pct=round(coverage_pct, 1),
        unpriced_count=unpriced_count,
        work_ceiling=round(work_ceiling, 2),
        work_cost=round(work_cost, 2),
        work_margin=round(work_ceiling - work_cost, 2),
        material_ceiling=round(material_ceiling, 2),
        material_cost=round(material_cost, 2),
        material_margin=round(material_ceiling - material_cost, 2),
        items=items,
    )


async def export_margin_excel(
    project_id: uuid.UUID, db: AsyncSession
) -> bytes:
    result = await calculate_margin(project_id, db)

    wb = Workbook()
    ws = wb.active
    ws.title = "Расчёт маржи"

    ws.append(["Итого НМЦК (потолок)", result.total_ceiling])
    ws.append(["Себестоимость", result.total_cost])
    ws.append(["Маржа", result.total_margin])
    ws.append(["Маржа %", f"{result.margin_pct:.2f}%"])
    ws.append(["Покрытие ценами %", f"{result.coverage_pct:.1f}% (без цены: {result.unpriced_count})"])
    ws.append(["Мин. прибыль (5%)", result.min_profit])
    ws.append(["Макс. снижение %", f"{result.max_discount_pct:.2f}%"])
    ws.append(["Цена пол (себестоимость + мин. прибыль)", result.floor_price])
    ws.append(["Работы: потолок / себестоимость / маржа", result.work_ceiling, result.work_cost, result.work_margin])
    ws.append(["Материалы и оборудование: потолок / себестоимость / маржа", result.material_ceiling, result.material_cost, result.material_margin])
    ws.append([])

    headers = [
        "№", "Наименование", "Код", "Тип", "Ед.изм.", "Кол-во",
        "Потолок", "Себестоимость", "Маржа", "Маржа %", "Статус",
    ]
    ws.append(headers)
    header_row_idx = ws.max_row
    for col in range(1, len(headers) + 1):
        cell = ws.cell(row=header_row_idx, column=col)
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="2563EB")
        cell.alignment = Alignment(horizontal="center")

    STATUS_COLORS = {
        "green": "16A34A",
        "yellow": "EAB308",
        "red": "DC2626",
        "loss": "7F1D1D",
        "unpriced": "64748B",
    }
    STATUS_LABELS = {
        "green": "Норма",
        "yellow": "Внимание",
        "red": "Риск",
        "loss": "Убыток",
        "unpriced": "Нет цены",
    }

    for idx, item in enumerate(result.items, start=1):
        display_status = item.status if item.has_price else "unpriced"
        ws.append([
            idx, item.name, item.code, item.item_type, item.unit,
            item.quantity, item.ceiling_price, item.cost_price,
            item.margin, f"{item.margin_pct:.2f}%",
            STATUS_LABELS.get(display_status, display_status),
        ])
        status_cell = ws.cell(row=ws.max_row, column=11)
        color = STATUS_COLORS.get(display_status, "64748B")
        status_cell.fill = PatternFill("solid", fgColor=color)
        status_cell.font = Font(color="FFFFFF")

    for col, width in zip("ABCDEFGHIJK", [5, 45, 18, 12, 10, 10, 15, 15, 15, 10, 14]):
        ws.column_dimensions[col].width = width

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
