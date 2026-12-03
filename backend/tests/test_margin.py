import io
import types
from unittest.mock import patch

import pytest
from httpx import AsyncClient


@pytest.fixture
async def project_with_prices(auth_client: AsyncClient) -> str:
    """Create project, upload smeta, set contractor price."""
    create_resp = await auth_client.post(
        "/api/v1/projects",
        json={"name": "Margin Test", "description": ""},
    )
    project_id = create_resp.json()["id"]

    from openpyxl import Workbook
    buf = io.BytesIO()
    wb = Workbook()
    wb.active.append(["header"])
    wb.save(buf)
    xlsx_bytes = buf.getvalue()

    mock_item = types.SimpleNamespace(
        number=1, code="ГЭСН11-01-009-04", name="Штукатурка стен",
        unit="м²", quantity=120.0, unit_price=700.0, total_price=84000.0,
        item_type="work", section="",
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

    items_resp = await auth_client.get(
        f"/api/v1/projects/{project_id}/smeta/items"
    )
    smeta_item_id = items_resp.json()["items"][0]["id"]

    await auth_client.put(
        f"/api/v1/projects/{project_id}/contractor-prices/{smeta_item_id}",
        json={"price": 580.0},
    )
    return project_id


@pytest.mark.asyncio
async def test_margin_not_available_without_smeta(
    auth_client: AsyncClient
) -> None:
    resp = await auth_client.post(
        "/api/v1/projects", json={"name": "Empty", "description": ""}
    )
    project_id = resp.json()["id"]

    resp = await auth_client.get(f"/api/v1/projects/{project_id}/margin")
    assert resp.status_code == 400


@pytest.mark.asyncio
async def test_margin_calculation(
    auth_client: AsyncClient, project_with_prices: str
) -> None:
    resp = await auth_client.get(f"/api/v1/projects/{project_with_prices}/margin")
    assert resp.status_code == 200
    data = resp.json()

    # ceiling = 84000, cost = 580 * 120 = 69600, margin = 14400
    assert data["total_ceiling"] == pytest.approx(84000.0)
    assert data["total_cost"] == pytest.approx(69600.0)
    assert data["total_margin"] == pytest.approx(14400.0)
    assert data["margin_pct"] == pytest.approx(17.14, rel=0.01)
    assert data["min_profit"] == pytest.approx(4200.0)
    # floor_price = total_cost + min_profit = 69600 + 4200 = 73800
    assert data["floor_price"] == pytest.approx(73800.0)
    assert data["max_discount_pct"] == pytest.approx(12.14, rel=0.01)
    assert data["coverage_pct"] == pytest.approx(100.0)
    assert data["unpriced_count"] == 0
    assert data["work_ceiling"] == pytest.approx(84000.0)
    assert data["work_cost"] == pytest.approx(69600.0)
    assert data["work_margin"] == pytest.approx(14400.0)

    assert len(data["items"]) == 1
    item = data["items"][0]
    assert item["name"] == "Штукатурка стен"
    assert item["ceiling_price"] == pytest.approx(84000.0)
    assert item["cost_price"] == pytest.approx(69600.0)
    assert item["margin_pct"] == pytest.approx(17.14, rel=0.01)
    assert item["status"] == "green"
    assert item["has_price"] is True


@pytest.mark.asyncio
async def test_margin_item_status_yellow(auth_client: AsyncClient) -> None:
    create_resp = await auth_client.post(
        "/api/v1/projects", json={"name": "Yellow Margin", "description": ""}
    )
    project_id = create_resp.json()["id"]

    from openpyxl import Workbook
    buf = io.BytesIO()
    wb = Workbook()
    wb.active.append(["h"])
    wb.save(buf)
    xlsx_bytes = buf.getvalue()

    mock_item = types.SimpleNamespace(
        number=1, code="CODE-01", name="Item",
        unit="шт", quantity=1.0, unit_price=100.0,
        total_price=100.0, item_type="work", section="",
    )
    mock_result = types.SimpleNamespace(items=[mock_item])

    with (
        patch("app.services.smeta_service.parse_excel", return_value=mock_result),
        patch("app.services.smeta_service.aggregate_materials", return_value=[]),
    ):
        await auth_client.post(
            f"/api/v1/projects/{project_id}/smeta/upload",
            files={"file": ("s.xlsx", io.BytesIO(xlsx_bytes), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        )

    items_resp = await auth_client.get(f"/api/v1/projects/{project_id}/smeta/items")
    smeta_item_id = items_resp.json()["items"][0]["id"]
    await auth_client.put(
        f"/api/v1/projects/{project_id}/contractor-prices/{smeta_item_id}",
        json={"price": 90.0},
    )

    resp = await auth_client.get(f"/api/v1/projects/{project_id}/margin")
    assert resp.status_code == 200
    assert resp.json()["items"][0]["status"] == "yellow"


@pytest.mark.asyncio
async def test_margin_item_status_loss(auth_client: AsyncClient) -> None:
    create_resp = await auth_client.post(
        "/api/v1/projects", json={"name": "Loss Project", "description": ""}
    )
    project_id = create_resp.json()["id"]

    from openpyxl import Workbook
    buf = io.BytesIO()
    wb = Workbook()
    wb.active.append(["h"])
    wb.save(buf)
    xlsx_bytes = buf.getvalue()

    mock_item = types.SimpleNamespace(
        number=1, code="CODE-02", name="Loss Item",
        unit="шт", quantity=1.0, unit_price=100.0,
        total_price=100.0, item_type="work", section="",
    )
    mock_result = types.SimpleNamespace(items=[mock_item])

    with (
        patch("app.services.smeta_service.parse_excel", return_value=mock_result),
        patch("app.services.smeta_service.aggregate_materials", return_value=[]),
    ):
        await auth_client.post(
            f"/api/v1/projects/{project_id}/smeta/upload",
            files={"file": ("s.xlsx", io.BytesIO(xlsx_bytes), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        )

    items_resp = await auth_client.get(f"/api/v1/projects/{project_id}/smeta/items")
    smeta_item_id = items_resp.json()["items"][0]["id"]
    await auth_client.put(
        f"/api/v1/projects/{project_id}/contractor-prices/{smeta_item_id}",
        json={"price": 120.0},
    )

    resp = await auth_client.get(f"/api/v1/projects/{project_id}/margin")
    assert resp.status_code == 200
    assert resp.json()["items"][0]["status"] == "loss"


@pytest.mark.asyncio
async def test_margin_export(
    auth_client: AsyncClient, project_with_prices: str
) -> None:
    resp = await auth_client.post(
        f"/api/v1/projects/{project_with_prices}/margin/export"
    )
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith(
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    assert len(resp.content) > 0


@pytest.mark.asyncio
async def test_margin_export_content(
    auth_client: AsyncClient, project_with_prices: str
) -> None:
    resp = await auth_client.post(
        f"/api/v1/projects/{project_with_prices}/margin/export"
    )
    from openpyxl import load_workbook
    wb = load_workbook(io.BytesIO(resp.content))
    ws = wb.active
    assert ws.cell(1, 1).value == "Итого НМЦК (потолок)"
    assert ws.cell(1, 2).value == pytest.approx(84000.0)


@pytest.mark.asyncio
async def test_margin_includes_supplier_materials_and_coverage(
    auth_client: AsyncClient, db_session
) -> None:
    """Margin uses ContractorPrice for works and accepted/manual PricelistMatch for materials/equipment."""
    import uuid as _uuid
    from decimal import Decimal
    from sqlalchemy import select
    from app.models.material import Material
    from app.models.pricelist import PricelistMatch

    create_resp = await auth_client.post(
        "/api/v1/projects", json={"name": "Combined Margin", "description": ""}
    )
    project_id = create_resp.json()["id"]

    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    ws.append(["№", "Код", "Наименование", "Ед.изм.", "Кол-во", "Цена", "Сумма"])
    ws.append([1, "ГЭСН15-04-007-01", "Окраска стен", "м2", 100.0, 500.0, 50000.0])
    ws.append([2, "ТЦ_14.3.02.01", "Краска акриловая", "л", 20.0, 1500.0, 30000.0])
    ws.append([3, "ФСБЦ-62.1.01.09", "Щит электрический", "шт", 1.0, 20000.0, 20000.0])
    ws.append([4, "ФСБЦ-14.4.01.15", "Грунтовка полимерная", "кг", 10.0, 1000.0, 10000.0])
    buf = io.BytesIO()
    wb.save(buf)

    up_resp = await auth_client.post(
        f"/api/v1/projects/{project_id}/smeta/upload",
        files={"file": ("smeta.xlsx", io.BytesIO(buf.getvalue()), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert up_resp.status_code == 200

    # Set contractor price for work item: 400 * 100 = 40000 (margin 10000)
    items_resp = await auth_client.get(f"/api/v1/projects/{project_id}/smeta/items")
    work_item_id = items_resp.json()["items"][0]["id"]
    await auth_client.put(
        f"/api/v1/projects/{project_id}/contractor-prices/{work_item_id}",
        json={"price": 400.0},
    )

    # Set supplier matches:
    # - Краска акриловая: accepted, 1000 * 20 = 20000 (margin 10000)
    # - Щит электрический: manual, 15000 * 1 = 15000 (margin 5000)
    # - Грунтовка полимерная: pending (must NOT be counted -> unpriced)
    pid = _uuid.UUID(project_id)
    mats = (await db_session.execute(select(Material).where(Material.project_id == pid))).scalars().all()
    mat_by_name = {m.name: m for m in mats}

    db_session.add_all([
        PricelistMatch(
            project_id=pid,
            material_id=mat_by_name["Краска акриловая"].id,
            supplier_name="Краска поставщика",
            supplier_price=Decimal("1000.00"),
            confidence=Decimal("0.95"),
            status="accepted",
        ),
        PricelistMatch(
            project_id=pid,
            material_id=mat_by_name["Щит электрический"].id,
            supplier_name="Щит поставщика",
            supplier_price=Decimal("15000.00"),
            confidence=Decimal("1.00"),
            status="manual",
        ),
        PricelistMatch(
            project_id=pid,
            material_id=mat_by_name["Грунтовка полимерная"].id,
            supplier_name="Грунтовка черновик",
            supplier_price=Decimal("500.00"),
            confidence=Decimal("0.60"),
            status="pending",
        ),
    ])
    await db_session.commit()

    resp = await auth_client.get(f"/api/v1/projects/{project_id}/margin")
    assert resp.status_code == 200
    data = resp.json()

    # total_ceiling = 50000 + 30000 + 20000 + 10000 = 110000
    # total_cost = 40000 + 20000 + 15000 + 10000(unpriced) = 85000
    # total_margin = 25000, min_profit = 5500, floor_price = 85000 + 5500 = 90500
    assert data["total_ceiling"] == pytest.approx(110000.0)
    assert data["total_cost"] == pytest.approx(85000.0)
    assert data["total_margin"] == pytest.approx(25000.0)
    assert data["floor_price"] == pytest.approx(90500.0)
    assert data["priced_ceiling"] == pytest.approx(100000.0)
    assert data["coverage_pct"] == pytest.approx(90.9, abs=0.1)
    assert data["unpriced_count"] == 1

    assert data["work_ceiling"] == pytest.approx(50000.0)
    assert data["work_cost"] == pytest.approx(40000.0)
    assert data["work_margin"] == pytest.approx(10000.0)
    assert data["material_ceiling"] == pytest.approx(60000.0)
    assert data["material_cost"] == pytest.approx(45000.0)
    assert data["material_margin"] == pytest.approx(15000.0)

    by_name = {it["name"]: it for it in data["items"]}
    assert by_name["Краска акриловая"]["has_price"] is True
    assert by_name["Щит электрический"]["has_price"] is True
    assert by_name["Грунтовка полимерная"]["has_price"] is False


@pytest.mark.asyncio
async def test_margin_available_with_only_supplier_prices(
    auth_client: AsyncClient, db_session
) -> None:
    """Margin is available and reflected in project progress even when only supplier prices are set."""
    import uuid as _uuid
    from decimal import Decimal
    from sqlalchemy import select
    from app.models.material import Material
    from app.models.pricelist import PricelistMatch

    create_resp = await auth_client.post(
        "/api/v1/projects", json={"name": "Materials Only", "description": ""}
    )
    project_id = create_resp.json()["id"]

    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    ws.append(["№", "Код", "Наименование", "Ед.изм.", "Кол-во", "Цена", "Сумма"])
    ws.append([1, "ТЦ_06.2.05.03", "Плиты керамогранитные", "м2", 100.0, 2000.0, 200000.0])
    buf = io.BytesIO()
    wb.save(buf)

    await auth_client.post(
        f"/api/v1/projects/{project_id}/smeta/upload",
        files={"file": ("smeta.xlsx", io.BytesIO(buf.getvalue()), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )

    pid = _uuid.UUID(project_id)
    mat = (await db_session.execute(select(Material).where(Material.project_id == pid))).scalar_one()
    db_session.add(
        PricelistMatch(
            project_id=pid,
            material_id=mat.id,
            supplier_name="Керамогранит опт",
            supplier_price=Decimal("1500.00"),
            confidence=Decimal("0.92"),
            status="accepted",
        )
    )
    await db_session.commit()

    margin_resp = await auth_client.get(f"/api/v1/projects/{project_id}/margin")
    assert margin_resp.status_code == 200
    assert margin_resp.json()["margin_pct"] == pytest.approx(25.0)

    detail_resp = await auth_client.get(f"/api/v1/projects/{project_id}")
    assert detail_resp.status_code == 200
    progress = detail_resp.json()["progress"]
    assert progress["margin"]["available"] is True
    assert progress["margin"]["margin_pct"] == pytest.approx(25.0)


@pytest.mark.asyncio
async def test_margin_coverage_with_negative_deduction(
    auth_client: AsyncClient, db_session
) -> None:
    """Negative deduction items must not inflate coverage_pct above actual positive-item coverage."""
    import uuid as _uuid
    from decimal import Decimal
    from sqlalchemy import select
    from app.models.material import Material
    from app.models.pricelist import PricelistMatch

    create_resp = await auth_client.post(
        "/api/v1/projects", json={"name": "Deduction Coverage", "description": ""}
    )
    project_id = create_resp.json()["id"]

    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    ws.append(["№", "Код", "Наименование", "Ед.изм.", "Кол-во", "Цена", "Сумма"])
    ws.append([1, "ГЭСН15-01-047-16", "Устройство потолка", "м2", 100.0, 1000.0, 100000.0])
    ws.append([2, "ФСБЦ-09.2.02.02-0011", "Рейка базовая (вычет)", "м", -1050.0, 112.0, -117600.0])
    ws.append([3, "ТЦ_01.6.04.02", "Кубообразная рейка", "м2", 100.0, 2000.0, 200000.0])
    buf = io.BytesIO()
    wb.save(buf)

    await auth_client.post(
        f"/api/v1/projects/{project_id}/smeta/upload",
        files={"file": ("smeta.xlsx", io.BytesIO(buf.getvalue()), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )

    pid = _uuid.UUID(project_id)
    mat = (await db_session.execute(select(Material).where(Material.project_id == pid))).scalar_one()
    db_session.add(
        PricelistMatch(
            project_id=pid,
            material_id=mat.id,
            supplier_name="Кубообразная рейка опт",
            supplier_price=Decimal("1500.00"),
            confidence=Decimal("0.95"),
            status="accepted",
        )
    )
    await db_session.commit()

    resp = await auth_client.get(f"/api/v1/projects/{project_id}/margin")
    assert resp.status_code == 200
    data = resp.json()

    # positive_ceiling = 100000 + 200000 = 300000; priced_ceiling = 200000 -> 66.7% (NOT 100%)
    assert data["total_ceiling"] == pytest.approx(182400.0)
    assert data["priced_ceiling"] == pytest.approx(200000.0)
    assert data["coverage_pct"] == pytest.approx(66.7, abs=0.1)
    assert data["unpriced_count"] == 1


@pytest.mark.asyncio
async def test_margin_economics_usn_income_and_overheads(
    auth_client: AsyncClient, project_with_prices: str
) -> None:
    """Custom target_margin_pct, overhead_pct, extra_costs, and USN Income 6% must be accurately applied."""
    # Update project economics
    upd = await auth_client.put(
        f"/api/v1/projects/{project_with_prices}",
        json={
            "target_margin_pct": 10.0,
            "tax_regime": "usn_income",
            "tax_rate_pct": 6.0,
            "overhead_pct": 2.0,
            "extra_costs": 5000.0,
        },
    )
    assert upd.status_code == 200
    assert upd.json()["tax_regime"] == "usn_income"
    assert upd.json()["target_margin_pct"] == 10.0

    resp = await auth_client.get(f"/api/v1/projects/{project_with_prices}/margin")
    assert resp.status_code == 200
    data = resp.json()

    # In project_with_prices: ceiling = 84000, direct_cost = 69600
    # overhead_cost = 84000 * 0.02 + 5000 = 6680 -> base_cost = 76280
    # tax_amount = 84000 * 0.06 = 5040 -> total_cost = 81320
    # total_margin = 84000 - 81320 = 2680
    # min_profit = 84000 * 0.10 = 8400
    # floor_price = (76280 + 8400) / (1 - 0.06) = 84680 / 0.94 = 90085.11
    assert data["direct_cost"] == pytest.approx(69600.0)
    assert data["overhead_cost"] == pytest.approx(6680.0)
    assert data["tax_amount"] == pytest.approx(5040.0)
    assert data["total_cost"] == pytest.approx(81320.0)
    assert data["total_margin"] == pytest.approx(2680.0)
    assert data["min_profit"] == pytest.approx(8400.0)
    assert data["floor_price"] == pytest.approx(90085.11, abs=0.05)

    # Verify self-consistency: at contract_price = floor_price, net profit == min_profit
    p_floor = data["floor_price"]
    net_at_floor = p_floor * (1 - 0.06) - (data["direct_cost"] + data["overhead_cost"])
    assert net_at_floor == pytest.approx(data["min_profit"], abs=0.1)


@pytest.mark.asyncio
async def test_margin_economics_usn_profit_and_excel_sections(
    auth_client: AsyncClient, project_with_prices: str
) -> None:
    """USN Profit 15% + sections summary in API and second sheet in Excel export."""
    from openpyxl import load_workbook

    upd = await auth_client.put(
        f"/api/v1/projects/{project_with_prices}",
        json={
            "target_margin_pct": 5.0,
            "tax_regime": "usn_profit",
            "tax_rate_pct": 15.0,
            "overhead_pct": 0.0,
            "extra_costs": 0.0,
        },
    )
    assert upd.status_code == 200

    resp = await auth_client.get(f"/api/v1/projects/{project_with_prices}/margin")
    assert resp.status_code == 200
    data = resp.json()

    # ceiling = 84000, direct_cost = 69600 -> pre_tax = 14400
    # 15% of 14400 = 2160 > 1% of 84000 (840) -> tax_amount = 2160
    assert data["tax_amount"] == pytest.approx(2160.0)
    assert data["total_margin"] == pytest.approx(12240.0)
    assert len(data["sections"]) >= 1
    assert sum(s["ceiling"] for s in data["sections"]) == pytest.approx(data["total_ceiling"])

    # Verify Excel export has both sheets
    exp = await auth_client.post(f"/api/v1/projects/{project_with_prices}/margin/export")
    assert exp.status_code == 200
    wb = load_workbook(io.BytesIO(exp.content))
    assert "Расчёт маржи" in wb.sheetnames
    assert "Сводка по разделам" in wb.sheetnames
    wb.close()
