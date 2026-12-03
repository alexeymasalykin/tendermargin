from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import List

from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.deps import get_current_user
from app.models.project import Project
from app.models.user import User
from app.schemas.project import (
    ProjectCreate,
    ProjectDetail,
    ProjectOut,
    ProjectUpdate,
)
from app.services.project_service import build_progress, get_project_or_404

router = APIRouter(prefix="/projects", tags=["projects"])


@router.get("", response_model=List[ProjectOut])
async def list_projects(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> List[ProjectOut]:
    result = await db.execute(
        select(Project)
        .where(
            Project.user_id == current_user.id,
            Project.active(),
        )
        .order_by(Project.created_at.desc())
    )
    projects = result.scalars().all()
    return [ProjectOut.model_validate(p) for p in projects]


@router.post("", response_model=ProjectOut, status_code=status.HTTP_201_CREATED)
async def create_project(
    body: ProjectCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ProjectOut:
    project = Project(
        user_id=current_user.id,
        name=body.name,
        description=body.description,
        target_margin_pct=body.target_margin_pct,
        tax_regime=body.tax_regime,
        tax_rate_pct=body.tax_rate_pct,
        overhead_pct=body.overhead_pct,
        extra_costs=body.extra_costs,
    )
    db.add(project)
    await db.commit()
    await db.refresh(project)
    return ProjectOut.model_validate(project)


@router.get("/{project_id}", response_model=ProjectDetail)
async def get_project(
    project_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ProjectDetail:
    project = await get_project_or_404(project_id, current_user.id, db)
    progress = await build_progress(project_id, db)
    detail = ProjectDetail(
        id=project.id,
        name=project.name,
        description=project.description,
        target_margin_pct=float(project.target_margin_pct),
        tax_regime=project.tax_regime,  # type: ignore[arg-type]
        tax_rate_pct=float(project.tax_rate_pct),
        overhead_pct=float(project.overhead_pct),
        extra_costs=float(project.extra_costs),
        created_at=project.created_at,
        updated_at=project.updated_at,
        progress=progress,
    )
    return detail


@router.put("/{project_id}", response_model=ProjectOut)
async def update_project(
    project_id: uuid.UUID,
    body: ProjectUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ProjectOut:
    project = await get_project_or_404(project_id, current_user.id, db)
    if body.name is not None:
        project.name = body.name
    if body.description is not None:
        project.description = body.description
    if body.target_margin_pct is not None:
        project.target_margin_pct = body.target_margin_pct
    if body.tax_regime is not None:
        project.tax_regime = body.tax_regime
    if body.tax_rate_pct is not None:
        project.tax_rate_pct = body.tax_rate_pct
    if body.overhead_pct is not None:
        project.overhead_pct = body.overhead_pct
    if body.extra_costs is not None:
        project.extra_costs = body.extra_costs
    project.updated_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(project)
    return ProjectOut.model_validate(project)


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT, response_model=None)
async def delete_project(
    project_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    project = await get_project_or_404(project_id, current_user.id, db)
    project.deleted_at = datetime.now(timezone.utc)
    await db.commit()
