"""Table export helpers for reports: CSV, Excel (xlsx) and PDF with no extra packages.

Each exporter takes an ExportTable with plain text cells and returns bytes.
The xlsx writer builds a minimal Open XML workbook. The PDF writer lays out a
simple text table with the standard Helvetica font.
"""

from __future__ import annotations

import csv
import io
import zipfile
from dataclasses import dataclass
from xml.sax.saxutils import escape


@dataclass(frozen=True)
class ExportTable:
    title: str
    headers: list[str]
    rows: list[list[str]]


def _cell_text(value: object) -> str:
    if value is None:
        return ""
    return str(value)


def render_csv(table: ExportTable) -> bytes:
    """Render the table as UTF-8 CSV with a header row."""
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(table.headers)
    for row in table.rows:
        writer.writerow([_cell_text(cell) for cell in row])
    return buffer.getvalue().encode("utf-8")


def _column_name(index: int) -> str:
    name = ""
    current = index
    while current >= 0:
        name = chr(65 + current % 26) + name
        current = current // 26 - 1
    return name


def _xlsx_sheet_xml(headers: list[str], rows: list[list[str]]) -> str:
    all_rows: list[list[str]] = [headers, *rows]
    lines = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?>']
    lines.append('<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">')
    lines.append("<sheetData>")
    for row_index, row in enumerate(all_rows, start=1):
        lines.append(f'<row r="{row_index}">')
        for col_index, cell in enumerate(row):
            ref = f"{_column_name(col_index)}{row_index}"
            text = escape(_cell_text(cell))
            style = ' s="1"' if row_index == 1 else ""
            lines.append(f'<c r="{ref}" t="inlineStr"{style}><is><t>{text}</t></is></c>')
        lines.append("</row>")
    lines.append("</sheetData>")
    lines.append("</worksheet>")
    return "".join(lines)


def render_xlsx(table: ExportTable) -> bytes:
    """Render the table as a minimal .xlsx workbook with one sheet."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(
            "[Content_Types].xml",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'  # noqa: E501
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/xl/workbook.xml" '
            'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
            '<Override PartName="/xl/worksheets/sheet1.xml" '
            'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
            '<Override PartName="/xl/styles.xml" '
            'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
            "</Types>",
        )
        archive.writestr(
            "_rels/.rels",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" '
            'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '  # noqa: E501
            'Target="xl/workbook.xml"/>'
            "</Relationships>",
        )
        archive.writestr(
            "xl/workbook.xml",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
            f'<sheets><sheet name="{escape(table.title[:28] or "Report")}" sheetId="1" r:id="rId1"/></sheets>'  # noqa: E501
            "</workbook>",
        )
        archive.writestr(
            "xl/_rels/workbook.xml.rels",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" '
            'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" '
            'Target="worksheets/sheet1.xml"/>'
            '<Relationship Id="rId2" '
            'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" '
            'Target="styles.xml"/>'
            "</Relationships>",
        )
        archive.writestr(
            "xl/styles.xml",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
            '<fonts count="2"><font><sz val="11"/><name val="Calibri"/></font>'
            '<font><b/><sz val="11"/><name val="Calibri"/></font></fonts>'
            '<fills count="2"><fill><patternFill patternType="none"/></fill>'
            '<fill><patternFill patternType="gray125"/></fill></fills>'
            '<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>'  # noqa: E501
            '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'  # noqa: E501
            '<cellXfs count="2"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'
            '<xf numFmtId="0" fontId="1" fillId="0" borderId="0" xfId="0" applyFont="1"/></cellXfs>'
            "</styleSheet>",
        )
        archive.writestr("xl/worksheets/sheet1.xml", _xlsx_sheet_xml(table.headers, table.rows))
    return buffer.getvalue()


def _pdf_escape(text: str) -> str:
    cleaned = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    return cleaned.encode("ascii", "replace").decode("ascii")


def _pdf_page_lines(table: ExportTable, max_chars: int = 105) -> list[list[str]]:
    header = " | ".join(table.headers)
    lines = [table.title, "-" * min(len(table.title), max_chars), header, "-" * max_chars]
    for row in table.rows:
        lines.append(" | ".join(_cell_text(cell) for cell in row))
    if len(table.rows) == 0:
        lines.append("(no rows)")
    return [lines[index : index + 50] for index in range(0, len(lines), 50)]


def render_pdf(table: ExportTable) -> bytes:
    """Render the table as a simple A4 PDF with text rows."""
    pages = _pdf_page_lines(table)
    objects: list[bytes] = []
    # Object 1: catalog, 2: pages, 3: font. Page and content objects follow.
    page_count = len(pages)
    first_page_object = 4
    kids = " ".join(f"{first_page_object + index * 2} 0 R" for index in range(page_count))
    objects.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    objects.append(f"<< /Type /Pages /Kids [{kids}] /Count {page_count} >>".encode("ascii"))
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    for index, page_lines in enumerate(pages):
        content_id = first_page_object + index * 2 + 1
        stream_lines = ["BT", "/F1 9 Tf", "40 800 Td", "12 TL"]
        for line in page_lines:
            stream_lines.append(f"({_pdf_escape(line[:110])}) Tj T*")
        stream_lines.append("ET")
        stream = "\n".join(stream_lines).encode("ascii")
        page_obj = (
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
            f"/Resources << /Font << /F1 3 0 R >> >> /Contents {content_id} 0 R >>"
        )
        objects.append(page_obj.encode("ascii"))
        objects.append(
            f"<< /Length {len(stream)} >>\nstream\n".encode("ascii") + stream + b"\nendstream"
        )
    output = io.BytesIO()
    output.write(b"%PDF-1.4\n")
    offsets: list[int] = [0]
    for number, body in enumerate(objects, start=1):
        offsets.append(output.tell())
        output.write(f"{number} 0 obj\n".encode("ascii"))
        output.write(body)
        output.write(b"\nendobj\n")
    xref_offset = output.tell()
    output.write(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    output.write(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        output.write(f"{offset:010d} 00000 n \n".encode("ascii"))
    output.write(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
        f"startxref\n{xref_offset}\n%%EOF\n".encode("ascii")
    )
    return output.getvalue()
