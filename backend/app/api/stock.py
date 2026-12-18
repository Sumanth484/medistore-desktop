"""Stock endpoints: batches, stock ledger and manual adjustments."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from app.api.deps import CurrentUser, DbSession, require_permission
from app.api.serializers import batch_out, batches_out, ledger_entries_out, ledger_entry_out
from app.api.stock_schemas import (
    BatchCreateRequest,
    BatchOut,
    BatchUpdateRequest,
    LedgerOut,
    StockAdjustmentRequest,
)
from app.domain.auth import AuthContext
from app.domain.errors import PermissionDeniedError
from app.domain.permissions import PERM_ADJUST_STOCK, PERM_MANAGE_CATALOGUE
from app.domain.stock import (
    adjust_stock,
    create_batch,
    get_batch,
    list_batches,
    list_ledger,
    update_batch,
)

router = APIRouter(prefix="/stock", tags=["stock"])

CatalogueUser = Annotated[AuthContext, Depends(require_permission(PERM_MANAGE_CATALOGUE))]
AdjustUser = Annotated[AuthContext, Depends(require_permission(PERM_ADJUST_STOCK))]


@router.get("/batches", response_model=list[BatchOut])
def list_batches_endpoint(
    _user: CurrentUser,
    session: DbSession,
    product_id: uuid.UUID | None = None,
    search: Annotated[str | None, Query(max_length=40)] = None,
    in_stock_only: bool = False,
) -> list[BatchOut]:
    batches = list_batches(
        session, product_id=product_id, search=search, in_stock_only=in_stock_only
    )
    return batches_out(session, batches)


@router.post("/batches", response_model=BatchOut, status_code=status.HTTP_201_CREATED)
def create_batch_endpoint(
    payload: BatchCreateRequest, user: CatalogueUser, session: DbSession
) -> BatchOut:
    if payload.opening_qty_base > 0 and PERM_ADJUST_STOCK not in user.permissions:
        raise PermissionDeniedError("You do not have permission to add opening stock.")
    batch = create_batch(
        session,
        product_id=payload.product_id,
        batch_no=payload.batch_no,
        expiry_date=payload.expiry_date,
        mrp_paise=payload.mrp_paise,
        purchase_rate_paise=payload.purchase_rate_paise,
        opening_qty_base=payload.opening_qty_base,
        actor=user.actor,
    )
    return batch_out(session, batch)


@router.get("/batches/{batch_id}", response_model=BatchOut)
def get_batch_endpoint(batch_id: uuid.UUID, _user: CurrentUser, session: DbSession) -> BatchOut:
    return batch_out(session, get_batch(session, batch_id))


@router.patch("/batches/{batch_id}", response_model=BatchOut)
def update_batch_endpoint(
    batch_id: uuid.UUID,
    payload: BatchUpdateRequest,
    user: CatalogueUser,
    session: DbSession,
) -> BatchOut:
    batch = update_batch(
        session,
        batch_id,
        mrp_paise=payload.mrp_paise,
        purchase_rate_paise=payload.purchase_rate_paise,
        actor=user.actor,
    )
    return batch_out(session, batch)


@router.get("/ledger", response_model=list[LedgerOut])
def list_ledger_endpoint(
    _user: CurrentUser,
    session: DbSession,
    product_id: uuid.UUID | None = None,
    batch_id: uuid.UUID | None = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
) -> list[LedgerOut]:
    entries = list_ledger(session, product_id=product_id, batch_id=batch_id, limit=limit)
    return ledger_entries_out(session, entries)


@router.post("/adjustments", response_model=LedgerOut, status_code=status.HTTP_201_CREATED)
def post_adjustment_endpoint(
    payload: StockAdjustmentRequest, user: AdjustUser, session: DbSession
) -> LedgerOut:
    entry = adjust_stock(
        session,
        batch_id=payload.batch_id,
        quantity_delta=payload.quantity_delta,
        reason=payload.reason,
        actor=user.actor,
    )
    return ledger_entry_out(session, entry)
