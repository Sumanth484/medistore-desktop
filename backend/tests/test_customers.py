import uuid
from datetime import date

import pytest
from sqlalchemy.orm import Session

from app.audit.service import Actor
from app.db.models import Batch, Product, SaleInvoice, TaxRate
from app.domain.billing import (
    BillDraft,
    PaymentInput,
    SaleLineInput,
    create_and_finalise_bill,
    sale_invoice_lines,
)
from app.domain.credit import customer_balance
from app.domain.customers import (
    create_customer,
    customer_ageing,
    customer_ledger_entries,
    record_customer_payment,
    update_customer,
)
from app.domain.errors import InvalidInputError
from app.domain.permissions import PERM_BILL_SALES
from app.domain.returns import ReturnLineInput, post_sale_return
from app.domain.stock import create_batch

ACTOR = Actor(user_id=None, username="tester")
PERMS = frozenset({PERM_BILL_SALES})


def _seed_product(session: Session, opening: int = 10) -> tuple[Product, Batch]:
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
    batch = create_batch(
        session,
        product_id=product.id,
        batch_no="B-1",
        expiry_date=date(2027, 6, 30),
        mrp_paise=2000,
        opening_qty_base=opening,
        actor=ACTOR,
    )
    return product, batch


def _sell(
    session: Session,
    product_id: uuid.UUID,
    *,
    request_key: str,
    quantity: int = 1,
    payments: list[PaymentInput] | None = None,
    customer_id: uuid.UUID | None = None,
    sale_date: date = date(2026, 12, 18),
) -> SaleInvoice:
    return create_and_finalise_bill(
        session,
        BillDraft(
            sale_date=sale_date,
            customer_id=customer_id,
            lines=[
                SaleLineInput(
                    product_id=product_id,
                    quantity_base=quantity,
                    unit_price_paise=1000,
                )
            ],
        ),
        request_key=request_key,
        payments=payments or [],
        actor=ACTOR,
        role_name="Owner",
        permissions=PERMS,
    )


def test_customer_credit_sale_limit_collection_and_refund(db_session: Session) -> None:
    product, batch = _seed_product(db_session)
    customer = create_customer(
        db_session,
        name="Ravi Kumar",
        phone="9876543210",
        credit_limit_paise=5000,
        actor=ACTOR,
    )
    assert customer.credit_limit_paise == 5000
    with pytest.raises(InvalidInputError):
        create_customer(db_session, name="Ravi Again", phone="9876543210", actor=ACTOR)
    updated = update_customer(
        db_session, customer.id, name="Ravi K", credit_limit_paise=5000, actor=ACTOR
    )
    assert updated.name == "Ravi K"

    first = _sell(
        db_session,
        product.id,
        request_key="sale-1",
        quantity=2,
        payments=[PaymentInput(mode="cash", amount_paise=500)],
        customer_id=customer.id,
    )
    assert first.paid_paise == 500
    assert first.total_paise == 2000
    assert customer_balance(db_session, customer.id) == 1500
    db_session.refresh(batch)
    assert batch.qty_on_hand == 8

    second = _sell(
        db_session,
        product.id,
        request_key="sale-2",
        quantity=1,
        customer_id=customer.id,
    )
    assert second.invoice_no == "0002"
    assert customer_balance(db_session, customer.id) == 2500
    db_session.refresh(batch)
    assert batch.qty_on_hand == 7

    with pytest.raises(InvalidInputError):
        _sell(
            db_session,
            product.id,
            request_key="sale-over-limit",
            quantity=4,
            customer_id=customer.id,
        )
    assert customer_balance(db_session, customer.id) == 2500
    db_session.refresh(batch)
    assert batch.qty_on_hand == 7

    with pytest.raises(InvalidInputError):
        _sell(db_session, product.id, request_key="sale-no-customer", quantity=1)

    paid = _sell(
        db_session,
        product.id,
        request_key="sale-paid",
        quantity=1,
        payments=[PaymentInput(mode="cash", amount_paise=1000)],
        customer_id=customer.id,
    )
    assert paid.invoice_no == "0003"
    assert paid.paid_paise == 1000
    assert customer_balance(db_session, customer.id) == 2500

    payment = record_customer_payment(
        db_session,
        customer_id=customer.id,
        amount_paise=1500,
        received_on=date(2026, 12, 15),
        mode="cash",
        actor=ACTOR,
    )
    assert payment.amount_paise == 1500
    assert customer_balance(db_session, customer.id) == 1000
    with pytest.raises(InvalidInputError):
        record_customer_payment(
            db_session,
            customer_id=customer.id,
            amount_paise=5000,
            received_on=date(2026, 12, 15),
            mode="cash",
            actor=ACTOR,
        )

    first_line = sale_invoice_lines(db_session, first.id)[0]
    credit_return = post_sale_return(
        db_session,
        request_key="return-credit-1",
        invoice_id=first.id,
        return_date=date(2026, 12, 19),
        reason="Damaged",
        refund_mode="credit",
        lines=[ReturnLineInput(invoice_line_id=first_line.id, quantity_base=1, restock=True)],
        actor=ACTOR,
    )
    assert credit_return.total_paise == 1000
    assert credit_return.refund_mode == "credit"
    assert customer_balance(db_session, customer.id) == 0

    second_line = sale_invoice_lines(db_session, second.id)[0]
    with pytest.raises(InvalidInputError):
        post_sale_return(
            db_session,
            request_key="return-credit-2",
            invoice_id=second.id,
            return_date=date(2026, 12, 19),
            reason="More than dues",
            refund_mode="credit",
            lines=[ReturnLineInput(invoice_line_id=second_line.id, quantity_base=1)],
            actor=ACTOR,
        )
    assert customer_balance(db_session, customer.id) == 0
    entries = customer_ledger_entries(db_session, customer.id)
    assert [entry.entry_type for entry in entries] == ["return", "collection", "sale", "sale"]
    assert [entry.amount_paise for entry in entries] == [-1000, -1500, 1000, 1500]
    assert [entry.balance_after for entry in entries] == [0, 1000, 2500, 1500]


def test_customer_ageing_buckets(db_session: Session) -> None:
    product, _batch = _seed_product(db_session, opening=20)
    customer = create_customer(
        db_session,
        name="Meena",
        phone="9876500001",
        credit_limit_paise=50000,
        actor=ACTOR,
    )
    dates = {
        "inv-a": date(2026, 7, 1),
        "inv-b": date(2026, 9, 20),
        "inv-c": date(2026, 11, 1),
        "inv-d": date(2026, 12, 5),
    }
    for index, (key, sale_date) in enumerate(dates.items()):
        _sell(
            db_session,
            product.id,
            request_key=key,
            quantity=1,
            payments=[PaymentInput(mode="cash", amount_paise=200)] if index == 3 else [],
            customer_id=customer.id,
            sale_date=sale_date,
        )
    assert customer_balance(db_session, customer.id) == 3800
    record_customer_payment(
        db_session,
        customer_id=customer.id,
        amount_paise=500,
        received_on=date(2026, 12, 10),
        mode="cash",
        actor=ACTOR,
    )
    rows = customer_ageing(db_session, as_of=date(2026, 12, 18))
    assert len(rows) == 1
    row = rows[0]
    assert row.customer_name == "Meena"
    assert row.phone == "9876500001"
    assert row.outstanding_paise == 3300
    assert row.over_90_paise == 500
    assert row.days_61_90_paise == 1000
    assert row.days_31_60_paise == 1000
    assert row.current_paise == 800
    assert customer_balance(db_session, customer.id) == 3300
