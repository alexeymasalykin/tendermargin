import io
import uuid
from unittest.mock import patch
import types

import pytest
from httpx import AsyncClient


@pytest.fixture
async def project_with_smeta(auth_client: AsyncClient) -> str:
    """Create a project and upload a minimal smeta with one work item."""
    create_resp = await auth_client.post(
        "/api/v1/projects",
        json={"name": "Contractor Test", "description": ""},
    )
    project_id = create_resp.json()["id"]

    from openpyxl import Workbook
    buf = io.BytesIO()
    wb = Workbook()
    wb.active.append(["№", "Код", "Наименование", "Ед.изм.", "Кол-во", "Цена", "Сумма"])
    wb.save(buf)
    xlsx_bytes = buf.getvalue()

    mock_item = types.SimpleNamespace(
        number=1,
        code="ГЭСН11-01-009-04",
        name="Штукатурка стен",
        unit="м²",
        quantity=120.0,
        unit_price=700.0,
        total_price=84000.0,
        item_type="work",
        section="",
    )
    mock_result = types.SimpleNamespace(items=[mock_item])

    with (
        patch("app.services.smeta_service.parse_excel", return_value=mock_result),
        patch("app.services.smeta_service.aggregate_materials", return_value=[]),
    ):
        await auth_client.post(
            f"/api/v1/projects/{project_id}/smeta/upload",
            files={
                "file": (
                    "smeta.xlsx",
                    io.BytesIO(xlsx_bytes),
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                )
            },
        )

    return project_id


@pytest.mark.asyncio
async def test_list_contractor_prices(
    auth_client: AsyncClient, project_with_smeta: str
) -> None:
    resp = await auth_client.get(
        f"/api/v1/projects/{project_with_smeta}/contractor-prices"
    )
    assert resp.status_code == 200
    data = resp.json()
    assert isinstance(data, list)
    assert len(data) == 1
    assert data[0]["name"] == "Штукатурка стен"
    assert data[0]["price"] is None


