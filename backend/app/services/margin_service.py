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
from app.models.project import Project
from app.models.smeta import SmetaItem
from app.schemas.margin import MarginItem, MarginResult, SectionSummary

MIN_PROFIT_PCT = 0.05
USN_PROFIT_MIN_TAX_RATE = 0.01
ACTIVE_MATCH_STATUSES = ("accepted", "manual")

TAX_REGIME_LABELS = {
    "osno": "ОСНО (без доп. налога с оборота)",
    "usn_income": "УСН Доходы",
    "usn_profit": "УСН Доходы − Расходы",
}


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


def compute_tax_amount(
    revenue: float,
    base_cost: float,
    tax_regime: str,
    tax_rate_pct: float,
) -> float:
    """Compute tax for a given contract revenue and direct+overhead base_cost."""
    if revenue <= 0 or tax_rate_pct <= 0 or tax_regime == "osno":
        return 0.0
    rate = tax_rate_pct / 100.0
    if tax_regime == "usn_income":
        return revenue * rate
    if tax_regime == "usn_profit":
        taxable = max(0.0, revenue - base_cost)
        return max(taxable * rate, revenue * USN_PROFIT_MIN_TAX_RATE)
    return 0.0


def compute_floor_price(
    base_cost: float,
    min_profit: float,
    tax_regime: str,
    tax_rate_pct: float,
) -> float:
    """Minimum contract price P such that P - base_cost - tax(P) >= min_profit."""
    if tax_regime == "osno" or tax_rate_pct <= 0:
        return base_cost + min_profit

    rate = min(0.95, max(0.0, tax_rate_pct / 100.0))
    if tax_regime == "usn_income":
        return (base_cost + min_profit) / (1.0 - rate)
    if tax_regime == "usn_profit":
        # Must satisfy both standard tax on profit and 1% minimum tax on revenue
        p_standard = base_cost + (min_profit / (1.0 - rate))
        p_min_tax = (base_cost + min_profit) / (1.0 - USN_PROFIT_MIN_TAX_RATE)
        return max(p_standard, p_min_tax)
    return base_cost + min_profit


async def calculate_margin(
    project_id: uuid.UUID, db: AsyncSession
) -> MarginResult:
    proj_res = await db.execute(select(Project).where(Project.id == project_id))
    project = proj_res.scalar_one_or_none()

    target_margin_pct = float(project.target_margin_pct) if project is not None else MIN_PROFIT_PCT * 100.0
    tax_regime = project.tax_regime if project is not None else "osno"
    tax_rate_pct = float(project.tax_rate_pct) if project is not None else 0.0
    overhead_pct = float(project.overhead_pct) if project is not None else 0.0
    extra_costs = float(project.extra_costs) if project is not None else 0.0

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
        .order_by(
            PricelistMatch.is_selected.desc(),
            PricelistMatch.supplier_price.asc(),
            PricelistMatch.updated_at.desc(),
        )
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
    direct_cost = 0.0
    positive_ceiling = 0.0
    priced_ceiling = 0.0
    unpriced_count = 0
    has_any_price = False

    work_ceiling = 0.0
    work_cost = 0.0
    material_ceiling = 0.0
    material_cost = 0.0

    # Preserve section order as in smeta
    section_acc: dict[str, dict[str, float | int]] = {}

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
        direct_cost += cost

        if item_type == "work":
            work_ceiling += ceiling
            work_cost += cost
        elif item_type in ("material", "equipment"):
            material_ceiling += ceiling
            material_cost += cost

        sec_name = (si.section or "").strip() or "Без раздела"
        if sec_name not in section_acc:
            section_acc[sec_name] = {"count": 0, "ceiling": 0.0, "cost": 0.0}
        section_acc[sec_name]["count"] = int(section_acc[sec_name]["count"]) + 1
        section_acc[sec_name]["ceiling"] = float(section_acc[sec_name]["ceiling"]) + ceiling
        section_acc[sec_name]["cost"] = float(section_acc[sec_name]["cost"]) + cost

    if not has_any_price:
        raise HTTPException(
            status_code=400,
            detail="No contractor or supplier prices set. Fill at least one contractor or supplier price.",
        )

    overhead_cost = (max(0.0, total_ceiling) * (overhead_pct / 100.0)) + extra_costs
    base_cost = direct_cost + overhead_cost
    tax_amount = compute_tax_amount(total_ceiling, base_cost, tax_regime, tax_rate_pct)
    total_cost = base_cost + tax_amount
    total_margin = total_ceiling - total_cost
    margin_pct_total = (
        (total_margin / total_ceiling * 100) if total_ceiling > 0 else 0.0
    )
    min_profit = max(0.0, total_ceiling) * (target_margin_pct / 100.0)
    floor_price = compute_floor_price(base_cost, min_profit, tax_regime, tax_rate_pct)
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

    sections: List[SectionSummary] = []
    for sec_name, acc in section_acc.items():
        s_ceil = float(acc["ceiling"])
        s_cost = float(acc["cost"])
        s_margin = s_ceil - s_cost
        s_pct = (s_margin / s_ceil * 100) if s_ceil > 0 else 0.0
        sections.append(
            SectionSummary(
                section=sec_name,
                item_count=int(acc["count"]),
                ceiling=round(s_ceil, 2),
                cost=round(s_cost, 2),
                margin=round(s_margin, 2),
                margin_pct=round(s_pct, 2),
            )
        )

    return MarginResult(
        total_ceiling=round(total_ceiling, 2),
        total_cost=round(total_cost, 2),
        total_margin=round(total_margin, 2),
        margin_pct=round(margin_pct_total, 2),
        min_profit=round(min_profit, 2),
        max_discount_pct=round(max_discount_pct, 2),
        floor_price=round(floor_price, 2),
        direct_cost=round(direct_cost, 2),
        overhead_cost=round(overhead_cost, 2),
        tax_amount=round(tax_amount, 2),
        target_margin_pct=round(target_margin_pct, 2),
        tax_regime=tax_regime,
        tax_rate_pct=round(tax_rate_pct, 2),
        overhead_pct=round(overhead_pct, 2),
        extra_costs=round(extra_costs, 2),
        priced_ceiling=round(priced_ceiling, 2),
        coverage_pct=round(coverage_pct, 1),
        unpriced_count=unpriced_count,
        work_ceiling=round(work_ceiling, 2),
        work_cost=round(work_cost, 2),
        work_margin=round(work_ceiling - work_cost, 2),
        material_ceiling=round(material_ceiling, 2),
        material_cost=round(material_cost, 2),
        material_margin=round(material_ceiling - material_cost, 2),
        sections=sections,
        items=items,
    )


