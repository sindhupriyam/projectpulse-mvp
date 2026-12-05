# ProjectPulse: Handoff Log

## Current status

| | |
|---|---|
| Date | 2026-12-05 |
| Branch | `feat/phase-2-core-intelligence` (from `feat/phase-1-synthetic-data`; local commits only, **not pushed**) |
| Phase | **2: Core intelligence infrastructure: complete, awaiting review.** Phase 3 not started. |
| Tests | 389 passed (150 Phase 0/1, of which 3 were updated for the sign-off; 6 new sign-off tests; 233 new Phase 2 tests) |
| Data validator | VALID, 0 issues |
| Permission matrix | v1.0 **APPROVED** and enforced |

---

## Session 3: Phase 2 (core intelligence infrastructure)

### Completed

- **RBAC sign-off applied in the generator** (`scripts/synthetic_content/global_data.py`, `phoenix.py`, `atlas.py`, `common.py`), then data regenerated:
  - The matrix is v1.0 APPROVED.
  - New resource `handover.transcripts.compliance` (TR-PHX-KT-03, TR-PHX-KT-09, TR-ATL-KT-02). CO has RS on it only, and was removed from `handover.transcripts`.
  - PA has KG RA on `knowledge_gap`.
  - Two new principles: actions are independent of reads; `take_quiz` is separate from reading results.
  - Summary IDs are now opaque (`SUM-PHX-001`), so a summary's ID never reveals its parent's ID.
- **`Citation`** gained required `project_id` and `version` fields.
- **Core services**, pure Python with no Streamlit or network:
  - `core/contracts.py`: typed request, context, response, intent and status.
  - `core/identity.py`: simulated identity from fixtures only.
  - `core/access_control.py`: resource/action RBAC with record-level rules; internal reason codes; generic denials.
  - `core/retrieval.py`: BM25 over the authorised corpus only, opaque summary citations, citation re-open with re-authorisation.
  - `core/aggregates.py`: aggregate and team-level projections; Factory Lead portfolio.
  - `core/commands.py`, `core/intent.py`, `core/session.py`, `core/text.py`.
- **Provider layer:** `llm/base.py` (`TextProvider`, `RenderPayload`), `llm/offline.py` (`OfflineTemplateProvider`), `config.py` (only `offline`; any other value raises).
- **Facade:** `skill.py` provides `PulseSkill.handle(request, context) -> PulseResponse` with the documented 10-step secure sequence (spec §3.1), `open_citation`, persona helpers and capability placeholders.
- **Demo:** `scripts/pulse_demo.py` runs 8 scenarios offline (`--json` for full output).
- **Tests (233 new):**
  - `test_identity_and_commands.py` (51)
  - `test_access_control.py` (26, including an exhaustive 29 personas × 37 resources × 11 actions sweep)
  - `test_retrieval.py` (35, with a spy ranker)
  - `test_intent_and_facade.py` (60, with spy and hostile providers, a no-network test and aggregates)
  - `test_session_and_adversarial.py` (61)
- **Docs:** spec v0.3 (§3.1 flow, §4 tree, §5 commands, §9 matrix v1.0 regenerated, §9.6 resolved, new §11 Phase 2 core); README (status, demo, core usage); CLAUDE.md §8.1 (sign-off rules; facade is the only UI entry point).

### Changes to existing tests (necessary, explained)

| Test | Change | Why |
|---|---|---|
| `test_permission_matrix.py::test_matrix_is_signed_off` | Asserts version `1.0` and status `APPROVED` (previously the draft status) | Matrix sign-off |
| `test_validation_negative.py` (summary-leak case) | Finds the summary by `summarises_id == "WIKI-PHX-05"` instead of the hardcoded `SUM-WIKI-PHX-05` | Summary IDs are now opaque |
| `test_schema.py` (Citation) | Adds `project_id` and `version` | Citation contract extended |
| `test_architecture_guard.py` | Streamlit and network guards now also cover `core/`, `llm/`, `skill.py` and `config.py` (same test names) | Widened scope; nothing relaxed |

Also added: 6 sign-off tests in `test_permission_matrix.py` and Phase 2 fixtures in `conftest.py`. No existing assertion was weakened.

