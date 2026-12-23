import io
import zipfile

from app.domain.exports import ExportTable, render_csv, render_pdf, render_xlsx


def test_export_formats() -> None:
    table = ExportTable(
        title="Sales summary",
        headers=["Metric", "Value"],
        rows=[["Invoices", "1"], ["Total (INR)", "30.00"]],
    )
    csv_bytes = render_csv(table)
    assert csv_bytes.decode("utf-8").splitlines() == [
        "Metric,Value",
        "Invoices,1",
        "Total (INR),30.00",
    ]

    xlsx_bytes = render_xlsx(table)
    with zipfile.ZipFile(io.BytesIO(xlsx_bytes)) as archive:
        names = set(archive.namelist())
        assert "xl/workbook.xml" in names
        assert "xl/worksheets/sheet1.xml" in names
        sheet = archive.read("xl/worksheets/sheet1.xml").decode("utf-8")
        assert "Sales summary" not in sheet
        assert "Invoices" in sheet
        assert "Total (INR)" in sheet

    pdf_bytes = render_pdf(table)
    assert pdf_bytes.startswith(b"%PDF-1.4")
    assert pdf_bytes.rstrip().endswith(b"%%EOF")
    assert b"Sales summary" in pdf_bytes
    assert b"Invoices" in pdf_bytes
