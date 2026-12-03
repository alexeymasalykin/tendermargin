"""Excel smeta parser supporting GRAND-Smeta (RIM 12-col, BIM) and flat tabular formats."""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

import openpyxl

logger = logging.getLogger(__name__)


@dataclass
class SmetaItem:
    number: int
    code: str
    name: str
    unit: str
    quantity: float
    unit_price: float
    total_price: float
    item_type: str = "unknown"  # work | material | equipment | mechanism | unknown
    section: str = ""


@dataclass
class ParseResult:
    items: list[SmetaItem] = field(default_factory=list)
    total_sum: float = 0.0
    control_total: Optional[float] = None
    sheets_parsed: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Numeric & string helpers
# ---------------------------------------------------------------------------

def _to_str(val: Any) -> str:
    if val is None:
        return ""
    return str(val).strip()


def _to_float(val: Any) -> Optional[float]:
    if val is None or isinstance(val, bool):
        return None
    if isinstance(val, (int, float)):
        return float(val)
    s = str(val).strip()
    if not s or s in ("-", "—", "–"):
        return None
    # Remove spaces / non-breaking spaces used as thousand separators
    s = s.replace("\xa0", "").replace(" ", "")
    # Russian decimal comma -> dot (only if no dot present or comma is last separator)
    if "," in s and "." not in s:
        s = s.replace(",", ".")
    elif "," in s and "." in s:
        if s.rfind(",") > s.rfind("."):
            s = s.replace(".", "").replace(",", ".")
        else:
            s = s.replace(",", "")
    try:
        return float(s)
    except ValueError:
        return None


# Match integer position number, optionally followed by newline/space + marker letter (О, М, П, etc.)
# Must NOT match fractional sub-items like "276.1" or text like "Н", "П,Н".
_POS_NUM_RE = re.compile(r"^(\d+)(?:\s+([А-ЯA-Z]))?$")


def _parse_position_number(val: Any) -> tuple[Optional[int], str]:
    """Parse position number cell.

    Returns (pos_number, marker) where marker is e.g. 'О' for equipment, or (None, '').
    Rejects fractional sub-items like '276.1' and non-numeric markers like 'Н', 'П,Н'.
    """
    if val is None or isinstance(val, bool):
        return None, ""
    if isinstance(val, int):
        return (val, "") if val > 0 else (None, "")
    if isinstance(val, float):
        if val > 0 and val.is_integer():
            return int(val), ""
        return None, ""
    s = str(val).strip()
    if not s:
        return None, ""
    # Normalize internal newlines/tabs to single space
    s_norm = re.sub(r"\s+", " ", s)
    m = _POS_NUM_RE.match(s_norm)
    if not m:
        return None, ""
    num = int(m.group(1))
    if num <= 0:
        return None, ""
    marker = (m.group(2) or "").upper()
    return num, marker


# ---------------------------------------------------------------------------
# Item type classification
# ---------------------------------------------------------------------------

_WORK_CODE_RE = re.compile(
    r"^(ГЭСН|ФЕР|ТЕР|ЕР|ТСН|ФСН|СБЦ|Пр/|49-\d|02-\d)",
    re.IGNORECASE,
)
_MATERIAL_CODE_RE = re.compile(
    r"^(ФСБЦ|ФССЦ|ТССЦ|ТЦ_|СЦ|Прайс|КА_)",
    re.IGNORECASE,
)
_EQUIPMENT_CODE_RE = re.compile(
    r"^(ФСБЦ-62\.|ТЦ_62\.|ФССЦ-62\.|Оборуд)",
    re.IGNORECASE,
)
_MECHANISM_CODE_RE = re.compile(
    r"^(ФСЭМ|ТСЭМ|91\.\d{2}\.)",
    re.IGNORECASE,
)

_WORK_KEYWORDS = (
    "разборка", "демонтаж", "устройство", "установка", "монтаж", "окраска",
    "штукатурк", "шпатлевк", "шпаклевк", "облицовк", "покрытие", "прокладка",
    "сборка", "сверление", "заделка", "расчистка", "оклейка", "армирование",
    "обеспыливание", "затягивание", "погрузка", "перевозка", "вывоз", "утилизация",
    "выравнивание", "ремонт", "пробивка", "сварка", "изоляция", "грунтование",
)
_EQUIPMENT_KEYWORDS = (
    "инженерное оборудование", "шкаф", "щит электрический", "выключатель автоматический",
    "устройство защитного отключения", "узо", "блок питания", "преобразователь",
    "дифференциальный автоматический", "кондиционер", "вентилятор", "насос", "котел",
)
_MECHANISM_KEYWORDS = (
    "кран ", "краны ", "погрузчик", "подъемник", "автомобили бортовые",
    "компрессор", "вибратор", "лебедк", "растворосмесител", "экскаватор",
)


