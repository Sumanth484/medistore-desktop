import uuid
from datetime import date

import pytest
from sqlalchemy.orm import Session

from app.audit.service import (
    ACTION_PURCHASE_POSTED,
    ACTION_PURCHASE_RETURN_POSTED,
    ACTION_SUPPLIER_CREATED,
    ACTION_SUPPLIER_PAYMENT_RECORDED,
    ACTION_SUPPLIER_UPDATED,
    Actor,
    list_audit_entries,
    verify_audit_chain,
)
from app.db.models import PurchaseInvoice
from app.domain.auth import create_first_owner
from app.domain.catalogue import SaltLine, create_manufacturer, create_product, create_salt
from app.domain.errors import InvalidInputError, NotFoundError
from app.domain.purchases import (
    PurchaseLineInput,
    ReturnLineInput,
    create_supplier,
    get_purchase_invoice,
    invoice_lines,
    list_purchase_invoices,
    list_purchase_returns,
    list_supplier_payments,
    list_suppliers,
    post_purchase_invoice,
    post_purchase_return,
    purchase_return_lines,
    record_supplier_payment,
    supplier_ageing,
    supplier_balance,
    update_supplier,
)
from app.domain.stock import get_batch, list_batches, list_ledger
from app.domain.tax_rates import create_tax_rate

PASSWORD = "strong-pass-1"
EXPIRY = date(2027, 6, 30)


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
    manufacturer = create_manufacturer(db_session, "Cipla", actor=actor)
    salt = create_salt(db_session, "Paracetamol", actor=actor)
    product = create_product(
        db_session,
        name="Dolo 650",
        base_unit="tablet",
        gst_rate_basis_points=1200,
        manufacturer_id=manufacturer.id,
        hsn_code="30049099",
        schedule="H",
        salts=[SaltLine(salt_id=salt.id, strength="650 mg")],
        actor=actor,
    )
    return actor, product.id


def _line(
    product_id: uuid.UUID,
    *,
    batch_no: str = "B-1",
    expiry_date: date = EXPIRY,
    mrp_paise: int = 3000,
    quantity_base: int = 10,
    free_qty_base: int = 2,
    purchase_rate_paise: int = 1800,
    gst_rate_basis_points: int = 1200,
) -> PurchaseLineInput:
    return PurchaseLineInput(
        product_id=product_id,
        batch_no=batch_no,
        expiry_date=expiry_date,
        mrp_paise=mrp_paise,
        quantity_base=quantity_base,
        free_qty_base=free_qty_base,
        purchase_rate_paise=purchase_rate_paise,
        gst_rate_basis_points=gst_rate_basis_points,
    )


def _post(
    session: Session,
    actor: Actor,
    supplier_id: uuid.UUID,
    product_id: uuid.UUID,
    *,
    invoice_no: str = "SINV-1",
    invoice_date: date = date(2026, 12, 1),
) -> tuple[uuid.UUID, PurchaseInvoice]:
    invoice = post_purchase_invoice(
        session,
        supplier_id=supplier_id,
        supplier_invoice_no=invoice_no,
        invoice_date=invoice_date,
        lines=[_line(product_id)],
        actor=actor,
    )
    return invoice.id, invoice


def test_supplier_rules(db_session: Session) -> None:
    owner = create_first_owner(db_session, "owner", "Shop Owner", PASSWORD)
    actor = Actor(user_id=owner.id, username=owner.username)
    supplier = create_supplier(
        db_session,
        name="Med Supply Co",
        phone="+91 98765 43210",
        gstin="36abcdefghijklm",
        address="Hyderabad",
        actor=actor,
    )
    assert supplier.gstin == "36ABCDEFGHIJKLM"
    with pytest.raises(InvalidInputError):
        create_supplier(db_session, name="med supply co")
    with pytest.raises(InvalidInputError):
        create_supplier(db_session, name="  ")
    with pytest.raises(InvalidInputError):
        create_supplier(db_session, name="Bad Phone", phone="abc$%")
    with pytest.raises(InvalidInputError):
        create_supplier(db_session, name="Bad GSTIN", gstin="12345")
    second = create_supplier(db_session, name="Second Supplier", actor=actor)
    updated = update_supplier(
        db_session,
        second.id,
        name="Second Supplier Pvt Ltd",
        phone="040-123456",
        clear_phone=False,
        is_active=False,
        actor=actor,
    )
    assert updated.phone == "040-123456"
    assert updated.is_active is False
    cleared = update_supplier(
        db_session, updated.id, clear_phone=True, clear_address=True, actor=actor
    )
    assert cleared.phone is None and cleared.address is None
    with pytest.raises(InvalidInputError):
        update_supplier(db_session, second.id, name="MED SUPPLY CO")
    with pytest.raises(NotFoundError):
        update_supplier(db_session, uuid.uuid4(), name="Nobody")
    assert [item.name for item in list_suppliers(db_session)] == ["Med Supply Co"]
    assert len(list_suppliers(db_session, include_inactive=True)) == 2
    assert [item.id for item in list_suppliers(db_session, search="98765")] == [supplier.id]
    actions = {entry.action for entry in list_audit_entries(db_session, limit=100)}
    assert {ACTION_SUPPLIER_CREATED, ACTION_SUPPLIER_UPDATED} <= actions
    assert verify_audit_chain(db_session).valid is True


