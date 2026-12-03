from __future__ import annotations

from typing import List

from pydantic import BaseModel, Field


class MarginItem(BaseModel):
    name: str
    code: str
    item_type: str
    unit: str
    quantity: float
    ceiling_price: float
    cost_price: float
    margin: float
    margin_pct: float
    status: str  # "green" >15%, "yellow" 5-15%, "red" <5%, "loss" <0%
    has_price: bool = True


class SectionSummary(BaseModel):
    section: str
    item_count: int
    ceiling: float
    cost: float
    margin: float
    margin_pct: float


class MarginResult(BaseModel):
    total_ceiling: float
    total_cost: float
    total_margin: float
    margin_pct: float
    min_profit: float
    max_discount_pct: float
    floor_price: float
    direct_cost: float = 0.0
    overhead_cost: float = 0.0
    tax_amount: float = 0.0
    target_margin_pct: float = 5.0
    tax_regime: str = "osno"
    tax_rate_pct: float = 0.0
    overhead_pct: float = 0.0
    extra_costs: float = 0.0
    priced_ceiling: float = 0.0
    coverage_pct: float = 0.0
    unpriced_count: int = 0
    work_ceiling: float = 0.0
    work_cost: float = 0.0
    work_margin: float = 0.0
    material_ceiling: float = 0.0
    material_cost: float = 0.0
    material_margin: float = 0.0
    sections: List[SectionSummary] = Field(default_factory=list)
    items: List[MarginItem]
