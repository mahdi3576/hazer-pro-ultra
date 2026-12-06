# Shared contracts

This directory contains technology-neutral contracts used by the mobile app, API, and future desktop sync adapter.

- `schemas/backup-v1.schema.json` — versioned user backup format.
- API routes and ownership rules are documented in `docs/API_FA.md`.

The desktop client is still local-first. The next sync milestone is a tested adapter in `desktop/sync_client.py` that maps local settings and records to the API. Do not mark desktop/cloud sync as enabled until that adapter is integrated into the UI and tested against a deployed API.
