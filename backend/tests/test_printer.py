import uuid
from datetime import UTC, date, datetime
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.db.models import SaleInvoice, SaleInvoiceLine, SalePayment
from app.domain.errors import (
    InvalidInputError,
    PrinterQueueUnavailableError,
    PrintSubmissionError,
)
from app.domain.shop_settings import (
    DrugLicenceSettings,
    GstSettings,
    InvoiceLayoutSettings,
    PrinterSettings,
    ShopProfileSettings,
)
from app.printing import receipt, spooler
from app.printing.escpos import EscPosEncoder, PrintLine, sanitize_text
from tests.test_auth_api import auth_headers, login_json
from tests.test_billing_api import (
    CASHIER_PASS,
    _create_batch,
    _create_user,
    _make_product,
    _owner_token,
    _payload,
    _seed_rate,
)


class FakeWinError(Exception):
    def __init__(self, winerror: int, funcname: str, strerror: str) -> None:
        super().__init__(winerror, funcname, strerror)
        self.winerror = winerror
        self.funcname = funcname
        self.strerror = strerror


class FakeWin32Print:
    PRINTER_ENUM_LOCAL = 2
    PRINTER_ENUM_CONNECTIONS = 4
    JOB_CONTROL_CANCEL = 2

    def __init__(
        self,
        *,
        queues: list[dict[str, Any]] | None = None,
        status: int = 0,
        jobs: int = 0,
        fail_write: bool = False,
        fail_open: bool = False,
    ) -> None:
        self.queues = (
            queues
            if queues is not None
            else [
                {"printerName": "HPRT TP80", "portName": "USB001", "status": 0},
                {"printerName": "Microsoft Print to PDF", "portName": "PORTPROMPT:", "status": 0},
            ]
        )
        self.status = status
        self.jobs: list[dict[str, Any]] = [{} for _ in range(jobs)]
        self.fail_write = fail_write
        self.fail_open = fail_open
        self.calls: list[Any] = []
        self.data = b""
        self.closed = 0
        self.ended = 0
        self.cancelled: list[tuple[int, int]] = []
        self.next_job_id = 42
        self.default = "HPRT TP80"
        self.start_doc_calls = 0

    def GetDefaultPrinter(self) -> str:
        return self.default

    def EnumPrinters(self, flags: int, name: str | None, level: int) -> list[dict[str, Any]]:
        self.calls.append(("EnumPrinters", flags, level))
        return self.queues

    def OpenPrinter(self, name: str) -> str:
        if self.fail_open:
            raise FakeWinError(1801, "OpenPrinter", "The printer name is invalid.")
        self.calls.append(("OpenPrinter", name))
        return "handle"

    def ClosePrinter(self, handle: str) -> None:
        self.closed += 1

    def GetPrinter(self, handle: str, level: int) -> dict[str, Any]:
        return {"Status": self.status}

    def EnumJobs(self, handle: str, first: int, count: int, level: int) -> list[dict[str, Any]]:
        return self.jobs

    def StartDocPrinter(self, handle: str, level: int, doc: tuple[str, str | None, str]) -> int:
        self.start_doc_calls += 1
        self.calls.append(("StartDocPrinter", doc))
        return self.next_job_id

    def StartPagePrinter(self, handle: str) -> None:
        self.calls.append("StartPagePrinter")

    def WritePrinter(self, handle: str, data: bytes) -> int:
        self.data += data
        if self.fail_write:
            return len(data) - 1
        return len(data)

    def EndPagePrinter(self, handle: str) -> None:
        self.calls.append("EndPagePrinter")

    def EndDocPrinter(self, handle: str) -> None:
        self.ended += 1

    def SetJob(self, handle: str, job_id: int, level: int, data: Any, command: int) -> None:
        self.cancelled.append((job_id, command))


@pytest.fixture
def fake_spooler(monkeypatch: pytest.MonkeyPatch) -> FakeWin32Print:
    fake = FakeWin32Print()
    monkeypatch.setattr("app.printing.spooler._load_win32print", lambda: fake)
    return fake


def _shop_settings() -> ShopProfileSettings:
    return ShopProfileSettings(
        shop_name="Shree Medicals",
        address_line1="12 Main Road",
        address_line2="Near Bus Stand",
        city="Hyderabad",
        state="Telangana",
        pincode="500001",
        phone="04012345678",
    )


