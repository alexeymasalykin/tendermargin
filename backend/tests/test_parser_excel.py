"""Unit tests for core.parser_excel and material aggregation on anonymized fixtures."""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

import openpyxl
import pytest

_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from core.materials import aggregate_materials  # noqa: E402
from core.parser_excel import classify_item_type, parse_excel  # noqa: E402


@pytest.fixture
def workdir():
    with tempfile.TemporaryDirectory() as d:
        yield Path(d)


def _build_grand_smeta_rim_sheet(ws) -> float:
    """Populate a worksheet with an anonymized GRAND-Smeta 12-graph RIM fixture.

    Returns expected control total (sum of all positions).
    """
    ws.append(["Наименование программного продукта", None, None, None, None, None, "ГРАНД-Смета, версия 2025.3"])
    ws.append(["ЛОКАЛЬНЫЙ СМЕТНЫЙ РАСЧЕТ (СМЕТА) № ЛС-01"])
    ws.append([])
    ws.append(["№ п/п", "Обоснование", "Наименование работ и затрат", None, None, None, None, "Единица измерения", "Количество", None, None, "Сметная стоимость, руб."])
    ws.append([None, None, None, None, None, None, None, None, "на ед.", "коэф.", "всего", "баз.", "индекс", "текущ. ед.", "коэф.", "всего тек."])
    ws.append([1, 2, 3, None, None, None, None, 4, 5, 6, 7, 8, 9, 10, 11, 12])

    # Section 1
    ws.append(["Раздел 1. Отделочные работы"])
    ws.append(["Потолки"])

    # Pos 1: Work (multi-row with resources, unpriced H, NR, SP, Всего по позиции)
    ws.append([1, "ГЭСН15-01-047-16", "Устройство потолков: реечных алюминиевых", None, None, None, None, "100 м2", 1.0, 1, 1.0])
    ws.append([None, 1, "ОТ(ЗТ)", None, None, None, None, "чел.-ч", None, None, 108.36, None, None, None, None, 41807.45])
    ws.append([None, 4, "М", None, None, None, None, None, None, None, None, None, None, None, None, 128000.00])
    ws.append(["Н", "09.2.01.05-0091", "Уголок алюминиевый", None, None, None, None, "м", 10, None, 10])
    ws.append([None, None, "Итого прямые затраты", None, None, None, None, None, None, None, None, None, None, None, None, 169807.45])
    ws.append([None, "Пр/812-015.0-1", "НР Отделочные работы", None, None, None, None, "%", 100, None, 100, None, None, None, None, 41807.45])
    ws.append([None, "Пр/774-015.0", "СП Отделочные работы", None, None, None, None, "%", 49, None, 49, None, None, None, None, 20485.65])
    ws.append([None, None, "Всего по позиции", None, None, None, None, None, None, None, None, None, None, 232100.55, None, 232100.55])

    # Pos 2: Negative material deduction (replacing base material from Pos 1)
    ws.append([2, "ФСБЦ-09.2.02.02-0011", "Рейка алюминиевая S-формы", None, None, None, None, "м", -1050.0, 1, -1050.0, 70.0, 1.6, 112.0, None, -117600.00])
    ws.append([None, None, "Всего по позиции", None, None, None, None, None, None, None, None, None, None, None, None, -117600.00])

    # Pos 3: Replacement material via ТЦ
    ws.append([3, "ТЦ_01.6.04.02_52_0001", "Реечный потолок Кубообразная рейка", None, None, None, None, "м2", 100.0, 1, 100.0, None, None, 4500.0, None, 450000.00])
    ws.append([None, None, "Всего по позиции", None, None, None, None, None, None, None, None, None, None, None, None, 450000.00])

    # Section 1 totals
    ws.append([None, None, "Итоги по разделу 1 Отделочные работы :"])
    ws.append([None, None, "Всего по разделу 1 Отделочные работы", None, None, None, None, None, None, None, None, None, None, None, None, 564500.55])

    # Section 2: Electrical + Equipment + Auxiliary sub-item 4.1 + Waste disposal
    ws.append(["Раздел 2. Электромонтажные работы"])

    # Pos 4: Electrical work with sub-item 4.1 (must NOT become separate item)
    ws.append([4, "ГЭСНм08-03-572-03", "Блок управления шкафного исполнения", None, None, None, None, "шт", 1, 1, 1])
    ws.append([None, None, "Итого прямые затраты", None, None, None, None, None, None, None, None, None, None, None, None, 3340.28])
    ws.append(["4.1", "421/пр_2020_п.75_пп.а", "Вспомогательные ненормируемые материальные ресурсы", None, None, None, None, "%", 2, None, 2, None, None, None, None, 16.75])
    ws.append([None, None, "Всего по позиции", None, None, None, None, None, None, None, None, None, None, 4719.38, None, 4719.38])

    # Pos 5: Equipment with "\nО" marker and "(Инженерное оборудование)" line
    ws.append(["5\nО", "ТЦ_62.1.02.23_52_0002", "Щит электрический ЩЭ-1", None, None, None, None, "шт", 1, 1, 1, None, None, 36475.41, None, 36475.41])
    ws.append([None, None, "(Инженерное оборудование)"])
    ws.append([None, None, "Всего по позиции", None, None, None, None, None, None, None, None, None, None, None, None, 36475.41])

    # Pos 6: Transport / disposal (classified as work, not material)
    ws.append([6, "ТЦ_52_0003", "Утилизация мусора", None, None, None, None, "м3", 10.0, 1, 10.0, None, None, 800.0, None, 8000.00])
    ws.append([None, None, "Всего по позиции", None, None, None, None, None, None, None, None, None, None, None, None, 8000.00])

    # Section 2 totals
    ws.append([None, None, "Итоги по разделу 2 Электромонтажные работы :"])
    ws.append([None, None, "Всего по разделу 2 Электромонтажные работы", None, None, None, None, None, None, None, None, None, None, None, None, 49194.79])

    # Smeta summary
    ws.append([None, None, "Итоги по смете:"])
    ws.append([None, None, "Всего", None, None, None, None, None, None, None, None, None, None, None, None, 613695.34])
    ws.append([None, None, "НДС 22%", None, None, None, None, None, None, None, None, None, None, None, None, 135012.97])
    ws.append([None, None, "ВСЕГО по смете", None, None, None, None, None, None, None, None, None, None, None, None, 748708.31])

    return 613695.34


