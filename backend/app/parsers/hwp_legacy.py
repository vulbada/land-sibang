"""Legacy binary .hwp detector and HWP 5.0 auxiliary text extractor via olefile.

Correctly skips all 16-byte HWP 5.0 INLINE and EXTENDED control characters
(codes 1..9, 11..12, 14..23 — including 16-byte TAB code=9!) so binary layout
metadata like tab width 4000 (0x0FA0 -> 'ྠ') never leaks into extracted text.
"""
from __future__ import annotations

import struct
import zlib
from dataclasses import dataclass
from pathlib import Path
import olefile

from app.utils.text_clean import sanitize_spec_text

LEGACY_HWP_WARNING = (
    "구버전 HWP(.hwp) 파일이 감지되었습니다. 표·서식의 손실 없는 정밀 분석을 위해 "
    "한컴오피스에서 HWPX(.hwpx) 형식으로 저장하는 것을 권장합니다. (보조 텍스트 추출 적용됨)"
)

# Per Hancom HWP 5.0 Specification Table 6 (제어 문자):
# INLINE (4, 5, 6, 7, 8, 9, 19, 20) and EXTENDED (1, 2, 3, 11, 12, 14, 15, 16, 17, 18, 21, 22, 23)
# each occupy 16 bytes total (2-byte code + 14-byte trailing payload).
HWP_16BYTE_CONTROLS = frozenset({1, 2, 3, 4, 5, 6, 7, 8, 9, 11, 12, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23})


@dataclass
class HwpLegacyResult:
    text: str
    warning: str = LEGACY_HWP_WARNING
    method: str = "none"


def _extract_bodytext_sections(ole: olefile.OleFileIO) -> str:
    """Decode HWPTAG_PARA_TEXT (tag_id=67) records from BodyText/Section* streams."""
    is_compressed = True
    if ole.exists("FileHeader"):
        header = ole.openstream("FileHeader").read()
        if len(header) >= 40:
            flags = struct.unpack_from("<I", header, 36)[0]
            is_compressed = bool(flags & 0x01)

    section_streams = sorted(
        [
            "/".join(entry)
            for entry in ole.listdir()
            if len(entry) == 2 and entry[0] == "BodyText" and entry[1].startswith("Section")
        ]
    )
    paragraphs: list[str] = []
    for stream_name in section_streams:
        raw = ole.openstream(stream_name).read()
        if is_compressed:
            try:
                raw = zlib.decompress(raw, -15)
            except zlib.error:
                try:
                    raw = zlib.decompress(raw)
                except zlib.error:
                    continue

        offset = 0
        length = len(raw)
        while offset + 4 <= length:
            rec_header = struct.unpack_from("<I", raw, offset)[0]
            offset += 4
            tag_id = rec_header & 0x3FF
            size = (rec_header >> 20) & 0xFFF
            if size == 0xFFF:
                if offset + 4 > length:
                    break
                size = struct.unpack_from("<I", raw, offset)[0]
                offset += 4
            if offset + size > length:
                break
            payload = raw[offset : offset + size]
            offset += size

            # HWPTAG_PARA_TEXT = 67 (0x43)
            if tag_id == 67:
                chars: list[str] = []
                i = 0
                plen = len(payload)
                while i + 2 <= plen:
                    code = struct.unpack_from("<H", payload, i)[0]
                    i += 2
                    if code in HWP_16BYTE_CONTROLS:
                        if code == 9:  # HWP 5.0 TAB (inline 16-byte control)
                            chars.append("  ")
                        i += 14
                        continue
                    if code in (0, 10, 13):
                        chars.append("\n")
                    elif code == 24:
                        chars.append("-")
                    elif code in (30, 31):
                        chars.append(" ")
                    elif code >= 32 and not (0xD800 <= code <= 0xDFFF):
                        chars.append(chr(code))
                line = sanitize_spec_text("".join(chars)).strip()
                if line:
                    paragraphs.append(line)

    return "\n\n".join(paragraphs)


def parse_legacy_hwp(path: str | Path) -> HwpLegacyResult:
    """Detect legacy binary HWP file and extract clean auxiliary text."""
    hwp_path = Path(path)
    if not olefile.isOleFile(str(hwp_path)):
        return HwpLegacyResult(
            text="",
            warning="구버전 .hwp 파일이지만 OLE2 구조를 읽을 수 없습니다. 한컴오피스에서 .hwpx로 변환해 주세요.",
            method="unreadable",
        )

    with olefile.OleFileIO(str(hwp_path)) as ole:
        body_text = _extract_bodytext_sections(ole)
        if body_text.strip():
            return HwpLegacyResult(text=body_text.strip(), warning=LEGACY_HWP_WARNING, method="bodytext")

        if ole.exists("PrvText"):
            raw = ole.openstream("PrvText").read()
            prv = sanitize_spec_text(raw.decode("utf-16le", errors="ignore")).strip()
            return HwpLegacyResult(text=prv, warning=LEGACY_HWP_WARNING, method="prvtext")

    return HwpLegacyResult(text="", warning=LEGACY_HWP_WARNING, method="empty")