def _invoice(**overrides: Any) -> SaleInvoice:
    values: dict[str, Any] = {
        "id": uuid.uuid4(),
        "invoice_no": "INV-0001",
        "status": "finalised",
        "sale_date": date(2026, 12, 24),
        "customer_name": "Ravi Kumar",
        "customer_phone": "9999999999",
        "customer_state": "Telangana",
        "prescriber_name": "Dr Rao",
        "prescriber_reg_no": "TS-12345",
        "prescription_ref": "RX-1",
        "gross_paise": 30000,
        "discount_paise": 2000,
        "taxable_paise": 25000,
        "tax_paise": 3000,
        "cgst_paise": 1500,
        "sgst_paise": 1500,
        "igst_paise": 0,
        "total_paise": 28000,
        "paid_paise": 28000,
        "supervisor_username": "pharma1",
        "finalised_at": datetime(2026, 12, 24, 10, 30, tzinfo=UTC),
    }
    values.update(overrides)
    return SaleInvoice(**values)


def _line(**overrides: Any) -> SaleInvoiceLine:
    values: dict[str, Any] = {
        "id": uuid.uuid4(),
        "product_name": "Paracetamol 500mg Tablet",
        "batch_no": "B-1",
        "expiry_date": date(2027, 6, 30),
        "hsn_code": "30049099",
        "quantity_base": 2,
        "unit_price_paise": 15000,
        "discount_paise": 2000,
        "gst_rate_basis_points": 1200,
        "total_paise": 28000,
    }
    values.update(overrides)
    return SaleInvoiceLine(**values)


def _payment(amount: int = 28000, mode: str = "cash") -> SalePayment:
    return SalePayment(id=uuid.uuid4(), mode=mode, amount_paise=amount)


def _receipt_lines(
    *,
    invoice: SaleInvoice | None = None,
    lines: list[SaleInvoiceLine] | None = None,
    payments: list[SalePayment] | None = None,
    layout: InvoiceLayoutSettings | None = None,
    printer: PrinterSettings | None = None,
) -> list[PrintLine]:
    return receipt.build_receipt(
        invoice=invoice or _invoice(),
        lines=lines if lines is not None else [_line()],
        payments=payments if payments is not None else [_payment()],
        shop=_shop_settings(),
        gst=GstSettings(gstin="36ABCDE1234F1Z5"),
        licences=DrugLicenceSettings(retail_licence_number="RL-TS-123"),
        layout=layout or InvoiceLayoutSettings(footer_note="Visit again"),
        printer=printer or PrinterSettings(invoice_printer="HPRT TP80", chars_per_line=42),
    )


# --- ESC/POS encoder ---------------------------------------------------------


def test_escpos_encode_has_init_code_page_and_styles() -> None:
    encoder = EscPosEncoder(code_page="cp437", cutter_enabled=False, feed_lines=2)
    data = encoder.encode(
        [
            PrintLine("Hello", align="center", bold=True, double_height=True),
            PrintLine("World"),
        ]
    )
    assert data.startswith(b"\x1b\x40")
    assert b"\x1b\x74\x00" in data
    assert b"\x1b\x61\x01" in data
    assert b"\x1b\x45\x01" in data
    assert b"\x1b\x45\x00" in data
    assert b"\x1d\x21\x01" in data
    assert b"\x1d\x21\x00" in data
    assert b"Hello\n" in data
    assert b"\x1b\x61\x00World\n" in data
    assert data.endswith(b"\x1b\x64\x02")
    assert b"\x1d\x56" not in data


def test_escpos_cut_is_optional_and_configurable() -> None:
    data = EscPosEncoder(cutter_enabled=False).encode([PrintLine("x")])
    assert b"\x1d\x56" not in data
    partial = EscPosEncoder(cutter_enabled=True, cut_mode="partial").encode([PrintLine("x")])
    assert partial.endswith(b"\x1d\x56\x42\x00")
    full = EscPosEncoder(cutter_enabled=True, cut_mode="full").encode([PrintLine("x")])
    assert full.endswith(b"\x1d\x56\x00")