def test_parse_grand_smeta_rim(workdir: Path) -> None:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Локальная смета"
    expected_total = _build_grand_smeta_rim_sheet(ws)
    path = workdir / "grand_smeta_rim.xlsx"
    wb.save(path)

    result = parse_excel(path)

    assert len(result.items) == 6
    assert result.total_sum == pytest.approx(expected_total, abs=0.01)
    assert result.control_total == pytest.approx(expected_total, abs=0.01)
    assert result.warnings == []
    assert result.sheets_parsed == ["Локальная смета"]

    # Check item types and sections
    assert result.items[0].item_type == "work"
    assert result.items[0].section == "Раздел 1. Отделочные работы"
    assert result.items[0].total_price == pytest.approx(232100.55)

    # Negative deduction kept in SmetaItems for exact total reconciliation
    assert result.items[1].item_type == "material"
    assert result.items[1].quantity == pytest.approx(-1050.0)
    assert result.items[1].total_price == pytest.approx(-117600.00)

    assert result.items[2].item_type == "material"
    assert result.items[2].total_price == pytest.approx(450000.00)

    # Sub-item 4.1 was NOT added as separate item
    assert result.items[3].code == "ГЭСНм08-03-572-03"
    assert result.items[3].item_type == "work"
    assert result.items[3].section == "Раздел 2. Электромонтажные работы"

    # Equipment detected via "\nО" marker and "(Инженерное оборудование)"
    assert result.items[4].item_type == "equipment"
    assert result.items[4].total_price == pytest.approx(36475.41)

    # Waste disposal priced via ТЦ classified as work
    assert result.items[5].item_type == "work"

    # Material aggregation excludes negative deductions
    materials = aggregate_materials(result.items)
    mat_names = {m.name for m in materials}
    assert "Реечный потолок Кубообразная рейка" in mat_names
    assert "Щит электрический ЩЭ-1" in mat_names
    assert "Рейка алюминиевая S-формы" not in mat_names
    assert "Утилизация мусора" not in mat_names


