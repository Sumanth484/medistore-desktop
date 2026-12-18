import uuid
from datetime import date

import pytest
from sqlalchemy.orm import Session

from app.audit.service import Actor
from app.db.models import Product, SaleInvoice, TaxRate
from app.domain.billing import (
    BillDraft,
    PaymentInput,
    SaleLineInput,
    create_and_finalise_bill,
    sale_invoice_lines,
)
from app.domain.cash_shifts import (
    close_shift,
    current_open_shift,
    list_shifts,
    open_shift,
    record_cash_movement,
    shift_report,
)
from app.domain.errors import InvalidInputError, NotFoundError
from app.domain.permissions import PERM_BILL_SALES
from app.domain.returns import ReturnLineInput, post_sale_return
from app.domain.stock import create_batch

ACTOR = Actor(user_id=None, username="tester")
PERMS = frozenset({PERM_BILL_SALES})


def _seed_product(session: Session, opening: int = 10) -> Product:
    session.add(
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
    session.add(product)
    session.commit()
    create_batch(
        session,
        product_id=product.id,
        batch_no="B-1",
        expiry_date=date(2027, 6, 30),
        mrp_paise=3000,
        opening_qty_base=opening,
        actor=ACTOR,
    )
    return product


def _sell(
    session: Session,
    product_id: uuid.UUID,
    *,
    request_key: str,
    payment_mode: str = "cash",
) -> SaleInvoice:
    return create_and_finalise_bill(
        session,
        BillDraft(
            sale_date=date(2026, 12, 18),
            lines=[SaleLineInput(product_id=product_id, quantity_base=1, unit_price_paise=3000)],
        ),
        request_key=request_key,
        payments=[PaymentInput(mode=payment_mode, amount_paise=3000)],
        actor=ACTOR,
        role_name="Owner",
        permissions=PERMS,
    )


def test_shift_open_close_and_totals(db_session: Session) -> None:
    product = _seed_product(db_session)
    shift = open_shift(db_session, counter_name="Main", opening_float_paise=5000, actor=ACTOR)
    assert shift.status == "open"
    with pytest.raises(InvalidInputError):
        open_shift(db_session, counter_name="main", opening_float_paise=0, actor=ACTOR)

    cash_sale = _sell(db_session, product.id, request_key="sale-cash", payment_mode="cash")
    upi_sale = _sell(db_session, product.id, request_key="sale-upi", payment_mode="upi")

    expense = record_cash_movement(
        db_session,
        shift_id=shift.id,
        movement_type="expense",
        amount_paise=500,
        reason="Cleaning",
        actor=ACTOR,
    )
    assert expense.amount_paise == 500
    record_cash_movement(
        db_session,
        shift_id=shift.id,
        movement_type="withdrawal",
        amount_paise=1000,
        reason="Owner draw",
        actor=ACTOR,
    )
    with pytest.raises(InvalidInputError):
        record_cash_movement(
            db_session,
            shift_id=shift.id,
            movement_type="deposit",
            amount_paise=100,
            reason="Wrong type",
            actor=ACTOR,
        )
    with pytest.raises(InvalidInputError):
        record_cash_movement(
            db_session,
            shift_id=shift.id,
            movement_type="expense",
            amount_paise=0,
            reason="Zero",
            actor=ACTOR,
        )

    cash_line = sale_invoice_lines(db_session, cash_sale.id)[0]
    post_sale_return(
        db_session,
        request_key="return-cash-1",
        invoice_id=cash_sale.id,
        return_date=date(2026, 12, 19),
        reason="Returned",
        refund_mode="cash",
        lines=[ReturnLineInput(invoice_line_id=cash_line.id, quantity_base=1, restock=True)],
        actor=ACTOR,
    )
    upi_line = sale_invoice_lines(db_session, upi_sale.id)[0]
    post_sale_return(
        db_session,
        request_key="return-upi-1",
        invoice_id=upi_sale.id,
        return_date=date(2026, 12, 19),
        reason="Returned",
        refund_mode="upi",
        lines=[ReturnLineInput(invoice_line_id=upi_line.id, quantity_base=1, restock=True)],
        actor=ACTOR,
    )

    report = shift_report(db_session, shift)
    assert report.cash_sales_paise == 3000
    assert report.cash_refunds_paise == 3000
    assert report.expenses_paise == 500
    assert report.withdrawals_paise == 1000
    assert report.expected_cash_paise is None

    with pytest.raises(InvalidInputError):
        close_shift(db_session, shift.id, counted_cash_paise=3400, actor=ACTOR)
    closed = close_shift(
        db_session,
        shift.id,
        counted_cash_paise=3400,
        closing_note="Short by 100",
        actor=ACTOR,
    )
    assert closed.status == "closed"
    assert closed.expected_cash_paise == 3500
    assert closed.counted_cash_paise == 3400
    assert closed.difference_paise == -100
    assert closed.closing_note == "Short by 100"
    closed_report = shift_report(db_session, closed)
    assert closed_report.expected_cash_paise == 3500
    assert closed_report.cash_sales_paise == 3000
    assert closed_report.cash_refunds_paise == 3000

    with pytest.raises(InvalidInputError):
        record_cash_movement(
            db_session,
            shift_id=shift.id,
            movement_type="expense",
            amount_paise=100,
            reason="After close",
            actor=ACTOR,
        )
    with pytest.raises(InvalidInputError):
        close_shift(db_session, shift.id, counted_cash_paise=3500, actor=ACTOR)

    reopened = open_shift(db_session, counter_name="Main", opening_float_paise=0, actor=ACTOR)
    assert reopened.id != shift.id
    assert reopened.status == "open"


def test_current_open_shift_and_list(db_session: Session) -> None:
    main = open_shift(db_session, counter_name="Main", opening_float_paise=0, actor=ACTOR)
    second = open_shift(db_session, counter_name="Counter 2", opening_float_paise=1000, actor=ACTOR)
    assert current_open_shift(db_session).id == main.id
    assert current_open_shift(db_session, "counter 2").id == second.id
    with pytest.raises(NotFoundError):
        current_open_shift(db_session, "Counter 9")
    open_rows = list_shifts(db_session, status="open")
    assert {row.id for row in open_rows} == {main.id, second.id}
    assert list_shifts(db_session, status="closed") == []
    with pytest.raises(InvalidInputError):
        list_shifts(db_session, status="bad")

    closed = close_shift(db_session, second.id, counted_cash_paise=1000, actor=ACTOR)
    assert closed.difference_paise == 0
    assert closed.closing_note is None
    assert [row.id for row in list_shifts(db_session, status="closed")] == [second.id]
    assert [row.id for row in list_shifts(db_session, status="open")] == [main.id]
