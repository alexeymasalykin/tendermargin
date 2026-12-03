"""Two-stage LLM-based mapping of supplier pricelists to smeta materials via OpenAI-compatible API (BotHub)."""

from __future__ import annotations

import json
import logging
import os
import re
from dataclasses import dataclass
from typing import Callable, Optional

import openpyxl
import pdfplumber
from dotenv import load_dotenv
from openai import OpenAI

from core.materials import MaterialRow

load_dotenv()

logger = logging.getLogger(__name__)

DEFAULT_LLM_BASE_URL = "https://openai.bothub.chat/v1"
DEFAULT_LLM_MODEL = "gpt-4o-mini"
DEFAULT_LLM_TIMEOUT = 60

_WORD_RE = re.compile(r"[a-zа-яё0-9]+", re.IGNORECASE)
_SPEC_RE = re.compile(
    r"(?:"
    r"\d+(?:[.,]\d+)?\s*[xх×*]\s*\d+(?:[.,]\d+)?(?:\s*[xх×*]\s*\d+(?:[.,]\d+)?)?"
    r"|\b[a-zа-яё]{1,3}\d+(?:[.,]\d+)?"
    r"|\d+(?:[.,]\d+)?\s*(?:мм|см|м2|м3|кв\.?м|куб\.?м|кг|г|т|л|вт|квт|а|в|кв|м|шт)\b"
    r"|\b\d+(?:[.,]\d+)?\b"
    r")",
    re.IGNORECASE,
)
_UNIT_MULT_RE = re.compile(r"^\s*(\d+(?:[.,]\d+)?)\s+(.+)$")

_UNIT_CANONICAL: dict[str, str] = {
    "шт": "шт",
    "штука": "шт",
    "штук": "шт",
    "м": "м",
    "мп": "м",
    "пм": "м",
    "погм": "м",
    "мпог": "м",
    "м2": "м2",
    "квм": "м2",
    "мкв": "м2",
    "м3": "м3",
    "кубм": "м3",
    "мкуб": "м3",
    "кг": "кг",
    "т": "т",
    "тн": "т",
    "тонна": "т",
    "л": "л",
    "литр": "л",
    "компл": "компл",
    "кт": "компл",
    "комплект": "компл",
    "уп": "упак",
    "упак": "упак",
    "упаковка": "упак",
    "рул": "рул",
    "рулон": "рул",
    "лист": "лист",
    "лст": "лист",
    "пач": "пач",
    "пачка": "пач",
    "меш": "меш",
    "мешок": "меш",
    "бухт": "бухт",
    "бухта": "бухт",
    "машч": "машч",
    "челч": "челч",
}

_HEADER_NAME_KW = ("наимен", "товар", "номенклат", "материал", "позиц", "описан")
_HEADER_PRICE_KW = ("цена", "стоим", "прайс", "руб")
_HEADER_UNIT_KW = ("ед", "изм", "единиц")


def _get_llm_model() -> str:
    return os.getenv("LLM_MODEL") or DEFAULT_LLM_MODEL


def _get_client() -> OpenAI:
    api_key = os.getenv("LLM_API_KEY") or os.getenv("OPENROUTER_API_KEY")
    if not api_key:
        raise ValueError("LLM_API_KEY not set in .env")
    base_url = os.getenv("LLM_BASE_URL") or DEFAULT_LLM_BASE_URL
    timeout = float(os.getenv("LLM_TIMEOUT_SECONDS") or DEFAULT_LLM_TIMEOUT)
    return OpenAI(
        base_url=base_url,
        api_key=api_key,
        timeout=timeout,
    )


def _chat(client: OpenAI, prompt: str, max_tokens: int = 2500) -> str:
    """Send a single prompt and return the text response."""
    response = client.chat.completions.create(
        model=_get_llm_model(),
        max_tokens=max_tokens,
        messages=[{"role": "user", "content": prompt}],
    )
    content = response.choices[0].message.content or ""
    return content.strip()