def test_parse_grand_smeta_multi_sheet_and_section_fallback(workdir: Path) -> None:
    wb = openpyxl.Workbook()
    ws1 = wb.active
    ws1.title = "Основная"
    total1 = _build_grand_smeta_rim_sheet(ws1)

    ws2 = wb.create_sheet("Допработы")
    ws2.append([1, 2, 3, None, None, None, None, 4, 5, 6, 7, 8, 9, 10, 11, 12])
    ws2.append(["Раздел 1. Строительные работы"])
    ws2.append([1, "ГЭСН13-06-004-01", "Обеспыливание поверхности", None, None, None, None, "м2", 50.0, 1, 50.0])
    ws2.append([None, None, "Всего по позиции", None, None, None, None, None, None, None, None, None, None, 100.0, None, 5000.0])
    ws2.append([None, None, "Итоги по разделу 1 Строительные работы :"])
    ws2.append([None, None, "Всего по разделу 1 Строительные работы", None, None, None, None, None, None, None, None, None, None, None, None, 5000.0])
    # Summary WITHOUT standalone "Всего" row (like single-work-type sheets)
    ws2.append([None, None, "Итоги по смете:"])
    ws2.append([None, None, "НДС 22%", None, None, None, None, None, None, None, None, None, None, None, None, 1100.0])
    ws2.append([None, None, "ВСЕГО по смете", None, None, None, None, None, None, None, None, None, None, None, None, 6100.0])

    path = workdir / "multi_sheet.xlsx"
    wb.save(path)

    result = parse_excel(path)
    assert len(result.items) == 7
    assert [it.number for it in result.items] == [1, 2, 3, 4, 5, 6, 7]
    assert result.total_sum == pytest.approx(total1 + 5000.0, abs=0.01)
    assert result.control_total == pytest.approx(total1 + 5000.0, abs=0.01)
    assert result.warnings == []
    assert result.sheets_parsed == ["Основная", "Допработы"]


def test_parse_flat_tabular_smeta(workdir: Path) -> None:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["№", "Код", "Наименование", "Ед.изм.", "Кол-во", "Цена", "Сумма"])
    ws.append([1, "ГЭСН11-01-009-04", "Штукатурка стен", "м2", 120.0, 700.0, 84000.0])
    ws.append([2, "ФСБЦ-04.3.02.13-0223", "Смесь штукатурная М100", "т", 2.5, 4000.0, 10000.0])
    ws.append([None, None, "Итого по смете", None, None, None, 94000.0])

    path = workdir / "flat.xlsx"
    wb.save(path)

    result = parse_excel(path)
    assert len(result.items) == 2
    assert result.items[0].item_type == "work"
    assert result.items[1].item_type == "material"
    assert result.total_sum == pytest.approx(94000.0)
    assert result.control_total == pytest.approx(94000.0)
    assert result.warnings == []


def test_parse_empty_workbook_raises(workdir: Path) -> None:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Просто текст", "Без таблицы"])
    path = workdir / "empty.xlsx"
    wb.save(path)

    with pytest.raises(ValueError, match="Не удалось найти позиции сметы"):
        parse_excel(path)


def test_classify_item_type_rules() -> None:
    assert classify_item_type("ГЭСНр55-01-008-04", "Разборка перегородок") == "work"
    assert classify_item_type("ФЕР15-04-007-01", "Окраска стен") == "work"
    assert classify_item_type("ФСБЦ-14.1.06.02-0202", "Клей монтажный сухой") == "material"
    assert classify_item_type("ТЦ_62.1.02.23_52_001", "Щит электрический", "О") == "equipment"
    assert classify_item_type("ФСБЦ-62.1.01.09-1099", "Выключатель автоматический") == "equipment"
    assert classify_item_type("91.06.05-056", "Погрузчики одноковшовые") == "mechanism"
    assert classify_item_type("49-1", "Погрузка в автотранспортное средство") == "work"
    assert classify_item_type("02-15-1-01-0030", "Перевозка грузов") == "work"
