# ProjectPulse: Handoff Log

## Current status

| | |
|---|---|
| Date | 2026-12-05 |
| Branch | `feat/phase-1-synthetic-data` (from `feat/phase-0-scaffold`; local commits only, **not pushed**) |
| Phase | **1: Synthetic data foundation and domain models: complete, awaiting review.** Phase 2 not started. |
| Tests | 150 passed (20 Phase 0 + 130 Phase 1) |
| Data validator | VALID, 0 issues |

---

## Session 2: Phase 1 (synthetic data and domain models)

### Completed

- **RBAC decisions A1–A13 applied** to `CLAUDE.md` (§8, new §8.1) and `docs/mvp_spec.md` §9. There are now 11 roles, with Tech Lead and Compliance Officer added as separate selectable roles. Tech Lead ≠ Project Architect.
- **Domain models** in `src/projectpulse/models.py`: frozen, keyword-only dataclasses for every requested entity, with a common `Record` base for metadata and `REFS` declarations for references.
- **Strict schema parser** in `src/projectpulse/data/schema.py`. It uses only the standard library.
- **Loader, validator and repository** in `src/projectpulse/data/`. The validator has about 30 stable issue codes. `KnowledgeRepository` refuses to load invalid data and is documented as internal and unfiltered.
- **Synthetic content** is authored in `scripts/synthetic_content/` and generated deterministically into `data/` (62 JSON files):
  - Phoenix: 323 records, Atlas: 113, Orion: 95.
  - 11 roles, 37 employees, 29 personas and 36 permission resources.
  - 1 knowledge-gap fixture, kept outside the searchable knowledge base.
- **Scripts:**
  - `scripts/build_synthetic_data.py` (with `--check`)
  - `scripts/validate_data.py`
  - `scripts/render_rbac_matrix.py`
- **Tests:**
  - `test_validation_negative.py` (62 tests: each corrupts a copy of the dataset and asserts the issue code)
  - `test_dataset.py` (34)
  - `test_permission_matrix.py` (14)
  - `test_schema.py` (10)
  - `test_repository.py` (5)
  - `test_architecture_guard.py` (3)
  - `test_generated_data_sync.py` (2)
- **Docs:** README (data commands, roles, telemetry and python3.12-venv notes), spec v0.2, this log.
- Removed the `.gitkeep` placeholders in `data/projects/` and `scripts/`, which now hold real files.

### Verification results

| Check | Result |
|---|---|
| `python scripts/validate_data.py` | VALID, 0 issues ✅ |
| `python scripts/build_synthetic_data.py --check` | In sync, 62 files ✅ |
| `pytest` | 150 passed ✅ |
| Phase 0 tests (`tests/test_scaffold.py`) | 20 passed ✅ |
| Cross-references | All resolve; cross-project, membership and dangling-reference checks clean ✅ |
| Streamlit placeholder (`AppTest`) | Renders, no exceptions ✅ |
| Portability | Validator and sync check pass on Python 3.12.3, 3.13.8 and 3.14.2 ✅ (3.10 not available here) |

### Commands (run from `/workspaces/projectpulse-mvp` with `source .venv/bin/activate`)

```bash
python scripts/validate_data.py
python scripts/build_synthetic_data.py --check
pytest
```

### Design decisions and deviations

- **Content is authored in Python and generated to JSON.** The JSON in `data/` is the runtime source of truth. The authoring modules avoid repeating the common metadata on 531 records, and a sync test prevents drift. Never hand-edit `data/`.
- **Phoenix has 64 export rules** (4 tiers × 4 regions²), slightly above the 40–60 target. This gives complete explicit coverage of every supported combination; any other combination fails closed as BLOCKED.
- **Negative tests use mutation fixtures:** a fresh copy of the real dataset with one targeted corruption per test, instead of many static invalid directories. This keeps each failure isolated and easy to maintain.
- **Permissions are role templates with project-scoped membership gates.** Effective access = membership on the project ∧ role provisioned ∧ matrix grant. There are no per-project matrix overrides yet; add them in Phase 2 if needed.
- **The `take_quiz` action was added** beyond the approved action list (spec §9.6.1).
- **Summary strategy:** 114 pre-sanitised `Summary` records cover every record on a `SUMMARY_RECORD` resource. Structured resources (sprints, work items, risks, releases, export rules) use allow-listed fields.
- **Employees are global, membership is per project.** Helen Brooks (Factory Lead) belongs to Phoenix and Atlas only.
- The knowledge-gap fixture lives in `data/fixtures/`. Its `answer_fingerprints` are verified to be absent from all searchable data.

### Limitations

- The data layer is complete, but nothing enforces RBAC yet. That is Phase 2, after matrix sign-off.
- Quiz questions and quiz results are not seeded. They will be generated at runtime in Phase 6.
- Atlas and Orion are intentionally small: 2 KT transcripts each, and no onboarding-progress records.
- Python 3.10 compatibility is untested (no 3.10 interpreter in this Codespace). The code uses only 3.10-compatible features (`kw_only` dataclasses, `X | None`).

## Next steps

1. **Review and sign off permission matrix v0.2,** especially spec §9.6 (six points).
2. Review the Phase 1 commit. Push and open PRs only when approved.
3. **Phase 2, after approval:**
   - command routing and `/pulse` discovery
   - project context and membership gate
   - RBAC enforcement with summary substitution
   - authorised retrieval
   - isolation and least-privilege tests

## Open issues

- Matrix v0.2 status is `DRAFT_PENDING_FINAL_SIGNOFF`.
- Python 3.10 check is deferred to Phase 9.

---

## Session 1: Phase 0 (scaffold)

### Completed

- Created the branch `feat/phase-0-scaffold` and a `.venv` on **Python 3.12.3**.
  - The system Python 3.12 lacked `ensurepip`, so I installed the OS package `python3.12-venv` (documented in the README).
- Installed `streamlit 1.68.0` and `pytest 9.2.0`. python-dotenv was not added.
- Created the directory layout, placeholder `app.py`, `.streamlit/config.toml` (telemetry off), `.gitignore`, `.env.example`, `pyproject.toml`, README, spec and handoff.
- `tests/test_scaffold.py`: 20 tests.

### Verification results

Python 3.12.3 in the venv ✅ · pytest 20 passed ✅ · Streamlit health `ok` and HTTP 200 ✅ · AppTest render clean ✅ · telemetry off ✅
