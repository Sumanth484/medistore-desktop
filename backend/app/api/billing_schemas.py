"""Request and response bodies for sales billing and prescriptions."""

from __future__ import annotations

import uuid
from datetime import date, datetime

from pydantic import BaseModel, Field


class SaleLineRequest(BaseModel):
    product_id: uuid.UUID
    batch_id: uuid.UUID | None = None
    quantity_base: int = Field(ge=1)
    unit_price_paise: int = Field(ge=0)
    discount_paise: int = Field(default=0, ge=0)
    batch_override_reason: str | None = Field(default=None, max_length=200)


class PaymentRequest(BaseModel):
    mode: str = Field(min_length=1, max_length=20)
    amount_paise: int = Field(ge=1)
    reference: str | None = Field(default=None, max_length=60)


class SaleDraftRequest(BaseModel):
    sale_date: date | None = None
    customer_id: uuid.UUID | None = None
    customer_name: str | None = Field(default=None, max_length=120)
    customer_phone: str | None = Field(default=None, max_length=30)
    customer_state: str | None = Field(default=None, max_length=80)
    prescriber_name: str | None = Field(default=None, max_length=120)
    prescriber_reg_no: str | None = Field(default=None, max_length=60)
    prescription_ref: str | None = Field(default=None, max_length=60)
    lines: list[SaleLineRequest] = Field(min_length=1)


class SaleCreateRequest(SaleDraftRequest):
    request_key: str = Field(min_length=1, max_length=64)
    payments: list[PaymentRequest] = Field(default_factory=list)
    supervisor_username: str | None = Field(default=None, max_length=50)
    supervisor_password: str | None = Field(default=None, max_length=200)


class HeldBillRequest(SaleDraftRequest):
    request_key: str = Field(min_length=1, max_length=64)


class BillFinaliseRequest(BaseModel):
    payments: list[PaymentRequest] = Field(default_factory=list)
    supervisor_username: str | None = Field(default=None, max_length=50)
    supervisor_password: str | None = Field(default=None, max_length=200)


class SaleLineOut(BaseModel):
    id: uuid.UUID
    product_id: uuid.UUID
    product_name: str
    batch_id: uuid.UUID
    batch_no: str
    expiry_date: date
    schedule: str | None
    hsn_code: str | None
    quantity_base: int
    mrp_paise: int
    unit_price_paise: int
    discount_paise: int
    gst_rate_basis_points: int
    gross_paise: int
    taxable_paise: int
    tax_paise: int
    cgst_paise: int
    sgst_paise: int
    igst_paise: int
    total_paise: int
    batch_override_reason: str | None


class SalePaymentOut(BaseModel):
    id: uuid.UUID
    mode: str
    amount_paise: int
    reference: str | None


class SaleInvoiceOut(BaseModel):
    id: uuid.UUID
    invoice_no: str | None
    financial_year: str | None
    status: str
    request_key: str
    customer_id: uuid.UUID | None
    sale_date: date
    customer_name: str | None
    customer_phone: str | None
    customer_state: str | None
    prescriber_name: str | None
    prescriber_reg_no: str | None
    prescription_ref: str | None
    inter_state: bool
    gross_paise: int
    discount_paise: int
    taxable_paise: int
    tax_paise: int
    cgst_paise: int
    sgst_paise: int
    igst_paise: int
    total_paise: int
    paid_paise: int
    supervisor_username: str | None
    finalised_at: datetime | None
    lines: list[SaleLineOut]
    payments: list[SalePaymentOut]


class H1RegisterRowOut(BaseModel):
    invoice_id: uuid.UUID
    invoice_no: str
    sale_date: date
    product_name: str
    batch_no: str
    expiry_date: date
    quantity_base: int
    patient_name: str | None
    prescriber_name: str | None
    prescriber_reg_no: str | None


class SaleReturnLineRequest(BaseModel):
    invoice_line_id: uuid.UUID
    quantity_base: int = Field(ge=1)
    restock: bool = True


class SaleReturnCreateRequest(BaseModel):
    request_key: str = Field(min_length=1, max_length=64)
    invoice_id: uuid.UUID
    return_date: date | None = None
    reason: str = Field(min_length=1, max_length=200)
    refund_mode: str = Field(min_length=1, max_length=20)
    refund_reference: str | None = Field(default=None, max_length=60)
    lines: list[SaleReturnLineRequest] = Field(min_length=1)


class SaleReturnLineOut(BaseModel):
    id: uuid.UUID
    invoice_line_id: uuid.UUID
    product_id: uuid.UUID
    product_name: str
    batch_id: uuid.UUID
    batch_no: str
    quantity_base: int
    restock: bool
    gst_rate_basis_points: int
    taxable_paise: int
    tax_paise: int
    cgst_paise: int
    sgst_paise: int
    igst_paise: int
    total_paise: int


class SaleReturnOut(BaseModel):
    id: uuid.UUID
    credit_note_no: str
    financial_year: str
    request_key: str
    invoice_id: uuid.UUID
    invoice_no: str
    return_date: date
    reason: str
    refund_mode: str
    refund_reference: str | None
    taxable_paise: int
    tax_paise: int
    cgst_paise: int
    sgst_paise: int
    igst_paise: int
    total_paise: int
    lines: list[SaleReturnLineOut]
