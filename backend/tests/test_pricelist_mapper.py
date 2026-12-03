from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path
from unittest.mock import MagicMock, patch

from openpyxl import Workbook

_REPO_ROOT = str(Path(__file__).resolve().parents[2])
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from core.materials import MaterialRow
from core.pricelist_mapper import (
    PricelistStructure,
    WorkItem,
    check_unit_mismatch,
    detect_structure_heuristic,
    map_materials,
    map_works,
    prefilter_candidates,
    read_pricelist_data,
)


def _save_workbook(rows: list[list], path: Path) -> Path:
    wb = Workbook()
    ws = wb.active
    for row in rows:
        ws.append(row)
    wb.save(path)
    wb.close()
    return path


def test_read_pricelist_data_skips_header_and_strips_vat() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        xlsx = _save_workbook(
            [
                ["Прайс-лист ООО Строй"],
                [],
                ["Наименование", "Ед.изм.", "Цена с НДС 20%"],
                ["Кабель ВВГнг 3*1.5", "м", "120,00"],
                ["Штукатурка гипсовая 30кг", "меш", 600],
            ],
            Path(tmpdir) / "pl.xlsx",
        )
        structure = PricelistStructure(
            header_row=2,
            name_col=0,
            price_col=2,
            unit_col=1,
            vat_included=True,
            vat_rate=20.0,
        )
        items = read_pricelist_data(str(xlsx), structure)
        assert len(items) == 2
        assert items[0]["name"] == "Кабель ВВГнг 3*1.5"
        assert items[0]["price"] == 100.0
        assert items[0]["raw_price"] == 120.0
        assert items[0]["unit"] == "м"
        assert items[1]["price"] == 500.0


def test_read_pricelist_data_header_row_zero_no_vat_strip() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        xlsx = _save_workbook(
            [
                ["Наименование", "Цена", "Ед."],
                ["Кирпич красный М150", 25.5, "шт"],
            ],
            Path(tmpdir) / "pl0.xlsx",
        )
        structure = PricelistStructure(
            header_row=0,
            name_col=0,
            price_col=1,
            unit_col=2,
            vat_included=False,
            vat_rate=20.0,
        )
        items = read_pricelist_data(str(xlsx), structure)
        assert len(items) == 1
        assert items[0]["name"] == "Кирпич красный М150"
        assert items[0]["price"] == 25.5


def test_detect_structure_heuristic() -> None:
    rows = [
        ["Прайс поставщика"],
        ["Артикул", "Наименование товара", "Ед. изм.", "Цена без НДС, руб"],
        ["001", "Цемент М500", "меш", "450"],
    ]
    st = detect_structure_heuristic(rows)
    assert st.header_row == 1
    assert st.name_col == 1
    assert st.unit_col == 2
    assert st.price_col == 3
    assert st.vat_included is False


def test_prefilter_candidates_prioritizes_matching_specs() -> None:
    pricelist_items = [
        {"index": i, "name": f"Труба стальная Д{20 + i}", "unit": "м", "price": 100.0 + i}
        for i in range(40)
    ]
    pricelist_items.append(
        {"index": 40, "name": "Кабель ВВГнг 3*1.5 черный", "unit": "м", "price": 85.0}
    )
    pricelist_items.append(
        {"index": 41, "name": "Кабель ВВГнг 3*2.5 черный", "unit": "м", "price": 130.0}
    )

    mat = MaterialRow(
        index=0,
        name="Кабель силовой ВВГнг(А)-LS 3х1,5",
        unit="м",
        quantity=100.0,
        smeta_total=9500.0,
        codes=[],
    )
    top = prefilter_candidates(mat, pricelist_items, top_k=5)
    assert len(top) <= 5
    assert top[0]["index"] == 40


def test_check_unit_mismatch() -> None:
    assert check_unit_mismatch("шт", "шт.") is False
    assert check_unit_mismatch("м", "пог.м") is False
    assert check_unit_mismatch("м2", "кв.м") is False
    assert check_unit_mismatch("м²", "м2") is False
    assert check_unit_mismatch("м³", "куб.м") is False
    assert check_unit_mismatch("м²", "м") is True
    assert check_unit_mismatch("100 м", "м") is True
    assert check_unit_mismatch("кг", "шт") is True
    assert check_unit_mismatch("м", "") is False