def _parse_json(text: str) -> dict | list:
    """Parse JSON from LLM response, stripping markdown fences if present."""
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.split("\n", 1)[1].rsplit("```", 1)[0].strip()
    return json.loads(cleaned)


@dataclass
class PricelistStructure:
    header_row: int
    name_col: int
    price_col: int
    unit_col: Optional[int]
    vat_included: bool
    vat_rate: float


@dataclass
class WorkItem:
    index: int
    name: str
    unit: str
    quantity: float
    ceiling_price: float = 0.0
    code: str = ""


@dataclass
class MappingMatch:
    material_index: int
    pricelist_index: Optional[int]
    confidence: float
    reason: str
    supplier_name: str = ""
    supplier_price: float = 0.0
    supplier_unit: str = ""
    unit_mismatch: bool = False


def _is_pdf(source) -> bool:
    """Check if the source file is a PDF by extension."""
    path = str(source)
    return path.lower().endswith(".pdf")


def _read_pdf_rows(source, max_rows: int = 0) -> list[list[str]]:
    """Extract table rows from a PDF file using pdfplumber."""
    all_rows: list[list[str]] = []
    with pdfplumber.open(source) as pdf:
        for page in pdf.pages:
            tables = page.extract_tables()
            for table in tables:
                if table:
                    for row in table:
                        all_rows.append([str(v).strip() if v else "" for v in row])
                        if max_rows and len(all_rows) >= max_rows:
                            return all_rows
            if not tables:
                text = page.extract_text() or ""
                for line in text.split("\n"):
                    parts = line.split()
                    if parts:
                        all_rows.append(parts)
                        if max_rows and len(all_rows) >= max_rows:
                            return all_rows
    return all_rows


def read_pricelist_preview(source, max_rows: int = 20) -> list[list[str]]:
    """Read first N rows from supplier pricelist (Excel or PDF)."""
    if _is_pdf(source):
        return _read_pdf_rows(source, max_rows=max_rows)

    wb = openpyxl.load_workbook(source, data_only=True)
    ws = wb.active
    rows: list[list[str]] = []
    max_r = min(max_rows, ws.max_row or 0)
    if max_r > 0:
        for row in ws.iter_rows(min_row=1, max_row=max_r, values_only=True):
            rows.append([str(v).strip() if v is not None else "" for v in row])
    wb.close()
    return rows


def _parse_price(val: str) -> float:
    """Parse a price string handling Russian formatting."""
    try:
        cleaned = (
            val.replace(",", ".")
            .replace(" ", "")
            .replace("\xa0", "")
            .replace("₽", "")
            .replace("руб.", "")
            .replace("руб", "")
            .strip()
        )
        return float(cleaned)
    except (ValueError, TypeError):
        return 0.0


def _strip_vat(price: float, vat_included: bool, vat_rate: float) -> float:
    """Convert VAT-inclusive supplier price to ex-VAT price to match smeta item prices."""
    if vat_included and vat_rate > 0:
        return round(price / (1.0 + vat_rate / 100.0), 2)
    return round(price, 2)


