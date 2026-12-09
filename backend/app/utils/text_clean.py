"""Sanitizer for Korean construction specifications — strips binary HWP/PDF artifacts while preserving all engineering symbols."""
from __future__ import annotations

import re

# Allowed Unicode code point ranges for Korean engineering specifications:
# - Tab/LF/CR + ASCII printable (0x20..0x7E)
# - Latin-1 Supplement (0x00A0..0x00FF: °, ±, ×, ÷, ², ³, µ, ·, Ø, ø)
# - Greek & Coptic (0x0370..0x03FF: α, β, γ, Δ, φ, Φ, π, Ω, σ, λ)
# - Hangul Jamo / Compatibility Jamo / Syllables (0x1100..0x11FF, 0x3130..0x318F, 0xAC00..0xD7A3)
# - General Punctuation, Superscripts, Currency, Letterlike, Number Forms, Arrows,
#   Math Operators, Misc Technical, Enclosed Alphanumerics (①~⑳), Box Drawing, Geometric Shapes, Misc Symbols (0x2000..0x27BF)
# - CJK Symbols & Punctuation (0x3000..0x303F)
# - Enclosed CJK & CJK Compatibility (㎡, ㎥, ㎜, ㎝, ㎞, ㎏, ㎫, ㈜: 0x3200..0x33FF)
# - CJK Unified Ideographs / Hanja (0x4E00..0x9FFF)
# - Halfwidth & Fullwidth Forms (0xFF01..0xFF60)
_ALLOWED_CHAR_RE = re.compile(
    r"[^\t\n\r"
    r"\u0020-\u007E"
    r"\u00A0-\u00FF"
    r"\u0370-\u03FF"
    r"\u1100-\u11FF"
    r"\u2000-\u27BF"
    r"\u3000-\u303F"
    r"\u3130-\u318F"
    r"\u3200-\u33FF"
    r"\u4E00-\u9FFF"
    r"\uAC00-\uD7A3"
    r"\uFF01-\uFF60]"
)

# Common PDF/Word Private-Use-Area bullet glyphs -> standard bullet
_PUA_BULLET_RE = re.compile(r"[\uF06C\uF0B7\uF0A7\uF076\uF0D8\uF0FC\uE000-\uE0FF]")
_MULTI_SPACE_RE = re.compile(r"[ \t]{3,}")


def sanitize_spec_text(text: str) -> str:
    """Remove HWP/PDF binary-decoded garbage characters (e.g. ྠ Ā, C0 controls, PUA tofu) cleanly.

    Preserves all Korean Hangul, English, Hanja, numbers, Markdown syntax, circled numbers (①~⑳),
    engineering units (㎡, ㎜, ㎫, ℃, Ø, ±, ×), Greek math symbols, and box/table symbols.
    """
    if not text:
        return ""
    # 1. Drop unpaired UTF-16 surrogates & NUL bytes
    cleaned = text.encode("utf-8", errors="ignore").decode("utf-8", errors="ignore").replace("\x00", "")
    # 2. Normalize common font-specific lookalikes to standard Unicode supported by 맑은 고딕 / 함초롬바탕
    cleaned = cleaned.replace("\u02DA", "°").replace("\u30FB", "·").replace("\u00A0", " ")
    # 3. Convert common Wingdings/Symbol PUA bullets to standard bullet before stripping remaining PUA
    cleaned = _PUA_BULLET_RE.sub("• ", cleaned)
    # 4. Strip XML-illegal control characters and leaked binary-decoded foreign script noise (e.g. ྠ Ā ȃ ஸ)
    cleaned = _ALLOWED_CHAR_RE.sub(" ", cleaned)
    # 5. Tidy excessive inline whitespace left behind by removed artifacts (preserving line breaks & Markdown indentation)
    cleaned = _MULTI_SPACE_RE.sub("  ", cleaned)
    return cleaned
