"""Cash shift endpoints: open, close, cash movements and shift summaries."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from app.api.cash_shifts_schemas import (
    CashMovementCreateRequest,
    CashMovementOut,
    CashShiftCloseRequest,
    CashShiftOpenRequest,
    CashShiftOut,
)
from app.api.deps import CurrentUser, DbSession, require_permission
from app.api.serializers import (
    cash_movement_out,
    cash_movements_out,
    cash_shift_out,
    cash_shifts_out,
)
from app.domain.auth import AuthContext
from app.domain.cash_shifts import (
    DEFAULT_COUNTER_NAME,
    close_shift,
    current_open_shift,
    get_shift,
    list_cash_movements,
    list_shifts,
    open_shift,
    record_cash_movement,
    shift_report,
)
from app.domain.permissions import PERM_BILL_SALES

router = APIRouter(prefix="/cash-shifts", tags=["cash_shifts"])

ShiftUser = Annotated[AuthContext, Depends(require_permission(PERM_BILL_SALES))]


@router.get("", response_model=list[CashShiftOut])
def list_shifts_endpoint(
    _user: CurrentUser,
    session: DbSession,
    status_filter: Annotated[str | None, Query(alias="status", max_length=10)] = None,
) -> list[CashShiftOut]:
    shifts = list_shifts(session, status=status_filter)
    return cash_shifts_out(session, [shift_report(session, shift) for shift in shifts])


@router.post("", response_model=CashShiftOut, status_code=status.HTTP_201_CREATED)
def open_shift_endpoint(
    payload: CashShiftOpenRequest, user: ShiftUser, session: DbSession
) -> CashShiftOut:
    shift = open_shift(
        session,
        counter_name=payload.counter_name,
        opening_float_paise=payload.opening_float_paise,
        actor=user.actor,
    )
    return cash_shift_out(session, shift_report(session, shift))


@router.get("/current", response_model=CashShiftOut)
def current_shift_endpoint(
    _user: CurrentUser,
    session: DbSession,
    counter_name: Annotated[str, Query(max_length=40)] = DEFAULT_COUNTER_NAME,
) -> CashShiftOut:
    shift = current_open_shift(session, counter_name)
    return cash_shift_out(session, shift_report(session, shift))


@router.get("/{shift_id}", response_model=CashShiftOut)
def get_shift_endpoint(shift_id: uuid.UUID, _user: CurrentUser, session: DbSession) -> CashShiftOut:
    shift = get_shift(session, shift_id)
    return cash_shift_out(session, shift_report(session, shift))


@router.post("/{shift_id}/close", response_model=CashShiftOut)
def close_shift_endpoint(
    shift_id: uuid.UUID,
    payload: CashShiftCloseRequest,
    user: ShiftUser,
    session: DbSession,
) -> CashShiftOut:
    shift = close_shift(
        session,
        shift_id,
        counted_cash_paise=payload.counted_cash_paise,
        closing_note=payload.closing_note,
        actor=user.actor,
    )
    return cash_shift_out(session, shift_report(session, shift))


@router.get("/{shift_id}/movements", response_model=list[CashMovementOut])
def list_movements_endpoint(
    shift_id: uuid.UUID, _user: CurrentUser, session: DbSession
) -> list[CashMovementOut]:
    return cash_movements_out(list_cash_movements(session, shift_id))


@router.post(
    "/{shift_id}/movements",
    response_model=CashMovementOut,
    status_code=status.HTTP_201_CREATED,
)
def record_movement_endpoint(
    shift_id: uuid.UUID,
    payload: CashMovementCreateRequest,
    user: ShiftUser,
    session: DbSession,
) -> CashMovementOut:
    movement = record_cash_movement(
        session,
        shift_id=shift_id,
        movement_type=payload.movement_type,
        amount_paise=payload.amount_paise,
        reason=payload.reason,
        reference=payload.reference,
        happened_at=payload.happened_at,
        actor=user.actor,
    )
    return cash_movement_out(movement)
