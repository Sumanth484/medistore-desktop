"""Pydantic request and response models for printer configuration and print jobs."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class PrinterQueueOut(BaseModel):
    name: str
    port_name: str
    status_flags: int
    status_text: str
    is_default: bool


class PrinterStatusOut(BaseModel):
    configured: bool
    printer_name: str
    available: bool
    online: bool
    status_text: str
    pending_jobs: int
    message: str


class PrinterSettingsUpdate(BaseModel):
    """Partial update of the existing printers settings group."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    invoice_printer: str | None = Field(default=None, max_length=120)
    paper_width_mm: int | None = Field(default=None, ge=58, le=112)
    chars_per_line: int | None = Field(default=None, ge=24, le=64)
    auto_print: bool | None = None
    copies: int | None = Field(default=None, ge=1, le=5)
    cutter_enabled: bool | None = None
    cut_mode: Literal["partial", "full"] | None = None
    code_page: Literal["cp437", "cp850", "cp858", "cp1252"] | None = None
    feed_lines: int | None = Field(default=None, ge=0, le=10)


class InvoicePrintRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    copies: int | None = Field(default=None, ge=1, le=5)
    request_key: str | None = Field(default=None, min_length=1, max_length=64)


class PrintJobOut(BaseModel):
    id: uuid.UUID
    invoice_id: uuid.UUID | None
    invoice_no: str | None
    windows_job_id: int | None
    status: Literal["submitted", "failed"]
    attempt: int
    copies: int
    error_message: str | None
    created_at: datetime
