import uuid
from datetime import date
from typing import Any

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.audit.service import (
    ACTION_MANUFACTURER_CREATED,
    ACTION_MANUFACTURER_UPDATED,
    ACTION_NUMBER_SERIES_CREATED,
    ACTION_NUMBER_SERIES_UPDATED,
    ACTION_PACK_UNIT_CREATED,
    ACTION_PACK_UNIT_DELETED,
    ACTION_PACK_UNIT_UPDATED,
    ACTION_PRODUCT_CREATED,
    ACTION_PRODUCT_UPDATED,
    ACTION_SALT_CREATED,
    ACTION_TAX_RATE_CREATED,
    Actor,
    list_audit_entries,
    verify_audit_chain,
)
from app.db.models import NumberSeries, Product, ProductComposition, TaxRate
from app.domain.auth import create_first_owner
from app.domain.catalogue import (
    PackUnitLine,
    SaltLine,
    add_pack_unit,
    create_manufacturer,
    create_product,
    create_salt,
    delete_pack_unit,
    find_duplicate_products,
    find_pack_by_barcode,
    list_products,
    update_manufacturer,
    update_pack_unit,
    update_product,
    update_salt,
)
from app.domain.errors import InvalidInputError, NotFoundError
from app.domain.number_series import (
    create_number_series,
    current_financial_year,
    list_number_series,
    update_number_series,
)
from app.domain.tax_rates import (
    create_tax_rate,
    ensure_active_rate,
    find_active_rate,
    update_tax_rate,
)

PASSWORD = "strong-pass-1"
EPOCH = date(2020, 1, 1)


def _setup(db_session: Session) -> tuple[Actor, uuid.UUID, uuid.UUID]:
    owner = create_first_owner(db_session, "owner", "Shop Owner", PASSWORD)
    actor = Actor(user_id=owner.id, username=owner.username)
    create_tax_rate(
        db_session,
        name="GST 12%",
        rate_basis_points=1200,
        effective_from=EPOCH,
        actor=actor,
    )
    manufacturer = create_manufacturer(db_session, "Cipla", actor=actor)
    salt = create_salt(db_session, "Paracetamol", actor=actor)
    return actor, manufacturer.id, salt.id


def _create_dolo(
    db_session: Session,
    actor: Actor,
    manufacturer_id: uuid.UUID,
    salt_id: uuid.UUID,
    *,
    name: str = "Dolo 650",
    barcode: str | None = "8901234567890",
) -> Product:
    return create_product(
        db_session,
        name=name,
        base_unit="tablet",
        gst_rate_basis_points=1200,
        manufacturer_id=manufacturer_id,
        hsn_code="30049099",
        schedule="H",
        salts=[SaltLine(salt_id=salt_id, strength="650 mg")],
        pack_units=[
            PackUnitLine(name="strip", factor=10, barcode=barcode),
            PackUnitLine(name="box", factor=100),
        ],
        actor=actor,
    )


def test_financial_year_boundaries() -> None:
    assert current_financial_year(date(2026, 3, 31)) == "2025-26"
    assert current_financial_year(date(2026, 4, 1)) == "2026-27"
    assert current_financial_year(date(2026, 12, 18)) == "2026-27"
    assert current_financial_year(date(2027, 1, 1)) == "2026-27"
    assert current_financial_year(date(2029, 5, 5)) == "2029-30"


