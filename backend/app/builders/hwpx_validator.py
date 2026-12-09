"""Automated HWPX / OWPML (KS X 6101) structural & referential integrity validator."""
from __future__ import annotations

import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from lxml import etree

from app.builders.base_template_gen import HWPX_MIMETYPE_BYTES

REQUIRED_ENTRIES = (
    "mimetype",
    "version.xml",
    "settings.xml",
    "META-INF/container.xml",
    "Contents/content.hpf",
    "Contents/header.xml",
    "Contents/section0.xml",
)

NS = {
    "hh": "http://www.hancom.co.kr/hwpml/2011/head",
    "hp": "http://www.hancom.co.kr/hwpml/2011/paragraph",
    "hs": "http://www.hancom.co.kr/hwpml/2011/section",
    "hc": "http://www.hancom.co.kr/hwpml/2011/core",
    "opf": "http://www.idpf.org/2007/opf/",
}


@dataclass
class HwpxValidationResult:
    valid: bool
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    stats: dict[str, int | str] = field(default_factory=dict)


def validate_hwpx(path: str | Path) -> HwpxValidationResult:
    """Validate HWPX ZIP structure, uncompressed first mimetype, XML well-formedness, and ID refs."""
    hwpx_path = Path(path)
    errors: list[str] = []
    warnings: list[str] = []
    stats: dict[str, int | str] = {}

    if not hwpx_path.exists():
        return HwpxValidationResult(False, [f"File does not exist: {hwpx_path}"])

    if not zipfile.is_zipfile(hwpx_path):
        return HwpxValidationResult(False, ["Not a valid ZIP archive"])

    with zipfile.ZipFile(hwpx_path, "r") as zf:
        infos = zf.infolist()
        names = [info.filename for info in infos]
        stats["entry_count"] = len(names)

        # 1. Check entry #0 is mimetype and stored uncompressed (ZIP_STORED)
        if not infos or infos[0].filename != "mimetype":
            errors.append(f"First ZIP entry must be 'mimetype', got: {infos[0].filename if infos else 'empty'}")
        else:
            if infos[0].compress_type != zipfile.ZIP_STORED:
                errors.append(f"'mimetype' must be ZIP_STORED (0), got compress_type={infos[0].compress_type}")
            raw_mime = zf.read("mimetype")
            if raw_mime != HWPX_MIMETYPE_BYTES:
                errors.append(f"'mimetype' content must be {HWPX_MIMETYPE_BYTES!r}, got {raw_mime!r}")

        # 2. Required entries
        for req in REQUIRED_ENTRIES:
            if req not in names:
                errors.append(f"Missing required entry: {req}")

        if errors:
            return HwpxValidationResult(False, errors, warnings, stats)

        # 3. XML well-formedness check for all XML / HPF entries
        parsed_docs: dict[str, etree._Element] = {}
        for name in names:
            if name.endswith((".xml", ".hpf")):
                try:
                    parsed_docs[name] = etree.fromstring(zf.read(name))
                except etree.XMLSyntaxError as exc:
                    errors.append(f"XML syntax error in {name}: {exc}")

        if errors:
            return HwpxValidationResult(False, errors, warnings, stats)

        header = parsed_docs["Contents/header.xml"]
        section0 = parsed_docs["Contents/section0.xml"]
        content_hpf = parsed_docs["Contents/content.hpf"]

        # 4. Header ID inventories & itemCnt checks
        char_ids = {el.get("id") for el in header.findall(".//hh:charProperties/hh:charPr", NS)}
        para_ids = {el.get("id") for el in header.findall(".//hh:paraProperties/hh:paraPr", NS)}
        bf_ids = {el.get("id") for el in header.findall(".//hh:borderFills/hh:borderFill", NS)}

        for tag, expected_set in (
            (".//hh:charProperties", char_ids),
            (".//hh:paraProperties", para_ids),
            (".//hh:borderFills", bf_ids),
        ):
            parent = header.find(tag, NS)
            if parent is not None and parent.get("itemCnt") is not None:
                declared = int(parent.get("itemCnt", "0"))
                if declared != len(expected_set):
                    errors.append(f"{tag} itemCnt={declared} does not match actual count {len(expected_set)}")

        # 5. Manifest binary items
        manifest_items: dict[str, str] = {}
        for item in content_hpf.findall(".//opf:manifest/opf:item", NS):
            iid = item.get("id")
            href = item.get("href")
            if iid and href:
                manifest_items[iid] = href
                if href not in names:
                    errors.append(f"content.hpf references missing archive entry: {href}")

        # 6. Referential integrity in section0.xml
        p_count = 0
        tbl_count = 0
        pic_count = 0
        for p in section0.findall(".//hp:p", NS):
            p_count += 1
            pp_ref = p.get("paraPrIDRef")
            if pp_ref and pp_ref not in para_ids:
                errors.append(f"Undefined paraPrIDRef='{pp_ref}' in section0.xml")

        for run in section0.findall(".//hp:run", NS):
            cp_ref = run.get("charPrIDRef")
            if cp_ref and cp_ref not in char_ids:
                errors.append(f"Undefined charPrIDRef='{cp_ref}' in section0.xml")

        for tbl in section0.findall(".//hp:tbl", NS):
            tbl_count += 1
            bf_ref = tbl.get("borderFillIDRef")
            if bf_ref and bf_ref not in bf_ids:
                errors.append(f"Undefined table borderFillIDRef='{bf_ref}' in section0.xml")

        for tc in section0.findall(".//hp:tc", NS):
            bf_ref = tc.get("borderFillIDRef")
            if bf_ref and bf_ref not in bf_ids:
                errors.append(f"Undefined cell borderFillIDRef='{bf_ref}' in section0.xml")

        for img in section0.findall(".//hc:img", NS):
            pic_count += 1
            bin_ref = img.get("binaryItemIDRef")
            if bin_ref and bin_ref not in manifest_items:
                errors.append(f"Undefined binaryItemIDRef='{bin_ref}' not declared in content.hpf")

        page_pr = section0.find(".//hp:pagePr", NS)
        if page_pr is not None:
            stats["landscape"] = page_pr.get("landscape", "")
            stats["width"] = int(page_pr.get("width", "0"))
            stats["height"] = int(page_pr.get("height", "0"))

        stats["paragraphs"] = p_count
        stats["tables"] = tbl_count
        stats["images"] = pic_count
        stats["char_styles"] = len(char_ids)
        stats["para_styles"] = len(para_ids)
        stats["border_fills"] = len(bf_ids)

    return HwpxValidationResult(len(errors) == 0, errors, warnings, stats)