def read_pricelist_data(source, structure: PricelistStructure) -> list[dict]:
    """Read all items from supplier pricelist using detected structure (Excel or PDF).

    header_row is 0-based. Data starts at the row immediately after header_row.
    If structure.vat_included is True and vat_rate > 0, prices are normalized to ex-VAT.
    """
    if _is_pdf(source):
        all_rows = _read_pdf_rows(source)
        rows_iter = all_rows[structure.header_row + 1 :]
    else:
        wb = openpyxl.load_workbook(source, data_only=True)
        ws = wb.active
        # openpyxl is 1-based; header_row is 0-based, so header is at header_row + 1
        # and data rows start at header_row + 2.
        rows_iter = list(ws.iter_rows(min_row=structure.header_row + 2, values_only=True))
        wb.close()

    items: list[dict] = []
    for row in rows_iter:
        row_list = list(row)
        name = (
            str(row_list[structure.name_col]).strip()
            if 0 <= structure.name_col < len(row_list) and row_list[structure.name_col] is not None
            else ""
        )
        if not name:
            continue

        raw_price = 0.0
        if 0 <= structure.price_col < len(row_list) and row_list[structure.price_col] is not None:
            raw_price = _parse_price(str(row_list[structure.price_col]))

        unit = ""
        if (
            structure.unit_col is not None
            and 0 <= structure.unit_col < len(row_list)
            and row_list[structure.unit_col] is not None
        ):
            unit = str(row_list[structure.unit_col]).strip()

        if raw_price > 0:
            price = _strip_vat(raw_price, structure.vat_included, structure.vat_rate)
            items.append({
                "index": len(items),
                "name": name,
                "price": price,
                "raw_price": round(raw_price, 2),
                "unit": unit,
            })

    return items


def detect_structure_heuristic(rows: list[list[str]]) -> PricelistStructure:
    """Fallback heuristic detector when LLM is unavailable or fails."""
    header_row = 0
    name_col = 0
    price_col = 1
    unit_col: Optional[int] = None
    vat_included = True
    vat_rate = 20.0

    best_score = -1
    for r_idx, row in enumerate(rows[:15]):
        score = 0
        cand_name: Optional[int] = None
        cand_price: Optional[int] = None
        cand_unit: Optional[int] = None

        for c_idx, cell in enumerate(row):
            low = cell.lower().strip()
            if not low:
                continue
            if cand_name is None and any(kw in low for kw in _HEADER_NAME_KW):
                cand_name = c_idx
                score += 2
            if cand_price is None and any(kw in low for kw in _HEADER_PRICE_KW):
                cand_price = c_idx
                score += 2
            if cand_unit is None and any(kw in low for kw in _HEADER_UNIT_KW):
                cand_unit = c_idx
                score += 1
            if "без ндс" in low:
                vat_included = False
            elif "с ндс" in low or "ндс" in low:
                vat_included = True
                m = re.search(r"(\d{1,2})\s*%", low)
                if m:
                    vat_rate = float(m.group(1))

        if score > best_score and (cand_name is not None or cand_price is not None):
            best_score = score
            header_row = r_idx
            if cand_name is not None:
                name_col = cand_name
            if cand_price is not None:
                price_col = cand_price
            unit_col = cand_unit

    return PricelistStructure(
        header_row=header_row,
        name_col=name_col,
        price_col=price_col,
        unit_col=unit_col,
        vat_included=vat_included,
        vat_rate=vat_rate,
    )


def detect_structure(source) -> PricelistStructure:
    """Use LLM to detect pricelist structure, with heuristic fallback."""
    rows = read_pricelist_preview(source)
    if not rows:
        return PricelistStructure(
            header_row=0, name_col=0, price_col=1, unit_col=None,
            vat_included=True, vat_rate=20.0,
        )

    rows_json = json.dumps(rows, ensure_ascii=False, indent=2)

    try:
        client = _get_client()
        text = _chat(
            client,
            f"""Ты анализируешь файл прайс-листа строительного поставщика.
Вот первые 20 строк файла (JSON):
{rows_json}

Определи:
1. Номер строки с заголовками (header_row, 0-based)
2. Номер колонки с наименованием товара (name_col, 0-based)
3. Номер колонки с ценой (price_col, 0-based)
4. Номер колонки с единицей измерения (unit_col, 0-based или null, если нет)
5. Цена с НДС или без (vat_included: true/false)
6. Ставка НДС если указана (vat_rate, например 20 или 22)

Ответь строго в JSON без markdown:
{{"header_row": N, "name_col": N, "price_col": N, "unit_col": N, "vat_included": true, "vat_rate": 20}}""",
            max_tokens=500,
        )
        data = _parse_json(text)
        if not isinstance(data, dict):
            raise ValueError("LLM returned non-object JSON for structure")
        raw_unit = data.get("unit_col")
        unit_col: Optional[int] = None
        if raw_unit is not None:
            parsed_unit = int(raw_unit)
            if parsed_unit >= 0:
                unit_col = parsed_unit
        raw_vat_rate = data.get("vat_rate")
        vat_rate = float(raw_vat_rate) if raw_vat_rate is not None else 20.0
        return PricelistStructure(
            header_row=max(0, int(data.get("header_row") or 0)),
            name_col=max(0, int(data.get("name_col") or 0)),
            price_col=max(0, int(data.get("price_col") if data.get("price_col") is not None else 1)),
            unit_col=unit_col,
            vat_included=bool(data.get("vat_included", True)),
            vat_rate=max(0.0, min(100.0, vat_rate)),
        )
    except Exception as exc:
        logger.warning("LLM structure detection failed (%s), falling back to heuristic", exc)
        return detect_structure_heuristic(rows)