def test_purchase_invoice_posting_and_free_quantity(db_session: Session) -> None:
    actor, product_id = _setup(db_session)
    supplier = create_supplier(db_session, name="Med Supply Co", actor=actor)
    invoice_id, _invoice = _post(db_session, actor, supplier.id, product_id)
    stored = get_purchase_invoice(db_session, invoice_id)
    assert stored.invoice_no == "0001"
    assert stored.subtotal_paise == 18000
    assert stored.tax_paise == 2160
    assert stored.total_paise == 20160
    lines = invoice_lines(db_session, stored.id)
    assert len(lines) == 1
    assert lines[0].quantity_base == 10
    assert lines[0].free_qty_base == 2
    assert lines[0].total_paise == 20160
    assert lines[0].effective_cost_paise == 1680
    batch = get_batch(db_session, lines[0].batch_id)
    assert batch.qty_on_hand == 12
    assert batch.mrp_paise == 3000
    assert batch.purchase_rate_paise == 1680
    ledger = list_ledger(db_session, batch_id=batch.id)
    assert len(ledger) == 1
    assert ledger[0].movement_type == "purchase"
    assert ledger[0].quantity_delta == 12
    assert ledger[0].reference_type == "purchase_invoice"
    assert ledger[0].reference_id == str(stored.id)
    assert supplier_balance(db_session, supplier.id) == 20160

    with pytest.raises(InvalidInputError):
        _post(db_session, actor, supplier.id, product_id, invoice_no="sinv-1")
    with pytest.raises(InvalidInputError):
        post_purchase_invoice(
            db_session,
            supplier_id=supplier.id,
            supplier_invoice_no="EMPTY",
            invoice_date=date(2026, 12, 2),
            lines=[],
        )
    bad_lines = [
        _line(product_id, quantity_base=0),
        _line(product_id, purchase_rate_paise=-1),
        _line(product_id, mrp_paise=0),
        _line(product_id, gst_rate_basis_points=10001),
        _line(product_id, batch_no="  "),
    ]
    for bad_line in bad_lines:
        with pytest.raises(InvalidInputError):
            post_purchase_invoice(
                db_session,
                supplier_id=supplier.id,
                supplier_invoice_no="BAD",
                invoice_date=date(2026, 12, 2),
                lines=[bad_line],
            )
    with pytest.raises(NotFoundError):
        post_purchase_invoice(
            db_session,
            supplier_id=uuid.uuid4(),
            supplier_invoice_no="NO-SUP",
            invoice_date=date(2026, 12, 2),
            lines=[_line(product_id)],
        )
    with pytest.raises(NotFoundError):
        post_purchase_invoice(
            db_session,
            supplier_id=supplier.id,
            supplier_invoice_no="NO-PROD",
            invoice_date=date(2026, 12, 2),
            lines=[_line(uuid.uuid4())],
        )

    second_supplier = create_supplier(db_session, name="Other Supplier", actor=actor)
    _, second = _post(db_session, actor, second_supplier.id, product_id, invoice_no="sinv-1")
    assert second.invoice_no == "0002"
    assert supplier_balance(db_session, second_supplier.id) == 20160

    merge_id, _third = _post(db_session, actor, supplier.id, product_id, invoice_no="SINV-3")
    assert len(list_batches(db_session, product_id=product_id)) == 1
    assert get_batch(db_session, batch.id).qty_on_hand == 36
    assert get_purchase_invoice(db_session, merge_id).total_paise == 20160
    assert supplier_balance(db_session, supplier.id) == 40320
    with pytest.raises(InvalidInputError):
        post_purchase_invoice(
            db_session,
            supplier_id=supplier.id,
            supplier_invoice_no="BAD-FREE",
            invoice_date=date(2026, 12, 2),
            lines=[_line(product_id, batch_no="B-9", free_qty_base=-1)],
        )
    total_ledger_rows = len(list_ledger(db_session, product_id=product_id))
    assert total_ledger_rows == 3
    actions = {entry.action for entry in list_audit_entries(db_session, limit=100)}
    assert ACTION_PURCHASE_POSTED in actions
    assert verify_audit_chain(db_session).valid is True
    assert len(list_purchase_invoices(db_session, supplier_id=supplier.id)) == 2


