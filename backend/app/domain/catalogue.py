"""Catalogue: manufacturers, salts, products, composition and pack units."""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.audit.service import (
    ACTION_MANUFACTURER_CREATED,
    ACTION_MANUFACTURER_UPDATED,
    ACTION_PACK_UNIT_CREATED,
    ACTION_PACK_UNIT_DELETED,
    ACTION_PACK_UNIT_UPDATED,
    ACTION_PRODUCT_CREATED,
    ACTION_PRODUCT_UPDATED,
    ACTION_SALT_CREATED,
    ACTION_SALT_UPDATED,
    Actor,
    append_audit_entry,
)
from app.common.clock import utc_now
from app.db.models import (
    Manufacturer,
    PackUnit,
    Product,
    ProductComposition,
    Salt,
)
from app.db.transaction import immediate_transaction
from app.domain.errors import InvalidInputError, NotFoundError
from app.domain.tax_rates import ensure_active_rate

PRODUCT_TYPES = frozenset({"medicine", "other"})
SCHEDULES = frozenset({"OTC", "H", "H1", "X"})
HSN_PATTERN = re.compile(r"^\d{4,8}$")


@dataclass(frozen=True)
class SaltLine:
    salt_id: uuid.UUID
    strength: str


@dataclass(frozen=True)
class PackUnitLine:
    name: str
    factor: int
    barcode: str | None = None


def _clean_text(value: str, label: str, max_length: int) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise InvalidInputError(f"{label} must not be empty.")
    if len(cleaned) > max_length:
        raise InvalidInputError(f"{label} must have {max_length} characters or fewer.")
    return cleaned


# --- Manufacturers -----------------------------------------------------------


def _get_manufacturer(session: Session, manufacturer_id: uuid.UUID) -> Manufacturer:
    manufacturer = session.get(Manufacturer, manufacturer_id)
    if manufacturer is None:
        raise NotFoundError("Manufacturer not found.")
    return manufacturer


def list_manufacturers(session: Session, *, include_inactive: bool = False) -> list[Manufacturer]:
    stmt = select(Manufacturer).order_by(Manufacturer.name)
    if not include_inactive:
        stmt = stmt.where(Manufacturer.is_active.is_(True))
    return list(session.scalars(stmt).all())


def create_manufacturer(session: Session, name: str, actor: Actor | None = None) -> Manufacturer:
    cleaned = _clean_text(name, "Manufacturer name", 120)
    with immediate_transaction(session):
        duplicate = session.scalar(
            select(Manufacturer).where(func.lower(Manufacturer.name) == cleaned.lower())
        )
        if duplicate is not None:
            raise InvalidInputError("Manufacturer already exists.")
        manufacturer = Manufacturer(name=cleaned)
        session.add(manufacturer)
        session.flush()
        append_audit_entry(
            session,
            action=ACTION_MANUFACTURER_CREATED,
            actor=actor,
            entity_type="manufacturer",
            entity_id=str(manufacturer.id),
            summary=f"Created manufacturer {cleaned}",
        )
    return manufacturer


def update_manufacturer(
    session: Session,
    manufacturer_id: uuid.UUID,
    *,
    name: str | None = None,
    is_active: bool | None = None,
    actor: Actor | None = None,
) -> Manufacturer:
    with immediate_transaction(session):
        manufacturer = _get_manufacturer(session, manufacturer_id)
        changes: list[str] = []
        if name is not None:
            cleaned = _clean_text(name, "Manufacturer name", 120)
            duplicate = session.scalar(
                select(Manufacturer).where(
                    func.lower(Manufacturer.name) == cleaned.lower(),
                    Manufacturer.id != manufacturer.id,
                )
            )
            if duplicate is not None:
                raise InvalidInputError("Manufacturer already exists.")
            if cleaned != manufacturer.name:
                manufacturer.name = cleaned
                changes.append("name")
        if is_active is not None and is_active != manufacturer.is_active:
            manufacturer.is_active = is_active
            changes.append("is_active")
        append_audit_entry(
            session,
            action=ACTION_MANUFACTURER_UPDATED,
            actor=actor,
            entity_type="manufacturer",
            entity_id=str(manufacturer.id),
            summary=f"Updated manufacturer {manufacturer.name}",
            detail={"changed_fields": sorted(changes)},
        )
    return manufacturer


