"""Build MealScan's compact, local search catalog from the provided MFDS workbooks."""
from pathlib import Path
import base64
import gzip
from zipfile import ZipFile
import json
import re
from lxml import etree

ROOT = Path(__file__).resolve().parent
OUTPUT = ROOT / "data" / "foods.json"
EMBEDDED_OUTPUT = ROOT / "foods-data.js"
SOURCES = [
    (Path(r"C:\Users\kimji\Downloads\20260828_음식DB_19617건.xlsx"), "음식", "영양성분함량기준량", "1인(회)분량 참고량", None, ""),
    (Path(r"C:\Users\kimji\Downloads\20261029_가공식품DB_329378건.xlsx"), "가공식품", "영양성분함량기준량", "1회 섭취참고량", None, "제조사명"),
    (Path(r"C:\Users\kimji\Downloads\20260623_건강기능식품DB_5556건 (3).xlsx"), "건강기능식품", "영양성분제공단위량", "1회분량중량/부피", None, "제조사명"),
]
NUM_RE = re.compile(r"^\s*([\d,]+(?:\.\d+)?)\s*([a-zA-Z가-힣μµ]*)\s*$")

def number(value):
    if value is None or value == "":
        return None
    try:
        parsed = float(str(value).replace(",", "").strip())
        return round(parsed, 2) if parsed >= 0 else None
    except (TypeError, ValueError):
        return None

def quantity(value):
    if value is None:
        return None
    match = NUM_RE.match(str(value))
    if not match:
        return None
    return float(match.group(1).replace(",", "")), match.group(2).lower()

def scale_factor(base, serving):
    b, s = quantity(base), quantity(serving)
    if not b or not s or b[1] != s[1] or b[0] <= 0:
        return 1.0
    return max(0.01, min(1000.0, s[0] / b[0]))

NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
ROW_TAG, CELL_TAG, VALUE_TAG = NS + "row", NS + "c", NS + "v"
REF_RE = re.compile(r"([A-Z]+)")

def col_index(ref):
    letters = REF_RE.match(ref).group(1)
    value = 0
    for char in letters:
        value = value * 26 + ord(char) - 64
    return value - 1

def read_shared_strings(book):
    try:
        stream = book.open("xl/sharedStrings.xml")
    except KeyError:
        return []
    values = []
    for _, node in etree.iterparse(stream, events=("end",), tag=NS + "si", huge_tree=True):
        values.append("".join(node.itertext()))
        node.clear()
    stream.close()
    return values

def decode_cell(cell, shared):
    value = cell.find(VALUE_TAG)
    if value is None or value.text is None:
        inline = cell.find(NS + "is")
        return "".join(inline.itertext()) if inline is not None else ""
    if cell.get("t") == "s":
        return shared[int(value.text)]
    return value.text

def stream_rows(book, shared, selected):
    stream = book.open("xl/worksheets/sheet1.xml")
    for _, row in etree.iterparse(stream, events=("end",), tag=ROW_TAG, huge_tree=True, recover=True):
        values = {}
        for cell in row:
            if cell.tag != CELL_TAG:
                continue
            index = col_index(cell.get("r", "A1"))
            if index in selected:
                values[index] = decode_cell(cell, shared)
        yield values
        row.clear()
        parent = row.getparent()
        while row.getprevious() is not None:
            del parent[0]
    stream.close()

records = []
seen = set()
for path, source_type, basis_col, serving_col, _unused, maker_col in SOURCES:
    if not path.exists():
        raise FileNotFoundError(path)
    workbook = ZipFile(path)
    shared = read_shared_strings(workbook)
    first_row = next(stream_rows(workbook, shared, set(range(169))))
    headers = [str(first_row.get(i, "") or "").strip().replace("\ufeff", "") for i in range(169)]
    col = {name: i for i, name in enumerate(headers) if name}
    required = ["식품코드", "식품명", "대표식품명", basis_col, serving_col, "에너지(kcal)", "탄수화물(g)", "단백질(g)", "지방(g)"]
    missing = [name for name in required if name not in col]
    if missing:
        raise ValueError(f"{path.name}: missing columns {missing}")
    selected = {col[name] for name in required}
    selected.update(col[name] for name in ("식품대분류명", maker_col) if name and name in col)
    row_stream = stream_rows(workbook, shared, selected)
    next(row_stream, None)  # Skip the header in the streaming data rows.
    for row in row_stream:
        code = str(row.get(col["식품코드"], "") or "").strip()
        name = str(row.get(col["식품명"], "") or "").replace("\ufeff", "").strip()
        if not code or not name or code in seen:
            continue
        kcal = number(row.get(col["에너지(kcal)"], ""))
        carb = number(row.get(col["탄수화물(g)"], ""))
        protein = number(row.get(col["단백질(g)"], ""))
        fat = number(row.get(col["지방(g)"], ""))
        if all(v is None for v in (kcal, carb, protein, fat)):
            continue
        basis = str(row.get(col[basis_col], "") or "").strip()
        source_serving = str(row.get(col[serving_col], "") or "").strip()
        basis_quantity, serving_quantity = quantity(basis), quantity(source_serving)
        if serving_quantity and basis_quantity and serving_quantity[1] == basis_quantity[1]:
            serving = source_serving
            factor = scale_factor(basis, serving)
        elif not serving_quantity and basis_quantity:
            # Some MFDS serving fields contain a description with alternatives
            # (for example, different gram amounts for bag and cup noodles).
            # Keep the declared nutrient basis instead of dropping the food.
            serving = basis
            factor = 1.0
        else:
            serving = source_serving or basis or "기준량 미상"
            factor = scale_factor(basis, serving)
        maker = str(row.get(col[maker_col], "") or "").strip() if maker_col and maker_col in col else ""
        category = str(row.get(col.get("식품대분류명", -1), "") or "").strip() if col.get("식품대분류명", -1) >= 0 else ""
        representative = str(row.get(col["대표식품명"], "") or "").strip()
        # Compact positional record: id, name, type, category, representative,
        # serving label, kcal, carb, protein, fat, manufacturer.
        records.append([
            code, name, source_type, category, representative, serving,
            round(kcal * factor, 1) if kcal is not None else None,
            round(carb * factor, 1) if carb is not None else None,
            round(protein * factor, 1) if protein is not None else None,
            round(fat * factor, 1) if fat is not None else None,
            maker,
        ])
        seen.add(code)
    workbook.close()

records.sort(key=lambda item: (item[2], item[1].casefold(), item[0]))
OUTPUT.parent.mkdir(parents=True, exist_ok=True)
payload = json.dumps(records, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
OUTPUT.write_bytes(payload)
compressed = base64.b64encode(gzip.compress(payload, compresslevel=9, mtime=0)).decode("ascii")
EMBEDDED_OUTPUT.write_text(
    "window.MEALSCAN_FOODS_GZIP = '" + compressed + "';\n",
    encoding="utf-8",
)
print(json.dumps({
    "records": len(records),
    "json_path": str(OUTPUT),
    "json_bytes": OUTPUT.stat().st_size,
    "standalone_path": str(EMBEDDED_OUTPUT),
    "standalone_bytes": EMBEDDED_OUTPUT.stat().st_size,
}, ensure_ascii=False))