async def export_margin_excel(
    project_id: uuid.UUID, db: AsyncSession
) -> bytes:
    result = await calculate_margin(project_id, db)

    wb = Workbook()
    ws = wb.active
    ws.title = "Расчёт маржи"

    regime_label = TAX_REGIME_LABELS.get(result.tax_regime, result.tax_regime)
    display_tax_rate = 0.0 if result.tax_regime == "osno" else result.tax_rate_pct
    ws.append(["Итого НМЦК (потолок)", result.total_ceiling])
    ws.append(["Прямая себестоимость (работы + материалы)", result.direct_cost])
    ws.append([f"Накладные и доп. расходы ({result.overhead_pct:.1f}% + {result.extra_costs:.2f} ₽)", result.overhead_cost])
    ws.append([f"Налог ({regime_label}, {display_tax_rate:.1f}%)", result.tax_amount])
    ws.append(["Полная себестоимость", result.total_cost])
    ws.append(["Чистая маржа", result.total_margin])
    ws.append(["Маржа %", f"{result.margin_pct:.2f}%"])
    ws.append(["Покрытие ценами %", f"{result.coverage_pct:.1f}% (без цены: {result.unpriced_count})"])
    ws.append([f"Целевая прибыль ({result.target_margin_pct:.1f}%)", result.min_profit])
    ws.append(["Макс. снижение %", f"{result.max_discount_pct:.2f}%"])
    ws.append(["Цена пол (с учётом налога и целевой прибыли)", result.floor_price])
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

    # Sheet 2: Section summary
    ws_sec = wb.create_sheet(title="Сводка по разделам")
    sec_headers = ["Раздел", "Позиций", "Потолок, ₽", "Себестоимость, ₽", "Маржа, ₽", "Маржа %"]
    ws_sec.append(sec_headers)
    for col in range(1, len(sec_headers) + 1):
        cell = ws_sec.cell(row=1, column=col)
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="2563EB")
        cell.alignment = Alignment(horizontal="center")

    for sec in result.sections:
        ws_sec.append([
            sec.section,
            sec.item_count,
            sec.ceiling,
            sec.cost,
            sec.margin,
            f"{sec.margin_pct:.2f}%",
        ])

    ws_sec.append([])
    total_direct_margin = round(result.total_ceiling - result.direct_cost, 2)
    total_direct_pct = (
        (total_direct_margin / result.total_ceiling * 100) if result.total_ceiling > 0 else 0.0
    )
    ws_sec.append([
        "ИТОГО (прямые затраты)",
        len(result.items),
        result.total_ceiling,
        result.direct_cost,
        total_direct_margin,
        f"{total_direct_pct:.2f}%",
    ])
    for col in range(1, len(sec_headers) + 1):
        ws_sec.cell(row=ws_sec.max_row, column=col).font = Font(bold=True)

    for col, width in zip("ABCDEF", [45, 10, 16, 18, 16, 12]):
        ws_sec.column_dimensions[col].width = width

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