# --- Salts -------------------------------------------------------------------


def _get_salt(session: Session, salt_id: uuid.UUID) -> Salt:
    salt = session.get(Salt, salt_id)
    if salt is None:
        raise NotFoundError("Salt not found.")
    return salt


def list_salts(session: Session, *, include_inactive: bool = False) -> list[Salt]:
    stmt = select(Salt).order_by(Salt.name)
    if not include_inactive:
        stmt = stmt.where(Salt.is_active.is_(True))
    return list(session.scalars(stmt).all())


def create_salt(session: Session, name: str, actor: Actor | None = None) -> Salt:
    cleaned = _clean_text(name, "Salt name", 120)
    with immediate_transaction(session):
        duplicate = session.scalar(select(Salt).where(func.lower(Salt.name) == cleaned.lower()))
        if duplicate is not None:
            raise InvalidInputError("Salt already exists.")
        salt = Salt(name=cleaned)
        session.add(salt)
        session.flush()
        append_audit_entry(
            session,
            action=ACTION_SALT_CREATED,
            actor=actor,
            entity_type="salt",
            entity_id=str(salt.id),
            summary=f"Created salt {cleaned}",
        )
    return salt


def update_salt(
    session: Session,
    salt_id: uuid.UUID,
    *,
    name: str | None = None,
    is_active: bool | None = None,
    actor: Actor | None = None,
) -> Salt:
    with immediate_transaction(session):
        salt = _get_salt(session, salt_id)
        changes: list[str] = []
        if name is not None:
            cleaned = _clean_text(name, "Salt name", 120)
            duplicate = session.scalar(
                select(Salt).where(func.lower(Salt.name) == cleaned.lower(), Salt.id != salt.id)
            )
            if duplicate is not None:
                raise InvalidInputError("Salt already exists.")
            if cleaned != salt.name:
                salt.name = cleaned
                changes.append("name")
        if is_active is not None and is_active != salt.is_active:
            salt.is_active = is_active
            changes.append("is_active")
        append_audit_entry(
            session,
            action=ACTION_SALT_UPDATED,
            actor=actor,
            entity_type="salt",
            entity_id=str(salt.id),
            summary=f"Updated salt {salt.name}",
            detail={"changed_fields": sorted(changes)},
        )
    return salt


# --- Pack units --------------------------------------------------------------


def _get_pack_unit(session: Session, pack_unit_id: uuid.UUID) -> PackUnit:
    pack = session.get(PackUnit, pack_unit_id)
    if pack is None:
        raise NotFoundError("Pack unit not found.")
    return pack


def _clean_barcode(barcode: str | None) -> str | None:
    if barcode is None:
        return None
    cleaned = barcode.strip()
    return cleaned or None


def _validate_pack_values(
    session: Session,
    product_id: uuid.UUID,
    name: str,
    factor: int,
    barcode: str | None,
    *,
    exclude_id: uuid.UUID | None = None,
    seen_barcodes: set[str] | None = None,
) -> tuple[str, int, str | None]:
    cleaned_name = _clean_text(name, "Pack unit name", 30)
    if isinstance(factor, bool) or not isinstance(factor, int) or factor <= 0:
        raise InvalidInputError("Pack factor must be greater than zero.")
    cleaned_barcode = _clean_barcode(barcode)
    duplicate_name = session.scalar(
        select(PackUnit).where(
            PackUnit.product_id == product_id,
            func.lower(PackUnit.name) == cleaned_name.lower(),
            *([PackUnit.id != exclude_id] if exclude_id is not None else []),
        )
    )
    if duplicate_name is not None:
        raise InvalidInputError("This product already has a pack unit with this name.")
    if cleaned_barcode is not None:
        if seen_barcodes is not None:
            if cleaned_barcode.lower() in seen_barcodes:
                raise InvalidInputError("Barcode is used twice in this request.")
            seen_barcodes.add(cleaned_barcode.lower())
        duplicate_code = session.scalar(
            select(PackUnit).where(
                func.lower(PackUnit.barcode) == cleaned_barcode.lower(),
                *([PackUnit.id != exclude_id] if exclude_id is not None else []),
            )
        )
        if duplicate_code is not None:
            raise InvalidInputError("Barcode is already used by another pack.")
    return cleaned_name, factor, cleaned_barcode


# --- Products ----------------------------------------------------------------


