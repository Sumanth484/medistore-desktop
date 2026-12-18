import uuid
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
    create_held_bill,
    discard_held_bill,
    discount_limit_basis_points,
    finalise_bill,
    update_held_bill,
)
from app.domain.errors import InvalidInputError
from app.domain.permissions import (
    PERM_BILL_SALES,
    PERM_DISCOUNT_ABOVE_LIMIT,
    PERM_SELL_SCHEDULED,
)
from app.domain.stock import create_batch

ACTOR = Actor(user_id=None, username="tester")


def test_discount_limit_by_role_and_permission() -> None:
    assert discount_limit_basis_points("Owner", frozenset({PERM_BILL_SALES})) is None
    assert discount_limit_basis_points("Cashier", frozenset({PERM_BILL_SALES})) == 1000
    assert discount_limit_basis_points("Pharmacist", frozenset({PERM_BILL_SALES})) == 2000
    assert discount_limit_basis_points("Custom", frozenset({PERM_BILL_SALES})) == 1000
    assert (
        discount_limit_basis_points(
            "Cashier", frozenset({PERM_BILL_SALES, PERM_DISCOUNT_ABOVE_LIMIT})
        )
        is None
    )
    assert discount_limit_basis_points("Pharmacist", frozenset({PERM_SELL_SCHEDULED})) == 2000


def _draft(product_id: uuid.UUID, quantity: int = 2) -> BillDraft:
    return BillDraft(
        sale_date=date(2026, 12, 18),
        lines=[
            SaleLineInput(
                product_id=product_id,
                quantity_base=quantity,
                unit_price_paise=3000,
            )
        ],
    )


def test_held_bill_finalise_stock_and_idempotency(db_session: Session) -> None:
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
        mrp_paise=3000,
        opening_qty_base=5,
        actor=ACTOR,
    )

    draft = _draft(product.id, quantity=2)
    held = create_held_bill(db_session, draft, request_key="hold-key-1", actor=ACTOR)
    assert held.status == "held"
    assert held.invoice_no is None
    assert held.total_paise == 6000
    assert held.taxable_paise == 5357
    assert held.tax_paise == 643
    assert held.cgst_paise == 321
    assert held.sgst_paise == 322
    replay = create_held_bill(db_session, draft, request_key="hold-key-1", actor=ACTOR)
    assert replay.id == held.id

    updated = update_held_bill(db_session, held.id, _draft(product.id, quantity=1), actor=ACTOR)
    assert updated.total_paise == 3000
    assert updated.taxable_paise == 2679
    assert updated.tax_paise == 321
    assert updated.cgst_paise == 160
    assert updated.sgst_paise == 161

    finalised = finalise_bill(
        db_session,
        held.id,
        payments=[PaymentInput(mode="cash", amount_paise=3000)],
        actor=ACTOR,
        role_name="Owner",
        permissions=frozenset({PERM_BILL_SALES}),
    )
    assert finalised.status == "finalised"
    assert finalised.invoice_no == "0001"
    assert finalised.financial_year == "2026-27"
    db_session.refresh(batch)
    assert batch.qty_on_hand == 4

    again = finalise_bill(
        db_session,
        held.id,
        payments=[],
        actor=ACTOR,
        role_name="Owner",
        permissions=frozenset({PERM_BILL_SALES}),
    )
    assert again.id == finalised.id
    db_session.refresh(batch)
    assert batch.qty_on_hand == 4

    with pytest.raises(InvalidInputError):
        update_held_bill(db_session, held.id, draft, actor=ACTOR)
    with pytest.raises(InvalidInputError):
        discard_held_bill(db_session, held.id, actor=ACTOR)

    direct_draft = _draft(product.id, quantity=1)
    first = create_and_finalise_bill(
        db_session,
        direct_draft,
        request_key="sale-key-2",
        payments=[PaymentInput(mode="cash", amount_paise=3000)],
        actor=ACTOR,
        role_name="Owner",
        permissions=frozenset({PERM_BILL_SALES}),
    )
    second = create_and_finalise_bill(
        db_session,
        direct_draft,
        request_key="sale-key-2",
        payments=[PaymentInput(mode="cash", amount_paise=3000)],
        actor=ACTOR,
        role_name="Owner",
        permissions=frozenset({PERM_BILL_SALES}),
    )
    assert second.id == first.id
    assert first.invoice_no == "0002"
    db_session.refresh(batch)
    assert batch.qty_on_hand == 3

    extra = create_held_bill(
        db_session, _draft(product.id, quantity=1), request_key="hold-key-3", actor=ACTOR
    )
    discard_held_bill(db_session, extra.id, actor=ACTOR)
    assert db_session.get(Product, product.id) is not None
