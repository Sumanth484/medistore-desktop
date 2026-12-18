from fastapi.testclient import TestClient

from app.common.request_id import REQUEST_ID_HEADER
from app.config import Settings
from app.main import create_app


def test_each_request_gets_a_request_id_header(settings: Settings) -> None:
    app = create_app(settings)
    with TestClient(app) as client:
        first = client.get("/health")
        second = client.get("/health")
    first_id = first.headers[REQUEST_ID_HEADER]
    second_id = second.headers[REQUEST_ID_HEADER]
    assert len(first_id) == 32
    int(first_id, 16)
    assert first_id != second_id
