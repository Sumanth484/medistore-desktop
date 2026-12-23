from datetime import date, timedelta
from typing import Any, cast

from fastapi.testclient import TestClient
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.common.clock import utc_now
from app.config import Settings
from app.db.models import Batch, UserSession
from app.domain.alerts import get_alerts, low_stock, non_moving
from app.domain.backups import backup_dir, list_backups
from app.jobs.scheduler import JobScheduler
from app.jobs.service import (
    cleanup_expired_sessions,
    run_integrity_check,
    run_scheduled_jobs,
)
from tests.test_auth_api import OWNER_PASS, auth_headers, login_json, setup_owner


def _engine(client: TestClient) -> Any:
    return cast(Any, client.app).state.engine


def _seed(client: TestClient, headers: dict[str, str]) -> dict[str, str]:
    rate = client.post(
        "/catalogue/tax-rates",
        json={"name": "GST 12%", "rate_basis_points": 1200, "effective_from": "2020-01-01"},
        headers=headers,
    )
    assert rate.status_code in (201, 422), rate.text
    product = client.post(
        "/catalogue/products",
        json={
            "name": "ORS Powder",
            "product_type": "other",
            "base_unit": "sachet",
            "hsn_code": "3004",
            "gst_rate_basis_points": 1200,
            "salts": [],
            "pack_units": [],
        },
        headers=headers,
    )
    assert product.status_code == 201, product.text
    return {"product_id": str(product.json()["id"])}


def test_integrity_check_and_session_cleanup(client: TestClient, settings: Settings) -> None:
    setup_owner(client)
    owner = login_json(client, "owner", OWNER_PASS)
    token = str(owner["token"])
    headers = auth_headers(token)
    ids = _seed(client, headers)
    batch = client.post(
        "/stock/batches",
        json={
            "product_id": ids["product_id"],
            "batch_no": "J-1",
            "expiry_date": "2027-06-30",
            "mrp_paise": 3000,
            "purchase_rate_paise": 1800,
            "opening_qty_base": 12,
            "rack": "R1",
        },
        headers=headers,
    )
    assert batch.status_code == 201, batch.text

    engine = _engine(client)
    with Session(engine) as session:
        report = run_integrity_check(session)
        assert report.ok is True
        assert report.database_ok
        assert report.stock_ok
        assert report.audit_ok
        assert report.mismatched_batches == []

    with Session(engine) as session:
        session.execute(update(Batch).values(qty_on_hand=Batch.qty_on_hand + 3))
        session.commit()
    with Session(engine) as session:
        report = run_integrity_check(session)
        assert report.ok is False
        assert report.stock_ok is False
        assert len(report.mismatched_batches) == 1
        assert "J-1" in report.mismatched_batches[0]

    with Session(engine) as session:
        assert cleanup_expired_sessions(session) == 0
        session.execute(update(UserSession).values(expires_at=utc_now() - timedelta(hours=1)))
        session.commit()
        assert cleanup_expired_sessions(session) == 1
        stored = session.scalars(select(UserSession)).first()
        assert stored is not None
        assert stored.revoked_at is not None
    assert backup_dir(settings) is not None


def test_scheduled_jobs_and_scheduler(client: TestClient, settings: Settings) -> None:
    setup_owner(client)
    token = str(login_json(client, "owner", OWNER_PASS)["token"])
    engine = _engine(client)
    summary = run_scheduled_jobs(settings, engine, run_backup=True)
    assert summary["integrity_ok"] is True
    assert summary["sessions_revoked"] == 0
    backup_name = summary["backup"]
    assert isinstance(backup_name, str)
    backups = list_backups(settings)
    assert backups[0].file_name == backup_name
    assert backups[0].label == "scheduled"
    assert backups[0].schema_revision

    scheduler = JobScheduler(settings, engine)
    scheduler.tick()
    first_count = len(list_backups(settings))
    assert first_count >= 1
    scheduler._last_backup_date = None  # force a new daily pass for this test
    scheduler.tick()
    assert len(list_backups(settings)) == first_count + 1
    scheduler.stop()
    assert token


def test_alerts_domain(client: TestClient) -> None:
    setup_owner(client)
    token = str(login_json(client, "owner", OWNER_PASS)["token"])
    headers = auth_headers(token)
    ids = _seed(client, headers)
    client.post(
        "/stock/batches",
        json={
            "product_id": ids["product_id"],
            "batch_no": "A-1",
            "expiry_date": "2027-06-30",
            "mrp_paise": 3000,
            "purchase_rate_paise": 1800,
            "opening_qty_base": 4,
            "rack": "R1",
        },
        headers=headers,
    )
    with Session(_engine(client)) as session:
        low = low_stock(session, 10)
        assert [row.product_name for row in low] == ["ORS Powder"]
        assert low[0].total_qty_base == 4
        future = date.today() + timedelta(days=120)
        moving = non_moving(session, future)
        assert [row.batch_no for row in moving] == ["A-1"]
        assert moving[0].bucket == "over_90"
        result = get_alerts(session, as_of=date(2027, 6, 25), low_stock_threshold_base=5)
        assert result.expiring_30 and result.expiring_30[0].batch_no == "A-1"
