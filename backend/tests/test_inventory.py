import json
import uuid
from datetime import date

import pytest
from sqlalchemy.orm import Session

from app.audit.service import (
    ACTION_STOCK_ADJUSTED,
    Actor,
    list_audit_entries,
    verify_audit_chain,
)
from app.domain.auth import create_first_owner
from app.domain.billing import (
    BillDraft,
    PaymentInput,
    SaleLineInput,
    create_and_finalise_bill,
)
from app.domain.catalogue import create_product
from app.domain.errors import InvalidInputError
from app.domain.permissions import PERM_BILL_SALES
from app.domain.purchases import PurchaseLineInput, create_supplier, post_purchase_invoice
from app.domain.recall import batch_recall
from app.domain.stock import (
    adjust_stock,
    adjustment_value,
    create_batch,
    get_batch,
    list_ledger,
    quarantine_batch,
    release_batch,
)
from app.domain.stock_counts import (
    CountLineInput,
    create_stock_count,
    list_stock_counts,
    reconcile_stock_count,
    review_stock_count,
    stock_count_difference_value,
    stock_count_lines,
    update_stock_count_counts,
)
from app.domain.tax_rates import create_tax_rate

PASSWORD = "strong-pass-1"
EXPIRY = date(2027, 6, 30)
PERMS = frozenset({PERM_BILL_SALES})


def _setup(db_session: Session) -> tuple[Actor, uuid.UUID]:
    owner = create_first_owner(db_session, "owner", "Shop Owner", PASSWORD)
    actor = Actor(user_id=owner.id, username=owner.username)
    create_tax_rate(
        db_session,
        name="GST 12%",
        rate_basis_points=1200,
        effective_from=date(2020, 1, 1),
        actor=actor,
    )
    product = create_product(
        db_session,
        name="Bandage Roll",
        product_type="other",
        base_unit="piece",
        gst_rate_basis_points=1200,
        hsn_code="4015",
        pack_units=[],
        actor=actor,
    )
    return actor, product.id


def _batch(
    db_session: Session,
    actor: Actor,
    product_id: uuid.UUID,
    *,
    batch_no: str = "B-1",
    expiry: date = EXPIRY,
    opening: int = 20,
    rack: str | None = "R1",
) -> uuid.UUID:
    batch = create_batch(
        db_session,
        product_id=product_id,
        batch_no=batch_no,
        expiry_date=expiry,
        mrp_paise=3000,
        purchase_rate_paise=1800,
        opening_qty_base=opening,
        rack=rack,
        actor=actor,
    )
    return batch.id


def _draft(
    product_id: uuid.UUID, *, quantity: int = 1, batch_id: uuid.UUID | None = None
) -> BillDraft:
    return BillDraft(
        sale_date=date(2026, 12, 18),
        lines=[
            SaleLineInput(
                product_id=product_id,
                quantity_base=quantity,
                unit_price_paise=3000,
                batch_id=batch_id,
                batch_override_reason="Test override" if batch_id is not None else None,
            )
        ],
    )


def test_adjustment_reason_code_and_quarantine(db_session: Session) -> None:
    actor, product_id = _setup(db_session)
    batch_id = _batch(db_session, actor, product_id)
    batch = get_batch(db_session, batch_id)
    assert batch.rack == "R1"
    assert batch.is_quarantined is False

    entry = adjust_stock(
        db_session,
        batch_id=batch_id,
        quantity_delta=-2,
        reason="Torn strip",
        reason_code="damage",
        actor=actor,
    )
    assert entry.movement_type == "adjustment_out"
    assert entry.balance_after == 18
    audit = list_audit_entries(db_session)
    assert audit[0].action == ACTION_STOCK_ADJUSTED
    detail = json.loads(audit[0].detail or "{}")
    assert detail["reason_code"] == "damage"
    with pytest.raises(InvalidInputError):
        adjust_stock(
            db_session,
            batch_id=batch_id,
            quantity_delta=-1,
            reason="Bad code",
            reason_code="unknown",
            actor=actor,
        )
    assert adjustment_value(db_session, batch_id, -10) == 18000

    quarantined = quarantine_batch(db_session, batch_id, reason="Suspected damage", actor=actor)
    assert quarantined.is_quarantined is True
    assert quarantined.quarantine_reason == "Suspected damage"
    assert quarantined.quarantined_at is not None
    with pytest.raises(InvalidInputError):
        quarantine_batch(db_session, batch_id, reason="Again", actor=actor)

    with pytest.raises(InvalidInputError, match="quarantined"):
        create_and_finalise_bill(
            db_session,
            _draft(product_id, batch_id=batch_id),
            request_key="quarantine-sale-1",
            payments=[PaymentInput(mode="cash", amount_paise=3000)],
            actor=actor,
            role_name="Owner",
            permissions=PERMS,
        )
    with pytest.raises(InvalidInputError):
        create_and_finalise_bill(
            db_session,
            _draft(product_id),
            request_key="quarantine-sale-2",
            payments=[PaymentInput(mode="cash", amount_paise=3000)],
            actor=actor,
            role_name="Owner",
            permissions=PERMS,
        )
    assert get_batch(db_session, batch_id).qty_on_hand == 18

    released = release_batch(db_session, batch_id, note="Checked by supplier", actor=actor)
    assert released.is_quarantined is False
    assert released.quarantine_reason is None
    assert released.quarantined_at is None
    with pytest.raises(InvalidInputError):
        release_batch(db_session, batch_id, actor=actor)

    create_and_finalise_bill(
        db_session,
        _draft(product_id),
        request_key="quarantine-sale-3",
        payments=[PaymentInput(mode="cash", amount_paise=3000)],
        actor=actor,
        role_name="Owner",
        permissions=PERMS,
    )
    assert get_batch(db_session, batch_id).qty_on_hand == 17
    assert verify_audit_chain(db_session).valid is True


