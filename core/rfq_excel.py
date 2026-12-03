"""Round-trip RFQ Excel templates for supplier materials and contractor works.

Generated workbooks contain:
- A clean, human-friendly sheet without customer ceiling prices (so suppliers/contractors
  cannot anchor their quotes to the tender NMCC).
- A hidden ID column and a hidden `_tm_meta` sheet so uploaded filled templates can be
  imported back with 100% accuracy and zero LLM calls.
"""

from __future__ import annotations

import io
import math
import uuid
from dataclasses import dataclass
from typing import Iterable, Optional

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

META_SHEET_NAME = "_tm_meta"
TEMPLATE_VERSION = "1"
KIND_MATERIALS = "materials_rfq"
KIND_WORKS = "works_rfq"

_HEADER_FILL = PatternFill("solid", fgColor="1E293B")
_HEADER_FONT = Font(bold=True, color="FFFFFF")
_TITLE_FONT = Font(bold=True, size=12, color="0F172A")
_HINT_FONT = Font(italic=True, size=9, color="475569")
_INPUT_FILL = PatternFill("solid", fgColor="FEF9C3")
_TOTAL_FILL = PatternFill("solid", fgColor="F1F5F9")
_THIN_SIDE = Side(style="thin", color="CBD5E1")
_CELL_BORDER = Border(left=_THIN_SIDE, right=_THIN_SIDE, top=_THIN_SIDE, bottom=_THIN_SIDE)


@dataclass
class RfqMaterialRow:
    material_id: str
    name: str
    unit: str
    quantity: float


@dataclass
class RfqWorkRow:
    smeta_item_id: str
    section: str
    code: str
    name: str
    unit: str
    quantity: float


@dataclass
class RfqParsedItem:
    entity_id: uuid.UUID
    name: str
    price: Optional[float]
    note: str


@dataclass
class RfqParseResult:
    kind: str  # KIND_MATERIALS | KIND_WORKS
    project_id: Optional[uuid.UUID]
    items: list[RfqParsedItem]


def _parse_numeric_price(raw: object) -> Optional[float]:
    if raw is None or isinstance(raw, bool):
        return None
    if isinstance(raw, (int, float)):
        val = float(raw)
        if not math.isfinite(val) or val < 0 or val > 1e12:
            return None
        return round(val, 2)
    text = (
        str(raw)
        .strip()
        .replace(",", ".")
        .replace(" ", "")
        .replace("\xa0", "")
        .replace("₽", "")
        .replace("руб.", "")
        .replace("руб", "")
    )
    if not text:
        return None
    try:
        val = float(text)
    except ValueError:
        return None
    if not math.isfinite(val) or val < 0 or val > 1e12:
        return None
    return round(val, 2)


def _write_meta_sheet(
    wb: Workbook,
    *,
    kind: str,
    project_id: str,
    header_row: int,
    id_col: int,
    price_col: int,
    note_col: int,
    name_col: int,
) -> None:
    ws_meta = wb.create_sheet(title=META_SHEET_NAME)
    ws_meta.sheet_state = "hidden"
    meta_rows = [
        ("template_version", TEMPLATE_VERSION),
        ("kind", kind),
        ("project_id", str(project_id)),
        ("header_row", str(header_row)),
        ("id_col", str(id_col)),
        ("price_col", str(price_col)),
        ("note_col", str(note_col)),
        ("name_col", str(name_col)),
    ]
    for k, v in meta_rows:
        ws_meta.append([k, v])


