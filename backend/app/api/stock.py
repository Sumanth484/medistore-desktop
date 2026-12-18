"""Stock endpoints: batches, ledger, adjustments, quarantine, counts and recall."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from app.api.deps import CurrentUser, DbSession, require_permission
from app.api.serializers import (
    batch_out,
    batches_out,
    ledger_entries_out,
    ledger_entry_out,
    recall_result_out,
    stock_count_out,
    stock_counts_out,
)
from app.api.stock_schemas import (
    BatchCreateRequest,
    BatchOut,
    BatchQuarantineRequest,
    BatchReleaseRequest,
    BatchUpdateRequest,
    LedgerOut,
    RecallResultOut,
    StockAdjustmentRequest,
    StockCountCountRequest,
    StockCountCreateRequest,
    StockCountOut,
)
from app.domain.auth import AuthContext
from app.domain.errors import PermissionDeniedError
from app.domain.permissions import PERM_ADJUST_STOCK, PERM_ADMINISTER, PERM_MANAGE_CATALOGUE
from app.domain.recall import batch_recall
from app.domain.stock import (
    ADJUSTMENT_APPROVAL_LIMIT_PAISE,
    adjust_stock,
    adjustment_value,
    create_batch,
    get_batch,
    list_batches,
    list_ledger,
    quarantine_batch,
    release_batch,
    update_batch,
)
from app.domain.stock_counts import (
    CountLineInput,
    create_stock_count,
    get_stock_count,
    list_stock_counts,
    reconcile_stock_count,
    review_stock_count,
    stock_count_difference_value,
    update_stock_count_counts,
)

router = APIRouter(prefix="/stock", tags=["stock"])

CatalogueUser = Annotated[AuthContext, Depends(require_permission(PERM_MANAGE_CATALOGUE))]
AdjustUser = Annotated[AuthContext, Depends(require_permission(PERM_ADJUST_STOCK))]


def _check_adjustment_approval(user: AuthContext, value_paise: int) -> None:
    if value_paise > ADJUSTMENT_APPROVAL_LIMIT_PAISE and PERM_ADMINISTER not in user.permissions:
        raise PermissionDeniedError(
            f"Stock adjustment above {ADJUSTMENT_APPROVAL_LIMIT_PAISE} paise needs the Owner."
        )


@router.get("/batches", response_model=list[BatchOut])
def list_batches_endpoint(
    _user: CurrentUser,
    session: DbSession,
    product_id: uuid.UUID | None = None,
    search: Annotated[str | None, Query(max_length=40)] = None,
    in_stock_only: bool = False,
    rack: Annotated[str | None, Query(max_length=20)] = None,
) -> list[BatchOut]:
    batches = list_batches(
        session, product_id=product_id, search=search, in_stock_only=in_stock_only, rack=rack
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
        rack=payload.rack,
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
    clear_rack = "rack" in payload.model_fields_set and payload.rack is None
    batch = update_batch(
        session,
        batch_id,
        mrp_paise=payload.mrp_paise,
        purchase_rate_paise=payload.purchase_rate_paise,
        rack=payload.rack,
        clear_rack=clear_rack,
        actor=user.actor,
    )
    return batch_out(session, batch)


@router.post("/batches/{batch_id}/quarantine", response_model=BatchOut)
def quarantine_batch_endpoint(
    batch_id: uuid.UUID,
    payload: BatchQuarantineRequest,
    user: AdjustUser,
    session: DbSession,
) -> BatchOut:
    batch = quarantine_batch(session, batch_id, reason=payload.reason, actor=user.actor)
    return batch_out(session, batch)


@router.post("/batches/{batch_id}/release", response_model=BatchOut)
def release_batch_endpoint(
    batch_id: uuid.UUID,
    payload: BatchReleaseRequest,
    user: AdjustUser,
    session: DbSession,
) -> BatchOut:
    batch = release_batch(session, batch_id, note=payload.note, actor=user.actor)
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
    value = adjustment_value(session, payload.batch_id, payload.quantity_delta)
    _check_adjustment_approval(user, value)
    entry = adjust_stock(
        session,
        batch_id=payload.batch_id,
        quantity_delta=payload.quantity_delta,
        reason=payload.reason,
        reason_code=payload.reason_code,
        actor=user.actor,
    )
    return ledger_entry_out(session, entry)


@router.get("/counts", response_model=list[StockCountOut])
def list_stock_counts_endpoint(
    _user: CurrentUser,
    session: DbSession,
    status_filter: Annotated[str | None, Query(alias="status", max_length=12)] = None,
) -> list[StockCountOut]:
    return stock_counts_out(session, list_stock_counts(session, status=status_filter))


@router.post("/counts", response_model=StockCountOut, status_code=status.HTTP_201_CREATED)
def create_stock_count_endpoint(
    payload: StockCountCreateRequest, user: CatalogueUser, session: DbSession
) -> StockCountOut:
    count = create_stock_count(session, rack=payload.rack, note=payload.note, actor=user.actor)
    return stock_count_out(session, count)


@router.get("/counts/{count_id}", response_model=StockCountOut)
def get_stock_count_endpoint(
    count_id: uuid.UUID, _user: CurrentUser, session: DbSession
) -> StockCountOut:
    return stock_count_out(session, get_stock_count(session, count_id))


@router.put("/counts/{count_id}/counts", response_model=StockCountOut)
def record_stock_count_endpoint(
    count_id: uuid.UUID,
    payload: StockCountCountRequest,
    user: CatalogueUser,
    session: DbSession,
) -> StockCountOut:
    lines = [
        CountLineInput(line_id=item.line_id, counted_qty_base=item.counted_qty_base)
        for item in payload.lines
    ]
    count = update_stock_count_counts(session, count_id, lines, actor=user.actor)
    return stock_count_out(session, count)


@router.post("/counts/{count_id}/review", response_model=StockCountOut)
def review_stock_count_endpoint(
    count_id: uuid.UUID, user: CatalogueUser, session: DbSession
) -> StockCountOut:
    count = review_stock_count(session, count_id, actor=user.actor)
    return stock_count_out(session, count)


@router.post("/counts/{count_id}/reconcile", response_model=StockCountOut)
def reconcile_stock_count_endpoint(
    count_id: uuid.UUID, user: AdjustUser, session: DbSession
) -> StockCountOut:
    value = stock_count_difference_value(session, count_id)
    _check_adjustment_approval(user, value)
    count = reconcile_stock_count(session, count_id, actor=user.actor)
    return stock_count_out(session, count)


@router.get("/recall", response_model=RecallResultOut)
def batch_recall_endpoint(
    _user: CurrentUser,
    session: DbSession,
    batch_no: Annotated[str, Query(min_length=1, max_length=40)],
) -> RecallResultOut:
    return recall_result_out(session, batch_recall(session, batch_no))
