from pathlib import Path
import json
import openpyxl

paths = [
    Path(r"C:\Users\kimji\Downloads\20261029_가공식품DB_329378건.xlsx"),
    Path(r"C:\Users\kimji\Downloads\20260623_건강기능식품DB_5556건 (3).xlsx"),
    Path(r"C:\Users\kimji\Downloads\20260828_음식DB_19617건.xlsx"),
]
result = []
for path in paths:
    book = openpyxl.load_workbook(path, read_only=True, data_only=True)
    for sheet in book.worksheets:
        rows = list(sheet.iter_rows(min_row=1, max_row=2, values_only=True))
        result.append({"file": path.name, "sheet": sheet.title, "rows": sheet.max_row,
                       "columns": [{"i": i, "name": value} for i, value in enumerate(rows[0])],
                       "sample": list(rows[1])})
    book.close()
Path("inspect_db.json").write_text(json.dumps(result, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