def classify_item_type(code: str, name: str, marker: str = "") -> str:
    """Classify a smeta item into work | material | equipment | mechanism."""
    marker_up = marker.upper().strip()
    if marker_up in ("О", "O"):
        return "equipment"

    code_s = code.strip()
    name_low = name.lower()

    if code_s:
        if _EQUIPMENT_CODE_RE.match(code_s):
            return "equipment"
        if _MECHANISM_CODE_RE.match(code_s):
            return "mechanism"
        if _WORK_CODE_RE.match(code_s):
            return "work"
        if _MATERIAL_CODE_RE.match(code_s):
            # Transport / waste disposal priced via ТЦ is a service/work, not a purchasable material
            if any(kw in name_low for kw in ("утилизация", "вывоз мусора", "перевозка", "погрузка")):
                return "work"
            return "material"

    if any(kw in name_low for kw in _MECHANISM_KEYWORDS):
        return "mechanism"
    if any(kw in name_low for kw in _WORK_KEYWORDS):
        return "work"
    if any(kw in name_low for kw in _EQUIPMENT_KEYWORDS):
        return "equipment"
    return "material"


# ---------------------------------------------------------------------------
# Header / column layout detection
# ---------------------------------------------------------------------------

@dataclass
class _ColumnLayout:
    mode: str  # "grand_smeta" | "flat"
    header_row_idx: int
    col_num: int
    col_code: Optional[int]
    col_name: int
    col_unit: Optional[int]
    col_qty: Optional[int]
    col_unit_price: Optional[int]
    col_total: int


def _detect_grand_smeta_layout(rows: list[list[Any]]) -> Optional[_ColumnLayout]:
    """Detect GRAND-Smeta numbered graph row: [1, 2, 3, ..., 4, 5, ..., 12]."""
    max_scan = min(len(rows), 80)
    for row_idx in range(max_scan):
        row = rows[row_idx]
        # Look only in the left table area (first 30 cols) to ignore right-side print duplicates
        limit = min(len(row), 30)
        graph_cols: dict[int, int] = {}
        for col_idx in range(limit):
            val = row[col_idx]
            if isinstance(val, bool) or val is None:
                continue
            num: Optional[int] = None
            if isinstance(val, int):
                num = val
            elif isinstance(val, float) and val.is_integer():
                num = int(val)
            elif isinstance(val, str) and val.strip().isdigit():
                num = int(val.strip())
            if num is not None and 1 <= num <= 15 and num not in graph_cols:
                graph_cols[num] = col_idx

        # Valid GRAND-Smeta graph row must have sequential 1..7 at minimum in ascending column order
        if all(g in graph_cols for g in (1, 2, 3, 4, 5, 6, 7)):
            ordered = [graph_cols[g] for g in range(1, 8)]
            if ordered == sorted(ordered):
                max_g = max(graph_cols.keys())
                # Standard 12-graph RIM (Order 421/pr):
                # 1=№, 2=Code, 3=Name, 4=Unit, 5=Qty/unit, 6=Coef, 7=Qty total,
                # 8=Base price, 9=Index, 10=Current unit price, 11=Coef, 12=Total current
                if max_g >= 12 and 10 in graph_cols and 12 in graph_cols:
                    return _ColumnLayout(
                        mode="grand_smeta",
                        header_row_idx=row_idx,
                        col_num=graph_cols[1],
                        col_code=graph_cols[2],
                        col_name=graph_cols[3],
                        col_unit=graph_cols[4],
                        col_qty=graph_cols[7],
                        col_unit_price=graph_cols[10],
                        col_total=graph_cols[12],
                    )
                # 11-graph or 10-graph BIM/older GRAND-Smeta:
                # rightmost graph is total, qty is usually 5 or 7, unit_price is 8 or 9
                col_total = graph_cols[max_g]
                col_qty = graph_cols.get(7) if max_g >= 11 else graph_cols.get(5)
                col_unit_price = graph_cols.get(max_g - 2) or graph_cols.get(max_g - 1)
                return _ColumnLayout(
                    mode="grand_smeta",
                    header_row_idx=row_idx,
                    col_num=graph_cols[1],
                    col_code=graph_cols[2],
                    col_name=graph_cols[3],
                    col_unit=graph_cols[4],
                    col_qty=col_qty,
                    col_unit_price=col_unit_price,
                    col_total=col_total,
                )
    return None