def _normalize_text(text: str) -> str:
    return re.sub(r"\s+", " ", text.lower().replace("ё", "е")).strip()


def _extract_words(text: str) -> set[str]:
    norm = _normalize_text(text)
    return {w for w in _WORD_RE.findall(norm) if len(w) >= 2}


def _extract_specs(text: str) -> set[str]:
    norm = _normalize_text(text)
    specs: set[str] = set()
    for match in _SPEC_RE.findall(norm):
        s = re.sub(r"\s+", "", match)
        s = s.replace(",", ".").replace("х", "x").replace("×", "x").replace("*", "x")
        specs.add(s)
    return specs


def _trigrams(text: str) -> set[str]:
    norm = re.sub(r"[^a-zа-яё0-9]+", " ", _normalize_text(text)).strip()
    if len(norm) < 3:
        return {norm} if norm else set()
    return {norm[i : i + 3] for i in range(len(norm) - 2)}


def _prefilter_by_text(
    query_text: str,
    pricelist_items: list[dict],
    top_k: int = 15,
) -> list[dict]:
    """Select top-K most relevant pricelist items for a text query using local text scoring."""
    if not pricelist_items:
        return []
    if len(pricelist_items) <= top_k:
        return list(pricelist_items)

    q_words = _extract_words(query_text)
    q_specs = _extract_specs(query_text)
    q_tris = _trigrams(query_text)

    scored: list[tuple[float, int, dict]] = []
    for item in pricelist_items:
        name = item.get("name", "")
        p_words = _extract_words(name)
        p_specs = _extract_specs(name)
        p_tris = _trigrams(name)

        word_score = (len(q_words & p_words) / len(q_words)) if q_words else 0.0
        tri_score = (len(q_tris & p_tris) / len(q_tris | p_tris)) if (q_tris or p_tris) else 0.0

        if q_specs:
            spec_score = len(q_specs & p_specs) / len(q_specs)
            total = 0.45 * word_score + 0.35 * spec_score + 0.20 * tri_score
        else:
            total = 0.65 * word_score + 0.35 * tri_score

        if total > 0:
            scored.append((total, item["index"], item))

    scored.sort(key=lambda t: (-t[0], t[1]))
    return [item for _, _, item in scored[:top_k]]


def prefilter_candidates(
    material: MaterialRow,
    pricelist_items: list[dict],
    top_k: int = 15,
) -> list[dict]:
    """Select top-K most relevant pricelist items for a single material using local text scoring."""
    return _prefilter_by_text(material.name, pricelist_items, top_k=top_k)


def prefilter_work_candidates(
    work: WorkItem,
    pricelist_items: list[dict],
    top_k: int = 15,
) -> list[dict]:
    """Select top-K most relevant pricelist items for a single work item."""
    return _prefilter_by_text(work.name, pricelist_items, top_k=top_k)


