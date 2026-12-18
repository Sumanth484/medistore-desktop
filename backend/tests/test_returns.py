from datetime import date

import pytest
from sqlalchemy.orm import Session

from app.audit.service import Actor
from app.db.models import Product, TaxRate
from app.domain.billing import (
    BillDraft,
    PaymentInput,
    SaleLineInput,
    create_and_finalise_bill,
    sale_invoice_lines,
)
from app.domain.errors import InvalidInputError
from app.domain.permissions import PERM_BILL_SALES
from app.domain.returns import ReturnLineInput, post_sale_return
from app.domain.stock import create_batch

ACTOR = Actor(user_id=None, username="tester")


def test_return_against_invoice_line_and_restock(db_session: Session) -> None:
    db_session.add(
        TaxRate(
            name="GST 12%",
            rate_basis_points=1200,
            effective_from=date(2020, 1, 1),
            effective_to=None,
        )
    )
    product = Product(
        name="Bandage",
        product_type="other",
        base_unit="piece",
        gst_rate_basis_points=1200,
    )
    db_session.add(product)
    db_session.commit()
    batch = create_batch(
        db_session,
        product_id=product.id,
        batch_no="B-1",
        expiry_date=date(2027, 6, 30),
        mrp_paise=2000,
        opening_qty_base=5,
        actor=ACTOR,
    )
    invoice = create_and_finalise_bill(
        db_session,
        BillDraft(
            sale_date=date(2026, 12, 18),
            lines=[SaleLineInput(product_id=product.id, quantity_base=3, unit_price_paise=1000)],
        ),
        request_key="sale-key-1",
        payments=[PaymentInput(mode="cash", amount_paise=3000)],
        actor=ACTOR,
        role_name="Owner",
        permissions=frozenset({PERM_BILL_SALES}),
    )
    assert invoice.total_paise == 3000
    db_session.refresh(batch)
    assert batch.qty_on_hand == 2

    line = sale_invoice_lines(db_session, invoice.id)[0]
    line_id = line.id
    first = post_sale_return(
        db_session,
        request_key="return-key-1",
        invoice_id=invoice.id,
        return_date=date(2026, 12, 20),
        reason="Customer changed mind",
        refund_mode="cash",
        lines=[ReturnLineInput(invoice_line_id=line_id, quantity_base=1, restock=True)],
        actor=ACTOR,
    )
    assert first.credit_note_no == "0001"
    assert first.financial_year == "2026-27"
    assert first.total_paise == 1000
    assert first.taxable_paise == 893
    assert first.tax_paise == 107
    assert first.cgst_paise == 53
    assert first.sgst_paise == 54
    db_session.refresh(batch)
    assert batch.qty_on_hand == 3

    replay = post_sale_return(
        db_session,
        request_key="return-key-1",
        invoice_id=invoice.id,
        return_date=date(2026, 12, 20),
        reason="Customer changed mind",
        refund_mode="cash",
        lines=[ReturnLineInput(invoice_line_id=line_id, quantity_base=1, restock=True)],
        actor=ACTOR,
    )
    assert replay.id == first.id
    db_session.refresh(batch)
    assert batch.qty_on_hand == 3

    second = post_sale_return(
        db_session,
        request_key="return-key-2",
        invoice_id=invoice.id,
        return_date=date(2026, 12, 21),
        reason="Damaged pack",
        refund_mode="upi",
        lines=[ReturnLineInput(invoice_line_id=line_id, quantity_base=2, restock=False)],
        actor=ACTOR,
    )
    assert second.total_paise == 2000
    assert second.taxable_paise == 1786
    assert second.tax_paise == 214
    db_session.refresh(batch)
    assert batch.qty_on_hand == 3

    with pytest.raises(InvalidInputError):
        post_sale_return(
            db_session,
            request_key="return-key-3",
            invoice_id=invoice.id,
            return_date=date(2026, 12, 22),
            reason="Too many",
            refund_mode="cash",
            lines=[ReturnLineInput(invoice_line_id=line_id, quantity_base=1)],
            actor=ACTOR,
        )
    with pytest.raises(InvalidInputError):
        post_sale_return(
            db_session,
            request_key="return-key-4",
            invoice_id=invoice.id,
            return_date=date(2026, 12, 1),
            reason="Before sale",
            refund_mode="cash",
            lines=[ReturnLineInput(invoice_line_id=line_id, quantity_base=1)],
            actor=ACTOR,
        )