def test_payments_returns_and_ageing(db_session: Session) -> None:
    actor, product_id = _setup(db_session)
    supplier = create_supplier(db_session, name="Med Supply Co", actor=actor)
    invoice_id, _invoice = _post(db_session, actor, supplier.id, product_id)
    line = invoice_lines(db_session, invoice_id)[0]

    payment = record_supplier_payment(
        db_session,
        supplier_id=supplier.id,
        amount_paise=5000,
        paid_on=date(2026, 12, 5),
        mode="UPI",
        reference="UPI-123",
        actor=actor,
    )
    assert payment.mode == "upi"
    assert supplier_balance(db_session, supplier.id) == 15160
    with pytest.raises(InvalidInputError):
        record_supplier_payment(
            db_session,
            supplier_id=supplier.id,
            amount_paise=15161,
            paid_on=date(2026, 12, 5),
            mode="cash",
        )
    with pytest.raises(InvalidInputError):
        record_supplier_payment(
            db_session,
            supplier_id=supplier.id,
            amount_paise=0,
            paid_on=date(2026, 12, 5),
            mode="cash",
        )
    with pytest.raises(InvalidInputError):
        record_supplier_payment(
            db_session,
            supplier_id=supplier.id,
            amount_paise=100,
            paid_on=date(2026, 12, 5),
            mode="barter",
        )
    with pytest.raises(NotFoundError):
        record_supplier_payment(
            db_session,
            supplier_id=uuid.uuid4(),
            amount_paise=100,
            paid_on=date(2026, 12, 5),
            mode="cash",
        )
    assert len(list_supplier_payments(db_session, supplier.id)) == 1

    purchase_return = post_purchase_return(
        db_session,
        invoice_id=invoice_id,
        return_date=date(2026, 12, 10),
        reason="Near expiry",
        lines=[ReturnLineInput(invoice_line_id=line.id, quantity_base=2)],
        actor=actor,
    )
    assert purchase_return.debit_note_no == "0001"
    assert purchase_return.total_paise == 3360
    return_lines = purchase_return_lines(db_session, purchase_return.id)
    assert len(return_lines) == 1
    assert return_lines[0].line_total_paise == 3000
    assert return_lines[0].tax_amount_paise == 360
    assert get_batch(db_session, line.batch_id).qty_on_hand == 10
    movements = list_ledger(db_session, batch_id=line.batch_id)
    assert movements[0].movement_type == "purchase_return"
    assert movements[0].quantity_delta == -2
    assert movements[0].balance_after == 10
    assert supplier_balance(db_session, supplier.id) == 11800

    with pytest.raises(InvalidInputError):
        post_purchase_return(
            db_session,
            invoice_id=invoice_id,
            return_date=date(2026, 12, 10),
            reason="Too many",
            lines=[ReturnLineInput(invoice_line_id=line.id, quantity_base=11)],
        )
    with pytest.raises(InvalidInputError):
        post_purchase_return(
            db_session,
            invoice_id=invoice_id,
            return_date=date(2026, 12, 10),
            reason="  ",
            lines=[ReturnLineInput(invoice_line_id=line.id, quantity_base=1)],
        )
    with pytest.raises(InvalidInputError):
        post_purchase_return(
            db_session,
            invoice_id=invoice_id,
            return_date=date(2026, 12, 10),
            reason="Bad line",
            lines=[ReturnLineInput(invoice_line_id=uuid.uuid4(), quantity_base=1)],
        )
    with pytest.raises(InvalidInputError):
        post_purchase_return(
            db_session,
            invoice_id=invoice_id,
            return_date=date(2026, 12, 10),
            reason="No lines",
            lines=[],
        )
    with pytest.raises(NotFoundError):
        post_purchase_return(
            db_session,
            invoice_id=uuid.uuid4(),
            return_date=date(2026, 12, 10),
            reason="Missing invoice",
            lines=[ReturnLineInput(invoice_line_id=line.id, quantity_base=1)],
        )
    assert len(list_purchase_returns(db_session, supplier_id=supplier.id)) == 1

    ageing_supplier = create_supplier(db_session, name="Ageing Supplier", actor=actor)
    dates = [
        date(2026, 12, 1),
        date(2026, 10, 20),
        date(2026, 9, 25),
        date(2026, 9, 10),
    ]
    for index, day in enumerate(dates):
        post_purchase_invoice(
            db_session,
            supplier_id=ageing_supplier.id,
            supplier_invoice_no=f"AGE-{index}",
            invoice_date=day,
            lines=[
                _line(
                    product_id,
                    batch_no=f"AGE-B{index}",
                    expiry_date=date(2028, 1, 31),
                    quantity_base=1,
                    free_qty_base=0,
                    purchase_rate_paise=10000,
                )
            ],
            actor=actor,
        )
    record_supplier_payment(
        db_session,
        supplier_id=ageing_supplier.id,
        amount_paise=11200,
        paid_on=date(2026, 12, 15),
        mode="cash",
        actor=actor,
    )
    report = {item.supplier_id: item for item in supplier_ageing(db_session, date(2026, 12, 18))}
    row = report[ageing_supplier.id]
    assert row.current_paise == 11200
    assert row.days_31_60_paise == 11200
    assert row.days_61_90_paise == 11200
    assert row.over_90_paise == 0
    assert row.outstanding_paise == 33600
    supplier_row = report[supplier.id]
    assert supplier_row.outstanding_paise == 11800
    assert supplier_row.current_paise == 11800
    actions = {entry.action for entry in list_audit_entries(db_session, limit=200)}
    assert {ACTION_SUPPLIER_PAYMENT_RECORDED, ACTION_PURCHASE_RETURN_POSTED} <= actions
    assert verify_audit_chain(db_session).valid is True
    assert len(list_ledger(db_session)) > 0
    assert len(list_batches(db_session)) > 0
