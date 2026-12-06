# HAZER Pro Ultra

**Persian-first control center for Windows, Android and iOS.**

This repository is a monorepo. The Windows desktop 6.0 baseline is retained while the mobile client and shared cloud API are developed alongside it.

## Repository map

```text
hazer-pro-ultra/
├── desktop/                  # Windows desktop app (Python)
├── mobile/                   # Android/iOS app (Expo + React Native + TypeScript)
├── backend/                  # Shared FastAPI + SQLAlchemy API
├── shared/                   # Versioned cross-client contracts
├── docs/                     # Persian architecture and deployment guides
├── .github/workflows/        # Desktop release and mobile/backend CI
├── docker-compose.yml
└── README.md
```

The root-level `hazer_bot.py`, `run.bat`, `build.bat`, and `requirements.txt` remain compatibility entry points for existing desktop workflows. The maintained desktop source is in `desktop/`.

## Desktop — Windows

Requirements: Windows 10/11, Python 3.10+, Microsoft Edge.

```powershell
python -m pip install -r desktop/requirements.txt
python desktop/hazer_bot.py
```

Build the executable with `desktop/build.bat` or the root compatibility `build.bat`. The existing desktop release workflow builds from `desktop/hazer_bot.py`.

## Mobile — Android and iOS

Requirements: Node.js 22 LTS and npm.

```powershell
cd mobile
Copy-Item .env.example .env
npm install
npx expo start
```

Set `EXPO_PUBLIC_API_BASE_URL` to the reachable backend URL. A physical phone cannot reach the development computer using `localhost`; use the computer's LAN IP or a deployed HTTPS host.

The mobile client currently includes:
- Email/password registration and login with secure token storage
- Persian RTL dashboard and account-scoped/admin analytics
- CRUD screens for groups, polls, schedules, keyword rules and logs
- Ten centralized themes, including the three desktop palette families
- Rule tester that prioritizes excluded keywords and never takes an action
- Notification center, Expo push token registration and a test push request
- JSON backup export and restore

Native APK/AAB and iOS builds use EAS. See `mobile/README.md` and `docs/DEPLOYMENT_FA.md`. iOS distribution requires Apple signing credentials. The EAS GitHub job is optional and requires repository variable `EAS_BUILD_ENABLED=true`, secret `EAS_TOKEN`, and a configured EAS project ID in `mobile/app.json`.

## Backend — shared API

Requirements: Python 3.12+ recommended.

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
uvicorn app.main:app --reload
```

API docs: `http://localhost:8000/docs`.

Or run the API with Docker Compose from the repository root:

```powershell
$env:HAZER_JWT_SECRET = "replace-with-a-long-random-secret"
docker compose up --build
```

The first registered account becomes the initial administrator. Role assignment and per-user data isolation are enforced by the API, not the mobile client. Admin analytics are system-wide; regular users only see their own data.

## Security and honest feature boundaries

- Passwords are hashed with Argon2; API access uses signed, short-lived JWTs.
- Password recovery sends a time-limited, single-use token only when SMTP is configured.
- Never commit `.env` files, signing keys, Firebase files, access tokens or user backups.
- Production deployment requires PostgreSQL, HTTPS, a strong JWT secret, restricted CORS, SMTP, database backups and platform push credentials.
- The mobile client manages HAZER configuration and does not cast votes.
- Live Rubika/Shad adapters are not implemented or verified.
- Desktop cloud snapshot sync is available through `python desktop/sync_cli.py --api https://YOUR-API-HOST push|pull`. It is a manual operation, not background sync; make a local backup before pulling. Mobile groups/rules/schedules are stored in the same API and are included when the desktop pulls.

## Checks

Backend tests:

```powershell
cd backend
pip install -r requirements.txt
pytest -q
```

Mobile checks:

```powershell
cd mobile
npm install
npm run typecheck
npm run export:android
```

GitHub Actions runs backend tests and mobile typecheck/export on relevant pushes and pull requests. A successful CI run or native store-ready build is not claimed until the workflow reports success.

## Documentation

- Persian architecture: `docs/ARCHITECTURE_FA.md`
- API routes: `docs/API_FA.md`
- Deployment: `docs/DEPLOYMENT_FA.md`
- Desktop guide: `desktop/README_FA.md`
- Mobile guide: `mobile/README.md`
- Shared backup contract: `shared/schemas/backup-v1.schema.json`

Desktop baseline: `6.0.0`. Mobile version: `0.1.0`; API version: `0.2.0`.