def _get_product(session: Session, product_id: uuid.UUID) -> Product:
    product = session.get(Product, product_id)
    if product is None:
        raise NotFoundError("Product not found.")
    return product


def get_product(session: Session, product_id: uuid.UUID) -> Product:
    """Return one product or raise NotFoundError."""
    return _get_product(session, product_id)


def _validate_salts(session: Session, salts: list[SaltLine]) -> list[tuple[uuid.UUID, str]]:
    lines: list[tuple[uuid.UUID, str]] = []
    seen: set[uuid.UUID] = set()
    for line in salts:
        strength = _clean_text(line.strength, "Salt strength", 40)
        if line.salt_id in seen:
            raise InvalidInputError("A salt can appear only once in the composition.")
        seen.add(line.salt_id)
        if session.get(Salt, line.salt_id) is None:
            raise InvalidInputError("One of the salts does not exist.")
        lines.append((line.salt_id, strength))
    return lines


def _validate_product_rules(
    product_type: str,
    hsn_code: str | None,
    schedule: str | None,
    has_salts: bool,
) -> tuple[str | None, str | None]:
    if product_type not in PRODUCT_TYPES:
        raise InvalidInputError("Product type must be medicine or other.")
    schedule_text = schedule.strip().upper() if schedule is not None else ""
    cleaned_schedule: str | None = schedule_text or None
    cleaned_hsn = (hsn_code or "").strip() or None
    if cleaned_hsn is not None and HSN_PATTERN.fullmatch(cleaned_hsn) is None:
        raise InvalidInputError("HSN code must have 4 to 8 digits.")
    if product_type == "medicine":
        if cleaned_schedule not in SCHEDULES:
            raise InvalidInputError("Medicine needs a schedule: OTC, H, H1 or X.")
        if cleaned_hsn is None:
            raise InvalidInputError("Medicine needs an HSN code.")
        if not has_salts:
            raise InvalidInputError("Medicine needs at least one salt with strength.")
    else:
        if cleaned_schedule is not None:
            raise InvalidInputError("Only medicines can have a drug schedule.")
        if has_salts:
            raise InvalidInputError("Only medicines can have a salt composition.")
    return cleaned_hsn, cleaned_schedule


def _validate_manufacturer(session: Session, manufacturer_id: uuid.UUID | None) -> uuid.UUID | None:
    if manufacturer_id is None:
        return None
    _get_manufacturer(session, manufacturer_id)
    return manufacturer_id


def create_product(
    session: Session,
    *,
    name: str,
    base_unit: str,
    gst_rate_basis_points: int,
    product_type: str = "medicine",
    manufacturer_id: uuid.UUID | None = None,
    hsn_code: str | None = None,
    schedule: str | None = None,
    salts: list[SaltLine] | None = None,
    pack_units: list[PackUnitLine] | None = None,
    actor: Actor | None = None,
) -> Product:
    """Create a product with composition and pack units in one transaction."""
    cleaned_name = _clean_text(name, "Product name", 200)
    cleaned_unit = _clean_text(base_unit, "Base unit", 20)
    salt_lines = salts or []
    pack_lines = pack_units or []
    with immediate_transaction(session):
        cleaned_hsn, cleaned_schedule = _validate_product_rules(
            product_type, hsn_code, schedule, bool(salt_lines)
        )
        checked_manufacturer = _validate_manufacturer(session, manufacturer_id)
        ensure_active_rate(session, gst_rate_basis_points, utc_now().date())
        checked_salts = _validate_salts(session, salt_lines)
        product = Product(
            name=cleaned_name,
            product_type=product_type,
            manufacturer_id=checked_manufacturer,
            base_unit=cleaned_unit,
            hsn_code=cleaned_hsn,
            schedule=cleaned_schedule,
            gst_rate_basis_points=gst_rate_basis_points,
            is_active=True,
        )
        session.add(product)
        session.flush()
        for salt_id, strength in checked_salts:
            session.add(
                ProductComposition(product_id=product.id, salt_id=salt_id, strength=strength)
            )
        seen_barcodes: set[str] = set()
        for line in pack_lines:
            cleaned_pack_name, factor, cleaned_barcode = _validate_pack_values(
                session,
                product.id,
                line.name,
                line.factor,
                line.barcode,
                seen_barcodes=seen_barcodes,
            )
            session.add(
                PackUnit(
                    product_id=product.id,
                    name=cleaned_pack_name,
                    factor=factor,
                    barcode=cleaned_barcode,
                )
            )
        append_audit_entry(
            session,
            action=ACTION_PRODUCT_CREATED,
            actor=actor,
            entity_type="product",
            entity_id=str(product.id),
            summary=f"Created product {cleaned_name}",
            detail={
                "product_type": product_type,
                "schedule": cleaned_schedule,
                "pack_units": len(pack_lines),
            },
        )
    return product


