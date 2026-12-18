import uuid
from datetime import date

import pytest
from sqlalchemy.orm import Session

from app.audit.service import (
    ACTION_BATCH_CREATED,
    ACTION_BATCH_UPDATED,
    ACTION_STOCK_ADJUSTED,
    Actor,
    list_audit_entries,
    verify_audit_chain,
)
from app.db.models import Batch
from app.domain.auth import create_first_owner
from app.domain.catalogue import SaltLine, create_manufacturer, create_product, create_salt
from app.domain.errors import InvalidInputError, NotFoundError
from app.domain.stock import (
    adjust_stock,
    create_batch,
    get_batch,
    list_batches,
    list_ledger,
    post_stock_movement,
    update_batch,
)
from app.domain.tax_rates import create_tax_rate

PASSWORD = "strong-pass-1"
EXPIRY = date(2027, 6, 30)


def _setup(db_session: Session) -> tuple[Actor, uuid.UUID, uuid.UUID]:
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
    other_product = create_product(
        db_session,
        name="Other Good",
        product_type="other",
        base_unit="piece",
        gst_rate_basis_points=1200,
        hsn_code="4015",
        pack_units=[],
        actor=actor,
    )
    return actor, product.id, other_product.id


def _batch(
    db_session: Session,
    actor: Actor,
    product_id: uuid.UUID,
    *,
    batch_no: str = "B-1",
    expiry: date = EXPIRY,
    opening: int = 0,
) -> Batch:
    return create_batch(
        db_session,
        product_id=product_id,
        batch_no=batch_no,
        expiry_date=expiry,
        mrp_paise=3000,
        purchase_rate_paise=1800,
        opening_qty_base=opening,
        actor=actor,
    )


def test_batch_creation_and_opening_stock(db_session: Session) -> None:
    actor, product_id, other_id = _setup(db_session)
    batch = _batch(db_session, actor, product_id, opening=50)
    assert batch.qty_on_hand == 50
    assert batch.mrp_paise == 3000
    assert batch.purchase_rate_paise == 1800
    entries = list_ledger(db_session, batch_id=batch.id)
    assert len(entries) == 1
    assert entries[0].movement_type == "opening"
    assert entries[0].quantity_delta == 50
    assert entries[0].balance_after == 50
    assert entries[0].created_by == actor.user_id

    with pytest.raises(InvalidInputError):
        _batch(db_session, actor, product_id, batch_no="b-1", opening=5)
    same_no_other_expiry = _batch(
        db_session, actor, product_id, batch_no="b-1", expiry=date(2028, 1, 31)
    )
    assert same_no_other_expiry.qty_on_hand == 0
    assert len(list_ledger(db_session, batch_id=same_no_other_expiry.id)) == 0
    with pytest.raises(InvalidInputError):
        _batch(db_session, actor, product_id, batch_no="   ")
    with pytest.raises(NotFoundError):
        _batch(db_session, actor, uuid.uuid4())
    with pytest.raises(InvalidInputError):
        create_batch(
            db_session,
            product_id=product_id,
            batch_no="ZERO",
            expiry_date=EXPIRY,
            mrp_paise=0,
        )
    with pytest.raises(InvalidInputError):
        create_batch(
            db_session,
            product_id=product_id,
            batch_no="NEG",
            expiry_date=EXPIRY,
            mrp_paise=100,
            purchase_rate_paise=-1,
        )
    with pytest.raises(InvalidInputError):
        create_batch(
            db_session,
            product_id=product_id,
            batch_no="NEGQTY",
            expiry_date=EXPIRY,
            mrp_paise=100,
            opening_qty_base=-3,
        )
    assert other_id != product_id
    actions = {entry.action for entry in list_audit_entries(db_session, limit=100)}
    assert ACTION_BATCH_CREATED in actions
    assert verify_audit_chain(db_session).valid is True


