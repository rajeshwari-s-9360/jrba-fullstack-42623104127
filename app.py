# AI-assisted (Gemini), checked by me
import os
import re
import sqlite3
from datetime import date
from functools import wraps

from flask import Flask, g, jsonify, request, session
from werkzeug.security import check_password_hash, generate_password_hash

import pricing

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
APP_ENV = os.environ.get("APP_ENV", "development")
DATABASE_PATH = os.environ.get("DATABASE_PATH", "arena.db")
SECRET_KEY = os.environ.get("SECRET_KEY", "dev-only-secret")

SEED_PASSWORDS = {
    "nandhini@aadukalam.in": "Staff@2026",  # staff
    "arun@example.com": "Arun@2026",
    "divya@example.com": "Divya@2026",
    "farhan@example.com": "Farhan@2026",
}

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

app = Flask(__name__)
app.config["SECRET_KEY"] = SECRET_KEY
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

if APP_ENV == "production":
    if not SECRET_KEY or SECRET_KEY == "dev-only-secret":
        raise RuntimeError("SECRET_KEY must be set in production")
    app.config["SESSION_COOKIE_SECURE"] = True


def get_db():
    conn = sqlite3.connect(DATABASE_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    conn = get_db()
    try:
        with open(os.path.join(BASE_DIR, "schema.sql"), "r", encoding="utf-8") as f:
            conn.executescript(f.read())
        with open(os.path.join(BASE_DIR, "seed.sql"), "r", encoding="utf-8") as f:
            conn.executescript(f.read())
        for email, password in SEED_PASSWORDS.items():
            conn.execute(
                "UPDATE users SET password_hash = ? WHERE email = ?",
                (generate_password_hash(password), email),
            )
        conn.commit()
    finally:
        conn.close()


def is_valid_iso_date(value):
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        return False
    try:
        date.fromisoformat(value)
        return True
    except ValueError:
        return False


def is_json_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def parse_query_int(value):
    if not isinstance(value, str) or not re.fullmatch(r"-?\d+", value.strip()):
        return None
    return int(value.strip())


def get_json_body():
    if not request.is_json:
        return None
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return None
    return data


def get_current_user():
    user_id = session.get("user_id")
    if not user_id:
        return None
    conn = get_db()
    try:
        row = conn.execute(
            "SELECT id, name, email, role FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        user = get_current_user()
        if user is None:
            return jsonify({"error": "Login required"}), 401
        g.current_user = user
        return view(*args, **kwargs)

    return wrapped


def staff_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        user = get_current_user()
        if user is None:
            return jsonify({"error": "Login required"}), 401
        if user["role"] != "staff":
            return jsonify({"error": "Staff only"}), 403
        g.current_user = user
        return view(*args, **kwargs)

    return wrapped


@app.errorhandler(404)
def handle_not_found(_err):
    return jsonify({"error": "Not found"}), 404


@app.errorhandler(405)
def handle_method_not_allowed(_err):
    return jsonify({"error": "Method not allowed"}), 405


@app.errorhandler(500)
def handle_internal_error(_err):
    return jsonify({"error": "Internal server error"}), 500


@app.get("/")
def index():
    return app.send_static_file("index.html")


@app.get("/api/health")
def api_health():
    return jsonify({"status": "ok", "env": APP_ENV}), 200


@app.get("/api/courts")
def api_courts():
    sport = request.args.get("sport", "").strip()
    conn = get_db()
    try:
        if sport:
            rows = conn.execute(
                """
                SELECT id, name, sport, price_per_hour
                FROM courts
                WHERE is_active = 1 AND LOWER(sport) = LOWER(?)
                ORDER BY id ASC
                """,
                (sport,),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT id, name, sport, price_per_hour
                FROM courts
                WHERE is_active = 1
                ORDER BY id ASC
                """
            ).fetchall()
        courts = [dict(r) for r in rows]
        return jsonify({"count": len(courts), "courts": courts}), 200
    finally:
        conn.close()


@app.get("/api/courts/<int:court_id>")
def api_court_detail(court_id):
    conn = get_db()
    try:
        row = conn.execute(
            """
            SELECT id, name, sport, price_per_hour
            FROM courts
            WHERE id = ? AND is_active = 1
            """,
            (court_id,),
        ).fetchone()
        if row is None:
            return jsonify({"error": "Court not found"}), 404
        return jsonify(dict(row)), 200
    finally:
        conn.close()


@app.get("/api/courts/<int:court_id>/slots")
def api_court_slots(court_id):
    play_date = request.args.get("date")
    conn = get_db()
    try:
        court = conn.execute(
            "SELECT id FROM courts WHERE id = ? AND is_active = 1",
            (court_id,),
        ).fetchone()
        if court is None:
            return jsonify({"error": "Court not found"}), 404

        if not is_valid_iso_date(play_date):
            return (
                jsonify(
                    {
                        "error": "Validation failed",
                        "details": {"date": "Must be a valid date in YYYY-MM-DD format"},
                    }
                ),
                400,
            )

        rows = conn.execute(
            """
            SELECT start_hour, hours
            FROM bookings
            WHERE court_id = ? AND play_date = ? AND status = 'booked'
            """,
            (court_id, play_date),
        ).fetchall()

        booked_hours = set()
        for row in rows:
            for hour in range(row["start_hour"], row["start_hour"] + row["hours"]):
                booked_hours.add(hour)

        slots = [
            {"hour": hour, "available": hour not in booked_hours}
            for hour in range(6, 22)
        ]
        return jsonify({"court_id": court_id, "date": play_date, "slots": slots}), 200
    finally:
        conn.close()


@app.get("/api/quote")
def api_quote():
    court_id = parse_query_int(request.args.get("court_id"))
    play_date = request.args.get("date")
    start_hour = parse_query_int(request.args.get("start_hour"))
    hours = parse_query_int(request.args.get("hours"))

    details = {}
    if court_id is None or court_id <= 0:
        details["court_id"] = "Must be a positive integer"
    if not is_valid_iso_date(play_date):
        details["date"] = "Must be a valid date in YYYY-MM-DD format"
    if start_hour is None or start_hour < pricing.OPEN_HOUR or start_hour >= pricing.CLOSE_HOUR:
        details["start_hour"] = f"Must be an integer between {pricing.OPEN_HOUR} and {pricing.CLOSE_HOUR - 1}"
    if hours is None or hours < 1 or hours > pricing.MAX_HOURS:
        details["hours"] = f"Must be an integer between 1 and {pricing.MAX_HOURS}"

    if details:
        return jsonify({"error": "Validation failed", "details": details}), 400

    slot_error = pricing.check_slot(start_hour, hours)
    if slot_error:
        return jsonify({"error": "Validation failed", "details": {"slot": slot_error}}), 400

    conn = get_db()
    try:
        court = conn.execute(
            "SELECT id, price_per_hour FROM courts WHERE id = ? AND is_active = 1",
            (court_id,),
        ).fetchone()
        if court is None:
            return jsonify({"error": "Court not found"}), 404
    finally:
        conn.close()

    q = pricing.quote(court["price_per_hour"], play_date, start_hour, hours)
    return (
        jsonify(
            {
                "court_id": court_id,
                "date": play_date,
                "start_hour": start_hour,
                "hours": hours,
                "lines": q["lines"],
                "subtotal": q["subtotal"],
                "gst": q["gst"],
                "total": q["total"],
            }
        ),
        200,
    )


@app.post("/api/auth/register")
def api_register():
    data = get_json_body()
    if data is None:
        return jsonify({"error": "Request body must be JSON"}), 400

    raw_name = data.get("name")
    raw_email = data.get("email")
    password = data.get("password")

    details = {}
    name = raw_name.strip() if isinstance(raw_name, str) else ""
    if len(name) < 2 or len(name) > 60:
        details["name"] = "Name must be 2 to 60 characters"

    email = raw_email.strip().lower() if isinstance(raw_email, str) else ""
    if not EMAIL_RE.fullmatch(email):
        details["email"] = "Must be a valid email address"

    if (
        not isinstance(password, str)
        or len(password) < 8
        or not re.search(r"[A-Za-z]", password)
        or not re.search(r"\d", password)
    ):
        details["password"] = "Password must be at least 8 characters with a letter and a digit"

    if details:
        return jsonify({"error": "Validation failed", "details": details}), 400

    conn = get_db()
    try:
        existing = conn.execute(
            "SELECT id FROM users WHERE email = ?",
            (email,),
        ).fetchone()
        if existing is not None:
            return jsonify({"error": "Email already registered"}), 409

        cursor = conn.execute(
            """
            INSERT INTO users (name, email, password_hash, role)
            VALUES (?, ?, ?, 'customer')
            """,
            (name, email, generate_password_hash(password)),
        )
        conn.commit()
        user_id = cursor.lastrowid
    finally:
        conn.close()

    session.clear()
    session["user_id"] = user_id
    return (
        jsonify(
            {
                "user": {
                    "id": user_id,
                    "name": name,
                    "email": email,
                    "role": "customer",
                }
            }
        ),
        201,
    )


@app.post("/api/auth/login")
def api_login():
    data = get_json_body()
    if data is None:
        return jsonify({"error": "Request body must be JSON"}), 400

    raw_email = data.get("email")
    password = data.get("password")
    email = raw_email.strip().lower() if isinstance(raw_email, str) else ""

    if not email or not isinstance(password, str):
        return jsonify({"error": "Invalid email or password"}), 401

    conn = get_db()
    try:
        user = conn.execute(
            "SELECT id, name, email, password_hash, role FROM users WHERE email = ?",
            (email,),
        ).fetchone()
    finally:
        conn.close()

    if user is None or not check_password_hash(user["password_hash"], password):
        return jsonify({"error": "Invalid email or password"}), 401

    session.clear()
    session["user_id"] = user["id"]
    return (
        jsonify(
            {
                "user": {
                    "id": user["id"],
                    "name": user["name"],
                    "email": user["email"],
                    "role": user["role"],
                }
            }
        ),
        200,
    )


@app.post("/api/auth/logout")
def api_logout():
    session.clear()
    return jsonify({"status": "logged out"}), 200


@app.get("/api/auth/me")
@login_required
def api_me():
    return jsonify({"user": g.current_user}), 200


@app.post("/api/bookings")
@login_required
def api_create_booking():
    data = get_json_body()
    if data is None:
        return jsonify({"error": "Request body must be JSON"}), 400

    court_id = data.get("court_id")
    play_date = data.get("date")
    start_hour = data.get("start_hour")
    hours = data.get("hours")

    details = {}
    if not is_json_int(court_id) or court_id <= 0:
        details["court_id"] = "Must be a positive integer"
    if not is_valid_iso_date(play_date):
        details["date"] = "Must be a valid date in YYYY-MM-DD format"
    if not is_json_int(start_hour) or start_hour < pricing.OPEN_HOUR or start_hour >= pricing.CLOSE_HOUR:
        details["start_hour"] = f"Must be an integer between {pricing.OPEN_HOUR} and {pricing.CLOSE_HOUR - 1}"
    if not is_json_int(hours) or hours < 1 or hours > pricing.MAX_HOURS:
        details["hours"] = f"Must be an integer between 1 and {pricing.MAX_HOURS}"

    if details:
        return jsonify({"error": "Validation failed", "details": details}), 400

    slot_error = pricing.check_slot(start_hour, hours)
    if slot_error:
        return jsonify({"error": "Validation failed", "details": {"slot": slot_error}}), 400

    conn = get_db()
    try:
        court = conn.execute(
            "SELECT id, name, price_per_hour FROM courts WHERE id = ? AND is_active = 1",
            (court_id,),
        ).fetchone()
        if court is None:
            return jsonify({"error": "Court not found"}), 404

        clash = conn.execute(
            """
            SELECT id FROM bookings
            WHERE court_id = ?
              AND play_date = ?
              AND status = 'booked'
              AND start_hour < ?
              AND (start_hour + hours) > ?
            """,
            (court_id, play_date, start_hour + hours, start_hour),
        ).fetchone()
        if clash is not None:
            return jsonify({"error": "Slot already booked"}), 409

        amount = pricing.quote(court["price_per_hour"], play_date, start_hour, hours)["total"]

        cursor = conn.execute(
            """
            INSERT INTO bookings (user_id, court_id, play_date, start_hour, hours, amount, status)
            VALUES (?, ?, ?, ?, ?, ?, 'booked')
            """,
            (g.current_user["id"], court_id, play_date, start_hour, hours, amount),
        )
        conn.commit()
        booking_id = cursor.lastrowid
    finally:
        conn.close()

    return (
        jsonify(
            {
                "id": booking_id,
                "user_id": g.current_user["id"],
                "court_id": court_id,
                "court_name": court["name"],
                "play_date": play_date,
                "start_hour": start_hour,
                "hours": hours,
                "amount": amount,
                "status": "booked",
            }
        ),
        201,
    )


@app.get("/api/bookings/mine")
@login_required
def api_my_bookings():
    conn = get_db()
    try:
        rows = conn.execute(
            """
            SELECT b.id, b.user_id, b.court_id, c.name AS court_name,
                   b.play_date, b.start_hour, b.hours, b.amount, b.status
            FROM bookings b
            JOIN courts c ON b.court_id = c.id
            WHERE b.user_id = ?
            ORDER BY b.play_date ASC, b.start_hour ASC
            """,
            (g.current_user["id"],),
        ).fetchall()
        bookings = [dict(r) for r in rows]
        return jsonify({"count": len(bookings), "bookings": bookings}), 200
    finally:
        conn.close()


@app.post("/api/bookings/<int:booking_id>/cancel")
@login_required
def api_cancel_booking(booking_id):
    conn = get_db()
    try:
        row = conn.execute(
            """
            SELECT b.id, b.user_id, b.court_id, c.name AS court_name,
                   b.play_date, b.start_hour, b.hours, b.amount, b.status
            FROM bookings b
            JOIN courts c ON b.court_id = c.id
            WHERE b.id = ?
            """,
            (booking_id,),
        ).fetchone()
        if row is None:
            return jsonify({"error": "Booking not found"}), 404

        if row["user_id"] != g.current_user["id"] and g.current_user["role"] != "staff":
            return jsonify({"error": "Not your booking"}), 403

        if row["status"] == "cancelled":
            return jsonify({"error": "Booking already cancelled"}), 409

        conn.execute(
            "UPDATE bookings SET status = 'cancelled' WHERE id = ?",
            (booking_id,),
        )
        conn.commit()
        booking = dict(row)
        booking["status"] = "cancelled"
        return jsonify(booking), 200
    finally:
        conn.close()


@app.get("/api/admin/bookings")
@staff_required
def api_admin_bookings():
    play_date = request.args.get("date")
    if not is_valid_iso_date(play_date):
        return (
            jsonify(
                {
                    "error": "Validation failed",
                    "details": {"date": "Must be a valid date in YYYY-MM-DD format"},
                }
            ),
            400,
        )

    conn = get_db()
    try:
        rows = conn.execute(
            """
            SELECT b.id, b.user_id, u.name AS customer_name, b.court_id,
                   c.name AS court_name, b.play_date, b.start_hour, b.hours,
                   b.amount, b.status
            FROM bookings b
            JOIN users u ON b.user_id = u.id
            JOIN courts c ON b.court_id = c.id
            WHERE b.play_date = ?
            ORDER BY b.court_id ASC, b.start_hour ASC
            """,
            (play_date,),
        ).fetchall()
        bookings = [dict(r) for r in rows]
        return jsonify({"date": play_date, "count": len(bookings), "bookings": bookings}), 200
    finally:
        conn.close()


if not os.path.exists(DATABASE_PATH):
    init_db()


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)


def demo_unsafe_lookup(cursor, email):
    query = "SELECT * FROM users WHERE email = %s"
    cursor.execute(query, (email,))
    return cursor.fetchone()