def test_tax_rate_table_rules(db_session: Session) -> None:
    owner = create_first_owner(db_session, "owner", "Shop Owner", PASSWORD)
    actor = Actor(user_id=owner.id, username=owner.username)
    first = create_tax_rate(
        db_session,
        name="GST 12%",
        rate_basis_points=1200,
        effective_from=EPOCH,
        effective_to=date(2026, 12, 31),
        actor=actor,
    )
    with pytest.raises(InvalidInputError):
        create_tax_rate(
            db_session,
            name="GST 12% overlapping",
            rate_basis_points=1200,
            effective_from=date(2026, 6, 1),
            effective_to=date(2027, 6, 1),
        )
    second = create_tax_rate(
        db_session,
        name="GST 12% next",
        rate_basis_points=1200,
        effective_from=date(2027, 1, 1),
    )
    assert second.id != first.id
    with pytest.raises(InvalidInputError):
        create_tax_rate(db_session, name="Bad", rate_basis_points=10001, effective_from=EPOCH)
    with pytest.raises(InvalidInputError):
        create_tax_rate(
            db_session,
            name="Bad period",
            rate_basis_points=500,
            effective_from=date(2026, 5, 1),
            effective_to=date(2026, 4, 1),
        )
    active = find_active_rate(db_session, 1200, date(2026, 12, 18))
    assert active is not None and active.id == first.id
    assert find_active_rate(db_session, 1200, date(2027, 1, 1)) == second
    assert find_active_rate(db_session, 1200, date(2019, 12, 31)) is None
    assert ensure_active_rate(db_session, 1200, date(2026, 12, 18)).id == first.id
    with pytest.raises(InvalidInputError):
        ensure_active_rate(db_session, 1200, date(2019, 12, 31))
    with pytest.raises(InvalidInputError):
        ensure_active_rate(db_session, 1800, date(2026, 12, 18))
    updated = update_tax_rate(
        db_session,
        first.id,
        name="GST 12% old",
        effective_to=date(2026, 3, 31),
        set_effective_to=True,
    )
    assert updated.effective_to == date(2026, 3, 31)
    assert find_active_rate(db_session, 1200, date(2026, 6, 1)) is None


def test_manufacturer_and_salt_rules(db_session: Session) -> None:
    actor, manufacturer_id, salt_id = _setup(db_session)
    with pytest.raises(InvalidInputError):
        create_manufacturer(db_session, "CIPLA")
    with pytest.raises(InvalidInputError):
        create_manufacturer(db_session, "cipla")
    with pytest.raises(InvalidInputError):
        create_salt(db_session, "paracetamol")
    manufacturer = update_manufacturer(db_session, manufacturer_id, is_active=False, actor=actor)
    assert manufacturer.is_active is False
    salt = update_salt(db_session, salt_id, name="Paracetamol IP", actor=actor)
    assert salt.name == "Paracetamol IP"
    actions = {entry.action for entry in list_audit_entries(db_session, limit=100)}
    assert {
        ACTION_MANUFACTURER_CREATED,
        ACTION_MANUFACTURER_UPDATED,
        ACTION_SALT_CREATED,
        ACTION_TAX_RATE_CREATED,
    } <= actions
    assert verify_audit_chain(db_session).valid is True


