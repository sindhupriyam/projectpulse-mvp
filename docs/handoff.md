# ProjectPulse: Handoff Log

## Current status

| | |
|---|---|
| Date | 2026-12-05 |
| Branch | `feat/phase-0-scaffold` (local commit only, **not pushed**, pending review) |
| Phase | **0: Scaffold: complete.** Phase 1 not started (awaiting approval). |
| Tests | 20 passed |

## Session 1: Phase 0 (scaffold)

### Completed

- Created the feature branch `feat/phase-0-scaffold` from `main`.
- Created `.venv` with **Python 3.12.3** (`/usr/bin/python3.12`).
  - Environment fix: the system Python 3.12 lacked `ensurepip`, so I installed the OS package `python3.12-venv` via apt. This is documented in the README.
- Installed dependencies in `.venv`: `streamlit 1.68.0`, `pytest 9.2.0` (plus their transitive dependencies). I didn't add python-dotenv because it isn't needed yet.
- Created the directory layout: `src/projectpulse/{core,services,llm,data,integrations/ado}`, `ui/`, `data/projects/`, `data/runtime/` (git-ignored), `scripts/`, `tests/`, `docs/`.
- Package `__init__.py` files contain docstrings only, with no business logic.
- `app.py`: placeholder page (title, synthetic-data banner) to verify that Streamlit launches.
- `.streamlit/config.toml`: telemetry off (`gatherUsageStats = false`), headless.
- `.gitignore`: venv, caches, `.env*` (except `.env.example`), keys, Streamlit secrets, `data/runtime/*`.
- `.env.example`: `PULSE_LLM_PROVIDER=offline` and `PULSE_ADO_MODE=mock` defaults. Live ADO variables are commented out and blank.
- `pyproject.toml`: metadata (`requires-python >=3.10`) and pytest config (`pythonpath = src, .`).
- `README.md` rewritten for ProjectPulse (replacing the one-line `# Pulse_DreamON`).
- `docs/mvp_spec.md`: architecture, request flow, target layout, commands, demo projects, data strategy, roadmap, **draft RBAC matrix**.
- `tests/test_scaffold.py`: package imports, required files, git-ignore hygiene for runtime data and secrets, no PAT in the template.

### Verification results

| Check | Result |
|---|---|
| Python in venv | `.venv/bin/python` → 3.12.3 ✅ |
| `pytest` | 20 passed ✅ |
| Streamlit headless launch | `/_stcore/health` → `ok`, `/` → HTTP 200 ✅ |
| `AppTest` render of `app.py` | No exceptions; title and synthetic banner present ✅ |
| Telemetry | `gatherUsageStats = false` confirmed via `streamlit config show` ✅ |

### Commands (run from `/workspaces/projectpulse-mvp`)

```bash
source .venv/bin/activate
pytest
streamlit run app.py     # port 8501, forwarded by Codespaces
```

## Next steps

1. **Review and approve the draft RBAC matrix** in `docs/mvp_spec.md` §9, including the seven decisions in §9.4.
2. Review the Phase 0 commit, then push `feat/phase-0-scaffold` and open a PR (only when approved).
3. **Phase 1, after approval:** domain models, JSON schemas, synthetic data for Phoenix, Atlas and Orion, repository and `scripts/validate_data.py`.

## Open issues and notes

- **Python 3.10 compatibility:** Streamlit 1.68 requires Python 3.11+. `requirements.txt` uses `streamlit>=1.40,<2` so that pip resolves an older compatible release on 3.10. This has not been tested on 3.10 yet; plan a check in Phase 9.
- **Imports:** the app will import `projectpulse` from `src/`. Phase 1/2 will choose between `pip install -e .` and a small path bootstrap in `app.py`. Tests already use pytest's `pythonpath`.
- **Role gaps:** Tech Lead and Compliance Officer personas are not among the 9 demo roles. The proposed mapping is in spec §9.4 and awaits approval.