def build_materials_rfq_excel(
    project_name: str,
    project_id: str,
    materials: Iterable[RfqMaterialRow],
) -> bytes:
    """Build a supplier RFQ Excel workbook for project materials (without customer ceiling prices)."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Запрос КП"

    ws.append([f"Запрос коммерческого предложения — {project_name}"])
    ws["A1"].font = _TITLE_FONT
    ws.append([
        "Заполните жёлтую колонку «Цена за ед. без НДС, ₽». "
        "При необходимости укажите аналог или комментарий. Не удаляйте строки."
    ])
    ws["A2"].font = _HINT_FONT

    headers = [
        "№",
        "Наименование материала / оборудования",
        "Ед. изм.",
        "Кол-во",
        "Цена за ед. без НДС, ₽",
        "Сумма, ₽",
        "Примечание / Аналог",
        "tm_id",
    ]
    header_row = 3
    ws.append(headers)
    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=header_row, column=col_idx)
        cell.font = _HEADER_FONT
        cell.fill = _HEADER_FILL
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

    rows_list = list(materials)
    first_data_row = header_row + 1
    for idx, mat in enumerate(rows_list, start=1):
        r = first_data_row + idx - 1
        ws.append([
            idx,
            mat.name,
            mat.unit,
            round(float(mat.quantity), 4),
            None,
            f'=IF(ISNUMBER(E{r}), D{r}*E{r}, "")',
            "",
            str(mat.material_id),
        ])
        for c in range(1, 8):
            cell = ws.cell(row=r, column=c)
            cell.border = _CELL_BORDER
        ws.cell(row=r, column=5).fill = _INPUT_FILL
        ws.cell(row=r, column=5).number_format = "#,##0.00"
        ws.cell(row=r, column=6).number_format = "#,##0.00"

    if rows_list:
        last_data_row = first_data_row + len(rows_list) - 1
        total_row = last_data_row + 1
        ws.cell(row=total_row, column=2, value="ИТОГО (без НДС)").font = Font(bold=True)
        total_cell = ws.cell(
            row=total_row,
            column=6,
            value=f"=SUM(F{first_data_row}:F{last_data_row})",
        )
        total_cell.font = Font(bold=True)
        total_cell.number_format = "#,##0.00"
        for c in range(1, 8):
            ws.cell(row=total_row, column=c).fill = _TOTAL_FILL
            ws.cell(row=total_row, column=c).border = _CELL_BORDER

    widths = [6, 52, 11, 12, 22, 18, 30, 38]
    for col_idx, width in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(col_idx)].width = width
    ws.column_dimensions["H"].hidden = True
    ws.freeze_panes = f"A{first_data_row}"

    _write_meta_sheet(
        wb,
        kind=KIND_MATERIALS,
        project_id=project_id,
        header_row=header_row,
        id_col=8,
        price_col=5,
        note_col=7,
        name_col=2,
    )

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def build_works_rfq_excel(
    project_name: str,
    project_id: str,
    works: Iterable[RfqWorkRow],
) -> bytes:
    """Build a contractor work-rates RFQ Excel workbook (without customer ceiling prices)."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Ведомость работ"

    ws.append([f"Ведомость объёмов работ — {project_name}"])
    ws["A1"].font = _TITLE_FONT
    ws.append([
        "Заполните жёлтую колонку «Расценка за ед., ₽» (без НДС). "
        "Учитывайте единицу измерения (например, 100 м² или м²). Не удаляйте строки."
    ])
    ws["A2"].font = _HINT_FONT

    headers = [
        "№",
        "Раздел",
        "Шифр",
        "Наименование работы",
        "Ед. изм.",
        "Кол-во",
        "Расценка за ед., ₽",
        "Сумма, ₽",
        "Комментарий",
        "tm_id",
    ]
    header_row = 3
    ws.append(headers)
    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=header_row, column=col_idx)
        cell.font = _HEADER_FONT
        cell.fill = _HEADER_FILL
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

    rows_list = list(works)
    first_data_row = header_row + 1
    for idx, work in enumerate(rows_list, start=1):
        r = first_data_row + idx - 1
        ws.append([
            idx,
            work.section,
            work.code,
            work.name,
            work.unit,
            round(float(work.quantity), 4),
            None,
            f'=IF(ISNUMBER(G{r}), F{r}*G{r}, "")',
            "",
            str(work.smeta_item_id),
        ])
        for c in range(1, 10):
            cell = ws.cell(row=r, column=c)
            cell.border = _CELL_BORDER
        ws.cell(row=r, column=7).fill = _INPUT_FILL
        ws.cell(row=r, column=7).number_format = "#,##0.00"
        ws.cell(row=r, column=8).number_format = "#,##0.00"

    if rows_list:
        last_data_row = first_data_row + len(rows_list) - 1
        total_row = last_data_row + 1
        ws.cell(row=total_row, column=4, value="ИТОГО (работы, без НДС)").font = Font(bold=True)
        total_cell = ws.cell(
            row=total_row,
            column=8,
            value=f"=SUM(H{first_data_row}:H{last_data_row})",
        )
        total_cell.font = Font(bold=True)
        total_cell.number_format = "#,##0.00"
        for c in range(1, 10):
            ws.cell(row=total_row, column=c).fill = _TOTAL_FILL
            ws.cell(row=total_row, column=c).border = _CELL_BORDER

    widths = [6, 26, 18, 48, 11, 12, 20, 18, 26, 38]
    for col_idx, width in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(col_idx)].width = width
    ws.column_dimensions["J"].hidden = True
    ws.freeze_panes = f"A{first_data_row}"

    _write_meta_sheet(
        wb,
        kind=KIND_WORKS,
        project_id=project_id,
        header_row=header_row,
        id_col=10,
        price_col=7,
        note_col=9,
        name_col=4,
    )

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def parse_rfq_excel(source: str | bytes) -> Optional[RfqParseResult]:
    """Detect and parse a TenderMargin RFQ template workbook.

    Returns None if the file is not a TenderMargin RFQ template (e.g. an external
    supplier/contractor pricelist that should go through AI mapping).
    """
    if isinstance(source, str) and not source.lower().endswith(".xlsx"):
        return None

    try:
        wb = load_workbook(
            io.BytesIO(source) if isinstance(source, bytes) else source,
            data_only=True,
        )
    except Exception:
        return None

    try:
        if META_SHEET_NAME not in wb.sheetnames:
            return None

        ws_meta = wb[META_SHEET_NAME]
        meta: dict[str, str] = {}
        for row in ws_meta.iter_rows(values_only=True):
            if row and len(row) >= 2 and row[0] is not None:
                meta[str(row[0]).strip()] = str(row[1]).strip() if row[1] is not None else ""

        kind = meta.get("kind", "")
        if kind not in (KIND_MATERIALS, KIND_WORKS):
            return None

        project_id: Optional[uuid.UUID] = None
        if meta.get("project_id"):
            try:
                project_id = uuid.UUID(meta["project_id"])
            except ValueError:
                project_id = None

        try:
            header_row = int(meta.get("header_row", "3"))
            id_col = int(meta.get("id_col", "8")) - 1
            price_col = int(meta.get("price_col", "5")) - 1
            note_col = int(meta.get("note_col", "7")) - 1
            name_col = int(meta.get("name_col", "2")) - 1
        except ValueError:
            return None

        if header_row < 1 or id_col < 0:
            return None

        data_sheets = [s for s in wb.sheetnames if s != META_SHEET_NAME]
        if not data_sheets:
            return None
        ws = wb[data_sheets[0]]

        items: list[RfqParsedItem] = []
        for row in ws.iter_rows(min_row=header_row + 1, values_only=True):
            row_list = list(row)
            if id_col < 0 or id_col >= len(row_list) or row_list[id_col] is None:
                continue
            raw_id = str(row_list[id_col]).strip()
            if not raw_id:
                continue
            try:
                entity_id = uuid.UUID(raw_id)
            except ValueError:
                continue

            price = (
                _parse_numeric_price(row_list[price_col])
                if 0 <= price_col < len(row_list)
                else None
            )
            note = (
                str(row_list[note_col]).strip()
                if 0 <= note_col < len(row_list) and row_list[note_col] is not None
                else ""
            )
            name = (
                str(row_list[name_col]).strip()
                if 0 <= name_col < len(row_list) and row_list[name_col] is not None
                else ""
            )
            items.append(RfqParsedItem(entity_id=entity_id, name=name, price=price, note=note))

        return RfqParseResult(kind=kind, project_id=project_id, items=items)
    finally:
        wb.close()
