from __future__ import annotations

import uuid
from typing import List

from fastapi import APIRouter, Depends, UploadFile
from fastapi.responses import Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.deps import get_current_user
from app.models.user import User
from app.schemas.contractor import (
    ContractorPriceBatchUpdate,
    ContractorPriceOut,
    ContractorPriceSingleUpdate,
)
from app.schemas.pricelist import (
    PricelistMapRequest,
    PricelistMapStarted,
    PricelistMapStatus,
    PricelistStructure,
    PricelistUploadResult,
)
from app.services.contractor_pricelist_service import (
    detect_contractor_structure,
    export_works_rfq_excel,
    get_contractor_task_status,
    start_contractor_mapping_task,
    upload_contractor_pricelist,
)
from app.services.contractor_service import (
    list_contractor_prices,
    update_contractor_price,
)
from app.services.project_service import get_project_or_404

router = APIRouter(tags=["contractor"])


@router.get(
    "/projects/{project_id}/contractor-prices",
    response_model=List[ContractorPriceOut],
)
async def get_contractor_prices(
    project_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> List[ContractorPriceOut]:
    await get_project_or_404(project_id, current_user.id, db)
    return await list_contractor_prices(project_id, db)


@router.put(
    "/projects/{project_id}/contractor-prices",
    response_model=List[ContractorPriceOut],
)
async def batch_update_contractor_prices(
    project_id: uuid.UUID,
    body: ContractorPriceBatchUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> List[ContractorPriceOut]:
    await get_project_or_404(project_id, current_user.id, db)
    results = []
    for update in body.prices:
        result = await update_contractor_price(
            project_id, update.smeta_item_id, update.price, current_user.id, db
        )
        results.append(result)
    return results


@router.put(
    "/projects/{project_id}/contractor-prices/{smeta_item_id}",
    response_model=ContractorPriceOut,
)
async def update_single_contractor_price(
    project_id: uuid.UUID,
    smeta_item_id: uuid.UUID,
    body: ContractorPriceSingleUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ContractorPriceOut:
    await get_project_or_404(project_id, current_user.id, db)
    return await update_contractor_price(
        project_id, smeta_item_id, body.price, current_user.id, db
    )


@router.post("/projects/{project_id}/contractor-prices/export-rfq")
async def export_contractor_works_rfq(
    project_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    await get_project_or_404(project_id, current_user.id, db)
    content = await export_works_rfq_excel(project_id, db)
    return Response(
        content=content,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": f'attachment; filename="rfq_works_{project_id}.xlsx"'
        },
    )


@router.post(
    "/projects/{project_id}/contractor-pricelist/upload",
    response_model=PricelistUploadResult,
)
async def upload_contractor_pl(
    project_id: uuid.UUID,
    file: UploadFile,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PricelistUploadResult:
    await get_project_or_404(project_id, current_user.id, db)
    return await upload_contractor_pricelist(project_id, file, db, user_id=current_user.id)


@router.post(
    "/projects/{project_id}/contractor-pricelist/detect",
    response_model=PricelistStructure,
)
async def detect_contractor_pl_structure(
    project_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PricelistStructure:
    await get_project_or_404(project_id, current_user.id, db)
    return await detect_contractor_structure(project_id)


@router.post(
    "/projects/{project_id}/contractor-pricelist/map",
    response_model=PricelistMapStarted,
)
async def start_contractor_map(
    project_id: uuid.UUID,
    body: PricelistMapRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PricelistMapStarted:
    await get_project_or_404(project_id, current_user.id, db)
    task_id = await start_contractor_mapping_task(
        project_id, body.structure, current_user.id, db
    )
    return PricelistMapStarted(task_id=task_id)


@router.get(
    "/projects/{project_id}/contractor-pricelist/map/status",
    response_model=PricelistMapStatus,
)
async def get_contractor_map_status(
    project_id: uuid.UUID,
    task_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PricelistMapStatus:
    await get_project_or_404(project_id, current_user.id, db)
    return await get_contractor_task_status(project_id, task_id, db)