def test_movements_and_negative_stock(db_session: Session) -> None:
    actor, product_id, _other_id = _setup(db_session)
    batch = _batch(db_session, actor, product_id, opening=50)
    purchase = post_stock_movement(
        db_session,
        batch_id=batch.id,
        movement_type="purchase",
        quantity_delta=100,
        reference_type="purchase",
        reference_id="P-1",
        actor=actor,
    )
    assert purchase.balance_after == 150
    sale = post_stock_movement(
        db_session, batch_id=batch.id, movement_type="sale", quantity_delta=-30, actor=actor
    )
    assert sale.balance_after == 120
    assert get_batch(db_session, batch.id).qty_on_hand == 120
    with pytest.raises(InvalidInputError):
        post_stock_movement(
            db_session, batch_id=batch.id, movement_type="sale", quantity_delta=-121
        )
    assert get_batch(db_session, batch.id).qty_on_hand == 120
    with pytest.raises(InvalidInputError):
        post_stock_movement(
            db_session, batch_id=batch.id, movement_type="purchase", quantity_delta=-5
        )
    with pytest.raises(InvalidInputError):
        post_stock_movement(db_session, batch_id=batch.id, movement_type="sale", quantity_delta=5)
    with pytest.raises(InvalidInputError):
        post_stock_movement(
            db_session, batch_id=batch.id, movement_type="teleport", quantity_delta=5
        )
    with pytest.raises(InvalidInputError):
        post_stock_movement(db_session, batch_id=batch.id, movement_type="damage", quantity_delta=0)
    with pytest.raises(NotFoundError):
        post_stock_movement(
            db_session, batch_id=uuid.uuid4(), movement_type="purchase", quantity_delta=5
        )
    damage = adjust_stock(
        db_session, batch_id=batch.id, quantity_delta=-20, reason="Damaged strips", actor=actor
    )
    assert damage.movement_type == "adjustment_out"
    assert damage.balance_after == 100
    found = adjust_stock(
        db_session, batch_id=batch.id, quantity_delta=10, reason="Count found stock", actor=actor
    )
    assert found.movement_type == "adjustment_in"
    assert found.balance_after == 110
    with pytest.raises(InvalidInputError):
        adjust_stock(db_session, batch_id=batch.id, quantity_delta=-1, reason="   ")
    with pytest.raises(InvalidInputError):
        adjust_stock(db_session, batch_id=batch.id, quantity_delta=0, reason="No change")
    with pytest.raises(InvalidInputError):
        adjust_stock(db_session, batch_id=batch.id, quantity_delta=-111, reason="Too much")
    assert get_batch(db_session, batch.id).qty_on_hand == 110
    entries = list_ledger(db_session, batch_id=batch.id)
    assert entries[0].movement_type == "adjustment_in"
    assert len(entries) == 5
    assert [entry.balance_after for entry in reversed(entries)] == [50, 150, 120, 100, 110]
    actions = {entry.action for entry in list_audit_entries(db_session, limit=100)}
    assert ACTION_STOCK_ADJUSTED in actions
    assert verify_audit_chain(db_session).valid is True


def test_batch_update_and_listing(db_session: Session) -> None:
    actor, product_id, other_id = _setup(db_session)
    first = _batch(db_session, actor, product_id, batch_no="B-10", opening=5)
    second = _batch(db_session, actor, other_id, batch_no="C-1", expiry=date(2026, 12, 31))
    updated = update_batch(
        db_session, first.id, mrp_paise=3500, purchase_rate_paise=2000, actor=actor
    )
    assert updated.mrp_paise == 3500
    assert updated.purchase_rate_paise == 2000
    assert updated.qty_on_hand == 5
    assert len(list_ledger(db_session, batch_id=first.id)) == 1
    with pytest.raises(InvalidInputError):
        update_batch(db_session, first.id, mrp_paise=0)
    with pytest.raises(NotFoundError):
        update_batch(db_session, uuid.uuid4(), mrp_paise=100)
    assert len(list_batches(db_session)) == 2
    assert [b.id for b in list_batches(db_session, product_id=product_id)] == [first.id]
    assert [b.id for b in list_batches(db_session, in_stock_only=True)] == [first.id]
    assert [b.id for b in list_batches(db_session, search="c-")] == [second.id]
    assert (
        list_ledger(db_session, product_id=product_id)[0].id
        == list_ledger(db_session, batch_id=first.id)[0].id
    )
    actions = {entry.action for entry in list_audit_entries(db_session, limit=100)}
    assert ACTION_BATCH_UPDATED in actions
