# HAZER API

FastAPI backend shared by the mobile app and future desktop sync adapter.

## Modules

- `app/config.py` — environment configuration
- `app/database.py` — SQLAlchemy engine and sessions
- `app/models.py` — users, groups, polls, schedules, rules, logs, devices, notifications
- `app/security.py` — Argon2 password hashing and signed access tokens
- `app/deps.py` — authenticated user and administrator dependencies
- `app/main.py` — REST API, ownership checks, backup, analytics, push registration and desktop sync bridge

## Run locally

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
uvicorn app.main:app --reload
```

OpenAPI docs: `http://localhost:8000/docs`.

For production, set a unique long `JWT_SECRET`, use PostgreSQL, configure CORS to exact app origins, configure SMTP for password recovery, and terminate TLS at a trusted reverse proxy. Do not expose SQLite or development credentials to the internet.

## Roles and data isolation

The first registered account is assigned administrator. A database partial unique index prevents two administrators from being created concurrently. All regular resources are filtered by authenticated owner ID; the client cannot set `owner_id` or change their role. System-wide user counts are returned only to an administrator.

## Password recovery

The API sends a time-limited, single-use reset token only when SMTP is configured. Without SMTP, the endpoint deliberately returns the same generic response and does not reveal whether an email exists.

## Push

The app registers Expo push tokens. The test endpoint submits notifications through Expo's push gateway. Real device delivery requires an EAS development/production build and valid platform push credentials. Delivery receipts and retry queues are future hardening work.

## Current implementation boundary

The backend stores configuration and records for HAZER. It does not automate votes, log into Rubika/Shad, or claim provider API integration. The desktop CLI adapter can push/pull a per-user desktop snapshot. The bridge also maps groups, group rules and weekly schedules to the shared API records so mobile edits can be pulled back into desktop. It is manual, not background sync; conflict resolution is not implemented.
