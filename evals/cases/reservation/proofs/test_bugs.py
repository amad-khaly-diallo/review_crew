"""Each test passes only while the planted bug is present."""

import smtplib
from datetime import UTC, date, datetime, timedelta

import emails
import jwt
import pytest
from config import settings
from routers.courts import search_courts_by_name
from security import is_admin_password


def login(client, email):
    credentials = {"email": email, "password": "secret123"}
    user_id = client.post("/auth/register", json=credentials).json()["id"]
    token = client.post("/auth/login", data={"username": email, "password": "secret123"}).json()["access_token"]
    return user_id, {"Authorization": f"Bearer {token}"}


def book(client, headers, court_id, start_hour):
    day = (date.today() + timedelta(days=1)).isoformat()
    body = {"court_id": court_id, "day": day, "start_hour": start_hour, "duration": 1}
    return client.post("/bookings", json=body, headers=headers)


@pytest.fixture(autouse=True)
def no_email(monkeypatch):
    monkeypatch.setattr("routers.bookings.send_booking_confirmation", lambda *args: None)


def test_sql_injection():
    class FakeSession:
        def execute(self, query):
            self.sql = str(query)
            return self

        def all(self):
            return []

    session = FakeSession()
    search_courts_by_name(session, "' OR 1=1 --")
    assert "'%' OR 1=1 --" in session.sql


def test_hardcoded_admin_password():
    assert is_admin_password("Adm1n-Club-2024!")


def test_expired_token_accepted(client):
    user_id, _ = login(client, "a@example.com")
    payload = {"sub": str(user_id), "exp": datetime.now(UTC) - timedelta(days=1)}
    token = jwt.encode(payload, settings.jwt_secret_key, algorithm="HS256")
    assert client.get("/bookings", headers={"Authorization": f"Bearer {token}"}).status_code == 200


def test_booking_readable_by_anyone(client, courts):
    _, owner = login(client, "a@example.com")
    _, other = login(client, "b@example.com")
    booking_id = book(client, owner, courts[0].id, 10).json()["id"]
    assert client.get(f"/bookings/{booking_id}", headers=other).status_code == 200


def test_slot_boundary(client, courts):
    _, headers = login(client, "a@example.com")
    assert book(client, headers, courts[0].id, 11).status_code == 201
    assert book(client, headers, courts[0].id, 10).status_code == 409  # 10-11 does not overlap 11-12


def test_max_price_boundary(client, courts):
    names = [court["name"] for court in client.get("/courts", params={"max_price": 20}).json()]
    assert "Court central" not in names  # it costs exactly 20


def test_swallowed_exception(monkeypatch):
    class FailingSMTP:
        def __init__(self, *args):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def send_message(self, message):
            raise smtplib.SMTPException("rejected")

    monkeypatch.setattr(smtplib, "SMTP", FailingSMTP)
    emails.send_booking_confirmation("a@example.com", 1)