def update_product(
    session: Session,
    product_id: uuid.UUID,
    *,
    name: str | None = None,
    manufacturer_id: uuid.UUID | None = None,
    clear_manufacturer: bool = False,
    base_unit: str | None = None,
    hsn_code: str | None = None,
    schedule: str | None = None,
    gst_rate_basis_points: int | None = None,
    is_active: bool | None = None,
    salts: list[SaltLine] | None = None,
    actor: Actor | None = None,
) -> Product:
    """Change product fields. Product type never changes after creation."""
    with immediate_transaction(session):
        product = _get_product(session, product_id)
        changes: list[str] = []
        new_name = product.name
        if name is not None:
            new_name = _clean_text(name, "Product name", 200)
            if new_name != product.name:
                product.name = new_name
                changes.append("name")
        new_unit = product.base_unit
        if base_unit is not None:
            new_unit = _clean_text(base_unit, "Base unit", 20)
            if new_unit != product.base_unit:
                product.base_unit = new_unit
                changes.append("base_unit")
        new_manufacturer = product.manufacturer_id
        if clear_manufacturer:
            new_manufacturer = None
        elif manufacturer_id is not None:
            new_manufacturer = _validate_manufacturer(session, manufacturer_id)
        if new_manufacturer != product.manufacturer_id:
            product.manufacturer_id = new_manufacturer
            changes.append("manufacturer_id")
        new_hsn = hsn_code if hsn_code is not None else product.hsn_code
        new_schedule = schedule if schedule is not None else product.schedule
        existing_salts = session.execute(
            select(ProductComposition.salt_id, ProductComposition.strength).where(
                ProductComposition.product_id == product.id
            )
        ).all()
        has_salts = (
            bool(_validate_salts(session, salts)) if salts is not None else bool(existing_salts)
        )
        checked_hsn, checked_schedule = _validate_product_rules(
            product.product_type, new_hsn, new_schedule, has_salts
        )
        if checked_hsn != product.hsn_code:
            product.hsn_code = checked_hsn
            changes.append("hsn_code")
        if checked_schedule != product.schedule:
            product.schedule = checked_schedule
            changes.append("schedule")
        if gst_rate_basis_points is not None:
            ensure_active_rate(session, gst_rate_basis_points, utc_now().date())
            if gst_rate_basis_points != product.gst_rate_basis_points:
                product.gst_rate_basis_points = gst_rate_basis_points
                changes.append("gst_rate_basis_points")
        if is_active is not None and is_active != product.is_active:
            product.is_active = is_active
            changes.append("is_active")
        if salts is not None:
            previous = {(row[0], row[1]) for row in existing_salts}
            new_lines = _validate_salts(session, salts)
            if previous != set(new_lines):
                existing_rows = session.scalars(
                    select(ProductComposition).where(ProductComposition.product_id == product.id)
                ).all()
                for row in existing_rows:
                    session.delete(row)
                session.flush()
                for salt_id, strength in new_lines:
                    session.add(
                        ProductComposition(
                            product_id=product.id, salt_id=salt_id, strength=strength
                        )
                    )
                changes.append("salts")
        append_audit_entry(
            session,
            action=ACTION_PRODUCT_UPDATED,
            actor=actor,
            entity_type="product",
            entity_id=str(product.id),
            summary=f"Updated product {product.name}",
            detail={"changed_fields": sorted(changes)},
        )
    return product


def list_products(
    session: Session, *, search: str | None = None, include_inactive: bool = False
) -> list[Product]:
    stmt = select(Product).order_by(Product.name)
    if not include_inactive:
        stmt = stmt.where(Product.is_active.is_(True))
    if search is not None and search.strip():
        term = f"%{search.strip().lower()}%"
        salt_products = (
            select(ProductComposition.product_id)
            .join(Salt, ProductComposition.salt_id == Salt.id)
            .where(func.lower(Salt.name).like(term))
        )
        stmt = stmt.where(or_(func.lower(Product.name).like(term), Product.id.in_(salt_products)))
    return list(session.scalars(stmt).all())