def test_map_materials_two_stage_batches_and_unit_mismatch() -> None:
    materials = [
        MaterialRow(index=0, name="Кабель ВВГнг(А)-LS 3х1,5", unit="100 м", quantity=2.0, smeta_total=20000.0, codes=[]),
        MaterialRow(index=1, name="Кирпич красный М150", unit="шт", quantity=500.0, smeta_total=15000.0, codes=[]),
        MaterialRow(index=2, name="Редкая позиция без аналога", unit="шт", quantity=1.0, smeta_total=100.0, codes=[]),
    ]
    pricelist_items = [
        {"index": 0, "name": "Кабель ВВГнг 3*1.5", "unit": "м", "price": 85.0},
        {"index": 1, "name": "Кирпич полнотелый М150", "unit": "шт", "price": 24.0},
    ]

    responses = [
        json.dumps([
            {"material_index": 0, "pricelist_index": 0, "confidence": 0.94, "reason": "Совпадает сечение"},
            {"material_index": 1, "pricelist_index": 1, "confidence": 0.90, "reason": "Совпадает марка"},
        ]),
        json.dumps({
            "matches": [
                {"material_index": 2, "pricelist_index": None, "confidence": 0.0, "reason": "Нет аналога"}
            ]
        }),
    ]
    progress_calls: list[tuple[int, int]] = []

    with (
        patch("core.pricelist_mapper._get_client", return_value=MagicMock()),
        patch("core.pricelist_mapper._chat", side_effect=responses) as mock_chat,
    ):
        matches = map_materials(
            materials,
            pricelist_items,
            batch_size=2,
            top_k=5,
            progress_cb=lambda done, total: progress_calls.append((done, total)),
        )

    assert mock_chat.call_count == 2
    assert progress_calls == [(2, 3), (3, 3)]
    assert len(matches) == 3

    m0 = matches[0]
    assert m0.pricelist_index == 0
    assert m0.supplier_price == 85.0
    assert m0.unit_mismatch is True  # "100 м" vs "м"

    m1 = matches[1]
    assert m1.pricelist_index == 1
    assert m1.supplier_price == 24.0
    assert m1.unit_mismatch is False

    m2 = matches[2]
    assert m2.pricelist_index is None
    assert m2.confidence == 0.0


def test_map_works_two_stage_and_unit_mismatch() -> None:
    works = [
        WorkItem(index=0, name="Штукатурка стен цементно-известковым раствором", unit="100 м²", quantity=1.5, code="ГЭСН15-02-016-01"),
        WorkItem(index=1, name="Облицовка стен керамической плиткой", unit="м²", quantity=40.0, code="ГЭСН15-01-047-01"),
    ]
    pricelist_items = [
        {"index": 0, "name": "Штукатурка стен по маякам", "unit": "м²", "price": 550.0},
        {"index": 1, "name": "Укладка керамической плитки на стены", "unit": "кв.м", "price": 1200.0},
    ]

    response = json.dumps([
        {"work_index": 0, "pricelist_index": 0, "confidence": 0.91, "reason": "Совпадает вид работ"},
        {"work_index": 1, "pricelist_index": 1, "confidence": 0.93, "reason": "Совпадает плитка"},
    ])
    progress_calls: list[tuple[int, int]] = []

    with (
        patch("core.pricelist_mapper._get_client", return_value=MagicMock()),
        patch("core.pricelist_mapper._chat", return_value=response) as mock_chat,
    ):
        matches = map_works(
            works,
            pricelist_items,
            batch_size=10,
            top_k=5,
            progress_cb=lambda done, total: progress_calls.append((done, total)),
        )

    assert mock_chat.call_count == 1
    assert progress_calls == [(2, 2)]
    assert len(matches) == 2
    assert matches[0].supplier_price == 550.0
    assert matches[0].unit_mismatch is True  # 100 м² vs м²
    assert matches[1].supplier_price == 1200.0
    assert matches[1].unit_mismatch is False  # м² vs кв.м
