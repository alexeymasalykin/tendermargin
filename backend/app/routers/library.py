from __future__ import annotations

import re
import uuid
from datetime import datetime, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.deps import get_current_user
from app.models.contractor import ContractorPriceLibrary
from app.models.pricelist import SupplierPriceLibrary
from app.models.user import User
from app.schemas.library import (
    ContractorLibraryItemOut,
    ContractorLibraryItemUpdate,
    ContractorLibraryItemUpsert,
    SupplierLibraryItemOut,
    SupplierLibraryItemUpdate,
    SupplierLibraryItemUpsert,
)

router = APIRouter(prefix="/library", tags=["library"])


def _norm_name(name: str) -> str:
    return re.sub(r"\s+", " ", name.lower().strip())


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


# --- Contractor Price Library ---

@router.get("/contractor", response_model=List[ContractorLibraryItemOut])
async def list_contractor_library(
    q: Optional[str] = Query(None, max_length=200),
    limit: int = Query(500, ge=1, le=2000),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> List[ContractorLibraryItemOut]:
    stmt = (
        select(ContractorPriceLibrary)
        .where(ContractorPriceLibrary.user_id == current_user.id)
        .order_by(ContractorPriceLibrary.updated_at.desc())
        .limit(limit)
    )
    if q and q.strip():
        pat = f"%{_escape_like(q.strip())}%"
        stmt = stmt.where(
            or_(
                ContractorPriceLibrary.fsnb_code.ilike(pat, escape="\\"),
                ContractorPriceLibrary.name.ilike(pat, escape="\\"),
            )
        )
    res = await db.execute(stmt)
    return [ContractorLibraryItemOut.model_validate(item) for item in res.scalars().all()]


@router.post("/contractor", response_model=ContractorLibraryItemOut, status_code=status.HTTP_201_CREATED)
async def upsert_contractor_library_item(
    body: ContractorLibraryItemUpsert,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ContractorLibraryItemOut:
    code = body.fsnb_code
    now = datetime.now(timezone.utc)

    existing_res = await db.execute(
        select(ContractorPriceLibrary).where(
            ContractorPriceLibrary.user_id == current_user.id,
            ContractorPriceLibrary.fsnb_code == code,
        )
    )
    entry = existing_res.scalar_one_or_none()
    if entry is not None:
        entry.name = body.name
        entry.unit = body.unit
        entry.price = body.price
        entry.updated_at = now
        await db.commit()
        await db.refresh(entry)
        return ContractorLibraryItemOut.model_validate(entry)

    entry = ContractorPriceLibrary(
        user_id=current_user.id,
        fsnb_code=code,
        name=body.name,
        unit=body.unit,
        price=body.price,
    )
    db.add(entry)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        retry_res = await db.execute(
            select(ContractorPriceLibrary).where(
                ContractorPriceLibrary.user_id == current_user.id,
                ContractorPriceLibrary.fsnb_code == code,
            )
        )
        entry = retry_res.scalar_one_or_none()
        if entry is None:
            raise HTTPException(status_code=409, detail="Concurrent library conflict")
        entry.name = body.name
        entry.unit = body.unit
        entry.price = body.price
        entry.updated_at = datetime.now(timezone.utc)
        await db.commit()

    await db.refresh(entry)
    return ContractorLibraryItemOut.model_validate(entry)


@router.put("/contractor/{item_id}", response_model=ContractorLibraryItemOut)
async def update_contractor_library_item(
    item_id: uuid.UUID,
    body: ContractorLibraryItemUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ContractorLibraryItemOut:
    res = await db.execute(
        select(ContractorPriceLibrary).where(
            ContractorPriceLibrary.id == item_id,
            ContractorPriceLibrary.user_id == current_user.id,
        )
    )
    entry = res.scalar_one_or_none()
    if entry is None:
        raise HTTPException(status_code=404, detail="Library item not found")

    if body.name is not None:
        entry.name = body.name
    if body.unit is not None:
        entry.unit = body.unit
    if body.price is not None:
        entry.price = body.price
    entry.updated_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(entry)
    return ContractorLibraryItemOut.model_validate(entry)


@router.delete("/contractor/{item_id}", status_code=status.HTTP_204_NO_CONTENT, response_model=None)
async def delete_contractor_library_item(
    item_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    res = await db.execute(
        select(ContractorPriceLibrary).where(
            ContractorPriceLibrary.id == item_id,
            ContractorPriceLibrary.user_id == current_user.id,
        )
    )
    entry = res.scalar_one_or_none()
    if entry is None:
        raise HTTPException(status_code=404, detail="Library item not found")
    await db.delete(entry)
    await db.commit()


# --- Supplier Price Library ---

@router.get("/supplier", response_model=List[SupplierLibraryItemOut])
async def list_supplier_library(
    q: Optional[str] = Query(None, max_length=200),
    limit: int = Query(500, ge=1, le=2000),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> List[SupplierLibraryItemOut]:
    stmt = (
        select(SupplierPriceLibrary)
        .where(SupplierPriceLibrary.user_id == current_user.id)
        .order_by(SupplierPriceLibrary.updated_at.desc())
        .limit(limit)
    )
    if q and q.strip():
        pat = f"%{_escape_like(q.strip())}%"
        stmt = stmt.where(
            or_(
                SupplierPriceLibrary.normalized_name.ilike(pat, escape="\\"),
                SupplierPriceLibrary.supplier_name.ilike(pat, escape="\\"),
            )
        )
    res = await db.execute(stmt)
    return [SupplierLibraryItemOut.model_validate(item) for item in res.scalars().all()]


@router.post("/supplier", response_model=SupplierLibraryItemOut, status_code=status.HTTP_201_CREATED)
async def upsert_supplier_library_item(
    body: SupplierLibraryItemUpsert,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SupplierLibraryItemOut:
    norm = _norm_name(body.name)
    unit = body.unit
    supplier_name = body.supplier_name or body.name
    source = body.source or "manual"
    now = datetime.now(timezone.utc)

    existing_res = await db.execute(
        select(SupplierPriceLibrary).where(
            SupplierPriceLibrary.user_id == current_user.id,
            SupplierPriceLibrary.normalized_name == norm,
            SupplierPriceLibrary.unit == unit,
        )
    )
    entry = existing_res.scalar_one_or_none()
    if entry is not None:
        entry.supplier_name = supplier_name
        entry.price = body.price
        entry.source = source
        entry.updated_at = now
        await db.commit()
        await db.refresh(entry)
        return SupplierLibraryItemOut.model_validate(entry)

    entry = SupplierPriceLibrary(
        user_id=current_user.id,
        normalized_name=norm,
        supplier_name=supplier_name,
        unit=unit,
        price=body.price,
        source=source,
    )
    db.add(entry)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        retry_res = await db.execute(
            select(SupplierPriceLibrary).where(
                SupplierPriceLibrary.user_id == current_user.id,
                SupplierPriceLibrary.normalized_name == norm,
                SupplierPriceLibrary.unit == unit,
            )
        )
        entry = retry_res.scalar_one_or_none()
        if entry is None:
            raise HTTPException(status_code=409, detail="Concurrent library conflict")
        entry.supplier_name = supplier_name
        entry.price = body.price
        entry.source = source
        entry.updated_at = datetime.now(timezone.utc)
        await db.commit()

    await db.refresh(entry)
    return SupplierLibraryItemOut.model_validate(entry)


@router.put("/supplier/{item_id}", response_model=SupplierLibraryItemOut)
async def update_supplier_library_item(
    item_id: uuid.UUID,
    body: SupplierLibraryItemUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SupplierLibraryItemOut:
    res = await db.execute(
        select(SupplierPriceLibrary).where(
            SupplierPriceLibrary.id == item_id,
            SupplierPriceLibrary.user_id == current_user.id,
        )
    )
    entry = res.scalar_one_or_none()
    if entry is None:
        raise HTTPException(status_code=404, detail="Library item not found")

    if body.supplier_name is not None:
        entry.supplier_name = body.supplier_name
    if body.unit is not None:
        new_unit = body.unit
        if new_unit != entry.unit:
            conflict = await db.execute(
                select(SupplierPriceLibrary.id).where(
                    SupplierPriceLibrary.user_id == current_user.id,
                    SupplierPriceLibrary.normalized_name == entry.normalized_name,
                    SupplierPriceLibrary.unit == new_unit,
                    SupplierPriceLibrary.id != entry.id,
                )
            )
            if conflict.scalar_one_or_none() is not None:
                raise HTTPException(
                    status_code=409,
                    detail="An entry with this material name and unit already exists",
                )
            entry.unit = new_unit
    if body.price is not None:
        entry.price = body.price
    entry.updated_at = datetime.now(timezone.utc)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            status_code=409,
            detail="An entry with this material name and unit already exists",
        )
    await db.refresh(entry)
    return SupplierLibraryItemOut.model_validate(entry)


@router.delete("/supplier/{item_id}", status_code=status.HTTP_204_NO_CONTENT, response_model=None)
async def delete_supplier_library_item(
    item_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    res = await db.execute(
        select(SupplierPriceLibrary).where(
            SupplierPriceLibrary.id == item_id,
            SupplierPriceLibrary.user_id == current_user.id,
        )
    )
    entry = res.scalar_one_or_none()
    if entry is None:
        raise HTTPException(status_code=404, detail="Library item not found")
    await db.delete(entry)
    await db.commit()