def test_escpos_rejects_unknown_code_page() -> None:
    with pytest.raises(InvalidInputError):
        EscPosEncoder(code_page="cp9999")


def test_escpos_code_page_command_changes_with_setting() -> None:
    data = EscPosEncoder(code_page="cp1252").encode([PrintLine("Ok")])
    assert b"\x1b\x74\x10" in data


def test_sanitize_handles_rupee_and_unsupported_characters() -> None:
    assert sanitize_text("\u20b9 500 \u2013 cash", "cp437") == "INR 500 - cash"
    assert sanitize_text("A\u2603B", "cp437") == "A?B"
    assert sanitize_text("\u010caj", "cp437") == "Caj"
    result = sanitize_text("\u0939\u093f\u0902\u0926\u0940", "cp437")
    assert result == "?????"
    result.encode("cp437")


# --- Receipt formatting ------------------------------------------------------


def test_receipt_contains_header_customer_items_and_footer() -> None:
    rows = _receipt_lines()
    text = receipt.receipt_text(rows)
    assert "Shree Medicals" in text
    assert "12 Main Road" in text
    assert "Hyderabad Telangana 500001" in text
    assert "Phone: 04012345678" in text
    assert "GSTIN: 36ABCDE1234F1Z5" in text
    assert "Drug Licence: RL-TS-123" in text
    assert "TAX INVOICE" in text
    assert "Bill No:" in text and "INV-0001" in text
    assert "24/12/2026" in text
    assert "Customer: Ravi Kumar" in text
    assert "Phone: 9999999999" in text
    assert "Prescriber: Dr Rao (TS-12345)" in text
    assert "Paracetamol 500mg Tablet" in text
    assert "Batch: B-1" in text
    assert "Exp: 06/27" in text
    assert "HSN: 30049099" in text
    assert "GST:" in text and "12%" in text
    assert "Qty: 2 Rate: INR 150.00" in text
    assert "Discount: INR 20.00" in text
    assert "Line total: INR 280.00" in text
    assert "Items total:" in text and "INR 300.00" in text
    assert "Discount:" in text and "- INR 20.00" in text
    assert "Taxable value:" in text and "INR 250.00" in text
    assert "CGST (incl.):" in text and "INR 15.00" in text
    assert "SGST (incl.):" in text
    assert "TOTAL:" in text and "INR 280.00" in text
    assert "Paid (CASH):" in text
    assert "Pharmacist: pharma1" in text
    assert "Visit again" in text
    assert "Keep this bill for returns and exchanges." in text
    assert max(len(row.text) for row in rows) <= 42


def test_receipt_wraps_long_medicine_and_customer_names() -> None:
    long_name = (
        "Paracetamol Extra Strength 650mg Dispersible Tablet With Vitamin C "
        "and Zinc Combination Pack"
    )
    rows = _receipt_lines(
        invoice=_invoice(customer_name="A Very Long Customer Name " * 3),
        lines=[_line(product_name=long_name)],
    )
    assert max(len(row.text) for row in rows) <= 42
    joined = " ".join(row.text.strip() for row in rows)
    assert "Paracetamol Extra Strength 650mg" in joined
    assert "Combination Pack" in joined
    assert "A Very Long Customer Name" in joined
    wrapped = receipt.wrap_text("X" * 90, 20)
    assert all(len(part) <= 20 for part in wrapped)
    assert "".join(wrapped) == "X" * 90


def test_receipt_handles_empty_optional_customer_fields() -> None:
    rows = _receipt_lines(
        invoice=_invoice(
            customer_name=None,
            customer_phone=None,
            customer_state=None,
            prescriber_name=None,
            prescriber_reg_no=None,
            prescription_ref=None,
            supervisor_username=None,
        )
    )
    text = receipt.receipt_text(rows)
    assert "Customer: Walk-in customer" in text
    assert "Phone: 9999999999" not in text
    assert "State:" not in text
    assert "Prescriber:" not in text
    assert "Pharmacist:" not in text


def test_receipt_decimal_currency_formatting() -> None:
    assert receipt.format_inr(0) == "INR 0.00"
    assert receipt.format_inr(5) == "INR 0.05"
    assert receipt.format_inr(3000) == "INR 30.00"
    assert receipt.format_inr(123456789) == "INR 1234567.89"


