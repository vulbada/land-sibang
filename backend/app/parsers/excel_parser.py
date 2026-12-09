"""Fast Excel (.xlsx via read_only openpyxl, .xls via xlrd/pandas) and CSV parser for BoQ & Quantity Takeoffs."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import openpyxl
import pandas as pd

from app.parsers.hwpx_parser import grid_to_markdown


@dataclass
class ExcelParseResult:
    markdown: str
    sheet_names: list[str] = field(default_factory=list)
    row_count: int = 0


def _rows_to_markdown(rows: list[list[str]]) -> str:
    cleaned = [r for r in rows if any(cell for cell in r)]
    if not cleaned:
        return ""
    # Trim trailing completely empty columns
    max_col = max(len(r) for r in cleaned)
    non_empty_cols = [
        c for c in range(max_col) if any((c < len(r) and r[c]) for r in cleaned)
    ]
    if not non_empty_cols:
        return ""
    trimmed = [[r[c] if c < len(r) else "" for c in non_empty_cols] for r in cleaned]
    return grid_to_markdown(trimmed)


def _df_to_markdown(df: pd.DataFrame, max_rows: int = 180) -> str:
    df = df.dropna(how="all").dropna(axis=1, how="all")
    if df.empty:
        return ""
    df = df.head(max_rows).fillna("")
    grid: list[list[str]] = []
    for _, row in df.iterrows():
        cells = [str(v).replace("\n", " ").replace("|", "\\|").strip() for v in row.tolist()]
        if any(cells):
            grid.append(cells)
    return grid_to_markdown(grid) if grid else ""


def parse_excel_or_csv(path: str | Path, max_sheets: int = 25, max_rows_per_sheet: int = 150) -> ExcelParseResult:
    """Parse .xlsx, .xls, or .csv files quickly into Markdown sheet tables."""
    file_path = Path(path)
    ext = file_path.suffix.lower()
    sections: list[str] = []
    sheet_names: list[str] = []
    total_rows = 0

    if ext == ".csv":
        df = None
        for enc in ("utf-8-sig", "utf-8", "cp949", "euc-kr"):
            try:
                df = pd.read_csv(file_path, encoding=enc, header=None)
                break
            except Exception:
                continue
        if df is None:
            raise ValueError(f"CSV 인코딩을 해석할 수 없습니다: {file_path.name}")
        sheet_names = [file_path.stem]
        total_rows = len(df)
        md = _df_to_markdown(df, max_rows=max_rows_per_sheet)
        if md:
            sections.append(f"### 시트: {file_path.stem}\n\n{md}")
    elif ext == ".xlsx":
        wb = openpyxl.load_workbook(str(file_path), read_only=True, data_only=True)
        try:
            sheet_names = list(wb.sheetnames)
            for name in sheet_names[:max_sheets]:
                ws = wb[name]
                rows: list[list[str]] = []
                for idx, r in enumerate(ws.iter_rows(max_col=20, values_only=True)):
                    if idx >= max_rows_per_sheet:
                        break
                    cells = [
                        "" if v is None else str(v).replace("\n", " ").replace("|", "\\|").strip()
                        for v in r
                    ]
                    if any(cells):
                        rows.append(cells)
                        total_rows += 1
                md = _rows_to_markdown(rows)
                if md:
                    sections.append(f"### 시트: {name}\n\n{md}")
        finally:
            wb.close()
    else:
        # Legacy .xls via xlrd
        xl = pd.ExcelFile(file_path, engine="xlrd")
        sheet_names = list(xl.sheet_names)
        for name in sheet_names[:max_sheets]:
            df = xl.parse(name, header=None, nrows=max_rows_per_sheet)
            total_rows += len(df)
            md = _df_to_markdown(df, max_rows=max_rows_per_sheet)
            if md:
                sections.append(f"### 시트: {name}\n\n{md}")

    return ExcelParseResult(
        markdown="\n\n".join(sections).strip()[:120000],
        sheet_names=sheet_names,
        row_count=total_rows,
    )
