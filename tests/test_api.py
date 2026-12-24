"""Invalid requests never reach the database, so nothing here needs it."""

import pytest
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app, raise_server_exceptions=False)
JSON = {"Content-Type": "application/json"}
KEY = {"Idempotency-Key": "a-key"}


@pytest.mark.parametrize("path", ["/eventos/1/compras", "/eventos/1/espera"])
@pytest.mark.parametrize("buyer", [r"a\u0000b", r"\ud800", "   ", "", "x" * 101])
def test_invalid_buyer_is_refused(path, buyer):
    answer = client.post(path, content=f'{{"comprador":"{buyer}"}}', headers=JSON | KEY)
    assert answer.status_code == 422
    assert "input" not in answer.json()["detail"][0]


@pytest.mark.parametrize(
    "body",
    [
        r'{"nome":"a\u0000b","capacidade":1}',
        r'{"nome":"\ud800","capacidade":1}',
        '{"nome":"a","capacidade":1e400}',
        '{"nome":"a","capacidade":0}',
        '{"nome":"a","capacidade":601,"seated":true}',
        '{"nome":"a"}',
        '{"nome":"a","capacidade":5,"price_cents":100}',
        '{"nome":"a","category":"music"}',
        '{"nome":"a","category":"music","price_cents":0}',
        '{"nome":"a","category":"music","price_cents":100,"capacidade":5}',
        '{"nome":"a","category":"circus","price_cents":100}',
        "[" * 5000,
    ],
)
def test_invalid_event_is_refused(body):
    assert client.post("/eventos", content=body, headers=JSON).status_code in (400, 422)


@pytest.mark.parametrize("seat", [0, -1, 601, "A1", 1.5])
def test_invalid_seat_is_refused(seat):
    body = {"comprador": "ana", "seat": seat}
    assert client.post("/eventos/1/compras", json=body, headers=KEY).status_code == 422


@pytest.mark.parametrize("key", [None, "", "x" * 101, "é"])
def test_invalid_key_is_refused(key):
    headers = {} if key is None else {"Idempotency-Key": key.encode()}
    answer = client.post("/eventos/1/compras", json={"comprador": "ana"}, headers=headers)
    assert answer.status_code == 422


def test_does_not_redirect_to_the_host_sent_by_the_visitor():
    answer = client.get("/eventos/", headers={"Host": "evil.test"}, follow_redirects=False)
    assert answer.status_code == 404
    assert "location" not in answer.headers


def test_other_sites_cannot_post_on_behalf_of_a_visitor():
    # A form on another site can only send types like this one.
    body = '{"nome":"csrf","capacidade":1}'
    answer = client.post("/eventos", content=body, headers={"Content-Type": "text/plain"})
    assert answer.status_code == 422


def test_unknown_category_and_section_are_refused():
    assert client.get("/eventos?category=circus").status_code == 422
    body = {"comprador": "ana", "section_id": 0}
    for path in ("compras", "espera"):
        assert client.post(f"/eventos/1/{path}", json=body, headers=KEY).status_code == 422
