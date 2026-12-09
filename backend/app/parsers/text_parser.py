"""Multi-encoding plain text / Markdown parser (UTF-8, CP949, EUC-KR)."""
from __future__ import annotations

from pathlib import Path


def parse_text(path: str | Path) -> str:
    raw = Path(path).read_bytes()
    for enc in ("utf-8-sig", "utf-8", "cp949", "euc-kr"):
        try:
            return raw.decode(enc).strip()
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace").strip()
