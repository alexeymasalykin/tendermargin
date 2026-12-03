from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated, Optional

from pydantic import BaseModel, Field, StringConstraints

NonEmptyCode = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
NonEmptyName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
StrippedOptionalName = Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)]
StrippedUnit = Annotated[str, StringConstraints(strip_whitespace=True, max_length=50)]
StrippedSource = Annotated[str, StringConstraints(strip_whitespace=True, max_length=255)]


class ContractorLibraryItemOut(BaseModel):
    id: uuid.UUID
    fsnb_code: str
    name: str
    unit: str
    price: Optional[float] = None
    updated_at: datetime

    model_config = {"from_attributes": True}


class ContractorLibraryItemUpsert(BaseModel):
    fsnb_code: NonEmptyCode
    name: NonEmptyName
    unit: StrippedUnit = ""
    price: float = Field(..., ge=0.0, le=1e12, allow_inf_nan=False)


class ContractorLibraryItemUpdate(BaseModel):
    name: Optional[NonEmptyName] = None
    unit: Optional[StrippedUnit] = None
    price: Optional[float] = Field(None, ge=0.0, le=1e12, allow_inf_nan=False)


class SupplierLibraryItemOut(BaseModel):
    id: uuid.UUID
    normalized_name: str
    supplier_name: str
    unit: str
    price: float
    source: str
    updated_at: datetime

    model_config = {"from_attributes": True}


class SupplierLibraryItemUpsert(BaseModel):
    name: NonEmptyName
    supplier_name: StrippedOptionalName = ""
    unit: StrippedUnit = ""
    price: float = Field(..., ge=0.0, le=1e12, allow_inf_nan=False)
    source: StrippedSource = "manual"


class SupplierLibraryItemUpdate(BaseModel):
    supplier_name: Optional[StrippedOptionalName] = None
    unit: Optional[StrippedUnit] = None
    price: Optional[float] = Field(None, ge=0.0, le=1e12, allow_inf_nan=False)