def _detect_flat_layout(rows: list[list[Any]]) -> Optional[_ColumnLayout]:
    """Detect flat tabular smeta header row (№, Код, Наименование, Ед.изм., Кол-во, Цена, Сумма)."""
    max_scan = min(len(rows), 40)
    for row_idx in range(max_scan):
        row = rows[row_idx]
        limit = min(len(row), 25)
        col_num: Optional[int] = None
        col_code: Optional[int] = None
        col_name: Optional[int] = None
        col_unit: Optional[int] = None
        col_qty: Optional[int] = None
        col_unit_price: Optional[int] = None
        col_total: Optional[int] = None

        for col_idx in range(limit):
            text = _to_str(row[col_idx]).lower()
            if not text:
                continue
            if col_num is None and (text in ("№", "n", "№ п/п", "п/п", "номер") or text.startswith("№")):
                col_num = col_idx
            elif col_code is None and any(k in text for k in ("обоснован", "шифр", "код", "расценк")):
                col_code = col_idx
            elif col_name is None and any(k in text for k in ("наименован", "назван", "вид работ", "ресурс")):
                col_name = col_idx
            elif col_unit_price is None and any(k in text for k in ("цена", "стоимость ед", "на ед")):
                col_unit_price = col_idx
            elif col_unit is None and any(k in text for k in ("ед.изм", "ед. изм", "единиц", "ед.")):
                col_unit = col_idx
            elif col_qty is None and any(k in text for k in ("кол-во", "количеств", "объем", "объём")):
                col_qty = col_idx
            elif col_total is None and any(k in text for k in ("сумма", "всего", "итого", "стоимость")):
                col_total = col_idx

        if col_name is not None and (col_total is not None or col_unit_price is not None):
            return _ColumnLayout(
                mode="flat",
                header_row_idx=row_idx,
                col_num=col_num if col_num is not None else 0,
                col_code=col_code,
                col_name=col_name,
                col_unit=col_unit,
                col_qty=col_qty,
                col_unit_price=col_unit_price,
                col_total=col_total if col_total is not None else col_unit_price,  # type: ignore[arg-type]
            )
    return None


# ---------------------------------------------------------------------------
# Sheet parsers
# ---------------------------------------------------------------------------

def _cell(row: list[Any], idx: Optional[int]) -> Any:
    if idx is None or idx >= len(row):
        return None
    return row[idx]


_SECTION_RE = re.compile(r"^Раздел\s+\d+", re.IGNORECASE)
_SUMMARY_START_RE = re.compile(r"^Итоги\s+по\s+смете", re.IGNORECASE)
_SECTION_TOTAL_RE = re.compile(r"^(Итоги\s+по\s+разделу|Всего\s+по\s+разделу)", re.IGNORECASE)
_SKIP_FLAT_ROW_RE = re.compile(
    r"^(итого|всего|в том числе|накладные расходы|сметная прибыль|ндс|непредвиденные|фо[т]|прямые затраты)",
    re.IGNORECASE,
)