def test_receipt_hides_zero_discount_tax_and_shows_igst() -> None:
    no_tax_rows = _receipt_lines(
        invoice=_invoice(
            gross_paise=20000,
            discount_paise=0,
            taxable_paise=20000,
            tax_paise=0,
            cgst_paise=0,
            sgst_paise=0,
            igst_paise=0,
            total_paise=20000,
            paid_paise=20000,
        ),
        lines=[
            _line(
                discount_paise=0,
                gst_rate_basis_points=0,
                total_paise=20000,
            )
        ],
        payments=[],
    )
    text = receipt.receipt_text(no_tax_rows)
    assert "Discount:" not in text
    assert "CGST" not in text
    assert "SGST" not in text
    assert "IGST" not in text
    assert "Taxable value:" not in text
    assert "Paid (CASH):" not in text
    assert "Paid:" in text and "INR 200.00" in text

    igst_rows = _receipt_lines(invoice=_invoice(cgst_paise=0, sgst_paise=0, igst_paise=3000))
    igst_text = receipt.receipt_text(igst_rows)
    assert "IGST (incl.):" in igst_text
    assert "CGST (incl.):" not in igst_text


def test_receipt_respects_chars_per_line_setting() -> None:
    rows = _receipt_lines(printer=PrinterSettings(chars_per_line=32))
    assert max(len(row.text) for row in rows) <= 32
    assert receipt.build_test_receipt(
        printer_name="HPRT TP80",
        width=32,
        now=datetime(2026, 12, 24, 9, 0, tzinfo=UTC),
    )


def test_receipt_shows_credit_balance() -> None:
    rows = _receipt_lines(
        invoice=_invoice(paid_paise=10000, total_paise=28000),
        payments=[_payment(amount=10000)],
    )
    text = receipt.receipt_text(rows)
    assert "Paid (CASH):" in text and "INR 100.00" in text
    assert "Balance (credit):" in text and "INR 180.00" in text


# --- Windows spooler adapter (mocked) ----------------------------------------


