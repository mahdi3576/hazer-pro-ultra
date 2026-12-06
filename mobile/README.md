# HAZER Pro Ultra Mobile

Native Android/iOS client built with Expo, React Native and TypeScript.

## Folder map

- `App.tsx` — Expo entry point
- `src/App.tsx` — authenticated RTL app shell and bottom navigation
- `src/api/client.ts` — REST client and secure token storage
- `src/components/ResourceManager.tsx` — CRUD for groups, polls, schedules, keyword rules and logs
- `src/screens/AuthScreen.tsx` — sign-in, registration and email-token password reset
- `src/screens/DashboardScreen.tsx` — personal/admin analytics
- `src/screens/SettingsScreen.tsx` — ten themes, notification center, Expo push registration, JSON backup/restore and sign-out
- `src/theme/themes.ts` — centralized design tokens matching desktop Aurora/Graphite/Platinum CSS colors

## Requirements and local run

Node.js 22 LTS, npm, and Expo Go or a development build:

```powershell
cd mobile
Copy-Item .env.example .env
npm install
npx expo start
```

Set `EXPO_PUBLIC_API_BASE_URL` to the reachable API host. On a physical phone, do not use `localhost`; use your computer's LAN IP or a deployed HTTPS API.

## Backend

Run the API from the repository root with Docker Compose, or follow `../backend/README.md`. The app needs the API reachable over the network. The first registered account becomes the initial administrator; all resource queries are owner-scoped by the backend.

## Android and iOS builds

```powershell
npm install -g eas-cli
eas login
eas build:configure
```

Set the generated EAS project ID in `app.json`. Build an installable Android APK with `eas build --profile preview --platform android`. Production Android uses AAB. iOS distribution requires Apple Developer signing credentials and App Store Connect setup.

GitHub Actions can run an optional EAS preview build when repository variable `EAS_BUILD_ENABLED=true` and secret `EAS_TOKEN` are configured. Select android, ios or all when manually starting the workflow.

## Push notifications

The app requests notification permission, obtains an Expo push token, and registers it with the API. Real delivery requires an EAS development/production build and configured FCM/APNs credentials. Expo Go is not a production push test environment.

## Implemented

- Email/password login and registration, Argon2-backed API auth and secure device token storage
- Email reset request and token-based password change (SMTP must be configured on the backend)
- Groups, polls, schedules, rules and activity logs with create/read/update/delete
- Rule evaluation: excluded keywords override included keywords; manual matches require confirmation; the tester never takes an action
- Admin system-wide and regular-user personal analytics
- Ten selectable themes with local persistence
- Push token registration, notification list/read state and test push request
- JSON backup export/share and file-based restore

## Not yet production-complete

- Desktop/mobile shared data is available through the API. Desktop uses the manual `desktop/sync_cli.py push|pull` bridge; background sync and automatic conflict resolution are not implemented.
- Rubika/Shad live provider integration is not implemented or verified.
- Push delivery receipts/retry queue, database migrations, API rate limiting and production monitoring need hardening.
- A successful CI run and native store-ready build must be confirmed by GitHub Actions/EAS; this repository does not claim either before those checks pass.