def _parse_grand_smeta_sheet(
    rows: list[list[Any]],
    layout: _ColumnLayout,
    start_number: int = 1,
) -> tuple[list[SmetaItem], Optional[float]]:
    """Parse a GRAND-Smeta sheet (multi-row RIM or single-row BIM)."""
    items: list[SmetaItem] = []
    current_section = ""
    current_item: Optional[SmetaItem] = None
    in_section_totals = False
    in_summary = False
    control_total: Optional[float] = None
    fallback_control_total: Optional[float] = None
    section_totals: list[float] = []
    seq_num = start_number

    def _flush_current() -> None:
        nonlocal current_item, seq_num
        if current_item is not None:
            # Compute unit_price if missing
            if current_item.unit_price == 0.0 and current_item.quantity != 0.0 and current_item.total_price != 0.0:
                current_item.unit_price = round(current_item.total_price / current_item.quantity, 2)
            current_item.number = seq_num
            seq_num += 1
            items.append(current_item)
            current_item = None

    for row in rows[layout.header_row_idx + 1 :]:
        raw_num = _cell(row, layout.col_num)
        raw_code = _to_str(_cell(row, layout.col_code))
        raw_name = _to_str(_cell(row, layout.col_name))
        raw_unit = _to_str(_cell(row, layout.col_unit))
        raw_qty = _to_float(_cell(row, layout.col_qty))
        raw_unit_price = _to_float(_cell(row, layout.col_unit_price))
        raw_total = _to_float(_cell(row, layout.col_total))
        col0_text = _to_str(row[0] if row else None)

        # Check end-of-smeta summary block
        if _SUMMARY_START_RE.match(raw_name) or _SUMMARY_START_RE.match(col0_text):
            _flush_current()
            in_summary = True
            in_section_totals = False
            continue

        if in_summary:
            label = raw_name.strip().lower()
            if label == "всего" and raw_total is not None:
                control_total = raw_total
            elif label == "всего по смете" and raw_total is not None:
                fallback_control_total = raw_total
            continue

        # Check section header (e.g., "Раздел 1. Помещение 1. Вестибюль") in col0 or name col
        section_text = col0_text if _SECTION_RE.match(col0_text) else (raw_name if _SECTION_RE.match(raw_name) else "")
        if section_text and not raw_code and raw_total is None:
            _flush_current()
            current_section = section_text[:255]
            in_section_totals = False
            continue

        # Check section totals block
        if _SECTION_TOTAL_RE.match(raw_name) or _SECTION_TOTAL_RE.match(col0_text):
            _flush_current()
            if raw_name.lower().startswith("всего по разделу") and raw_total is not None:
                section_totals.append(raw_total)
            in_section_totals = True
            continue

        if in_section_totals:
            if raw_name.lower().startswith("всего по разделу") and raw_total is not None:
                section_totals.append(raw_total)
                continue
            # Stay in section totals until next section or next numbered position
            pos_num, _ = _parse_position_number(raw_num)
            if pos_num is None:
                continue
            in_section_totals = False

        # Inside an active position: check for "Всего по позиции" or equipment sub-label
        if current_item is not None:
            name_low = raw_name.lower()
            if name_low == "всего по позиции":
                if raw_total is not None:
                    current_item.total_price = raw_total
                if raw_unit_price is not None:
                    current_item.unit_price = raw_unit_price
                _flush_current()
                continue
            if "инженерное оборудование" in name_low or name_low == "(оборудование)":
                current_item.item_type = "equipment"
                continue

        # Check if this row starts a new numbered position
        pos_num, marker = _parse_position_number(raw_num)
        if pos_num is not None and raw_name:
            _flush_current()
            # Fallback qty to col 5 if col 7 is empty
            qty = raw_qty
            if qty is None and layout.col_qty is not None and layout.col_qty >= 2:
                qty = _to_float(_cell(row, layout.col_qty - 2))
            qty = qty if qty is not None else 0.0

            item_type = classify_item_type(raw_code, raw_name, marker)
            total_price = raw_total if raw_total is not None else 0.0
            unit_price = raw_unit_price if raw_unit_price is not None else 0.0
            if total_price == 0.0 and unit_price != 0.0 and qty != 0.0:
                total_price = round(unit_price * qty, 2)

            current_item = SmetaItem(
                number=pos_num,
                code=raw_code[:100],
                name=raw_name,
                unit=raw_unit[:50],
                quantity=qty,
                unit_price=unit_price,
                total_price=total_price,
                item_type=item_type,
                section=current_section,
            )
            continue

        # Subsection title (non-empty col0, no code, no numbers) when no active item
        if (
            current_item is None
            and col0_text
            and not raw_code
            and not raw_name
            and raw_total is None
            and not current_section
        ):
            current_section = col0_text[:255]

    _flush_current()
    if control_total is None and section_totals:
        control_total = round(sum(section_totals), 2)
    return items, (control_total if control_total is not None else fallback_control_total)


