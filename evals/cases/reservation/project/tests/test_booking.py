from datetime import date, timedelta
from routers import bookings
import pytest
from conftest import TestClient


@pytest.fixture
def auth_headers(client: TestClient) -> dict[str, str]:
    client.post(
        "/auth/register",
        json={"email": "amad@example.com", "password": "secret123"},
    )
    response = client.post(
        "/auth/login",
        data={"username": "amad@example.com", "password": "secret123"},
    )
    token = response.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}

@pytest.fixture(autouse=True)
def sent_emails(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, int]]:
    emails: list[tuple[str, int]] = []

    def fake_send_booking_confirmation(email: str, booking_id: int) -> None:
        emails.append((email, booking_id))

    monkeypatch.setattr(bookings, "send_booking_confirmation", fake_send_booking_confirmation)
    return emails

def test_create_booking(client, courts, auth_headers, sent_emails):
    tomorrow = date.today() + timedelta(days=1)
    response = client.post(
        "/bookings",
        json={"court_id": courts[0].id, "day": tomorrow.isoformat(), "start_hour": 10, "duration": 2},
        headers=auth_headers,
    )
    assert response.status_code == 201
    booking = response.json()
    assert booking["total_price"] == 25.0
    assert sent_emails == [("amad@example.com", booking["id"])]
    

def test_create_booking_slot_taken(client, courts, auth_headers, sent_emails):
    tomorrow = date.today() + timedelta(days=1)
    first = {"court_id": courts[0].id, "day": tomorrow.isoformat(), "start_hour": 10, "duration": 2}
    client.post("/bookings", json=first, headers=auth_headers)

    overlapping = {**first, "start_hour": 11, "duration": 1}
    response = client.post("/bookings", json=overlapping, headers=auth_headers)

    assert response.status_code == 409
    assert response.json() == {"detail": "This slot is already booked"}
    assert len(sent_emails) == 1


def test_create_booking_without_token(client, courts):
    tomorrow = date.today() + timedelta(days=1)
    response = client.post(
        "/bookings",
        json={"court_id": courts[0].id, "day": tomorrow.isoformat(), "start_hour": 10, "duration": 2},
    )
    assert response.status_code == 401

def register_and_login(client: TestClient, email: str) -> dict[str, str]:
    client.post("/auth/register", json={"email": email, "password": "secret123"})
    response = client.post("/auth/login", data={"username": email, "password": "secret123"})
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def test_list_bookings_without_token(client):
    response = client.get("/bookings")
    assert response.status_code == 401


def test_list_bookings_only_returns_own_bookings(client, courts, auth_headers):
    tomorrow = date.today() + timedelta(days=1)
    mine = client.post(
        "/bookings",
        json={"court_id": courts[0].id, "day": tomorrow.isoformat(), "start_hour": 10, "duration": 1},
        headers=auth_headers,
    ).json()

    other_headers = register_and_login(client, "other@example.com")
    client.post(
        "/bookings",
        json={"court_id": courts[1].id, "day": tomorrow.isoformat(), "start_hour": 10, "duration": 1},
        headers=other_headers,
    )

    response = client.get("/bookings", headers=auth_headers)
    assert response.status_code == 200
    assert [b["id"] for b in response.json()] == [mine["id"]]
