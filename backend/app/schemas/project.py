from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field

TaxRegime = Literal["osno", "usn_income", "usn_profit"]


class ProjectCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    description: str = Field(default="", max_length=5000)
    target_margin_pct: float = Field(default=5.0, ge=0.0, le=90.0)
    tax_regime: TaxRegime = "osno"
    tax_rate_pct: float = Field(default=0.0, ge=0.0, le=50.0)
    overhead_pct: float = Field(default=0.0, ge=0.0, le=50.0)
    extra_costs: float = Field(default=0.0, ge=0.0, le=1e12, allow_inf_nan=False)


class ProjectUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=255)
    description: Optional[str] = Field(None, max_length=5000)
    target_margin_pct: Optional[float] = Field(None, ge=0.0, le=90.0)
    tax_regime: Optional[TaxRegime] = None
    tax_rate_pct: Optional[float] = Field(None, ge=0.0, le=50.0)
    overhead_pct: Optional[float] = Field(None, ge=0.0, le=50.0)
    extra_costs: Optional[float] = Field(None, ge=0.0, le=1e12, allow_inf_nan=False)


class SmetaProgress(BaseModel):
    status: str  # "not_started" | "completed"
    item_count: int = 0
    total_sum: float = 0.0


class MaterialsProgress(BaseModel):
    status: str  # "not_started" | "in_progress" | "completed"
    filled: int = 0
    total: int = 0


class ContractorProgress(BaseModel):
    status: str  # "not_started" | "in_progress" | "completed"
    filled: int = 0
    total: int = 0


class PricelistProgress(BaseModel):
    status: str  # "not_started" | "in_progress" | "completed"


class MarginProgress(BaseModel):
    available: bool
    margin_pct: Optional[float] = None


class ProjectProgress(BaseModel):
    smeta: SmetaProgress
    materials: MaterialsProgress
    contractor: ContractorProgress
    pricelist: PricelistProgress
    margin: MarginProgress


class ProjectOut(BaseModel):
    id: uuid.UUID
    name: str
    description: str
    target_margin_pct: float = 5.0
    tax_regime: TaxRegime = "osno"
    tax_rate_pct: float = 0.0
    overhead_pct: float = 0.0
    extra_costs: float = 0.0
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class ProjectDetail(ProjectOut):
    progress: ProjectProgress