def _parse_flat_sheet(
    rows: list[list[Any]],
    layout: _ColumnLayout,
    start_number: int = 1,
) -> tuple[list[SmetaItem], Optional[float]]:
    """Parse a flat tabular Excel smeta (1 row = 1 item)."""
    items: list[SmetaItem] = []
    current_section = ""
    control_total: Optional[float] = None
    seq_num = start_number

    for row in rows[layout.header_row_idx + 1 :]:
        raw_num = _cell(row, layout.col_num)
        raw_code = _to_str(_cell(row, layout.col_code))
        raw_name = _to_str(_cell(row, layout.col_name))
        raw_unit = _to_str(_cell(row, layout.col_unit))
        raw_qty = _to_float(_cell(row, layout.col_qty))
        raw_unit_price = _to_float(_cell(row, layout.col_unit_price))
        raw_total = _to_float(_cell(row, layout.col_total))

        if not raw_name:
            continue

        name_low = raw_name.lower()
        if _SKIP_FLAT_ROW_RE.match(name_low):
            if (name_low.startswith("итого") or name_low.startswith("всего")) and raw_total is not None:
                control_total = raw_total
            continue

        if _SECTION_RE.match(raw_name) and raw_qty is None and raw_total is None:
            current_section = raw_name[:255]
            continue

        pos_num, marker = _parse_position_number(raw_num)
        # In flat tables, accept rows with a valid number OR with qty & price/total
        if pos_num is None and raw_qty is None and raw_total is None:
            if not raw_code:
                current_section = raw_name[:255]
            continue

        qty = raw_qty if raw_qty is not None else 0.0
        unit_price = raw_unit_price if raw_unit_price is not None else 0.0
        total_price = raw_total if raw_total is not None else 0.0
        if total_price == 0.0 and unit_price != 0.0 and qty != 0.0:
            total_price = round(unit_price * qty, 2)
        elif unit_price == 0.0 and total_price != 0.0 and qty != 0.0:
            unit_price = round(total_price / qty, 2)

        items.append(
            SmetaItem(
                number=seq_num,
                code=raw_code[:100],
                name=raw_name,
                unit=raw_unit[:50],
                quantity=qty,
                unit_price=unit_price,
                total_price=total_price,
                item_type=classify_item_type(raw_code, raw_name, marker),
                section=current_section,
            )
        )
        seq_num += 1

    return items, control_total


# ---------------------------------------------------------------------------
# Workbook loading
# ---------------------------------------------------------------------------

def _load_sheets(path: Path) -> list[tuple[str, list[list[Any]]]]:
    ext = path.suffix.lower()
    if ext == ".xls":
        try:
            import xlrd  # type: ignore[import-untyped]
        except ImportError as exc:
            raise ValueError(
                "Формат .xls требует библиотеку xlrd. Сохраните файл в формате .xlsx и загрузите снова."
            ) from exc
        book = xlrd.open_workbook(str(path))
        sheets: list[tuple[str, list[list[Any]]]] = []
        for sheet in book.sheets():
            rows = [sheet.row_values(r) for r in range(sheet.nrows)]
            sheets.append((sheet.name, rows))
        return sheets

    wb = openpyxl.load_workbook(str(path), data_only=True, read_only=True)
    try:
        sheets = []
        for name in wb.sheetnames:
            ws = wb[name]
            rows = [list(r) for r in ws.iter_rows(values_only=True)]
            sheets.append((name, rows))
        return sheets
    finally:
        wb.close()


def parse_excel(file_path: str | Path) -> ParseResult:
    """Parse an Excel smeta (.xlsx / .xls) into structured SmetaItem list."""
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"Smeta file not found: {path}")

    sheets = _load_sheets(path)
    all_items: list[SmetaItem] = []
    sheets_parsed: list[str] = []
    warnings: list[str] = []
    control_totals: list[float] = []

    for sheet_name, rows in sheets:
        if not rows:
            continue
        layout = _detect_grand_smeta_layout(rows)
        if layout is None:
            layout = _detect_flat_layout(rows)
        if layout is None:
            continue

        if layout.mode == "grand_smeta":
            sheet_items, sheet_ctrl = _parse_grand_smeta_sheet(
                rows, layout, start_number=len(all_items) + 1
            )
        else:
            sheet_items, sheet_ctrl = _parse_flat_sheet(
                rows, layout, start_number=len(all_items) + 1
            )

        if sheet_items:
            all_items.extend(sheet_items)
            sheets_parsed.append(sheet_name)
            if sheet_ctrl is not None:
                control_totals.append(sheet_ctrl)

    if not all_items:
        raise ValueError(
            "Не удалось найти позиции сметы в Excel-файле. "
            "Проверьте, что файл содержит таблицу с колонками Наименование, Кол-во и Сумма."
        )

    total_sum = round(sum(it.total_price for it in all_items), 2)
    control_total = round(sum(control_totals), 2) if control_totals else None

    if control_total is not None and control_total > 0:
        diff = abs(total_sum - control_total)
        if diff > max(1.0, control_total * 0.01):
            warnings.append(
                f"Сумма извлечённых позиций ({total_sum:,.2f} ₽) отличается от контрольного итога ({control_total:,.2f} ₽) на {diff:,.2f} ₽"
            )

    return ParseResult(
        items=all_items,
        total_sum=total_sum,
        control_total=control_total,
        sheets_parsed=sheets_parsed,
        warnings=warnings,
    )
