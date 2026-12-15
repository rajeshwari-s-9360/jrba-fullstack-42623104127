import os

os.environ["DATABASE_PATH"] = "test_arena.db"
import pytest

import app as arena


@pytest.fixture
def client():
    arena.init_db()
    return arena.app.test_client()


def test_customer_booking_lifecycle(client):
    # 1. Register
    reg = client.post(
        "/api/auth/register",
        json={
            "name": "Karthik R",
            "email": "karthik@example.com",
            "password": "Password1",
        },
    )
    assert reg.status_code == 201
    assert reg.get_json()["user"]["role"] == "customer"

    # 2. Me
    me = client.get("/api/auth/me")
    assert me.status_code == 200
    assert me.get_json()["user"]["email"] == "karthik@example.com"

    # 3. Slots before booking (hour 10 on court 3 is free)
    slots_before = client.get("/api/courts/3/slots?date=2026-12-16").get_json()["slots"]
    assert next(s for s in slots_before if s["hour"] == 10)["available"] is True

    # 4. Book
    book = client.post(
        "/api/bookings",
        json={"court_id": 3, "date": "2026-12-16", "start_hour": 10, "hours": 2},
    )
    assert book.status_code == 201
    booking_id = book.get_json()["id"]

    # 5. Slot is now unavailable (10 and 11)
    slots_during = client.get("/api/courts/3/slots?date=2026-12-16").get_json()["slots"]
    assert next(s for s in slots_during if s["hour"] == 10)["available"] is False
    assert next(s for s in slots_during if s["hour"] == 11)["available"] is False

    # 6. My bookings
    mine = client.get("/api/bookings/mine")
    assert mine.status_code == 200
    assert any(b["id"] == booking_id and b["status"] == "booked" for b in mine.get_json()["bookings"])

    # 7. Cancel
    cancel = client.post(f"/api/bookings/{booking_id}/cancel")
    assert cancel.status_code == 200
    assert cancel.get_json()["status"] == "cancelled"

    # 8. Slot is free again
    slots_after = client.get("/api/courts/3/slots?date=2026-12-16").get_json()["slots"]
    assert next(s for s in slots_after if s["hour"] == 10)["available"] is True

    # 9. Logout
    logout = client.post("/api/auth/logout")
    assert logout.status_code == 200

    # 10. My bookings is 401
    mine_after = client.get("/api/bookings/mine")
    assert mine_after.status_code == 401


def test_customer_cannot_cancel_another_customers_booking(client):
    login_resp = client.post(
        "/api/auth/login",
        json={"email": "arun@example.com", "password": "Arun@2026"},
    )
    assert login_resp.status_code == 200

    # Booking 3 belongs to Farhan (user_id 4) in seed.sql
    cancel_other = client.post("/api/bookings/3/cancel")
    assert cancel_other.status_code == 403
    assert cancel_other.get_json()["error"] == "Not your booking"
