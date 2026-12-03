from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field


class PricelistUploadResult(BaseModel):
    upload_id: uuid.UUID
    filename: str
    supplier_label: str = ""
    is_rfq_template: bool = False
    imported_count: int = 0


class PricelistUploadOut(BaseModel):
    id: uuid.UUID
    filename: str
    supplier_label: str
    match_count: int = 0
    created_at: datetime

    model_config = {"from_attributes": True}


class PricelistStructure(BaseModel):
    header_row: int = Field(0, ge=0)
    name_col: int = Field(0, ge=0)
    price_col: int = Field(1, ge=0)
    unit_col: Optional[int] = Field(None, ge=0)
    vat_included: bool = True
    vat_rate: float = Field(20.0, ge=0, le=100)
    preview_rows: List[List[str]] = Field(default_factory=list)

    # Backward-compatible optional fields
    name_column: Optional[str] = None
    unit_column: Optional[str] = None
    price_column: Optional[str] = None
    raw_columns: List[str] = Field(default_factory=list)
    extra: Dict[str, Any] = Field(default_factory=dict)


class PricelistMapRequest(BaseModel):
    structure: PricelistStructure
    upload_id: Optional[uuid.UUID] = None


class PricelistMapStarted(BaseModel):
    task_id: str


class PricelistMatchPartial(BaseModel):
    material_name: str
    supplier_name: Optional[str] = None
    supplier_price: Optional[float] = None
    confidence: Optional[float] = None
    status: str = "pending"
    unit_mismatch: bool = False


class PricelistMapStatus(BaseModel):
    status: str   # "running" | "completed" | "failed"
    progress: int
    total: int
    matches: List[PricelistMatchPartial] = Field(default_factory=list)
    error: Optional[str] = None


class PricelistMatchOut(BaseModel):
    id: uuid.UUID
    material_id: uuid.UUID
    pricelist_upload_id: Optional[uuid.UUID] = None
    supplier_label: str = ""
    material_name: str = ""
    material_unit: str = ""
    supplier_name: Optional[str] = None
    supplier_price: Optional[float] = None
    confidence: Optional[float] = None
    status: str
    unit_mismatch: bool = False
    is_selected: bool = True
    updated_at: datetime

    model_config = {"from_attributes": True}


class PricelistMatchUpdate(BaseModel):
    id: uuid.UUID
    supplier_price: Optional[float] = Field(None, ge=0)
    status: Optional[Literal["pending", "accepted", "manual", "rejected"]] = None
    clear_price: bool = False


class PricelistMatchBatchUpdate(BaseModel):
    updates: List[PricelistMatchUpdate]
