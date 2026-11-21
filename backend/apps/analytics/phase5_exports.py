import csv
import io
import zipfile
from datetime import date, datetime
from decimal import Decimal
from xml.sax.saxutils import escape


def _value(value):
    if value is None:
        return ""
    if isinstance(value, bool):
        return "Yes" if value else "No"
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, (dict, list)):
        return str(value)
    return str(value)


def _filename(report, extension):
    return f"{report['report_type']}-report.{extension}"


def csv_export(report):
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(report["columns"])
    for row in report["rows"]:
        writer.writerow([_value(row.get(column)) for column in report["columns"]])
    return _filename(report, "csv"), output.getvalue().encode("utf-8"), "text/csv"


def _column_name(index):
    name = ""
    while index >= 0:
        name = chr(index % 26 + 65) + name
        index = index // 26 - 1
    return name


def _xlsx_cell(reference, value):
    text = escape(_value(value))
    return f'<c r="{reference}" t="inlineStr"><is><t xml:space="preserve">{text}</t></is></c>'


def xlsx_export(report):
    rows = []
    rows.append("".join(_xlsx_cell(f"{_column_name(index)}1", column) for index, column in enumerate(report["columns"])))
    for row_index, row in enumerate(report["rows"], start=2):
        rows.append(
            "".join(
                _xlsx_cell(f"{_column_name(index)}{row_index}", row.get(column))
                for index, column in enumerate(report["columns"])
            )
        )
    sheet_rows = "".join(f'<row r="{index}">{row}</row>' for index, row in enumerate(rows, start=1))
    sheet = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        f'<sheetData>{sheet_rows}</sheetData></worksheet>'
    )
    content_types = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
        '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        '</Types>'
    )
    root_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
        '</Relationships>'
    )
    workbook = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        '<sheets><sheet name="Report" sheetId="1" r:id="rId1"/></sheets></workbook>'
    )
    workbook_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>'
        '</Relationships>'
    )
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", content_types)
        archive.writestr("_rels/.rels", root_rels)
        archive.writestr("xl/workbook.xml", workbook)
        archive.writestr("xl/_rels/workbook.xml.rels", workbook_rels)
        archive.writestr("xl/worksheets/sheet1.xml", sheet)
    return (
        _filename(report, "xlsx"),
        output.getvalue(),
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


def _pdf_escape(value):
    return _value(value).encode("cp1252", "replace").decode("cp1252").replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _pdf_pages(report):
    lines = [report["label"], report["description"]]
    meta = report.get("meta", {})
    lines.append(f"Period: {meta.get('start') or 'all'} to {meta.get('end') or 'all'}")
    lines.append(f"Generated: {meta.get('generated_at') or ''}")
    lines.append("")
    lines.append(" | ".join(report["columns"]))
    for row in report["rows"]:
        lines.append(" | ".join(_value(row.get(column)) for column in report["columns"]))
    pages = []
    for start in range(0, max(len(lines), 1), 52):
        pages.append(lines[start:start + 52])
    return pages or [["No records"]]


def _pdf_content(page_lines):
    parts = ["BT", "/F1 9 Tf", "40 802 Td", "12 TL"]
    for line in page_lines:
        text = _pdf_escape(line[:140])
        parts.append(f"({text}) Tj")
        parts.append("T*")
    parts.append("ET")
    return "\n".join(parts).encode("latin-1", "replace")


def pdf_export(report):
    pages = _pdf_pages(report)
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    page_refs = []
    for index in range(len(pages)):
        page_number = 4 + index * 2
        content_number = page_number + 1
        page_refs.append(f"{page_number} 0 R")
        objects.append(
            (
                f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
                f"/Resources << /Font << /F1 3 0 R >> >> /Contents {content_number} 0 R >>"
            ).encode()
        )
        content = _pdf_content(pages[index])
        objects.append(
            b"<< /Length " + str(len(content)).encode() + b" >>\nstream\n" + content + b"\nendstream"
        )
    objects[1] = f"<< /Type /Pages /Count {len(pages)} /Kids [{' '.join(page_refs)}] >>".encode()
    output = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for number, obj in enumerate(objects, start=1):
        offsets.append(len(output))
        output.extend(f"{number} 0 obj\n".encode())
        output.extend(obj)
        output.extend(b"\nendobj\n")
    xref_offset = len(output)
    output.extend(f"xref\n0 {len(objects) + 1}\n".encode())
    output.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        output.extend(f"{offset:010d} 00000 n \n".encode())
    output.extend(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_offset}\n%%EOF\n".encode()
    )
    return _filename(report, "pdf"), bytes(output), "application/pdf"


def build_export(report, export_format):
    exporters = {"csv": csv_export, "xlsx": xlsx_export, "pdf": pdf_export}
    exporter = exporters.get(export_format)
    return exporter(report) if exporter else None
