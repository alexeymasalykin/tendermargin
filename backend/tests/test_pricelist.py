import io
import uuid
from unittest.mock import AsyncMock, patch

import pytest
from httpx import AsyncClient


@pytest.fixture
async def project_id(auth_client: AsyncClient) -> str:
    resp = await auth_client.post(
        "/api/v1/projects",
        json={"name": "Pricelist Test", "description": ""},
    )
    return resp.json()["id"]


def _make_xlsx_bytes() -> bytes:
    from openpyxl import Workbook
    buf = io.BytesIO()
    wb = Workbook()
    ws = wb.active
    ws.append(["Наименование", "Ед.изм.", "Цена"])
    ws.append(["Штукатурка", "кг", 85.0])
    wb.save(buf)
    return buf.getvalue()


@pytest.mark.asyncio
async def test_upload_pricelist(auth_client: AsyncClient, project_id: str) -> None:
    xlsx_bytes = _make_xlsx_bytes()
    resp = await auth_client.post(
        f"/api/v1/projects/{project_id}/pricelist/upload",
        files={
            "file": (
                "pricelist.xlsx",
                io.BytesIO(xlsx_bytes),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert "upload_id" in data


@pytest.mark.asyncio
async def test_upload_pricelist_invalid_extension(
    auth_client: AsyncClient, project_id: str
) -> None:
    resp = await auth_client.post(
        f"/api/v1/projects/{project_id}/pricelist/upload",
        files={"file": ("prices.txt", io.BytesIO(b"plain text"), "text/plain")},
    )
    assert resp.status_code == 400


@pytest.mark.asyncio
async def test_detect_structure_no_upload(
    auth_client: AsyncClient, project_id: str
) -> None:
    resp = await auth_client.post(
        f"/api/v1/projects/{project_id}/pricelist/detect-structure"
    )
    assert resp.status_code == 400


@pytest.mark.asyncio
async def test_detect_structure_success(
    auth_client: AsyncClient, project_id: str
) -> None:
    xlsx_bytes = _make_xlsx_bytes()
    await auth_client.post(
        f"/api/v1/projects/{project_id}/pricelist/upload",
        files={
            "file": (
                "pricelist.xlsx",
                io.BytesIO(xlsx_bytes),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )

    # Heuristic fallback works even without LLM_API_KEY and returns aligned indices + preview
    resp = await auth_client.post(
        f"/api/v1/projects/{project_id}/pricelist/detect-structure"
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["header_row"] == 0
    assert data["name_col"] == 0
    assert data["unit_col"] == 1
    assert data["price_col"] == 2
    assert len(data["preview_rows"]) >= 2


@pytest.mark.asyncio
async def test_start_mapping_returns_task_id(
    auth_client: AsyncClient, project_id: str
) -> None:
    xlsx_bytes = _make_xlsx_bytes()
    await auth_client.post(
        f"/api/v1/projects/{project_id}/pricelist/upload",
        files={
            "file": (
                "pricelist.xlsx",
                io.BytesIO(xlsx_bytes),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )

    mock_task_id = str(uuid.uuid4())
    with patch(
        "app.routers.pricelist.start_mapping_task",
        new=AsyncMock(return_value=mock_task_id),
    ):
        resp = await auth_client.post(
            f"/api/v1/projects/{project_id}/pricelist/map",
            json={
                "structure": {
                    "header_row": 0,
                    "name_col": 0,
                    "unit_col": 1,
                    "price_col": 2,
                    "vat_included": True,
                    "vat_rate": 20.0,
                }
            },
        )

    assert resp.status_code == 200
    data = resp.json()
    assert "task_id" in data
    assert data["task_id"] == mock_task_id


@pytest.mark.asyncio
async def test_get_task_status(
    auth_client: AsyncClient, project_id: str, db_session
) -> None:
    from app.models.pricelist import MappingTask

    task = MappingTask(
        project_id=uuid.UUID(project_id),
        task_type="supplier",
        status="running",
        progress=5,
        total=10,
        matches_json=[],
    )
    db_session.add(task)
    await db_session.commit()

    resp = await auth_client.get(
        f"/api/v1/projects/{project_id}/pricelist/map/status?task_id={task.id}"
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "running"
    assert data["progress"] == 5
    assert data["total"] == 10


@pytest.mark.asyncio
async def test_get_task_status_project_isolation(
    auth_client: AsyncClient, project_id: str, db_session
) -> None:
    from app.models.pricelist import MappingTask

    other_proj = await auth_client.post(
        "/api/v1/projects",
        json={"name": "Other Project", "description": ""},
    )
    other_project_id = other_proj.json()["id"]

    task = MappingTask(
        project_id=uuid.UUID(other_project_id),
        task_type="supplier",
        status="completed",
        progress=3,
        total=3,
        matches_json=[],
    )
    db_session.add(task)
    await db_session.commit()

    resp = await auth_client.get(
        f"/api/v1/projects/{project_id}/pricelist/map/status?task_id={task.id}"
    )
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_get_task_status_not_found(
    auth_client: AsyncClient, project_id: str
) -> None:
    resp = await auth_client.get(
        f"/api/v1/projects/{project_id}/pricelist/map/status?task_id=nonexistent"
    )
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_update_matches(auth_client: AsyncClient, project_id: str, db_session) -> None:
    """Directly insert a pricelist match and test manual correction."""
    import types
    from unittest.mock import patch
    import uuid as _uuid
    from openpyxl import Workbook

    buf = io.BytesIO()
    wb = Workbook()
    wb.active.append(["header"])
    wb.save(buf)
    xlsx_bytes = buf.getvalue()

    mock_item = types.SimpleNamespace(
        number=1, code="CODE", name="Кирпич",
        unit="шт", quantity=100.0, unit_price=50.0,
        total_price=5000.0, item_type="material", section="",
    )
    mock_material = types.SimpleNamespace(
        name="Кирпич", unit="шт", quantity=100.0, smeta_total=5000.0, codes=[],
    )
    mock_result = types.SimpleNamespace(items=[mock_item])

    with (
        patch("app.services.smeta_service.parse_excel", return_value=mock_result),
        patch("app.services.smeta_service.aggregate_materials", return_value=[mock_material]),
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

    # Upload pricelist
    pl_bytes = _make_xlsx_bytes()
    await auth_client.post(
        f"/api/v1/projects/{project_id}/pricelist/upload",
        files={
            "file": (
                "pricelist.xlsx",
                io.BytesIO(pl_bytes),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )

    # Seed a PricelistMatch via db_session
    from app.models.material import Material as _Mat
    from app.models.pricelist import PricelistMatch as _PM
    from sqlalchemy import select as _sel
    mat_res = await db_session.execute(_sel(_Mat).where(_Mat.project_id == _uuid.UUID(project_id)))
    mat = mat_res.scalar_one()
    pm = _PM(
        project_id=_uuid.UUID(project_id),
        material_id=mat.id,
        supplier_name="Старое название",
        supplier_price=70.0,
        confidence=0.6,
        status="pending",
    )
    db_session.add(pm)
    await db_session.commit()
    match_id = str(pm.id)

    resp = await auth_client.put(
        f"/api/v1/projects/{project_id}/pricelist/matches",
        json={
            "updates": [
                {"id": match_id, "supplier_price": 95.0, "status": "accepted"}
            ]
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data[0]["supplier_price"] == 95.0
    assert data[0]["status"] == "accepted"

    # Verify price was saved to supplier library
    from app.models.pricelist import SupplierPriceLibrary as _SPL
    lib_res = await db_session.execute(_sel(_SPL))
    lib_entries = lib_res.scalars().all()
    assert len(lib_entries) == 1
    assert lib_entries[0].normalized_name == "кирпич"
    assert float(lib_entries[0].price) == 95.0

    # Manual price update must also sync to library
    resp_manual = await auth_client.put(
        f"/api/v1/projects/{project_id}/pricelist/matches",
        json={
            "updates": [
                {"id": match_id, "supplier_price": 110.0, "status": "manual"}
            ]
        },
    )
    assert resp_manual.status_code == 200
    assert resp_manual.json()[0]["material_name"] == "Кирпич"
    lib_res2 = await db_session.execute(_sel(_SPL))
    lib_entries2 = lib_res2.scalars().all()
    assert len(lib_entries2) == 1
    assert float(lib_entries2[0].price) == 110.0

    # Clearing price via rejected + clear_price resets supplier_price to None
    resp_clear = await auth_client.put(
        f"/api/v1/projects/{project_id}/pricelist/matches",
        json={
            "updates": [
                {"id": match_id, "status": "rejected", "clear_price": True}
            ]
        },
    )
    assert resp_clear.status_code == 200
    assert resp_clear.json()[0]["supplier_price"] is None
    assert resp_clear.json()[0]["status"] == "rejected"


@pytest.mark.asyncio
async def test_run_mapping_task_end_to_end_and_list_matches(
    auth_client: AsyncClient, project_id: str, db_session
) -> None:
    """End-to-end test of _run_mapping_task (library cache + LLM mock + unit_mismatch + GET /matches)."""
    from contextlib import asynccontextmanager
    from sqlalchemy import select as _sel
    from app.models.material import Material as _Mat
    from app.models.pricelist import MappingTask, SupplierPriceLibrary
    from app.models.project import Project
    from app.schemas.pricelist import PricelistStructure
    from app.services.pricelist_service import _run_mapping_task
    from core.pricelist_mapper import MappingMatch

    # Seed two materials directly
    proj_res = await db_session.execute(_sel(Project).where(Project.id == uuid.UUID(project_id)))
    project = proj_res.scalar_one()

    m_cached = _Mat(
        project_id=project.id,
        name="Цемент М500",
        unit="меш",
        quantity=10,
        smeta_total=5000,
        codes=[],
    )
    m_llm = _Mat(
        project_id=project.id,
        name="Кабель ВВГнг 3х1,5",
        unit="100 м",
        quantity=2,
        smeta_total=20000,
        codes=[],
    )
    db_session.add_all([m_cached, m_llm])
    # Pre-seed library cache for Цемент М500
    db_session.add(
        SupplierPriceLibrary(
            user_id=project.user_id,
            normalized_name="цемент м500",
            supplier_name="Цемент М500 50кг (кэш)",
            unit="меш",
            price=420.0,
            source="manual",
        )
    )
    await db_session.commit()

    # Upload pricelist
    xlsx_bytes = _make_xlsx_bytes()
    up_resp = await auth_client.post(
        f"/api/v1/projects/{project_id}/pricelist/upload",
        files={
            "file": (
                "pricelist.xlsx",
                io.BytesIO(xlsx_bytes),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert up_resp.status_code == 200

    task = MappingTask(
        project_id=project.id,
        task_type="supplier",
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

    def _fake_map(materials_rows, pricelist_items, batch_size=12):
        # Only non-cached material should reach LLM
        assert len(materials_rows) == 1
        assert materials_rows[0].name == "Кабель ВВГнг 3х1,5"
        return [
            MappingMatch(
                material_index=materials_rows[0].index,
                pricelist_index=0,
                confidence=0.95,
                reason="Совпало",
                supplier_name="Кабель ВВГнг 3*1.5",
                supplier_price=85.0,
                supplier_unit="м",
                unit_mismatch=True,
            )
        ]

    structure = PricelistStructure(
        header_row=0, name_col=0, unit_col=1, price_col=2, vat_included=False, vat_rate=20.0
    )

    with (
        patch("app.database.AsyncSessionLocal", _fake_session_ctx),
        patch("core.pricelist_mapper.map_materials", side_effect=_fake_map),
    ):
        await _run_mapping_task(task.id, project.id, structure, project.user_id)

    # Check status endpoint
    st_resp = await auth_client.get(
        f"/api/v1/projects/{project_id}/pricelist/map/status?task_id={task.id}"
    )
    assert st_resp.status_code == 200
    st_data = st_resp.json()
    assert st_data["status"] == "completed"
    assert st_data["progress"] == 2
    assert st_data["total"] == 2

    # Check GET /matches endpoint
    m_resp = await auth_client.get(f"/api/v1/projects/{project_id}/pricelist/matches")
    assert m_resp.status_code == 200
    matches_by_name = {m["material_name"]: m for m in m_resp.json()}
    assert matches_by_name["Цемент М500"]["supplier_price"] == 420.0
    assert matches_by_name["Цемент М500"]["status"] == "accepted"
    # Even with confidence=0.95, unit_mismatch=True must keep status="pending"
    assert matches_by_name["Кабель ВВГнг 3х1,5"]["supplier_price"] == 85.0
    assert matches_by_name["Кабель ВВГнг 3х1,5"]["unit_mismatch"] is True
    assert matches_by_name["Кабель ВВГнг 3х1,5"]["status"] == "pending"


@pytest.mark.asyncio
async def test_multi_supplier_pricelists_compare_select_and_delete(
    auth_client: AsyncClient, project_id: str, db_session
) -> None:
    """Multiple supplier pricelists coexist, cheapest is auto-selected, manual select updates margin/materials, delete re-selects."""
    from contextlib import asynccontextmanager
    from sqlalchemy import select as _sel
    from app.models.material import Material as _Mat
    from app.models.pricelist import MappingTask
    from app.models.project import Project
    from app.models.smeta import SmetaItem
    from app.schemas.pricelist import PricelistStructure
    from app.services.pricelist_service import _run_mapping_task
    from core.pricelist_mapper import MappingMatch

    proj = (
        await db_session.execute(_sel(Project).where(Project.id == uuid.UUID(project_id)))
    ).scalar_one()

    mat = _Mat(
        project_id=proj.id,
        name="Кабель ВВГнг 3х1,5",
        unit="м",
        quantity=100,
        smeta_total=12000,
        codes=[],
    )
    db_session.add(mat)
    await db_session.flush()
    db_session.add(
        SmetaItem(
            project_id=proj.id,
            material_id=mat.id,
            number=1,
            code="ФСБЦ-01",
            name="Кабель ВВГнг 3х1,5",
            unit="м",
            quantity=100,
            unit_price=120,
            total_price=12000,
            item_type="material",
            section="Электрика",
        )
    )
    await db_session.commit()

    # Upload supplier A and supplier B
    up_a = await auth_client.post(
        f"/api/v1/projects/{project_id}/pricelist/upload",
        data={"supplier_label": "ЭТМ"},
        files={"file": ("etm.xlsx", io.BytesIO(_make_xlsx_bytes()), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert up_a.status_code == 200
    up_a_id = uuid.UUID(up_a.json()["upload_id"])
    assert up_a.json()["supplier_label"] == "ЭТМ"

    up_b = await auth_client.post(
        f"/api/v1/projects/{project_id}/pricelist/upload",
        data={"supplier_label": "Петрович"},
        files={"file": ("petrovich.xlsx", io.BytesIO(_make_xlsx_bytes()), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert up_b.status_code == 200
    up_b_id = uuid.UUID(up_b.json()["upload_id"])

    # Both uploads must be listed
    uploads_resp = await auth_client.get(f"/api/v1/projects/{project_id}/pricelist/uploads")
    assert uploads_resp.status_code == 200
    assert len(uploads_resp.json()) == 2

    @asynccontextmanager
    async def _fake_session_ctx():
        yield db_session

    structure = PricelistStructure(
        header_row=0, name_col=0, unit_col=1, price_col=2, vat_included=False, vat_rate=20.0
    )

    # Map supplier A (price = 100)
    t_a = MappingTask(project_id=proj.id, task_type="supplier", status="running", progress=0, total=0, matches_json=[])
    db_session.add(t_a)
    await db_session.commit()

    with (
        patch("app.database.AsyncSessionLocal", _fake_session_ctx),
        patch(
            "core.pricelist_mapper.map_materials",
            return_value=[
                MappingMatch(
                    material_index=0, pricelist_index=0, confidence=0.95, reason="ok",
                    supplier_name="Кабель ЭТМ", supplier_price=100.0, supplier_unit="м",
                )
            ],
        ),
    ):
        await _run_mapping_task(t_a.id, proj.id, structure, proj.user_id, upload_id=up_a_id)

    # Map supplier B (cheaper price = 80 -> must auto-select B over A)
    t_b = MappingTask(project_id=proj.id, task_type="supplier", status="running", progress=0, total=0, matches_json=[])
    db_session.add(t_b)
    await db_session.commit()

    with (
        patch("app.database.AsyncSessionLocal", _fake_session_ctx),
        patch(
            "core.pricelist_mapper.map_materials",
            return_value=[
                MappingMatch(
                    material_index=0, pricelist_index=0, confidence=0.95, reason="ok",
                    supplier_name="Кабель Петрович", supplier_price=80.0, supplier_unit="м",
                )
            ],
        ),
    ):
        await _run_mapping_task(t_b.id, proj.id, structure, proj.user_id, upload_id=up_b_id)

    matches = (await auth_client.get(f"/api/v1/projects/{project_id}/pricelist/matches")).json()
    assert len(matches) == 2
    by_label = {m["supplier_label"]: m for m in matches}
    assert by_label["Петрович"]["is_selected"] is True
    assert by_label["ЭТМ"]["is_selected"] is False

    # Margin and materials list must use selected price (80) without duplicating rows
    mats_resp = (await auth_client.get(f"/api/v1/projects/{project_id}/materials")).json()
    assert len(mats_resp) == 1
    assert mats_resp[0]["supplier_price"] == 80.0

    margin_b = (await auth_client.get(f"/api/v1/projects/{project_id}/margin")).json()
    assert margin_b["direct_cost"] == pytest.approx(8000.0)

    # Manually select supplier A (price = 100)
    sel_resp = await auth_client.post(
        f"/api/v1/projects/{project_id}/pricelist/matches/{by_label['ЭТМ']['id']}/select"
    )
    assert sel_resp.status_code == 200
    assert sel_resp.json()["is_selected"] is True

    margin_a = (await auth_client.get(f"/api/v1/projects/{project_id}/margin")).json()
    assert margin_a["direct_cost"] == pytest.approx(10000.0)

    # Delete supplier A -> supplier B (80) must be auto-reselected
    del_resp = await auth_client.delete(
        f"/api/v1/projects/{project_id}/pricelist/uploads/{up_a_id}"
    )
    assert del_resp.status_code == 204

    margin_after = (await auth_client.get(f"/api/v1/projects/{project_id}/margin")).json()
    assert margin_after["direct_cost"] == pytest.approx(8000.0)
