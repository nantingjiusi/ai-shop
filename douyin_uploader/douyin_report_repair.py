import json
import re
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Tuple
from urllib.parse import urlparse
from xml.sax.saxutils import escape
from zipfile import ZIP_DEFLATED, ZipFile
import xml.etree.ElementTree as ET

from database import ProductDAO


XLSX_NS = {"a": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
REPORT_DIR = Path(__file__).parent / "logs" / "report_repair"


def _normalize_text(value: str) -> str:
    text = str(value or "").strip().lower()
    text = re.sub(r"\s+", "", text)
    text = re.sub(r"[`~!@#$%^&*()+=|{}':;\",\\[\\].<>/?！￥…（）—【】‘；：”“’。，、？《》·-]+", "", text)
    return text


def _column_index(cell_ref: str) -> int:
    letters = "".join(ch for ch in cell_ref if ch.isalpha()).upper()
    result = 0
    for ch in letters:
        result = result * 26 + (ord(ch) - 64)
    return max(result - 1, 0)


def _read_shared_strings(zf: ZipFile) -> List[str]:
    shared = []
    if "xl/sharedStrings.xml" not in zf.namelist():
        return shared
    root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
    for si in root.findall("a:si", XLSX_NS):
        texts = [t.text or "" for t in si.iterfind(".//a:t", XLSX_NS)]
        shared.append("".join(texts))
    return shared


def _read_first_sheet_rows(path: Path) -> List[Dict[str, str]]:
    with ZipFile(path) as zf:
        shared = _read_shared_strings(zf)
        workbook = ET.fromstring(zf.read("xl/workbook.xml"))
        sheets = workbook.find("a:sheets", XLSX_NS)
        first_sheet = sheets[0]

        rels = ET.fromstring(zf.read("xl/_rels/workbook.xml.rels"))
        rel_map = {rel.attrib["Id"]: rel.attrib["Target"] for rel in rels}
        target = rel_map[first_sheet.attrib["{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"]]
        if not target.startswith("xl/"):
            target = f"xl/{target}"

        sheet_root = ET.fromstring(zf.read(target))
        sheet_data = sheet_root.find("a:sheetData", XLSX_NS)
        raw_rows = []

        for row in sheet_data.findall("a:row", XLSX_NS):
            values = {}
            for cell in row.findall("a:c", XLSX_NS):
                ref = cell.attrib.get("r", "")
                idx = _column_index(ref)
                cell_type = cell.attrib.get("t")
                if cell_type == "inlineStr":
                    is_el = cell.find("a:is", XLSX_NS)
                    value = "".join((t.text or "") for t in is_el.iterfind(".//a:t", XLSX_NS)) if is_el is not None else ""
                else:
                    value_el = cell.find("a:v", XLSX_NS)
                    value = value_el.text if value_el is not None else ""
                    if cell_type == "s" and value:
                        value = shared[int(value)]
                values[idx] = value or ""
            raw_rows.append(values)

    if not raw_rows:
        return []

    max_col = max(max(row.keys(), default=0) for row in raw_rows)
    headers = [raw_rows[0].get(i, "").strip() for i in range(max_col + 1)]
    rows = []
    for raw in raw_rows[1:]:
        item = {}
        for i, header in enumerate(headers):
            if header:
                item[header] = str(raw.get(i, "") or "").strip()
        rows.append(item)
    return rows


def _excel_col_name(index: int) -> str:
    result = ""
    index += 1
    while index:
        index, rem = divmod(index - 1, 26)
        result = chr(65 + rem) + result
    return result


def _build_sheet_xml(rows: List[List[str]]) -> str:
    xml_rows = []
    for r_idx, row in enumerate(rows, start=1):
        cells = []
        for c_idx, value in enumerate(row):
            cell_ref = f"{_excel_col_name(c_idx)}{r_idx}"
            text = "" if value is None else str(value)
            cells.append(
                f'<c r="{cell_ref}" t="inlineStr"><is><t xml:space="preserve">{escape(text)}</t></is></c>'
            )
        xml_rows.append(f'<row r="{r_idx}">{"".join(cells)}</row>')
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        f'<sheetData>{"".join(xml_rows)}</sheetData>'
        "</worksheet>"
    )


