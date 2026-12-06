# HAZER Pro Ultra Mobile

React Native + Expo + TypeScript application for Android and iOS.

## Current status

This is the initial mobile foundation (0.1.0): RTL app shell, premium dashboard direction, and centralized ten-theme registry. Group management, polling, scheduling, authentication, cloud sync, real push delivery, and Rubika/Shad adapters are not yet implemented.

## Requirements

- Node.js LTS
- npm
- Expo Go for quick device preview, or an Android/iOS development build

## Run locally

```bash
cd mobile
npm install
npx expo start
```

## Checks

```bash
npm run typecheck
npm run export:android
```

## Theme configuration

Edit `src/theme/themes.ts`. The Aurora, Graphite, and Platinum mobile palettes are coordinated starting values; exact parity with the desktop palette requires importing/confirming the canonical desktop color tokens.

## Configuration and security

- Never commit Firebase service credentials, signing keys, API secrets, or production environment files.
- Real push notifications require Firebase/Expo configuration and a development or production build; they do not work as a fully functional push service in a generic preview.
- Backend authentication, first-user administrator assignment, authorization, and per-user data isolation must be enforced server-side.
- Provider adapters must not claim live Rubika or Shad compatibility until implemented and tested.
