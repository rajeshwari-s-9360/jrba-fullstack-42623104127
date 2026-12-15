# Aadukalam Sports Arena – Slot Booking App

Live App: https://jrba-fullstack-42623104127.onrender.com/

A full-stack sports venue booking web application built with Flask, SQLite (`sqlite3`), and plain HTML/CSS/JavaScript.

## How to Run Locally

```bash
python -m venv .venv
# Windows (PowerShell):
.\.venv\Scripts\Activate.ps1
# Mac/Linux:
# source .venv/bin/activate

pip install -r requirements.txt
python app.py
```

Open `http://127.0.0.1:5000` in your browser.

## Environment Variables

| Variable | Default | Description |
| --- | --- | --- |
| `APP_ENV` | `development` | Application environment (`development` or `production`). In `production`, cookies use `Secure` and `SECRET_KEY` is required. |
| `SECRET_KEY` | `dev-only-secret` | Flask session signing key. Must be overridden with a long random string in production. |
| `DATABASE_PATH` | `arena.db` | Path to the SQLite database file. Created and seeded automatically if missing. |

## API Endpoints

| Method & Path | Auth | Description |
| --- | --- | --- |
| `GET /` | Public | Serves the booking web page |
| `GET /api/health` | Public | Health check (`{"status": "ok", "env": ...}`) |
| `GET /api/courts` | Public | Lists active courts (optional `?sport=`) |
| `GET /api/courts/<id>` | Public | Gets details of one active court |
| `GET /api/courts/<id>/slots?date=YYYY-MM-DD` | Public | Lists hourly availability (6 AM to 9 PM) for a date |
| `GET /api/quote?court_id=...&date=...&start_hour=...&hours=...` | Public | Calculates an itemized price quote with GST |
| `POST /api/auth/register` | Public | Registers a new customer and sets session cookie |
| `POST /api/auth/login` | Public | Logs in a user and sets session cookie |
| `POST /api/auth/logout` | Public | Clears the session cookie |
| `GET /api/auth/me` | Login | Returns the currently logged-in user |
| `POST /api/bookings` | Login | Creates a booking with server-calculated amount |
| `GET /api/bookings/mine` | Login | Lists the logged-in user's bookings |
| `POST /api/bookings/<id>/cancel` | Owner / Staff | Cancels a booking |
| `GET /api/admin/bookings?date=YYYY-MM-DD` | Staff | Lists all bookings on a date with `customer_name` |
