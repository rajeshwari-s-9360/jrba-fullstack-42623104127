import os

os.environ["DATABASE_PATH"] = "test_arena.db"  # tests use their own database
import pytest

import app as arena
import pricing


@pytest.fixture
def client():
    arena.init_db()  # fresh tables + seed data for every test
    return arena.app.test_client()


def login(client, email, password):
    return client.post("/api/auth/login", json={"email": email, "password": password})


def test_health(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.get_json()["status"] == "ok"


def test_quote_weekday_morning():
    assert pricing.quote(400, "2026-12-14", 7, 1)["total"] == 472


def test_quote_6pm_is_peak(client):
    assert pricing.is_peak(18) is True
    resp = client.get("/api/quote?court_id=4&date=2026-12-14&start_hour=18&hours=1")
    assert resp.status_code == 200
    assert resp.get_json()["subtotal"] == 500


def test_9pm_slot_ending_at_22_is_allowed(client):
    assert pricing.check_slot(21, 1) is None
    assert pricing.check_slot(20, 3) == "Arena closes at 22:00"
    resp = client.get("/api/quote?court_id=4&date=2026-12-15&start_hour=21&hours=1")
    assert resp.status_code == 200
    assert resp.get_json()["total"] == 590


def test_gst_rounds_half_up_cricket_net_7pm_monday(client):
    resp = client.get("/api/quote?court_id=5&date=2026-12-14&start_hour=19&hours=1")
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["subtotal"] == 375
    assert data["gst"] == 68
    assert data["total"] == 443


def test_quote_weekend_peak_matches_seed_booking_1(client):
    resp = client.get("/api/quote?court_id=1&date=2026-12-12&start_hour=18&hours=2")
    assert resp.status_code == 200
    data = resp.get_json()
    assert [line["rate"] for line in data["lines"]] == [1600, 1600]
    assert data["subtotal"] == 3200
    assert data["gst"] == 576
    assert data["total"] == 3776


def test_quote_mixed_offpeak_and_peak(client):
    resp = client.get("/api/quote?court_id=4&date=2026-12-14&start_hour=17&hours=2")
    assert resp.status_code == 200
    data = resp.get_json()
    assert [line["rate"] for line in data["lines"]] == [400, 500]
    assert data["total"] == 1062


def test_quote_validation_and_inactive_court(client):
    bad_slot = client.get("/api/quote?court_id=3&date=2026-12-14&start_hour=20&hours=3")
    assert bad_slot.status_code == 400
    assert bad_slot.get_json()["details"]["slot"] == "Arena closes at 22:00"

    inactive = client.get("/api/quote?court_id=6&date=2026-12-14&start_hour=10&hours=1")
    assert inactive.status_code == 404


def test_courts_filter_and_inactive_404(client):
    all_resp = client.get("/api/courts")
    assert all_resp.status_code == 200
    assert all_resp.get_json()["count"] == 5

    badm_resp = client.get("/api/courts?sport=badminton")
    assert badm_resp.status_code == 200
    assert badm_resp.get_json()["count"] == 2

    assert client.get("/api/courts/6").status_code == 404


def test_register_ignores_role_and_blocks_duplicate_email(client):
    r1 = client.post(
        "/api/auth/register",
        json={
            "name": "Priya S",
            "email": "PRIYA@example.com",
            "password": "Password1",
            "role": "staff",
        },
    )
    assert r1.status_code == 201
    assert r1.get_json()["user"]["role"] == "customer"

    r2 = client.post(
        "/api/auth/register",
        json={"name": "Priya Two", "email": "priya@example.com", "password": "Password1"},
    )
    assert r2.status_code == 409


def test_login_wrong_credentials_same_message(client):
    r1 = login(client, "arun@example.com", "WrongPass1")
    r2 = login(client, "nobody@example.com", "WrongPass1")
    assert r1.status_code == 401
    assert r2.status_code == 401
    assert r1.get_json() == r2.get_json()


def test_booking_ignores_client_amount_and_blocks_clash(client):
    assert login(client, "divya@example.com", "Divya@2026").status_code == 200
    r1 = client.post(
        "/api/bookings",
        json={
            "court_id": 4,
            "date": "2026-12-14",
            "start_hour": 18,
            "hours": 2,
            "amount": 1,
        },
    )
    assert r1.status_code == 201
    assert r1.get_json()["amount"] == 1180

    clash = client.post(
        "/api/bookings",
        json={"court_id": 4, "date": "2026-12-14", "start_hour": 19, "hours": 1},
    )
    assert clash.status_code == 409


def test_admin_bookings_requires_staff(client):
    assert login(client, "arun@example.com", "Arun@2026").status_code == 200
    assert client.get("/api/admin/bookings?date=2026-12-12").status_code == 403

    assert login(client, "nandhini@aadukalam.in", "Staff@2026").status_code == 200
    staff_resp = client.get("/api/admin/bookings?date=2026-12-12")
    assert staff_resp.status_code == 200
    assert "customer_name" in staff_resp.get_json()["bookings"][0]