### Verification results

| Check | Result |
|---|---|
| `python scripts/build_synthetic_data.py --check` | In sync, 62 files ✅ |
| `python scripts/validate_data.py` | VALID, 0 issues ✅ |
| `pytest` | 389 passed ✅ |
| `python scripts/pulse_demo.py` | All 8 scenarios behave as specified ✅ |
| Demo with sockets disabled | Runs; no network attempted ✅ (also `test_no_network_needed`) |
| `app.py` placeholder | Unchanged ✅ |

### Commands (run from `/workspaces/projectpulse-mvp` with `source .venv/bin/activate`)

```bash
python scripts/build_synthetic_data.py --check
python scripts/validate_data.py
pytest
python scripts/pulse_demo.py            # or: python scripts/pulse_demo.py 3 --json
```

### Design decisions and deviations

- **Capabilities are placeholders.** Navigator, export, sprint and handover requests return `NOT_IMPLEMENTED` with authorised citations and say that no analysis or decision was made. An export check returns parsed parameters with `decision: null`. Permitted actions return `permitted: true, recorded: false`. The sprint placeholder already returns the authorised blocker projection, and the Factory Lead portfolio returns `SUCCESS` because it is a pure aggregate.
- **Explicit actions are checked first,** before reads and independently of them: "approve this export" goes to `export.approval:approve` whatever the persona can read.
- **Summary units for non-restricted parents are matchable by the parent's ID** ("What does SOP-REL-04 say?" finds the Product Owner's summary). The citation still shows only the opaque `SUM-` ID and `sim://summary/...` locator. Restricted parents' IDs are not indexed.
- **No retrieval cache.** The authorised corpus is rebuilt per request (milliseconds at this size). This removes the risk of a stale cache across identities.
- **History is kept per (persona, project)** rather than cleared. Switching back shows only that scope's turns.
- **Unknown or unresolvable personas** return `ACCESS_DENIED / IDENTITY_UNRESOLVED`, not `INVALID_REQUEST`, so callers treat them as an authorisation failure.
- **Ambiguous requests** where Export ties with another capability return `CLARIFICATION_REQUIRED`. An explicit action phrase pins the owning intent and is permission-checked.

### Limitations

- **Simulated security:** no authentication, no audit log, and a single trusted process (spec §11.7).
- **Lexical retrieval only:** BM25 length normalisation can rank a long SOP below short glossary entries for vague keyword queries (exact IDs always rank first). Phase 4 can add field boosts if needed.
- **Restricted terms can still appear in other records a persona may read:** for example, a vault path appears in both WIKI-PHX-05 (restricted architecture) and TR-PHX-KT-03 (compliance KT, RF for DL and DS). This follows the approved matrix, not a leak through the summary path. Review whether that transcript segment should be redacted at the source.
- **Intent router is keyword-based:** unusual phrasings fall back to `GENERAL_KNOWLEDGE` (authorised search) and never to a capability with side effects.
- Readiness and knowledge-gap aggregates report `available: false` until Phase 6.
- Python 3.10 is still untested (no interpreter here).

## Next steps

1. Review the Phase 2 commit on `feat/phase-2-core-intelligence`. Push and open PRs only when approved.
2. **Phase 3, after approval:** deterministic export compliance service (frozen `Decision` from `export_rules`, policy citation, anonymisation requirements, approver), plugged into the `EXPORT_GATEKEEPER` placeholder. The LLM provider only explains the decision.

## Open issues

- Possible source redaction of the vault path in TR-PHX-KT-03 (see Limitations): a content decision for the user.
- Python 3.10 check is deferred to Phase 9.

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

### Next steps (at end of Phase 1)

1. **Review and sign off permission matrix v0.2,** especially spec §9.6 (six points).
2. Review the Phase 1 commit. Push and open PRs only when approved.
3. **Phase 2, after approval:**
   - command routing and `/pulse` discovery
   - project context and membership gate
   - RBAC enforcement with summary substitution
   - authorised retrieval
   - isolation and least-privilege tests

### Open issues (at end of Phase 1)

- Matrix v0.2 status was `DRAFT_PENDING_FINAL_SIGNOFF` (resolved in Phase 2).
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
