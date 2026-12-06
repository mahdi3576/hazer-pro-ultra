# HAZER Pro Ultra 6.0

**Persian-first desktop control center for Windows.**

HAZER Pro Ultra is a multi-platform project. The Windows desktop application remains the stable 6.0 baseline, while the Android/iOS application is being developed in `mobile/`. The mobile app is an early foundation and is not yet feature-complete or connected to a production backend.

## Features

- Persian, right-to-left interface
- Ten built-in visual themes and a theme customization studio
- Group selection and weekly scheduling
- User-configured include/exclude keyword rules
- Manual poll selection with user confirmation, or rule-based automatic selection
- Live status monitor and activity logs
- JSON settings/group backup and restore
- Local application data stored under `%APPDATA%\\HazerBot`

## Requirements

- Windows 10 or Windows 11
- Python 3.10 or newer
- Microsoft Edge
- Internet access for the supported messaging web interfaces

## Run from source

```powershell
python -m pip install -r requirements.txt
.\\run.bat
```

Or run:

```powershell
python hazer_bot.py
```

## Build an executable

On Windows, run `build.bat`. The build output is expected under `dist/`.

## Privacy and security

- Do not commit browser profiles, local settings, logs, credentials, or personal data.
- Local application data is stored in `%APPDATA%\\HazerBot`.
- Review backup JSON files before sharing them; they may contain group names and personal configuration.
- Messaging-provider access depends on the current web interface and user session. This repository does not claim independently verified live compatibility with every service version.

## Automation behavior

Manual mode requires user confirmation. Automatic mode uses only user-configured keyword rules; excluded terms take priority. If no eligible match is found, no selection is made. The project does not include an AI assistant.

## Tests

Run the included unit tests with:

```powershell
python -m unittest -v
```

The included test report documents unit/syntax checks. These do not replace visual testing on Windows or live integration testing against messaging services.

## Documentation

- Persian documentation: [README_FA.md](README_FA.md)
- Version 6.0 release notes: [RELEASE_NOTES_6.0_FA.md](RELEASE_NOTES_6.0_FA.md)
- Version 6.0 test report: [TEST_REPORT_6.0_FA.md](TEST_REPORT_6.0_FA.md)

## Repository layout

- `mobile/` — React Native + Expo application for Android and iOS (initial foundation)
- `.github/workflows/build-windows.yml` — existing Windows desktop build
- `.github/workflows/mobile-checks.yml` — mobile TypeScript and Expo export checks

The existing desktop source layout and Windows release workflow are intentionally preserved during the mobile integration.

## Mobile development

See [mobile/README.md](mobile/README.md) for setup and current implementation status.

## Version

`6.0.0` — baseline release.
