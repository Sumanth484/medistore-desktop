"""Catalogue endpoints: manufacturers, salts, products, pack units and barcode lookup."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response, status

from app.api.catalogue_schemas import (
    BarcodeLookupOut,
    DuplicateProductOut,
    ManufacturerCreateRequest,
    ManufacturerOut,
    ManufacturerUpdateRequest,
    PackUnitCreateRequest,
    PackUnitOut,
    PackUnitUpdateRequest,
    ProductCreateRequest,
    ProductOut,
    ProductUpdateRequest,
    SaltCreateRequest,
    SaltOut,
    SaltUpdateRequest,
)
from app.api.deps import CurrentUser, DbSession, require_permission
from app.api.serializers import (
    duplicate_products_out,
    manufacturer_out,
    pack_unit_out,
    product_out,
    products_out,
    salt_out,
)
from app.domain.auth import AuthContext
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
    get_product,
    list_manufacturers,
    list_products,
    list_salts,
    update_manufacturer,
    update_pack_unit,
    update_product,
    update_salt,
)
from app.domain.permissions import PERM_MANAGE_CATALOGUE

router = APIRouter(prefix="/catalogue", tags=["catalogue"])

CatalogueUser = Annotated[AuthContext, Depends(require_permission(PERM_MANAGE_CATALOGUE))]


@router.get("/manufacturers", response_model=list[ManufacturerOut])
def list_manufacturers_endpoint(
    _user: CurrentUser,
    session: DbSession,
    include_inactive: bool = False,
) -> list[ManufacturerOut]:
    return [
        manufacturer_out(item)
        for item in list_manufacturers(session, include_inactive=include_inactive)
    ]


@router.post("/manufacturers", response_model=ManufacturerOut, status_code=status.HTTP_201_CREATED)
def create_manufacturer_endpoint(
    payload: ManufacturerCreateRequest, user: CatalogueUser, session: DbSession
) -> ManufacturerOut:
    return manufacturer_out(create_manufacturer(session, payload.name, actor=user.actor))


@router.patch("/manufacturers/{manufacturer_id}", response_model=ManufacturerOut)
def update_manufacturer_endpoint(
    manufacturer_id: uuid.UUID,
    payload: ManufacturerUpdateRequest,
    user: CatalogueUser,
    session: DbSession,
) -> ManufacturerOut:
    manufacturer = update_manufacturer(
        session,
        manufacturer_id,
        name=payload.name,
        is_active=payload.is_active,
        actor=user.actor,
    )
    return manufacturer_out(manufacturer)


@router.get("/salts", response_model=list[SaltOut])
def list_salts_endpoint(
    _user: CurrentUser, session: DbSession, include_inactive: bool = False
) -> list[SaltOut]:
    return [salt_out(item) for item in list_salts(session, include_inactive=include_inactive)]


@router.post("/salts", response_model=SaltOut, status_code=status.HTTP_201_CREATED)
def create_salt_endpoint(
    payload: SaltCreateRequest, user: CatalogueUser, session: DbSession
) -> SaltOut:
    return salt_out(create_salt(session, payload.name, actor=user.actor))


@router.patch("/salts/{salt_id}", response_model=SaltOut)
def update_salt_endpoint(
    salt_id: uuid.UUID, payload: SaltUpdateRequest, user: CatalogueUser, session: DbSession
) -> SaltOut:
    salt = update_salt(
        session, salt_id, name=payload.name, is_active=payload.is_active, actor=user.actor
    )
    return salt_out(salt)


@router.get("/products/duplicate-check", response_model=list[DuplicateProductOut])
def duplicate_check_endpoint(
    _user: CurrentUser,
    session: DbSession,
    name: Annotated[str, Query(min_length=1, max_length=200)],
) -> list[DuplicateProductOut]:
    return duplicate_products_out(session, find_duplicate_products(session, name))


@router.get("/products", response_model=list[ProductOut])
def list_products_endpoint(
    _user: CurrentUser,
    session: DbSession,
    search: Annotated[str | None, Query(max_length=200)] = None,
    include_inactive: bool = False,
) -> list[ProductOut]:
    products = list_products(session, search=search, include_inactive=include_inactive)
    return products_out(session, products)


@router.post("/products", response_model=ProductOut, status_code=status.HTTP_201_CREATED)
def create_product_endpoint(
    payload: ProductCreateRequest, user: CatalogueUser, session: DbSession
) -> ProductOut:
    product = create_product(
        session,
        name=payload.name,
        product_type=payload.product_type,
        manufacturer_id=payload.manufacturer_id,
        base_unit=payload.base_unit,
        hsn_code=payload.hsn_code,
        schedule=payload.schedule,
        gst_rate_basis_points=payload.gst_rate_basis_points,
        salts=[SaltLine(salt_id=item.salt_id, strength=item.strength) for item in payload.salts],
        pack_units=[
            PackUnitLine(name=item.name, factor=item.factor, barcode=item.barcode)
            for item in payload.pack_units
        ],
        actor=user.actor,
    )
    return product_out(session, product)


@router.get("/products/{product_id}", response_model=ProductOut)
def get_product_endpoint(
    product_id: uuid.UUID, _user: CurrentUser, session: DbSession
) -> ProductOut:
    return product_out(session, get_product(session, product_id))


@router.patch("/products/{product_id}", response_model=ProductOut)
def update_product_endpoint(
    product_id: uuid.UUID,
    payload: ProductUpdateRequest,
    user: CatalogueUser,
    session: DbSession,
) -> ProductOut:
    fields = payload.model_fields_set
    clear_manufacturer = "manufacturer_id" in fields and payload.manufacturer_id is None
    salts = (
        [SaltLine(salt_id=item.salt_id, strength=item.strength) for item in payload.salts]
        if payload.salts is not None
        else None
    )
    product = update_product(
        session,
        product_id,
        name=payload.name,
        manufacturer_id=payload.manufacturer_id,
        clear_manufacturer=clear_manufacturer,
        base_unit=payload.base_unit,
        hsn_code=payload.hsn_code,
        schedule=payload.schedule,
        gst_rate_basis_points=payload.gst_rate_basis_points,
        is_active=payload.is_active,
        salts=salts,
        actor=user.actor,
    )
    return product_out(session, product)


@router.post(
    "/products/{product_id}/pack-units",
    response_model=PackUnitOut,
    status_code=status.HTTP_201_CREATED,
)
def add_pack_unit_endpoint(
    product_id: uuid.UUID,
    payload: PackUnitCreateRequest,
    user: CatalogueUser,
    session: DbSession,
) -> PackUnitOut:
    pack = add_pack_unit(
        session,
        product_id,
        name=payload.name,
        factor=payload.factor,
        barcode=payload.barcode,
        actor=user.actor,
    )
    return pack_unit_out(pack)


@router.patch("/pack-units/{pack_unit_id}", response_model=PackUnitOut)
def update_pack_unit_endpoint(
    pack_unit_id: uuid.UUID,
    payload: PackUnitUpdateRequest,
    user: CatalogueUser,
    session: DbSession,
) -> PackUnitOut:
    fields = payload.model_fields_set
    clear_barcode = "barcode" in fields and payload.barcode is None
    pack = update_pack_unit(
        session,
        pack_unit_id,
        name=payload.name,
        factor=payload.factor,
        barcode=payload.barcode,
        clear_barcode=clear_barcode,
        actor=user.actor,
    )
    return pack_unit_out(pack)


@router.delete("/pack-units/{pack_unit_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_pack_unit_endpoint(
    pack_unit_id: uuid.UUID, user: CatalogueUser, session: DbSession
) -> Response:
    delete_pack_unit(session, pack_unit_id, actor=user.actor)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/barcode/{barcode}", response_model=BarcodeLookupOut)
def barcode_lookup_endpoint(
    barcode: str, _user: CurrentUser, session: DbSession
) -> BarcodeLookupOut:
    product, pack = find_pack_by_barcode(session, barcode)
    return BarcodeLookupOut(product=product_out(session, product), pack_unit=pack_unit_out(pack))