def test_spooler_submits_raw_job_and_closes_handles(
    fake_spooler: FakeWin32Print, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("app.printing.spooler._load_win32print", lambda: fake_spooler)
    job_id = spooler.submit_raw_job("HPRT TP80", b"\x1b\x40hello", "Invoice INV-0001")
    assert job_id == 42
    assert fake_spooler.data == b"\x1b\x40hello"
    assert fake_spooler.closed == 1
    assert fake_spooler.ended == 1
    assert fake_spooler.cancelled == []
    assert ("StartDocPrinter", ("Invoice INV-0001", None, "RAW")) in fake_spooler.calls


def test_spooler_failed_write_cancels_job_and_cleans_up(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake = FakeWin32Print(fail_write=True)
    monkeypatch.setattr("app.printing.spooler._load_win32print", lambda: fake)
    with pytest.raises(PrintSubmissionError):
        spooler.submit_raw_job("HPRT TP80", b"hello", "Invoice INV-0001")
    assert fake.cancelled == [(42, 2)]
    assert fake.closed == 1
    assert fake.ended == 1


def test_spooler_missing_printer_has_clear_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake = FakeWin32Print(fail_open=True)
    monkeypatch.setattr("app.printing.spooler._load_win32print", lambda: fake)
    with pytest.raises(PrinterQueueUnavailableError) as info:
        spooler.submit_raw_job("Missing Printer", b"x", "doc")
    assert "Missing Printer" in str(info.value)
    assert "Windows error 1801" in str(info.value)


def test_spooler_lists_queues_and_status(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = FakeWin32Print(status=0, jobs=2)
    monkeypatch.setattr("app.printing.spooler._load_win32print", lambda: fake)
    queues = spooler.list_printer_queues()
    assert [queue.name for queue in queues] == ["HPRT TP80", "Microsoft Print to PDF"]
    assert queues[0].is_default is True
    status = spooler.get_printer_status("HPRT TP80")
    assert status.available is True
    assert status.online is True
    assert status.pending_jobs == 2
    assert status.status_text == "Ready"
    assert fake.closed == 1


def test_spooler_reports_offline_paper_out_and_paused(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake = FakeWin32Print(status=0x80 | 0x10)
    monkeypatch.setattr("app.printing.spooler._load_win32print", lambda: fake)
    status = spooler.get_printer_status("HPRT TP80")
    assert status.online is False
    assert "Offline" in status.status_text
    assert "Paper out" in status.status_text
    assert "Offline" in spooler.blocking_problems(status.status_flags)
    assert "Paused" in spooler.blocking_problems(0x1)


def test_spooler_rejects_non_windows(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.printing.spooler.sys.platform", "linux")
    with pytest.raises(PrinterQueueUnavailableError):
        spooler.list_printer_queues()


# --- Printer API and print-job tracking --------------------------------------


def _sale(client: TestClient, headers: dict[str, str]) -> dict[str, Any]:
    _seed_rate(client, headers)
    response = client.put(
        "/settings/shop_profile",
        json={"shop_name": "Shree Medicals", "state": "Telangana"},
        headers=headers,
    )
    assert response.status_code == 200, response.text
    product = _make_product(client, headers, "Dolo 650", "H")
    _create_batch(client, headers, product["id"], batch_no="B-1", opening=5)
    created = client.post(
        "/sales/invoices",
        json=_payload("sale-1", product["id"], unit_price_paise=3000),
        headers=headers,
    )
    assert created.status_code == 201, created.text
    return dict(created.json())


def _configure_printer(
    client: TestClient,
    headers: dict[str, str],
    **changes: Any,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "invoice_printer": "HPRT TP80",
        "auto_print": True,
        "copies": 1,
        "paper_width_mm": 80,
        "chars_per_line": 48,
    }
    payload.update(changes)
    response = client.put("/printer/settings", json=payload, headers=headers)
    assert response.status_code == 200, response.text
    return dict(response.json())


def test_printer_settings_get_put_and_validation(
    client: TestClient, fake_spooler: FakeWin32Print
) -> None:
    token = _owner_token(client)
    headers = auth_headers(token)
    initial = client.get("/printer/settings", headers=headers)
    assert initial.status_code == 200
    assert initial.json()["auto_print"] is True
    assert initial.json()["paper_width_mm"] == 80
    assert initial.json()["cutter_enabled"] is False

    saved = _configure_printer(client, headers, copies=3, cutter_enabled=False)
    assert saved["invoice_printer"] == "HPRT TP80"
    assert saved["copies"] == 3
    assert saved["code_page"] == "cp437"

    bad_copies = client.put("/printer/settings", json={"copies": 9}, headers=headers)
    assert bad_copies.status_code == 422
    bad_width = client.put("/printer/settings", json={"chars_per_line": 200}, headers=headers)
    assert bad_width.status_code == 422
    bad_code_page = client.put("/printer/settings", json={"code_page": "utf-8"}, headers=headers)
    assert bad_code_page.status_code == 422


def test_printer_queues_and_status_endpoints(
    client: TestClient, fake_spooler: FakeWin32Print
) -> None:
    token = _owner_token(client)
    headers = auth_headers(token)
    no_printer_status = client.get("/printer/status", headers=headers)
    assert no_printer_status.status_code == 200
    assert no_printer_status.json()["configured"] is False
    assert "No invoice printer" in no_printer_status.json()["message"]

    _configure_printer(client, headers)
    queues = client.get("/printer/queues", headers=headers)
    assert queues.status_code == 200
    assert queues.json()[0]["name"] == "HPRT TP80"
    assert queues.json()[0]["is_default"] is True

    fake_spooler.status = 0x10
    status = client.get("/printer/status", headers=headers)
    assert status.status_code == 200
    body = status.json()
    assert body["configured"] is True
    assert body["available"] is True
    assert body["online"] is False
    assert "Paper out" in body["status_text"]
    assert "Paper out" in body["message"]


def test_print_invoice_without_printer_configured_records_failure(
    client: TestClient, fake_spooler: FakeWin32Print
) -> None:
    token = _owner_token(client)
    headers = auth_headers(token)
    invoice = _sale(client, headers)
    response = client.post(f"/sales/invoices/{invoice['id']}/print", json={}, headers=headers)
    assert response.status_code == 422
    assert "No invoice printer is configured" in response.json()["detail"]
    assert fake_spooler.start_doc_calls == 0

    jobs = client.get(f"/sales/invoices/{invoice['id']}/print-jobs", headers=headers)
    assert jobs.status_code == 200
    rows = jobs.json()
    assert len(rows) == 1
    assert rows[0]["status"] == "failed"
    assert rows[0]["attempt"] == 1
    assert rows[0]["windows_job_id"] is None
    assert "No invoice printer is configured" in rows[0]["error_message"]

    still_there = client.get(f"/sales/invoices/{invoice['id']}", headers=headers)
    assert still_there.status_code == 200
    assert still_there.json()["invoice_no"] == invoice["invoice_no"]


def test_print_missing_invoice_returns_404(
    client: TestClient, fake_spooler: FakeWin32Print
) -> None:
    token = _owner_token(client)
    headers = auth_headers(token)
    response = client.post(f"/sales/invoices/{uuid.uuid4()}/print", json={}, headers=headers)
    assert response.status_code == 404


def test_print_invoice_success_and_duplicate_request_protection(
    client: TestClient, fake_spooler: FakeWin32Print
) -> None:
    token = _owner_token(client)
    headers = auth_headers(token)
    invoice = _sale(client, headers)
    _configure_printer(client, headers)

    first = client.post(
        f"/sales/invoices/{invoice['id']}/print",
        json={"request_key": "print-1"},
        headers=headers,
    )
    assert first.status_code == 200, first.text
    body = first.json()
    assert body["status"] == "submitted"
    assert body["windows_job_id"] == 42
    assert body["attempt"] == 1
    assert body["invoice_no"] == invoice["invoice_no"]
    assert body["copies"] == 1
    assert body["error_message"] is None
    assert b"TAX INVOICE" in fake_spooler.data
    assert b"Shree Medicals" in fake_spooler.data
    assert b"INR 30.00" in fake_spooler.data
    assert fake_spooler.start_doc_calls == 1
    assert fake_spooler.closed >= 2

    again = client.post(
        f"/sales/invoices/{invoice['id']}/print",
        json={"request_key": "print-1"},
        headers=headers,
    )
    assert again.status_code == 200
    assert again.json()["id"] == body["id"]
    assert fake_spooler.start_doc_calls == 1

    jobs = client.get(f"/sales/invoices/{invoice['id']}/print-jobs", headers=headers).json()
    assert len(jobs) == 1
    assert jobs[0]["status"] == "submitted"


def test_print_invoice_queue_unavailable_and_offline_then_retry(
    client: TestClient, fake_spooler: FakeWin32Print
) -> None:
    token = _owner_token(client)
    headers = auth_headers(token)
    invoice = _sale(client, headers)
    _configure_printer(client, headers)

    fake_spooler.status = 0x80
    offline = client.post(f"/sales/invoices/{invoice['id']}/print", json={}, headers=headers)
    assert offline.status_code == 503
    assert "not ready" in offline.json()["detail"]
    assert "Offline" in offline.json()["detail"]
    assert fake_spooler.start_doc_calls == 0

    fake_spooler.status = 0
    fake_spooler.fail_open = True
    unavailable = client.post(f"/sales/invoices/{invoice['id']}/print", json={}, headers=headers)
    assert unavailable.status_code == 503
    assert "HPRT TP80" in unavailable.json()["detail"]

    fake_spooler.fail_open = False
    retry = client.post(
        f"/sales/invoices/{invoice['id']}/print",
        json={"request_key": "retry-1"},
        headers=headers,
    )
    assert retry.status_code == 200, retry.text
    assert retry.json()["attempt"] == 3
    assert retry.json()["status"] == "submitted"

    jobs = client.get(f"/sales/invoices/{invoice['id']}/print-jobs", headers=headers).json()
    assert [row["status"] for row in jobs] == ["submitted", "failed", "failed"]
    assert [row["attempt"] for row in jobs] == [3, 2, 1]


def test_print_submission_failure_records_failed_attempt(
    client: TestClient, fake_spooler: FakeWin32Print
) -> None:
    token = _owner_token(client)
    headers = auth_headers(token)
    invoice = _sale(client, headers)
    _configure_printer(client, headers)
    fake_spooler.fail_write = True

    response = client.post(f"/sales/invoices/{invoice['id']}/print", json={}, headers=headers)
    assert response.status_code == 503
    assert "accepted only" in response.json()["detail"]
    jobs = client.get(f"/sales/invoices/{invoice['id']}/print-jobs", headers=headers).json()
    assert jobs[0]["status"] == "failed"
    assert jobs[0]["windows_job_id"] is None
    assert "accepted only" in jobs[0]["error_message"]

    preserved = client.get(f"/sales/invoices/{invoice['id']}", headers=headers)
    assert preserved.status_code == 200


def test_print_invoice_copies_and_invalid_copy_count(
    client: TestClient, fake_spooler: FakeWin32Print
) -> None:
    token = _owner_token(client)
    headers = auth_headers(token)
    invoice = _sale(client, headers)
    _configure_printer(client, headers, copies=2)

    response = client.post(f"/sales/invoices/{invoice['id']}/print", json={}, headers=headers)
    assert response.status_code == 200, response.text
    assert response.json()["copies"] == 2
    assert fake_spooler.data.count(b"TAX INVOICE") == 2

    too_many = client.post(
        f"/sales/invoices/{invoice['id']}/print",
        json={"copies": 9},
        headers=headers,
    )
    assert too_many.status_code == 422
    zero = client.post(
        f"/sales/invoices/{invoice['id']}/print",
        json={"copies": 0},
        headers=headers,
    )
    assert zero.status_code == 422


def test_test_print_and_recent_jobs_history(
    client: TestClient, fake_spooler: FakeWin32Print
) -> None:
    token = _owner_token(client)
    headers = auth_headers(token)
    invoice = _sale(client, headers)
    _configure_printer(client, headers)

    invoice_print = client.post(
        f"/sales/invoices/{invoice['id']}/print",
        json={"request_key": "hist-1"},
        headers=headers,
    )
    assert invoice_print.status_code == 200

    test_response = client.post("/printer/test", headers=headers)
    assert test_response.status_code == 200, test_response.text
    body = test_response.json()
    assert body["status"] == "submitted"
    assert body["invoice_id"] is None
    assert body["windows_job_id"] == 42
    assert b"MEDISTORE TEST RECEIPT" in fake_spooler.data

    history = client.get("/printer/jobs", headers=headers)
    assert history.status_code == 200
    rows = history.json()
    assert len(rows) == 2
    assert {row["invoice_no"] for row in rows} == {invoice["invoice_no"], None}


def test_test_print_without_printer_returns_422_and_records_failure(
    client: TestClient, fake_spooler: FakeWin32Print
) -> None:
    token = _owner_token(client)
    headers = auth_headers(token)
    response = client.post("/printer/test", headers=headers)
    assert response.status_code == 422
    history = client.get("/printer/jobs", headers=headers).json()
    assert len(history) == 1
    assert history[0]["status"] == "failed"
    assert history[0]["invoice_no"] is None


def test_printer_permissions_and_cashier_can_print(
    client: TestClient, fake_spooler: FakeWin32Print
) -> None:
    token = _owner_token(client)
    headers = auth_headers(token)
    invoice = _sale(client, headers)
    _configure_printer(client, headers)
    _create_user(client, token, "cashier1", "Cashier", CASHIER_PASS)
    cashier_token = str(login_json(client, "cashier1", CASHIER_PASS)["token"])
    cashier_headers = auth_headers(cashier_token)

    assert client.get("/printer/queues", headers=cashier_headers).status_code == 403
    assert (
        client.put("/printer/settings", json={"copies": 2}, headers=cashier_headers).status_code
        == 403
    )
    assert client.post("/printer/test", headers=cashier_headers).status_code == 403
    assert client.get("/printer/jobs", headers=cashier_headers).status_code == 403

    printed = client.post(
        f"/sales/invoices/{invoice['id']}/print",
        json={"request_key": "cashier-1"},
        headers=cashier_headers,
    )
    assert printed.status_code == 200, printed.text
    assert printed.json()["status"] == "submitted"
    history = client.get(f"/sales/invoices/{invoice['id']}/print-jobs", headers=cashier_headers)
    assert history.status_code == 200
    assert len(history.json()) == 1