def test_stock_count_flow(db_session: Session) -> None:
    actor, product_id = _setup(db_session)
    first_id = _batch(db_session, actor, product_id, batch_no="B-1", opening=20, rack="R1")
    second_id = _batch(
        db_session,
        actor,
        product_id,
        batch_no="B-2",
        expiry=date(2027, 7, 31),
        opening=5,
        rack="R1",
    )
    _batch(db_session, actor, product_id, batch_no="B-3", opening=7, rack="R2")

    count = create_stock_count(db_session, rack="R1", note="Evening count", actor=actor)
    assert count.status == "draft"
    lines = stock_count_lines(db_session, count.id)
    assert [line.batch_id for line in lines] == [first_id, second_id]
    assert [line.system_qty_base for line in lines] == [20, 5]
    with pytest.raises(InvalidInputError):
        create_stock_count(db_session, rack="R9", actor=actor)

    updated = update_stock_count_counts(
        db_session,
        count.id,
        [
            CountLineInput(line_id=lines[0].id, counted_qty_base=18),
            CountLineInput(line_id=lines[1].id, counted_qty_base=7),
        ],
        actor=actor,
    )
    assert updated.counted_by == actor.user_id
    assert updated.counted_at is not None
    lines = stock_count_lines(db_session, count.id)
    assert [line.difference_qty_base for line in lines] == [-2, 2]
    assert stock_count_difference_value(db_session, count.id) == 7200

    reviewed = review_stock_count(db_session, count.id, actor=actor)
    assert reviewed.status == "reviewed"
    assert reviewed.reviewed_by == actor.user_id
    with pytest.raises(InvalidInputError):
        update_stock_count_counts(
            db_session,
            count.id,
            [CountLineInput(line_id=lines[0].id, counted_qty_base=19)],
            actor=actor,
        )

    reconciled = reconcile_stock_count(db_session, count.id, actor=actor)
    assert reconciled.status == "reconciled"
    assert reconciled.reconciled_by == actor.user_id
    assert get_batch(db_session, first_id).qty_on_hand == 18
    assert get_batch(db_session, second_id).qty_on_hand == 7
    first_ledger = list_ledger(db_session, batch_id=first_id)[0]
    assert first_ledger.movement_type == "adjustment_out"
    assert first_ledger.quantity_delta == -2
    assert first_ledger.reference_type == "stock_count"
    assert first_ledger.reference_id == str(count.id)
    second_ledger = list_ledger(db_session, batch_id=second_id)[0]
    assert second_ledger.movement_type == "adjustment_in"
    assert second_ledger.quantity_delta == 2
    with pytest.raises(InvalidInputError):
        reconcile_stock_count(db_session, count.id, actor=actor)

    draft = create_stock_count(db_session, rack="R2", actor=actor)
    with pytest.raises(InvalidInputError):
        review_stock_count(db_session, draft.id, actor=actor)
    assert [item.id for item in list_stock_counts(db_session, status="reconciled")] == [count.id]
    with pytest.raises(InvalidInputError):
        list_stock_counts(db_session, status="bad")
    actions = {entry.action for entry in list_audit_entries(db_session)}
    assert {
        "stock_count.created",
        "stock_count.counted",
        "stock_count.reviewed",
        "stock_count.reconciled",
    } <= actions
    assert verify_audit_chain(db_session).valid is True


def test_batch_recall(db_session: Session) -> None:
    actor, product_id = _setup(db_session)
    supplier = create_supplier(db_session, name="Med Supply Co", actor=actor)
    post_purchase_invoice(
        db_session,
        supplier_id=supplier.id,
        supplier_invoice_no="SINV-1",
        invoice_date=date(2026, 12, 1),
        lines=[
            PurchaseLineInput(
                product_id=product_id,
                batch_no="RECALL-9",
                expiry_date=date(2027, 12, 31),
                mrp_paise=3000,
                quantity_base=10,
                free_qty_base=0,
                purchase_rate_paise=1800,
                gst_rate_basis_points=1200,
            )
        ],
        actor=actor,
    )
    draft = BillDraft(
        sale_date=date(2026, 12, 18),
        customer_name="Ravi",
        customer_phone="9876543210",
        lines=[SaleLineInput(product_id=product_id, quantity_base=1, unit_price_paise=3000)],
    )
    create_and_finalise_bill(
        db_session,
        draft,
        request_key="recall-sale-1",
        payments=[PaymentInput(mode="cash", amount_paise=3000)],
        actor=actor,
        role_name="Owner",
        permissions=PERMS,
    )

    result = batch_recall(db_session, "recall-9")
    assert result.query == "recall-9"
    assert len(result.batches) == 1
    assert result.batches[0].batch_no == "RECALL-9"
    assert result.batches[0].qty_on_hand == 9
    assert len(result.purchases) == 1
    purchase = result.purchases[0]
    assert purchase.supplier_name == "Med Supply Co"
    assert purchase.invoice_no == "0001"
    assert purchase.product_name == "Bandage Roll"
    assert purchase.quantity_base == 10
    assert len(result.sales) == 1
    sale = result.sales[0]
    assert sale.invoice_no == "0001"
    assert sale.quantity_base == 1
    assert sale.customer_name == "Ravi"
    assert sale.customer_phone == "9876543210"

    empty = batch_recall(db_session, "NOPE")
    assert empty.batches == []
    assert empty.purchases == []
    assert empty.sales == []
    with pytest.raises(InvalidInputError):
        batch_recall(db_session, "   ")
