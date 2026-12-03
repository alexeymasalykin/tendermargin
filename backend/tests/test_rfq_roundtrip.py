from __future__ import annotations

import io
import uuid

import pytest
from httpx import AsyncClient
from openpyxl import Workbook, load_workbook


def _make_smeta_xlsx() -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.append(["№", "Код", "Наименование", "Ед.изм.", "Кол-во", "Цена", "Сумма"])
    ws.append([1, "ГЭСН15-02-016-01", "Штукатурка стен", "м2", 100.0, 800.0, 80000.0])
    ws.append([2, "ТЦ_01.7.15.06", "Кабель ВВГнг 3х1,5", "м", 200.0, 120.0, 24000.0])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _fill_rfq_prices(xlsx_bytes: bytes, price_col: int, values: list[tuple[float, str]]) -> bytes:
    wb = load_workbook(io.BytesIO(xlsx_bytes))
    ws = wb.worksheets[0]
    for offset, (price, note) in enumerate(values):
        row_idx = 4 + offset
        ws.cell(row=row_idx, column=price_col, value=price)
        ws.cell(row=row_idx, column=price_col + 2, value=note)
    out = io.BytesIO()
    wb.save(out)
    wb.close()
    return out.getvalue()


@pytest.mark.asyncio
async def test_full_rfq_roundtrip_materials_and_works_zero_llm(
    auth_client: AsyncClient,
) -> None:
    """Full client flow without LLM: upload smeta -> download RFQs -> fill prices -> upload back -> margin calculated."""
    proj = (
        await auth_client.post(
            "/api/v1/projects",
            json={"name": "ЖК Северный", "description": ""},
        )
    ).json()
    project_id = proj["id"]

    # 1. Upload smeta
    up_smeta = await auth_client.post(
        f"/api/v1/projects/{project_id}/smeta/upload",
        files={
            "file": (
                "smeta.xlsx",
                io.BytesIO(_make_smeta_xlsx()),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert up_smeta.status_code == 200

    # 2. Download supplier materials RFQ and verify customer ceiling price (120 / 24000) is NOT leaked
    rfq_mat_resp = await auth_client.post(
        f"/api/v1/projects/{project_id}/materials/export-rfq"
    )
    assert rfq_mat_resp.status_code == 200
    wb_mat = load_workbook(io.BytesIO(rfq_mat_resp.content))
    ws_mat = wb_mat["Запрос КП"]
    row4_vals = [ws_mat.cell(row=4, column=c).value for c in range(1, 8)]
    assert 120.0 not in row4_vals
    assert 24000.0 not in row4_vals
    assert ws_mat.column_dimensions["H"].hidden is True
    assert wb_mat["_tm_meta"].sheet_state == "hidden"
    wb_mat.close()

    # 3. Download contractor works RFQ and verify customer ceiling price (800 / 80000) is NOT leaked
    rfq_works_resp = await auth_client.post(
        f"/api/v1/projects/{project_id}/contractor-prices/export-rfq"
    )
    assert rfq_works_resp.status_code == 200
    wb_w = load_workbook(io.BytesIO(rfq_works_resp.content))
    ws_w = wb_w["Ведомость работ"]
    w_row4 = [ws_w.cell(row=4, column=c).value for c in range(1, 10)]
    assert 800.0 not in w_row4
    assert 80000.0 not in w_row4
    assert ws_w.column_dimensions["J"].hidden is True
    wb_w.close()

    # 4. Two suppliers fill the materials RFQ (95₽ and 85₽) and upload back -> instant import, best price selected
    sup1_bytes = _fill_rfq_prices(rfq_mat_resp.content, price_col=5, values=[(95.0, "Кабель ГОСТ ЭТМ")])
    sup2_bytes = _fill_rfq_prices(rfq_mat_resp.content, price_col=5, values=[(85.0, "Кабель ГОСТ Петрович")])

    r_sup1 = await auth_client.post(
        f"/api/v1/projects/{project_id}/pricelist/upload",
        data={"supplier_label": "ЭТМ"},
        files={"file": ("etm_rfq.xlsx", io.BytesIO(sup1_bytes), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert r_sup1.status_code == 200
    assert r_sup1.json()["is_rfq_template"] is True
    assert r_sup1.json()["imported_count"] == 1

    r_sup2 = await auth_client.post(
        f"/api/v1/projects/{project_id}/pricelist/upload",
        data={"supplier_label": "Петрович"},
        files={"file": ("petrovich_rfq.xlsx", io.BytesIO(sup2_bytes), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert r_sup2.status_code == 200
    assert r_sup2.json()["is_rfq_template"] is True
    assert r_sup2.json()["imported_count"] == 1

    # 5. Contractor fills the works RFQ (550₽) and uploads back -> instant import
    works_filled = _fill_rfq_prices(rfq_works_resp.content, price_col=7, values=[(550.0, "Бригада №1")])
    r_works = await auth_client.post(
        f"/api/v1/projects/{project_id}/contractor-pricelist/upload",
        files={"file": ("works_filled.xlsx", io.BytesIO(works_filled), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert r_works.status_code == 200
    assert r_works.json()["is_rfq_template"] is True
    assert r_works.json()["imported_count"] == 1

    # 6. Check margin: ceiling = 80000 + 24000 = 104000; cost = 550*100 + 85*200 = 55000 + 17000 = 72000
    margin_resp = await auth_client.get(f"/api/v1/projects/{project_id}/margin")
    assert margin_resp.status_code == 200
    m = margin_resp.json()
    assert m["total_ceiling"] == pytest.approx(104000.0)
    assert m["direct_cost"] == pytest.approx(72000.0)
    assert m["total_margin"] == pytest.approx(32000.0)
    assert m["coverage_pct"] == pytest.approx(100.0)

    # 7. Cross-type and cross-project protection -> 400
    wrong_section = await auth_client.post(
        f"/api/v1/projects/{project_id}/pricelist/upload",
        files={"file": ("works_in_mat.xlsx", io.BytesIO(works_filled), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert wrong_section.status_code == 400

    wrong_section2 = await auth_client.post(
        f"/api/v1/projects/{project_id}/contractor-pricelist/upload",
        files={"file": ("mat_in_works.xlsx", io.BytesIO(sup1_bytes), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert wrong_section2.status_code == 400

    other_proj = (
        await auth_client.post("/api/v1/projects", json={"name": "Другой", "description": ""})
    ).json()["id"]
    wrong_proj = await auth_client.post(
        f"/api/v1/projects/{other_proj}/pricelist/upload",
        files={"file": ("other.xlsx", io.BytesIO(sup1_bytes), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert wrong_proj.status_code == 400
    assert uuid.UUID(other_proj) != uuid.UUID(project_id)


def test_parse_rfq_edge_cases() -> None:
    """Edge cases in parse_rfq_excel: corrupted bytes, bad _tm_meta, NaN/inf/bool/negative prices."""
    import sys
    from pathlib import Path

    repo_root = str(Path(__file__).resolve().parents[2])
    if repo_root not in sys.path:
        sys.path.insert(0, repo_root)

    from core.rfq_excel import _parse_numeric_price, parse_rfq_excel

    # Non-xlsx / corrupted bytes -> None
    assert parse_rfq_excel(b"not a zip") is None

    # Corrupted _tm_meta with non-numeric header_row -> None (no 500)
    wb = Workbook()
    ws_meta = wb.create_sheet("_tm_meta")
    ws_meta.append(["kind", "materials_rfq"])
    ws_meta.append(["header_row", "abc"])
    buf = io.BytesIO()
    wb.save(buf)
    assert parse_rfq_excel(buf.getvalue()) is None

    # _parse_numeric_price safety checks
    assert _parse_numeric_price(True) is None
    assert _parse_numeric_price(False) is None
    assert _parse_numeric_price("NaN") is None
    assert _parse_numeric_price("inf") is None
    assert _parse_numeric_price(float("inf")) is None
    assert _parse_numeric_price(-10) is None
    assert _parse_numeric_price("1 250,50 ₽") == 1250.5