def test_product_creation_rules(db_session: Session) -> None:
    actor, manufacturer_id, salt_id = _setup(db_session)
    product = _create_dolo(db_session, actor, manufacturer_id, salt_id)
    assert product.name == "Dolo 650"
    assert product.product_type == "medicine"
    assert product.schedule == "H"
    assert product.hsn_code == "30049099"
    assert product.gst_rate_basis_points == 1200
    compositions = db_session.scalars(
        select(ProductComposition).where(ProductComposition.product_id == product.id)
    ).all()
    assert len(compositions) == 1
    assert compositions[0].strength == "650 mg"
    barcode_product, strip = find_pack_by_barcode(db_session, "8901234567890")
    assert barcode_product.id == product.id
    assert strip.factor == 10
    assert strip.name == "strip"

    base: dict[str, Any] = {
        "name": "Test Med",
        "base_unit": "tablet",
        "gst_rate_basis_points": 1200,
        "manufacturer_id": manufacturer_id,
        "hsn_code": "30049099",
        "schedule": "H",
        "salts": [SaltLine(salt_id=salt_id, strength="500 mg")],
    }
    bad_cases: list[dict[str, Any]] = [
        {"schedule": None},
        {"schedule": "Z"},
        {"hsn_code": None},
        {"hsn_code": "12AB"},
        {"gst_rate_basis_points": 1800},
        {"base_unit": "   "},
        {"name": "  "},
        {"salts": []},
        {"product_type": "other"},
        {"salts": [SaltLine(salt_id=uuid.uuid4(), strength="500 mg")]},
        {"salts": [SaltLine(salt_id=salt_id, strength="1 mg")] * 2},
    ]
    for override in bad_cases:
        payload = {**base, **override}
        with pytest.raises(InvalidInputError):
            create_product(db_session, **payload)
    with pytest.raises(NotFoundError):
        create_product(db_session, **{**base, "manufacturer_id": uuid.uuid4()})
    with pytest.raises(InvalidInputError):
        _create_dolo(
            db_session, actor, manufacturer_id, salt_id, name="Copy", barcode="8901234567890"
        )
    with pytest.raises(InvalidInputError):
        create_product(
            db_session,
            name="Factor zero",
            base_unit="tablet",
            gst_rate_basis_points=1200,
            hsn_code="30049099",
            schedule="OTC",
            salts=[SaltLine(salt_id=salt_id, strength="500 mg")],
            pack_units=[PackUnitLine(name="strip", factor=0)],
        )
    with pytest.raises(InvalidInputError):
        create_product(
            db_session,
            name="Bad packs",
            base_unit="tablet",
            gst_rate_basis_points=1200,
            hsn_code="30049099",
            schedule="OTC",
            salts=[SaltLine(salt_id=salt_id, strength="500 mg")],
            pack_units=[
                PackUnitLine(name="strip", factor=10),
                PackUnitLine(name="STRIP", factor=20),
            ],
        )

    other = create_product(
        db_session,
        name="Surgical Gloves",
        product_type="other",
        base_unit="pair",
        gst_rate_basis_points=1200,
        hsn_code="4015",
        pack_units=[PackUnitLine(name="box", factor=50, barcode="123456")],
        actor=actor,
    )
    assert other.schedule is None and other.product_type == "other"
    total = db_session.scalar(select(func.count()).select_from(Product))
    assert total == 2
    actions = {entry.action for entry in list_audit_entries(db_session, limit=100)}
    assert ACTION_PRODUCT_CREATED in actions
    assert verify_audit_chain(db_session).valid is True


def test_product_update_search_duplicates_and_barcode(db_session: Session) -> None:
    actor, manufacturer_id, salt_id = _setup(db_session)
    product = _create_dolo(db_session, actor, manufacturer_id, salt_id)
    caffeine = create_salt(db_session, "Caffeine", actor=actor)
    create_tax_rate(
        db_session,
        name="GST 18%",
        rate_basis_points=1800,
        effective_from=EPOCH,
        actor=actor,
    )
    updated = update_product(
        db_session,
        product.id,
        name="Dolo 650mg",
        schedule="X",
        gst_rate_basis_points=1800,
        salts=[
            SaltLine(salt_id=salt_id, strength="650 mg"),
            SaltLine(salt_id=caffeine.id, strength="50 mg"),
        ],
        actor=actor,
    )
    assert updated.name == "Dolo 650mg"
    assert updated.schedule == "X"
    assert updated.gst_rate_basis_points == 1800
    compositions = db_session.scalars(
        select(ProductComposition).where(ProductComposition.product_id == product.id)
    ).all()
    assert len(compositions) == 2
    with pytest.raises(InvalidInputError):
        update_product(db_session, product.id, hsn_code="bad", actor=actor)
    with pytest.raises(InvalidInputError):
        update_product(db_session, product.id, salts=[], actor=actor)
    with pytest.raises(InvalidInputError):
        update_product(db_session, product.id, gst_rate_basis_points=2800, actor=actor)
    cleared = update_product(db_session, product.id, clear_manufacturer=True, actor=actor)
    assert cleared.manufacturer_id is None

    other = create_product(
        db_session,
        name="Thermometer",
        product_type="other",
        base_unit="piece",
        gst_rate_basis_points=1200,
        pack_units=[PackUnitLine(name="box", factor=20, barcode="111222")],
        actor=actor,
    )
    strip = find_pack_by_barcode(db_session, "8901234567890")[1]
    with pytest.raises(InvalidInputError):
        update_pack_unit(db_session, strip.id, barcode="111222", actor=actor)
    assert other.id != product.id

    deactivated = update_product(db_session, other.id, is_active=False, actor=actor)
    assert deactivated.is_active is False
    names = [item.name for item in list_products(db_session)]
    assert names == ["Dolo 650mg"]
    all_names = [item.name for item in list_products(db_session, include_inactive=True)]
    assert sorted(all_names) == ["Dolo 650mg", "Thermometer"]
    assert [item.name for item in list_products(db_session, search="dolo")] == ["Dolo 650mg"]
    assert [item.name for item in list_products(db_session, search="caffeine")] == ["Dolo 650mg"]
    assert list_products(db_session, search="nothing matches") == []
    duplicates = find_duplicate_products(db_session, "dolo")
    assert [item.name for item in duplicates] == ["Dolo 650mg"]
    assert find_duplicate_products(db_session, "   ") == []
    with pytest.raises(NotFoundError):
        find_pack_by_barcode(db_session, "000000")
    actions = {entry.action for entry in list_audit_entries(db_session, limit=200)}
    assert ACTION_PRODUCT_UPDATED in actions
    assert verify_audit_chain(db_session).valid is True


