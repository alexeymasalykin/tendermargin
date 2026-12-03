"""Deterministic anomaly detector for Russian construction smetas (GRAND-Smeta, FER/GESN).

Catches common estimator mistakes that sometimes slip even through expertise:
- Unit scale errors (e.g. primer/paint/glue entered in tons instead of kg without dividing by 1000)
- Suspiciously tiny fractional quantities for kg/l/pcs (double division by 1000)
- Single item dominating an abnormally large share of a multi-item smeta
- Unpriced positive-quantity items (total_price == 0)
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Sequence

_TON_UNITS = {"т", "тн", "тонна", "тонн"}
_SMALL_UNITS = {"кг", "л", "литр", "шт", "штука", "штук"}

# Consumables / finishing materials / fasteners matched at word boundary so e.g. "шлак"
# never triggers "лак".
_KG_TYPICAL_RE = re.compile(
    r"(?:^|[^a-zа-яё])("
    r"грунтовк|краск|эмал|лак(?:\b|и|а|у|ом|е|ов)|шпатлев|шпаклев|герметик|"
    r"клей|клея|клеев|мастик|праймер|антисептик|растворител|уайт-спирит|олиф|"
    r"затирк|пена\s+монтаж|саморез|дюбел|шуруп|гвозд|болт|гайк|шайб|анкер|"
    r"электрод|проволок|скотч|лент[аы]"
    r")",
    re.IGNORECASE,
)

# Bulk construction materials legitimately measured in tens/hundreds of tons
_BULK_TON_RE = re.compile(
    r"(?:^|[^a-zа-яё])("
    r"щебен|щебн|песок|песк|грави|шлак|бетон|асфальт|цемент|арматур|"
    r"металлопрокат|сталь|прокат|швеллер|двутавр|труба\s+стальн|сваи|"
    r"отсев|пгс|сухая\s+смесь|смесь\s+песч"
    r")",
    re.IGNORECASE,
)


@dataclass
class AnomalyItemInput:
    item_id: str
    number: int
    code: str
    name: str
    unit: str
    quantity: float
    unit_price: float
    total_price: float
    item_type: str
    section: str = ""


@dataclass
class SmetaAnomaly:
    item_id: str
    item_number: int
    item_name: str
    unit: str
    quantity: float
    total_price: float
    kind: str  # "unit_scale_tons" | "tiny_fractional_qty" | "dominant_share" | "zero_price"
    severity: str  # "high" | "medium"
    title: str
    detail: str


def _normalize_unit(unit: str) -> str:
    return re.sub(r"[^a-zа-яё0-9]+", "", (unit or "").lower().replace("ё", "е"))


def _has_kg_typical_keyword(name: str) -> bool:
    low = (name or "").lower().replace("ё", "е")
    return bool(_KG_TYPICAL_RE.search(low))


def _is_bulk_ton_material(name: str) -> bool:
    low = (name or "").lower().replace("ё", "е")
    return bool(_BULK_TON_RE.search(low))


def detect_smeta_anomalies(items: Sequence[AnomalyItemInput]) -> list[SmetaAnomaly]:
    """Run deterministic anomaly checks over parsed smeta items."""
    if not items:
        return []

    anomalies: list[SmetaAnomaly] = []
    positive_total = sum(it.total_price for it in items if it.total_price > 0)
    total_items_count = len(items)

    for it in items:
        qty = float(it.quantity)
        total = float(it.total_price)
        unit_norm = _normalize_unit(it.unit)
        item_type = (it.item_type or "").lower()

        flagged_ton = False

        # 1. Unit scale error: consumable/finishing material in tons with large qty (kg -> t mistake)
        if unit_norm in _TON_UNITS and qty >= 5.0 and item_type in ("material", "equipment", "unknown"):
            if _has_kg_typical_keyword(it.name):
                flagged_ton = True
                anomalies.append(
                    SmetaAnomaly(
                        item_id=it.item_id,
                        item_number=it.number,
                        item_name=it.name,
                        unit=it.unit,
                        quantity=qty,
                        total_price=total,
                        kind="unit_scale_tons",
                        severity="high",
                        title="Возможна ошибка единиц (кг вместо т)",
                        detail=(
                            f"Объём {qty:g} {it.unit} на сумму {total:,.2f} ₽ для расходного/отделочного материала — "
                            f"проверьте, не забыли ли перевести килограммы в тонны (÷1000)."
                        ),
                    )
                )
            elif (
                total_items_count >= 15
                and qty >= 50.0
                and positive_total > 0
                and total >= positive_total * 0.15
                and not _is_bulk_ton_material(it.name)
            ):
                flagged_ton = True
                share = total / positive_total * 100.0
                anomalies.append(
                    SmetaAnomaly(
                        item_id=it.item_id,
                        item_number=it.number,
                        item_name=it.name,
                        unit=it.unit,
                        quantity=qty,
                        total_price=total,
                        kind="unit_scale_tons",
                        severity="high",
                        title="Подозрительно большой объём в тоннах",
                        detail=(
                            f"Объём {qty:g} {it.unit} ({share:.1f}% всей сметы, {total:,.2f} ₽) — "
                            f"проверьте единицу измерения и коэффициент перевода."
                        ),
                    )
                )

        # 2. Suspiciously tiny fractional qty for kg / l / pcs (likely double ÷1000 or t -> kg)
        if (
            unit_norm in _SMALL_UNITS
            and 0 < qty < 0.05
            and item_type in ("material", "equipment")
        ):
            anomalies.append(
                SmetaAnomaly(
                    item_id=it.item_id,
                    item_number=it.number,
                    item_name=it.name,
                    unit=it.unit,
                    quantity=qty,
                    total_price=total,
                    kind="tiny_fractional_qty",
                    severity="medium",
                    title="Подозрительно малый объём",
                    detail=(
                        f"Указано {qty:g} {it.unit} — проверьте, не перепутаны ли единицы "
                        f"(например, тонны вместо кг или лишнее деление на 1000)."
                    ),
                )
            )

        # 3. Single item dominates >= 25% of a multi-item smeta (skip if already flagged as unit_scale_tons)
        if (
            not flagged_ton
            and total_items_count >= 15
            and positive_total > 0
            and total >= positive_total * 0.25
        ):
            share = total / positive_total * 100.0
            anomalies.append(
                SmetaAnomaly(
                    item_id=it.item_id,
                    item_number=it.number,
                    item_name=it.name,
                    unit=it.unit,
                    quantity=qty,
                    total_price=total,
                    kind="dominant_share",
                    severity="medium",
                    title=f"Позиция занимает {share:.1f}% всей сметы",
                    detail=(
                        f"Сумма {total:,.2f} ₽ ({qty:g} {it.unit}) — перепроверьте объём, "
                        f"кратность единицы измерения и цену за единицу."
                    ),
                )
            )

        # 4. Positive quantity with zero total price (unpriced item in customer smeta)
        if qty > 0 and total == 0:
            anomalies.append(
                SmetaAnomaly(
                    item_id=it.item_id,
                    item_number=it.number,
                    item_name=it.name,
                    unit=it.unit,
                    quantity=qty,
                    total_price=total,
                    kind="zero_price",
                    severity="medium",
                    title="Нулевая стоимость при ненулевом объёме",
                    detail=(
                        f"Объём {qty:g} {it.unit}, но стоимость в смете 0 ₽ — "
                        f"проверьте, учтена ли позиция в другой расценке или пропущена цена."
                    ),
                )
            )

    severity_order = {"high": 0, "medium": 1}
    anomalies.sort(key=lambda a: (severity_order.get(a.severity, 9), a.item_number))
    return anomalies


def summarize_anomalies(anomalies: Sequence[SmetaAnomaly]) -> dict[str, int]:
    high = sum(1 for a in anomalies if a.severity == "high")
    medium = sum(1 for a in anomalies if a.severity == "medium")
    return {"total": len(anomalies), "high": high, "medium": medium}