@pytest.mark.asyncio
async def test_batch_update_contractor_prices(
    auth_client: AsyncClient, project_with_smeta: str
) -> None:
    items_resp = await auth_client.get(
        f"/api/v1/projects/{project_with_smeta}/smeta/items"
    )
    smeta_item_id = items_resp.json()["items"][0]["id"]

    resp = await auth_client.put(
        f"/api/v1/projects/{project_with_smeta}/contractor-prices",
        json={"prices": [{"smeta_item_id": smeta_item_id, "price": 580.0}]},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert len(data) == 1
    assert data[0]["price"] == 580.0
    assert data[0]["total"] == pytest.approx(580.0 * 120.0)


@pytest.mark.asyncio
async def test_single_update_contractor_price(
    auth_client: AsyncClient, project_with_smeta: str
) -> None:
    items_resp = await auth_client.get(
        f"/api/v1/projects/{project_with_smeta}/smeta/items"
    )
    smeta_item_id = items_resp.json()["items"][0]["id"]

    resp = await auth_client.put(
        f"/api/v1/projects/{project_with_smeta}/contractor-prices/{smeta_item_id}",
        json={"price": 620.0},
    )
    assert resp.status_code == 200
    assert resp.json()["price"] == 620.0


@pytest.mark.asyncio
async def test_price_syncs_to_library(
    auth_client: AsyncClient, project_with_smeta: str
) -> None:
    """Setting a price in a project must create/update the library entry."""
    items_resp = await auth_client.get(
        f"/api/v1/projects/{project_with_smeta}/smeta/items"
    )
    smeta_item_id = items_resp.json()["items"][0]["id"]

    await auth_client.put(
        f"/api/v1/projects/{project_with_smeta}/contractor-prices/{smeta_item_id}",
        json={"price": 750.0},
    )

    # Create another project and upload same smeta — library price must be used
    create_resp = await auth_client.post(
        "/api/v1/projects",
        json={"name": "Second Project", "description": ""},
    )
    new_project_id = create_resp.json()["id"]

    from openpyxl import Workbook
    buf = io.BytesIO()
    wb = Workbook()
    wb.active.append(["header"])
    wb.save(buf)
    xlsx_bytes = buf.getvalue()

    mock_item2 = types.SimpleNamespace(
        number=1,
        code="ГЭСН11-01-009-04",
        name="Штукатурка стен",
        unit="м²",
        quantity=80.0,
        unit_price=700.0,
        total_price=56000.0,
        item_type="work",
        section="",
    )
    mock_result2 = types.SimpleNamespace(items=[mock_item2])

    with (
        patch("app.services.smeta_service.parse_excel", return_value=mock_result2),
        patch("app.services.smeta_service.aggregate_materials", return_value=[]),
    ):
        await auth_client.post(
            f"/api/v1/projects/{new_project_id}/smeta/upload",
            files={
                "file": (
                    "smeta.xlsx",
                    io.BytesIO(xlsx_bytes),
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                )
            },
        )

    prices_resp = await auth_client.get(
        f"/api/v1/projects/{new_project_id}/contractor-prices"
    )
    assert prices_resp.status_code == 200
    prices = prices_resp.json()
    assert prices[0]["price"] == 750.0


@pytest.mark.asyncio
async def test_contractor_price_not_found(
    auth_client: AsyncClient, project_with_smeta: str
) -> None:
    fake_id = str(uuid.uuid4())
    resp = await auth_client.put(
        f"/api/v1/projects/{project_with_smeta}/contractor-prices/{fake_id}",
        json={"price": 100.0},
    )
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_project_progress_contractor_in_progress(
    auth_client: AsyncClient, project_with_smeta: str
) -> None:
    items_resp = await auth_client.get(
        f"/api/v1/projects/{project_with_smeta}/smeta/items"
    )
    smeta_item_id = items_resp.json()["items"][0]["id"]

    await auth_client.put(
        f"/api/v1/projects/{project_with_smeta}/contractor-prices/{smeta_item_id}",
        json={"price": 500.0},
    )

    detail_resp = await auth_client.get(f"/api/v1/projects/{project_with_smeta}")
    progress = detail_resp.json()["progress"]
    assert progress["contractor"]["status"] == "completed"
    assert progress["contractor"]["filled"] == 1
    assert progress["margin"]["available"] is True
    assert progress["margin"]["margin_pct"] is not None


def _make_contractor_pl_bytes() -> bytes:
    from openpyxl import Workbook

    buf = io.BytesIO()
    wb = Workbook()
    ws = wb.active
    ws.append(["Наименование работ", "Ед. изм.", "Цена без НДС"])
    ws.append(["Штукатурка стен по маякам", "м²", 550.0])
    ws.append(["Покраска стен водоэмульсионкой", "м²", 220.0])
    wb.save(buf)
    return buf.getvalue()


@pytest.mark.asyncio
async def test_contractor_pricelist_upload_and_detect(
    auth_client: AsyncClient, project_with_smeta: str
) -> None:
    bad_resp = await auth_client.post(
        f"/api/v1/projects/{project_with_smeta}/contractor-pricelist/upload",
        files={"file": ("rates.txt", io.BytesIO(b"text"), "text/plain")},
    )
    assert bad_resp.status_code == 400

    up_resp = await auth_client.post(
        f"/api/v1/projects/{project_with_smeta}/contractor-pricelist/upload",
        files={
            "file": (
                "contractor_rates.xlsx",
                io.BytesIO(_make_contractor_pl_bytes()),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert up_resp.status_code == 200
    assert up_resp.json()["filename"] == "contractor_rates.xlsx"

    det_resp = await auth_client.post(
        f"/api/v1/projects/{project_with_smeta}/contractor-pricelist/detect"
    )
    assert det_resp.status_code == 200
    data = det_resp.json()
    assert data["header_row"] == 0
    assert data["name_col"] == 0
    assert data["unit_col"] == 1
    assert data["price_col"] == 2
    assert len(data["preview_rows"]) >= 3


@pytest.mark.asyncio
async def test_contractor_pricelist_map_and_status_isolation(
    auth_client: AsyncClient, project_with_smeta: str, db_session
) -> None:
    from unittest.mock import AsyncMock
    from app.models.pricelist import MappingTask

    mock_tid = str(uuid.uuid4())
    with patch(
        "app.routers.contractor.start_contractor_mapping_task",
        new=AsyncMock(return_value=mock_tid),
    ):
        resp = await auth_client.post(
            f"/api/v1/projects/{project_with_smeta}/contractor-pricelist/map",
            json={
                "structure": {
                    "header_row": 0,
                    "name_col": 0,
                    "unit_col": 1,
                    "price_col": 2,
                    "vat_included": False,
                    "vat_rate": 20.0,
                }
            },
        )
    assert resp.status_code == 200
    assert resp.json()["task_id"] == mock_tid

    # Create a contractor task on another project and verify isolation
    other_proj = await auth_client.post(
        "/api/v1/projects",
        json={"name": "Other Contractor Project", "description": ""},
    )
    other_id = other_proj.json()["id"]
    task = MappingTask(
        project_id=uuid.UUID(other_id),
        task_type="contractor",
        status="completed",
        progress=1,
        total=1,
        matches_json=[],
    )
    db_session.add(task)
    await db_session.commit()

    iso_resp = await auth_client.get(
        f"/api/v1/projects/{project_with_smeta}/contractor-pricelist/map/status?task_id={task.id}"
    )
    assert iso_resp.status_code == 404


@pytest.mark.asyncio
async def test_run_contractor_mapping_task_end_to_end(
    auth_client: AsyncClient, project_with_smeta: str, db_session
) -> None:
    """End-to-end test of _run_contractor_mapping_task: filters work items, updates ContractorPrice, skips unit_mismatch."""
    from contextlib import asynccontextmanager
    from sqlalchemy import select as _sel
    from app.models.contractor import ContractorPrice, ContractorPriceLibrary
    from app.models.pricelist import MappingTask
    from app.models.project import Project
    from app.models.smeta import SmetaItem
    from app.schemas.pricelist import PricelistStructure
    from app.services.contractor_pricelist_service import _run_contractor_mapping_task
    from core.pricelist_mapper import MappingMatch

    proj_res = await db_session.execute(
        _sel(Project).where(Project.id == uuid.UUID(project_with_smeta))
    )
    project = proj_res.scalar_one()

    # Add a second work item (with 100 м² unit) and a material item (must be ignored by contractor mapping)
    work2 = SmetaItem(
        project_id=project.id,
        number=2,
        code="ГЭСН15-04-005-01",
        name="Покраска стен",
        unit="100 м²",
        quantity=1.0,
        unit_price=15000.0,
        total_price=15000.0,
        item_type="work",
        section="",
    )
    mat_item = SmetaItem(
        project_id=project.id,
        number=3,
        code="ФССЦ-01",
        name="Краска водоэмульсионная",
        unit="кг",
        quantity=50.0,
        unit_price=120.0,
        total_price=6000.0,
        item_type="material",
        section="",
    )
    db_session.add_all([work2, mat_item])
    await db_session.flush()
    db_session.add(
        ContractorPrice(
            project_id=project.id,
            smeta_item_id=work2.id,
            fsnb_code=work2.code,
            name=work2.name,
            unit=work2.unit,
            price=None,
        )
    )
    await db_session.commit()

    # Upload contractor pricelist
    up_resp = await auth_client.post(
        f"/api/v1/projects/{project_with_smeta}/contractor-pricelist/upload",
        files={
            "file": (
                "rates.xlsx",
                io.BytesIO(_make_contractor_pl_bytes()),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert up_resp.status_code == 200

    task = MappingTask(
        project_id=project.id,
        task_type="contractor",
        status="running",
        progress=0,
        total=0,
        matches_json=[],
    )
    db_session.add(task)
    await db_session.commit()

    @asynccontextmanager
    async def _fake_session_ctx():
        yield db_session

    def _fake_map_works(work_rows, pricelist_items, batch_size=12):
        # Only the 2 work items should reach map_works (material item excluded)
        assert len(work_rows) == 2
        return [
            MappingMatch(
                material_index=work_rows[0].index,
                pricelist_index=0,
                confidence=0.92,
                reason="Штукатурка",
                supplier_name="Штукатурка стен по маякам",
                supplier_price=550.0,
                supplier_unit="м²",
                unit_mismatch=False,
            ),
            MappingMatch(
                material_index=work_rows[1].index,
                pricelist_index=1,
                confidence=0.90,
                reason="Покраска",
                supplier_name="Покраска стен водоэмульсионкой",
                supplier_price=220.0,
                supplier_unit="м²",
                unit_mismatch=True,
            ),
        ]

    structure = PricelistStructure(
        header_row=0, name_col=0, unit_col=1, price_col=2, vat_included=False, vat_rate=20.0
    )

    with (
        patch("app.database.AsyncSessionLocal", _fake_session_ctx),
        patch("core.pricelist_mapper.map_works", side_effect=_fake_map_works),
    ):
        await _run_contractor_mapping_task(task.id, project.id, structure, project.user_id)

    st_resp = await auth_client.get(
        f"/api/v1/projects/{project_with_smeta}/contractor-pricelist/map/status?task_id={task.id}"
    )
    assert st_resp.status_code == 200
    st_data = st_resp.json()
    assert st_data["status"] == "completed"
    assert st_data["progress"] == 2
    assert st_data["total"] == 2

    # Check updated ContractorPrice rows
    prices_resp = await auth_client.get(
        f"/api/v1/projects/{project_with_smeta}/contractor-prices"
    )
    assert prices_resp.status_code == 200
    by_name = {p["name"]: p for p in prices_resp.json()}
    assert by_name["Штукатурка стен"]["price"] == 550.0
    # unit_mismatch=True must NOT auto-fill ContractorPrice
    assert by_name["Покраска стен"]["price"] is None

    # Library synced only for Штукатурка стен
    lib_res = await db_session.execute(_sel(ContractorPriceLibrary))
    lib_codes = {e.fsnb_code: float(e.price) for e in lib_res.scalars().all() if e.price is not None}
    assert lib_codes.get("ГЭСН11-01-009-04") == 550.0
    assert "ГЭСН15-04-005-01" not in lib_codes