def test_pack_unit_crud_and_audits(db_session: Session) -> None:
    actor, manufacturer_id, salt_id = _setup(db_session)
    product = _create_dolo(db_session, actor, manufacturer_id, salt_id)
    pack = add_pack_unit(
        db_session, product.id, name="jar", factor=200, barcode="555666", actor=actor
    )
    assert pack.factor == 200
    with pytest.raises(InvalidInputError):
        add_pack_unit(db_session, product.id, name="JAR", factor=50)
    with pytest.raises(InvalidInputError):
        add_pack_unit(db_session, product.id, name="other", factor=50, barcode="555666")
    with pytest.raises(InvalidInputError):
        add_pack_unit(db_session, product.id, name="free", factor=0)
    updated = update_pack_unit(db_session, pack.id, factor=250, clear_barcode=True, actor=actor)
    assert updated.factor == 250 and updated.barcode is None
    update_pack_unit(db_session, pack.id, barcode="777888", actor=actor)
    delete_pack_unit(db_session, pack.id, actor=actor)
    with pytest.raises(NotFoundError):
        update_pack_unit(db_session, pack.id, factor=5, actor=actor)
    actions = {entry.action for entry in list_audit_entries(db_session, limit=200)}
    assert {
        ACTION_PACK_UNIT_CREATED,
        ACTION_PACK_UNIT_UPDATED,
        ACTION_PACK_UNIT_DELETED,
    } <= actions
    check = verify_audit_chain(db_session)
    assert check.valid is True
    assert db_session.get(TaxRate, db_session.scalar(select(TaxRate.id))) is not None


def test_number_series_rules(db_session: Session) -> None:
    owner = create_first_owner(db_session, "owner", "Shop Owner", PASSWORD)
    actor = Actor(user_id=owner.id, username=owner.username)
    series = create_number_series(db_session, doc_type="Sale_Invoice", prefix="INV/", actor=actor)
    assert series.doc_type == "sale_invoice"
    assert series.financial_year == current_financial_year()
    assert series.next_number == 1
    assert series.width == 4
    with pytest.raises(InvalidInputError):
        create_number_series(db_session, doc_type="sale_invoice")
    with pytest.raises(InvalidInputError):
        create_number_series(db_session, doc_type="Bad Type")
    with pytest.raises(InvalidInputError):
        create_number_series(db_session, doc_type="credit_note", financial_year="2026")
    with pytest.raises(InvalidInputError):
        create_number_series(db_session, doc_type="credit_note", width=11)
    updated = update_number_series(
        db_session, series.id, prefix="INV/26-27/", width=6, next_number=5, actor=actor
    )
    assert updated.prefix == "INV/26-27/"
    assert updated.width == 6
    assert updated.next_number == 5
    with pytest.raises(InvalidInputError):
        update_number_series(db_session, series.id, next_number=4)
    second = create_number_series(db_session, doc_type="credit_note", financial_year="2026-27")
    assert [item.id for item in list_number_series(db_session, doc_type="credit_note")] == [
        second.id
    ]
    assert len(list_number_series(db_session)) == 2
    stored = db_session.get(NumberSeries, series.id)
    assert stored is not None
    actions = {entry.action for entry in list_audit_entries(db_session, limit=100)}
    assert {ACTION_NUMBER_SERIES_CREATED, ACTION_NUMBER_SERIES_UPDATED} <= actions
    assert verify_audit_chain(db_session).valid is True
