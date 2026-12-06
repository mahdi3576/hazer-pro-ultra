# HAZER Pro Ultra Desktop

Windows desktop application source, separated from the mobile and backend modules.

## Files
- `hazer_bot.py` — desktop application source (6.0 baseline)
- `requirements.txt` — desktop Python dependencies
- `run.bat` — local Windows launcher
- `build.bat` — PyInstaller build script
- `tests.py` — desktop unit tests
- `sync_client.py` and `sync_cli.py` — optional cloud snapshot sync
- `SYNC_FA.md` — Persian sync guide
- `README_FA.md` — Persian user guide
- `RELEASE_NOTES_6.0_FA.md` — baseline release notes
- `TEST_REPORT_6.0_FA.md` — recorded test report

## Run from repository root
```powershell
python -m pip install -r desktop/requirements.txt
python desktop/hazer_bot.py
```

The root-level launcher files remain as compatibility shims for existing commands and CI. Desktop source remains local-first; cloud sync is not enabled until its API adapter is implemented and tested.
