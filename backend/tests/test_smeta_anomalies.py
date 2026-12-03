from __future__ import annotations

import io
import sys
from pathlib import Path

import pytest
from httpx import AsyncClient
from openpyxl import Workbook

_REPO_ROOT = str(Path(__file__).resolve().parents[2])
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from core.smeta_anomalies import AnomalyItemInput, detect_smeta_anomalies, summarize_anomalies


def test_detect_unit_scale_tons_for_primer() -> None:
    items = [
        AnomalyItemInput(
            item_id="1", number=1, code="ГЭСН15-02-016-01",
            name="Штукатурка стен", unit="м2", quantity=100.0,
            unit_price=800.0, total_price=80000.0, item_type="work",
        ),
        AnomalyItemInput(
            item_id="2", number=2, code="ФССЦ-14.4.02.04",
            name="Грунтовка глубокого проникновения", unit="т", quantity=120.0,
            unit_price=150000.0, total_price=18000000.0, item_type="material",
        ),
    ]
    anoms = detect_smeta_anomalies(items)
    assert len(anoms) == 1
    assert anoms[0].kind == "unit_scale_tons"
    assert anoms[0].severity == "high"
    assert anoms[0].item_number == 2


def test_detect_tiny_fractional_qty_and_zero_price() -> None:
    items = [
        AnomalyItemInput(
            item_id="1", number=4, code="ТЦ-01",
            name="Грунтовочная полимерная дисперсия Праймер", unit="л", quantity=0.02,
            unit_price=200.0, total_price=4.0, item_type="material",
        ),
        AnomalyItemInput(
            item_id="2", number=5, code="ТЦ-02",
            name="Клей плиточный", unit="кг", quantity=50.0,
            unit_price=0.0, total_price=0.0, item_type="material",
        ),
    ]
    anoms = detect_smeta_anomalies(items)
    kinds = {a.kind for a in anoms}
    assert "tiny_fractional_qty" in kinds
    assert "zero_price" in kinds


def test_detect_dominant_share_and_no_false_positive_on_slag() -> None:
    items = [
        AnomalyItemInput(
            item_id=str(i), number=i, code=f"ГЭСН-{i}",
            name=f"Работа {i}", unit="м2", quantity=10.0,
            unit_price=1000.0, total_price=10000.0, item_type="work",
        )
        for i in range(1, 16)
    ]
    items.append(
        AnomalyItemInput(
            item_id="16", number=16, code="ФССЦ-99",
            name="Кабель силовой", unit="1000 м", quantity=2.0,
            unit_price=250000.0, total_price=500000.0, item_type="material",
        )
    )
    anoms = detect_smeta_anomalies(items)
    kinds = {a.kind for a in anoms}
    assert "dominant_share" in kinds
    summary = summarize_anomalies(anoms)
    assert summary["total"] == len(anoms)

    # "Шлак доменный" in tons must NOT false-positive on "лак" or on short smeta
    short_bulk = [
        AnomalyItemInput(
            item_id="b1", number=1, code="ФССЦ-1",
            name="Шлак доменный гранулированный", unit="т", quantity=80.0,
            unit_price=2500.0, total_price=200000.0, item_type="material",
        ),
        AnomalyItemInput(
            item_id="b2", number=2, code="ГЭСН-1",
            name="Устройство основания", unit="м3", quantity=100.0,
            unit_price=8000.0, total_price=800000.0, item_type="work",
        ),
    ]
    assert detect_smeta_anomalies(short_bulk) == []


def test_clean_smeta_returns_zero_anomalies() -> None:
    items = [
        AnomalyItemInput(
            item_id="1", number=1, code="ГЭСН15-02-016-01",
            name="Штукатурка стен", unit="м2", quantity=100.0,
            unit_price=800.0, total_price=80000.0, item_type="work",
        ),
        AnomalyItemInput(
            item_id="2", number=2, code="ФССЦ-01",
            name="Смесь штукатурная", unit="т", quantity=2.5,
            unit_price=18000.0, total_price=45000.0, item_type="material",
        ),
    ]
    assert detect_smeta_anomalies(items) == []


@pytest.mark.asyncio
async def test_smeta_anomalies_api_endpoint_and_isolation(
    auth_client: AsyncClient, other_auth_client: AsyncClient
) -> None:
    proj = (
        await auth_client.post("/api/v1/projects", json={"name": "Anomaly API", "description": ""})
    ).json()
    project_id = proj["id"]

    wb = Workbook()
    ws = wb.active
    ws.append(["№", "Код", "Наименование", "Ед.изм.", "Кол-во", "Цена", "Сумма"])
    ws.append([1, "ГЭСН15-02-016-01", "Штукатурка стен", "м2", 100.0, 800.0, 80000.0])
    ws.append([2, "ТЦ_01", "Грунтовка акриловая", "т", 80.0, 120000.0, 9600000.0])
    buf = io.BytesIO()
    wb.save(buf)

    up = await auth_client.post(
        f"/api/v1/projects/{project_id}/smeta/upload",
        files={
            "file": (
                "smeta.xlsx",
                io.BytesIO(buf.getvalue()),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert up.status_code == 200

    res = await auth_client.get(f"/api/v1/projects/{project_id}/smeta/anomalies")
    assert res.status_code == 200
    data = res.json()
    assert data["high"] == 1
    assert data["anomalies"][0]["kind"] == "unit_scale_tons"
    assert data["anomalies"][0]["item_number"] == 2

    # Tenant isolation
    other_res = await other_auth_client.get(f"/api/v1/projects/{project_id}/smeta/anomalies")
    assert other_res.status_code == 404