def _parse_unit(unit: str) -> tuple[float, str]:
    """Parse unit into (multiplier, canonical_base_unit), e.g. '100 м' -> (100.0, 'м')."""
    raw = _normalize_text(unit)
    if not raw:
        return (1.0, "")

    mult = 1.0
    base = raw
    m = _UNIT_MULT_RE.match(raw)
    if m:
        try:
            mult = float(m.group(1).replace(",", "."))
            base = m.group(2).strip()
        except ValueError:
            mult = 1.0
            base = raw

    base_ascii_sup = base.replace("²", "2").replace("³", "3")
    cleaned = re.sub(r"[^a-zа-яё0-9]+", "", base_ascii_sup)
    canonical = _UNIT_CANONICAL.get(cleaned, cleaned)
    return (mult, canonical)


def check_unit_mismatch(smeta_unit: str, supplier_unit: str) -> bool:
    """Return True if smeta and supplier units are both non-empty and incompatible (including multiplier mismatch)."""
    if not smeta_unit or not supplier_unit:
        return False
    s_mult, s_base = _parse_unit(smeta_unit)
    p_mult, p_base = _parse_unit(supplier_unit)
    if not s_base or not p_base:
        return False
    if s_base != p_base:
        return True
    return abs(s_mult - p_mult) > 1e-6


def map_materials(
    materials: list[MaterialRow],
    pricelist_items: list[dict],
    batch_size: int = 12,
    top_k: int = 15,
    progress_cb: Optional[Callable[[int, int], None]] = None,
) -> list[MappingMatch]:
    """Two-stage matching: local pre-filter top-K candidates per material, then batch by materials to LLM."""
    if not materials or not pricelist_items:
        return []

    client = _get_client()
    items_by_index = {item["index"]: item for item in pricelist_items}
    materials_by_index = {m.index: m for m in materials}
    best_by_material: dict[int, MappingMatch] = {}

    total_materials = len(materials)
    processed = 0

    for batch_start in range(0, total_materials, batch_size):
        batch_materials = materials[batch_start : batch_start + batch_size]

        # Stage 1: local pre-filter per material, union candidate pool for this batch
        candidate_pool: dict[int, dict] = {}
        materials_payload: list[dict] = []
        for mat in batch_materials:
            cands = prefilter_candidates(mat, pricelist_items, top_k=top_k)
            cand_indices = [c["index"] for c in cands]
            for c in cands:
                candidate_pool[c["index"]] = {
                    "index": c["index"],
                    "name": c["name"],
                    "unit": c.get("unit", ""),
                    "price": c["price"],
                }
            materials_payload.append({
                "index": mat.index,
                "name": mat.name,
                "unit": mat.unit,
                "quantity": mat.quantity,
                "candidate_indices": cand_indices,
            })

        if not candidate_pool:
            for mat in batch_materials:
                best_by_material[mat.index] = MappingMatch(
                    material_index=mat.index,
                    pricelist_index=None,
                    confidence=0.0,
                    reason="Подходящих кандидатов в прайсе не найдено",
                )
            processed += len(batch_materials)
            if progress_cb:
                progress_cb(processed, total_materials)
            continue

        # Stage 2: LLM matching on filtered candidates only
        materials_json = json.dumps(materials_payload, ensure_ascii=False)
        candidates_json = json.dumps(list(candidate_pool.values()), ensure_ascii=False)

        text = _chat(
            client,
            f"""Ты сопоставляешь ведомость материалов строительной сметы с позициями прайс-листа поставщика.

Материалы сметы (для каждого указаны предварительно отобранные candidate_indices):
{materials_json}

Кандидаты из прайса поставщика:
{candidates_json}

Для каждого материала выбери одну наиболее подходящую позицию из кандидатов (или null, если точного/допустимого аналога нет).
Учитывай марку, сечение, размеры, ГОСТ, тип. Например, "ВВГнг(А)-LS 3x1,5" и "Кабель ВВГнг 3*1.5" — одно и то же.
Если совпадают только общие слова, а марка/сечение/размер разные — ставь низкий confidence (< 0.5) или null.

Ответь строго в JSON-массиве без markdown:
[
  {{
    "material_index": 0,
    "pricelist_index": 5,
    "confidence": 0.92,
    "reason": "Совпадение марки и сечения кабеля"
  }}
]

Если подходящей позиции нет, укажи "pricelist_index": null, "confidence": 0.""",
            max_tokens=2500,
        )

        parsed = _parse_json(text)
        if isinstance(parsed, dict) and "matches" in parsed:
            raw_matches = parsed["matches"]
        elif isinstance(parsed, list):
            raw_matches = parsed
        else:
            raw_matches = []

        for match in raw_matches:
            if not isinstance(match, dict) or "material_index" not in match:
                continue
            try:
                mat_idx = int(match["material_index"])
            except (TypeError, ValueError):
                continue
            if mat_idx not in materials_by_index:
                continue

            pl_idx = match.get("pricelist_index")
            if pl_idx is not None:
                try:
                    pl_idx = int(pl_idx)
                except (TypeError, ValueError):
                    pl_idx = None

            supplier_name = ""
            supplier_price = 0.0
            supplier_unit = ""
            unit_mismatch = False

            if pl_idx is not None and pl_idx in items_by_index:
                item = items_by_index[pl_idx]
                supplier_name = item["name"]
                supplier_price = float(item["price"])
                supplier_unit = item.get("unit", "")
                unit_mismatch = check_unit_mismatch(materials_by_index[mat_idx].unit, supplier_unit)
            else:
                pl_idx = None

            conf = max(0.0, min(1.0, float(match.get("confidence") or 0.0)))
            mm = MappingMatch(
                material_index=mat_idx,
                pricelist_index=pl_idx,
                confidence=conf,
                reason=str(match.get("reason") or ""),
                supplier_name=supplier_name,
                supplier_price=supplier_price,
                supplier_unit=supplier_unit,
                unit_mismatch=unit_mismatch,
            )

            prev = best_by_material.get(mat_idx)
            if prev is None or mm.confidence > prev.confidence:
                best_by_material[mat_idx] = mm

        # Ensure every material in batch has a result
        for mat in batch_materials:
            if mat.index not in best_by_material:
                best_by_material[mat.index] = MappingMatch(
                    material_index=mat.index,
                    pricelist_index=None,
                    confidence=0.0,
                    reason="",
                )

        processed += len(batch_materials)
        if progress_cb:
            progress_cb(processed, total_materials)

    return [best_by_material[m.index] for m in materials if m.index in best_by_material]