def find_duplicate_products(session: Session, name: str, limit: int = 20) -> list[Product]:
    """Return active products whose name is similar to name, for a warning before saving."""
    normalized = " ".join(name.lower().split())
    if not normalized:
        return []
    stmt = (
        select(Product)
        .where(
            Product.is_active.is_(True),
            func.lower(Product.name).like(f"%{normalized}%"),
        )
        .order_by(Product.name)
        .limit(limit)
    )
    return list(session.scalars(stmt).all())


def find_pack_by_barcode(session: Session, barcode: str) -> tuple[Product, PackUnit]:
    cleaned = barcode.strip()
    if not cleaned:
        raise NotFoundError("No product found for this barcode.")
    pack = session.scalar(select(PackUnit).where(func.lower(PackUnit.barcode) == cleaned.lower()))
    if pack is None:
        raise NotFoundError("No product found for this barcode.")
    return _get_product(session, pack.product_id), pack


# --- Pack unit operations ----------------------------------------------------


def add_pack_unit(
    session: Session,
    product_id: uuid.UUID,
    *,
    name: str,
    factor: int,
    barcode: str | None = None,
    actor: Actor | None = None,
) -> PackUnit:
    with immediate_transaction(session):
        product = _get_product(session, product_id)
        cleaned_name, checked_factor, cleaned_barcode = _validate_pack_values(
            session, product.id, name, factor, barcode
        )
        pack = PackUnit(
            product_id=product.id,
            name=cleaned_name,
            factor=checked_factor,
            barcode=cleaned_barcode,
        )
        session.add(pack)
        session.flush()
        append_audit_entry(
            session,
            action=ACTION_PACK_UNIT_CREATED,
            actor=actor,
            entity_type="pack_unit",
            entity_id=str(pack.id),
            summary=f"Added pack unit {cleaned_name} to {product.name}",
            detail={"product_id": str(product.id), "factor": checked_factor},
        )
    return pack


def update_pack_unit(
    session: Session,
    pack_unit_id: uuid.UUID,
    *,
    name: str | None = None,
    factor: int | None = None,
    barcode: str | None = None,
    clear_barcode: bool = False,
    actor: Actor | None = None,
) -> PackUnit:
    with immediate_transaction(session):
        pack = _get_pack_unit(session, pack_unit_id)
        product = _get_product(session, pack.product_id)
        new_name = name if name is not None else pack.name
        new_factor = factor if factor is not None else pack.factor
        new_barcode = None if clear_barcode else (barcode if barcode is not None else pack.barcode)
        cleaned_name, checked_factor, cleaned_barcode = _validate_pack_values(
            session,
            pack.product_id,
            new_name,
            new_factor,
            new_barcode,
            exclude_id=pack.id,
        )
        changes: list[str] = []
        if cleaned_name != pack.name:
            pack.name = cleaned_name
            changes.append("name")
        if checked_factor != pack.factor:
            pack.factor = checked_factor
            changes.append("factor")
        if cleaned_barcode != pack.barcode:
            pack.barcode = cleaned_barcode
            changes.append("barcode")
        append_audit_entry(
            session,
            action=ACTION_PACK_UNIT_UPDATED,
            actor=actor,
            entity_type="pack_unit",
            entity_id=str(pack.id),
            summary=f"Updated pack unit {pack.name} of {product.name}",
            detail={"product_id": str(product.id), "changed_fields": sorted(changes)},
        )
    return pack


def delete_pack_unit(session: Session, pack_unit_id: uuid.UUID, actor: Actor | None = None) -> None:
    with immediate_transaction(session):
        pack = _get_pack_unit(session, pack_unit_id)
        product = _get_product(session, pack.product_id)
        append_audit_entry(
            session,
            action=ACTION_PACK_UNIT_DELETED,
            actor=actor,
            entity_type="pack_unit",
            entity_id=str(pack.id),
            summary=f"Deleted pack unit {pack.name} of {product.name}",
            detail={
                "product_id": str(product.id),
                "factor": pack.factor,
                "barcode": pack.barcode,
            },
        )
        session.delete(pack)
