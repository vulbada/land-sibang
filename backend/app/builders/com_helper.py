"""Optional Windows + Hancom Office COM / pyhwpx capability detector and converter."""
from __future__ import annotations

import importlib.util
import os
from pathlib import Path
from typing import Any


def detect_hancom_com_capability() -> dict[str, Any]:
    """Detect whether Windows Hancom Office COM automation (pyhwpx / pywin32) is available."""
    if os.name != "nt":
        return {"available": False, "reason": "Windows 환경이 아닙니다."}

    has_pyhwpx = importlib.util.find_spec("pyhwpx") is not None

    has_com_progid = False
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, "HWPFrame.HwpObject"):
            has_com_progid = True
    except Exception:
        has_com_progid = False

    return {
        "available": has_pyhwpx and has_com_progid,
        "has_pyhwpx": has_pyhwpx,
        "has_hancom_office": has_com_progid,
        "reason": (
            "한컴오피스 COM(pyhwpx) 보조 변환 사용 가능"
            if (has_pyhwpx and has_com_progid)
            else "순수 Python OWPML 엔진으로 100% 독립 동작 중 (한컴오피스 COM 미감지)"
        ),
    }


def convert_hwpx_via_com(src_hwpx: Path, dst_path: Path, fmt: str = "HWPX") -> dict[str, Any]:
    """Optionally re-save or convert an HWPX file through installed Hancom Office COM."""
    cap = detect_hancom_com_capability()
    if not cap["available"]:
        return {"ok": False, "message": cap["reason"]}

    try:
        from pyhwpx import Hwp  # type: ignore

        hwp = Hwp(visible=False)
        try:
            hwp.open(str(src_hwpx))
            hwp.save_as(str(dst_path), format=fmt)
        finally:
            hwp.quit()
        return {"ok": True, "path": str(dst_path)}
    except Exception as exc:
        return {"ok": False, "message": f"COM 변환 실패: {exc}"}