def map_works(
    works: list[WorkItem],
    pricelist_items: list[dict],
    batch_size: int = 12,
    top_k: int = 15,
    progress_cb: Optional[Callable[[int, int], None]] = None,
) -> list[MappingMatch]:
    """Two-stage matching of smeta work items to contractor pricelist items."""
    if not works or not pricelist_items:
        return []

    client = _get_client()
    items_by_index = {item["index"]: item for item in pricelist_items}
    works_by_index = {w.index: w for w in works}
    best_by_work: dict[int, MappingMatch] = {}

    total_works = len(works)
    processed = 0

    for batch_start in range(0, total_works, batch_size):
        batch_works = works[batch_start : batch_start + batch_size]

        candidate_pool: dict[int, dict] = {}
        works_payload: list[dict] = []
        for work in batch_works:
            cands = prefilter_work_candidates(work, pricelist_items, top_k=top_k)
            cand_indices = [c["index"] for c in cands]
            for c in cands:
                candidate_pool[c["index"]] = {
                    "index": c["index"],
                    "name": c["name"],
                    "unit": c.get("unit", ""),
                    "price": c["price"],
                }
            works_payload.append({
                "index": work.index,
                "code": work.code,
                "name": work.name,
                "unit": work.unit,
                "quantity": work.quantity,
                "candidate_indices": cand_indices,
            })

        if not candidate_pool:
            for work in batch_works:
                best_by_work[work.index] = MappingMatch(
                    material_index=work.index,
                    pricelist_index=None,
                    confidence=0.0,
                    reason="Подходящих расценок в прайсе подрядчика не найдено",
                )
            processed += len(batch_works)
            if progress_cb:
                progress_cb(processed, total_works)
            continue

        works_json = json.dumps(works_payload, ensure_ascii=False)
        candidates_json = json.dumps(list(candidate_pool.values()), ensure_ascii=False)

        text = _chat(
            client,
            f"""Ты сопоставляешь сметные работы (ГЭСН/ФЕР/ТЕР) с коммерческими расценками из прайс-листа субподрядчика.

Работы из сметы (для каждой указаны предварительно отобранные candidate_indices):
{works_json}

Кандидаты из прайса подрядчика:
{candidates_json}

Для каждой работы выбери одну наиболее подходящую расценку из кандидатов (или null, если подходящей нет).
Учитывай вид работ, технологию (монтаж vs демонтаж), тип основания, толщину/сечение.
Если работа и расценка различаются по сути (например, демонтаж вместо монтажа), ставь null и confidence 0.

Ответь строго в JSON-массиве без markdown:
[
  {{
    "work_index": 0,
    "pricelist_index": 5,
    "confidence": 0.90,
    "reason": "Совпадение вида и технологии работ"
  }}
]

Если подходящей расценки нет, укажи "pricelist_index": null, "confidence": 0.""",
            max_tokens=2500,
        )

        parsed = _parse_json(text)
        if isinstance(parsed, dict) and "matches" in parsed:
            raw_matches = parsed["matches"]
        elif isinstance(parsed, list):
            raw_matches = parsed
        else:
            raw_matches = []

        for match in raw_matches:
            if not isinstance(match, dict):
                continue
            raw_idx = match.get("work_index", match.get("material_index"))
            if raw_idx is None:
                continue
            try:
                work_idx = int(raw_idx)
            except (TypeError, ValueError):
                continue
            if work_idx not in works_by_index:
                continue

            pl_idx = match.get("pricelist_index")
            if pl_idx is not None:
                try:
                    pl_idx = int(pl_idx)
                except (TypeError, ValueError):
                    pl_idx = None

            supplier_name = ""
            supplier_price = 0.0
            supplier_unit = ""
            unit_mismatch = False

            if pl_idx is not None and pl_idx in items_by_index:
                item = items_by_index[pl_idx]
                supplier_name = item["name"]
                supplier_price = float(item["price"])
                supplier_unit = item.get("unit", "")
                unit_mismatch = check_unit_mismatch(works_by_index[work_idx].unit, supplier_unit)
            else:
                pl_idx = None

            conf = max(0.0, min(1.0, float(match.get("confidence") or 0.0)))
            mm = MappingMatch(
                material_index=work_idx,
                pricelist_index=pl_idx,
                confidence=conf,
                reason=str(match.get("reason") or ""),
                supplier_name=supplier_name,
                supplier_price=supplier_price,
                supplier_unit=supplier_unit,
                unit_mismatch=unit_mismatch,
            )

            prev = best_by_work.get(work_idx)
            if prev is None or mm.confidence > prev.confidence:
                best_by_work[work_idx] = mm

        for work in batch_works:
            if work.index not in best_by_work:
                best_by_work[work.index] = MappingMatch(
                    material_index=work.index,
                    pricelist_index=None,
                    confidence=0.0,
                    reason="",
                )

        processed += len(batch_works)
        if progress_cb:
            progress_cb(processed, total_works)

    return [best_by_work[w.index] for w in works if w.index in best_by_work]


def confidence_color(confidence: float) -> str:
    """Return color category for confidence level."""
    if confidence >= 0.85:
        return "green"
    if confidence >= 0.50:
        return "yellow"
    return "red"