def _write_xlsx(path: Path, sheets: List[Tuple[str, List[List[str]]]]) -> None:
    workbook_xml = [
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>',
    ]
    workbook_rels = [
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">',
    ]
    content_types = [
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">',
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>',
        '<Default Extension="xml" ContentType="application/xml"/>',
        '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>',
        '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>',
    ]

    for idx, (name, _) in enumerate(sheets, start=1):
        safe_name = re.sub(r"[:\\\\/?*\\[\\]]", "_", name)[:31] or f"Sheet{idx}"
        workbook_xml.append(f'<sheet name="{escape(safe_name)}" sheetId="{idx}" r:id="rId{idx}"/>')
        workbook_rels.append(
            f'<Relationship Id="rId{idx}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet{idx}.xml"/>'
        )
        content_types.append(
            f'<Override PartName="/xl/worksheets/sheet{idx}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        )

    workbook_xml.append("</sheets></workbook>")
    workbook_rels.append(
        '<Relationship Id="rIdStyles" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
    )
    workbook_rels.append("</Relationships>")
    content_types.append("</Types>")

    root_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
        '</Relationships>'
    )
    styles_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        '<fonts count="1"><font><sz val="11"/><name val="Calibri"/></font></fonts>'
        '<fills count="1"><fill><patternFill patternType="none"/></fill></fills>'
        '<borders count="1"><border/></borders>'
        '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
        '<cellXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/></cellXfs>'
        '<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>'
        '</styleSheet>'
    )

    path.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(path, "w", compression=ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", "".join(content_types))
        zf.writestr("_rels/.rels", root_rels)
        zf.writestr("xl/workbook.xml", "".join(workbook_xml))
        zf.writestr("xl/_rels/workbook.xml.rels", "".join(workbook_rels))
        zf.writestr("xl/styles.xml", styles_xml)
        for idx, (_, rows) in enumerate(sheets, start=1):
            zf.writestr(f"xl/worksheets/sheet{idx}.xml", _build_sheet_xml(rows))


def _dedupe_report_rows(rows: List[Dict[str, str]]) -> List[Dict[str, str]]:
    deduped = {}
    for row in rows:
        item_id = (row.get("商品ID") or "").strip()
        title = (row.get("商品名称") or "").strip()
        key = item_id or f"title::{_normalize_text(title)}"
        if key not in deduped:
            deduped[key] = {
                "douyin_item_id": item_id,
                "douyin_title": title,
                "sku": (row.get("货号") or row.get("商家编码") or "").strip(),
                "douyin_url": (row.get("商品链接") or "").strip(),
            }
    return list(deduped.values())


def _load_local_products() -> List[Dict[str, str]]:
    return ProductDAO.list_all(limit=None)


def _pick_local_match(candidates: List[Dict[str, str]], report_item: Dict[str, str]) -> Tuple[Dict[str, str], str]:
    available = [item for item in candidates]
    if not available:
        return None, "本地没有匹配记录"

    report_sku = _normalize_text(report_item.get("sku", ""))
    if report_sku:
        sku_matches = [item for item in available if _normalize_text(item.get("sku", "")) == report_sku]
        if len(sku_matches) == 1:
            return sku_matches[0], ""
        if len(sku_matches) > 1:
            return None, "本地有多条相同货号记录"

    if len(available) == 1:
        return available[0], ""
    return None, "本地标题匹配到多条记录"


def _save_local_mapping(local_item: Dict[str, str], report_item: Dict[str, str]) -> None:
    json_path = local_item.get("json_path", "")
    data = {}
    if json_path and Path(json_path).exists():
        with open(json_path, "r", encoding="utf-8") as f:
            data = json.load(f)
    data["douyin_item_id"] = report_item.get("douyin_item_id", "")
    data["douyin_url"] = report_item.get("douyin_url", "")
    if json_path:
        with open(json_path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    ProductDAO.upsert({
        "shop_name": data.get("shop_name", "") or local_item.get("shop_name", ""),
        "sku": data.get("sku", "") or local_item.get("sku", ""),
        "title": data.get("title", "") or local_item.get("title", ""),
        "douyin_title": data.get("douyin_title", "") or local_item.get("douyin_title", ""),
        "url": data.get("url", "") or local_item.get("url", ""),
        "douyin_url": report_item.get("douyin_url", "") or local_item.get("douyin_url", ""),
        "douyin_item_id": report_item.get("douyin_item_id", ""),
        "folder_path": data.get("folder_path", "") or data.get("folder", "") or local_item.get("folder_path", ""),
        "json_path": json_path or local_item.get("json_path", ""),
        "shop_profile_id": data.get("shop_profile_id", "") or local_item.get("shop_profile_id", ""),
    })


def repair_douyin_ids_from_report(report_path: str) -> Dict[str, object]:
    source_path = Path(report_path)
    if not source_path.exists():
        raise FileNotFoundError(f"报表不存在: {source_path}")

    report_rows = _read_first_sheet_rows(source_path)
    report_items = _dedupe_report_rows(report_rows)
    local_items = _load_local_products()

    title_index = defaultdict(list)
    for item in local_items:
        for key in {item.get("douyin_title", ""), item.get("title", "")}:
            normalized = _normalize_text(key)
            if normalized:
                title_index[normalized].append(item)

    matched_local_paths = set()
    matched_report_ids = set()
    matched_rows = []
    report_unmatched = []
    local_unmatched = []

    for report_item in report_items:
        normalized_title = _normalize_text(report_item.get("douyin_title", ""))
        candidates = [item for item in title_index.get(normalized_title, []) if item.get("json_path", "") not in matched_local_paths]
        local_match, reason = _pick_local_match(candidates, report_item)
        if local_match:
            try:
                _save_local_mapping(local_match, report_item)
                matched_local_paths.add(local_match.get("json_path", ""))
                matched_report_ids.add(report_item.get("douyin_item_id", ""))
                matched_rows.append({
                    "抖音商品ID": report_item.get("douyin_item_id", ""),
                    "抖音商品名称": report_item.get("douyin_title", ""),
                    "货号": report_item.get("sku", ""),
                    "本地店铺": local_match.get("shop_name", ""),
                    "本地标题": local_match.get("title", ""),
                    "本地抖音标题": local_match.get("douyin_title", ""),
                    "本地路径": local_match.get("folder_path", ""),
                    "json_path": local_match.get("json_path", ""),
                    "抖音链接": report_item.get("douyin_url", ""),
                })
            except Exception as e:
                local_unmatched_reason = f"写入本地记录失败: {e}"
                report_unmatched.append({
                    "抖音商品ID": report_item.get("douyin_item_id", ""),
                    "抖音商品名称": report_item.get("douyin_title", ""),
                    "货号": report_item.get("sku", ""),
                    "抖音链接": report_item.get("douyin_url", ""),
                    "原因": local_unmatched_reason,
                })
                local_unmatched.append({
                    "本地店铺": local_match.get("shop_name", ""),
                    "货号": local_match.get("sku", ""),
                    "本地标题": local_match.get("title", ""),
                    "本地抖音标题": local_match.get("douyin_title", ""),
                    "本地路径": local_match.get("folder_path", ""),
                    "json_path": local_match.get("json_path", ""),
                    "原因": local_unmatched_reason,
                })
        else:
            report_unmatched.append({
                "抖音商品ID": report_item.get("douyin_item_id", ""),
                "抖音商品名称": report_item.get("douyin_title", ""),
                "货号": report_item.get("sku", ""),
                "抖音链接": report_item.get("douyin_url", ""),
                "原因": reason or "本地没有记录",
            })

    for item in local_items:
        if item.get("douyin_item_id"):
            continue
        if item.get("json_path", "") in matched_local_paths:
            continue
        local_unmatched.append({
            "本地店铺": item.get("shop_name", ""),
            "货号": item.get("sku", ""),
            "本地标题": item.get("title", ""),
            "本地抖音标题": item.get("douyin_title", ""),
            "本地路径": item.get("folder_path", ""),
            "json_path": item.get("json_path", ""),
            "原因": "未在报表中找到匹配标题",
        })

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_path = REPORT_DIR / f"douyin_id_repair_result_{timestamp}.xlsx"
    summary_rows = [
        ["项目", "数值"],
        ["报表原始行数", str(len(report_rows))],
        ["报表去重后商品数", str(len(report_items))],
        ["成功补充ID数量", str(len(matched_rows))],
        ["本地未映射ID数量", str(len(local_unmatched))],
        ["抖音报表无本地记录数量", str(len(report_unmatched))],
        ["源报表路径", str(source_path)],
        ["结果文件路径", str(output_path)],
    ]

    def rows_from_dicts(items: List[Dict[str, str]], headers: List[str]) -> List[List[str]]:
        rows = [headers]
        for item in items:
            rows.append([str(item.get(header, "")) for header in headers])
        return rows

    sheets = [
        ("统计", summary_rows),
        ("成功映射", rows_from_dicts(matched_rows, ["抖音商品ID", "抖音商品名称", "货号", "本地店铺", "本地标题", "本地抖音标题", "本地路径", "json_path", "抖音链接"])),
        ("本地未映射", rows_from_dicts(local_unmatched, ["本地店铺", "货号", "本地标题", "本地抖音标题", "本地路径", "json_path", "原因"])),
        ("报表无本地记录", rows_from_dicts(report_unmatched, ["抖音商品ID", "抖音商品名称", "货号", "抖音链接", "原因"])),
    ]
    _write_xlsx(output_path, sheets)

    return {
        "success": True,
        "report_path": str(source_path),
        "result_path": str(output_path),
        "summary": {
            "report_row_count": len(report_rows),
            "report_unique_count": len(report_items),
            "matched_count": len(matched_rows),
            "local_unmatched_count": len(local_unmatched),
            "report_unmatched_count": len(report_unmatched),
        },
        "matched_preview": matched_rows[:20],
        "local_unmatched_preview": local_unmatched[:20],
        "report_unmatched_preview": report_unmatched[:20],
    }
