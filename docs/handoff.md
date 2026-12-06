# ProjectPulse: Handoff Log

## Current status

| | |
|---|---|
| Date | 2026-12-06 |
| Branch | `feat/phase-4-navigator-hybrid-rag` (from `main` at `4c727a0`; local commit only, **not pushed**) |
| Phase | **4: Lifecycle, SOP & RACI Navigator + local hybrid retrieval: complete, awaiting review.** Phase 5 not started. |
| Tests | 730 passed: the 557 Phase 3 tests (3 updated, explained below) and 173 new Phase 4 tests. `test_semantic_model.py` (5) runs only when the local model is installed and skips otherwise. |
| Data validator | VALID, 0 issues; generator in sync (62 files); synthetic data unchanged in Phase 4 |
| Permission matrix | v1.0 **APPROVED** and enforced (unchanged) |

---

## Session 5: Phase 4 (Navigator and hybrid RAG)

### Completed

- **Dependencies (approved option B, ONNX Runtime without torch).** `requirements-semantic.txt` adds numpy, onnxruntime and tokenizers on top of `requirements.txt`. Installed in `.venv`: +119 MB (the estimate was ~80 MB; the difference is transitive packages that are never called). Model: all-MiniLM-L6-v2 ONNX, revision `1110a243…`, 90.9 MB, in `models/` (git-ignored).
- `scripts/download_embedding_model.py`: explicit download, pinned revision, SHA-256 manifest, `--verify` offline.
- `core/embeddings.py`: `OnnxMiniLMEncoder` (CPU), `CachedEncoder` and `EmbeddingCache` (in-memory, hash-keyed, no text), `probe_encoder` and `load_encoder` (never download; return a reason when unavailable).
- `core/retrieval.py`:
  - modes `bm25`, `semantic` and `hybrid`, with fallback and honest mode reporting;
  - section-aware SOP and policy chunks;
  - chunk metadata;
  - reverse and collection-filtered traversal.
- `core/ranking.py`: NumPy similarity fast path.
- `config.py`: `PULSE_RETRIEVAL_MODE`, default `hybrid`.
- `services/navigator.py`:
  - structured RACI, role responsibilities and approval authority;
  - procedure answers (steps, RACI, escalation, related records);
  - support check, exact-ID handling, summary-only path, access and deploy notes;
  - deployment-SOP anchor from governance data.
- `skill.py`:
  - Navigator wired (no longer a placeholder);
  - `retrieval_status()` and `prepare_retrieval()`;
  - per-request mode preference;
  - `data.retrieval` on evidence and Navigator responses.
- `core/intent.py`: Navigator patterns, and SOP-, RACI-, ADR-, WIKI- and non-export POL- IDs route to the Navigator. Export policy IDs still route to the gatekeeper.
- `llm/offline.py`: `navigator` template, which labels the basis and never claims an LLM.
- `app.py`: Navigator rendering, retrieval caption, mode selector, prepare button, examples.
- `eval/retrieval_questions.json` (55 questions) and `scripts/evaluate_retrieval.py`.
- `scripts/pulse_demo.py`: scenarios 12–15 (Navigator, role projection, cross-project, modes). Scenario 8's heading now matches the routing.
- New tests:

  | File | Tests |
  |---|---|
  | `test_embeddings_and_modes.py` | 44 |
  | `test_chunking_and_traversal.py` | 36 |
  | `test_navigator.py` | 79 |
  | `test_retrieval_eval.py` | 3 |
  | `test_semantic_model.py` | 5, real model, skipped when absent |
  | `test_streamlit_preview.py` | +6 |

  Unit tests use a fake encoder. The suite is pinned to BM25 in `conftest.py`.

### Changes to existing tests (necessary, explained)

| Test | Change | Why |
|---|---|---|
| `test_intent_and_facade.py::test_capabilities_are_honest_placeholders` | Navigator row removed | Navigator is no longer a placeholder. Sprint Pulse and Handover rows are unchanged. |
| new `test_navigator_is_no_longer_a_placeholder` | added | asserts a real structured answer |
| JSON-serialisable response test | expects SUCCESS for the Navigator question | was NOT_IMPLEMENTED; serialisation assertions unchanged |
| `conftest.py` | sets `PULSE_RETRIEVAL_MODE=bm25` at import | keeps the suite deterministic and independent of the model; real-model behaviour is tested separately |

No security assertion was weakened.

### Verification results

- `python scripts/build_synthetic_data.py --check` → In sync: 62 files.
- `python scripts/validate_data.py` → VALID, 0 issues.
- `pytest` → 730 passed (about 54 s with the model installed; the 5 real-model tests skip without it).
- `python scripts/evaluate_retrieval.py` → see spec §13.6. Hybrid: Hit@5 0.930, MRR 0.784, zero leaks. BM25: Hit@5 0.860, MRR 0.655.
- `python scripts/pulse_demo.py 12 13 14 15` → 14 Navigator questions answered from structured data or cited evidence; role projection is DE/TL PROCEDURE, PO/FL SUMMARY_ONLY, PM no procedure; Atlas and Orion use their own SOPs and approvers; modes reported.
- **Offline fallback:** `PULSE_EMBEDDING_MODEL_DIR=<empty dir> python scripts/pulse_demo.py 12 15` → `retrieval: bm25 (fallback from hybrid: MODEL_FILES_MISSING)`, with identical Navigator answers.
- **Export regression:** `python scripts/pulse_demo.py 9 10 11` (without the model) → ALLOWED POL-EXP-03, APPROVAL_REQUIRED POL-EXP-09 (Ananya Rao, 48h), BLOCKED POL-EXP-11, Atlas POL-ATL-EXP-02 (Clara Dubois, 72h), and an approval flow identical to Phase 3. All Phase 3 gatekeeper tests pass.
- `python -m streamlit run app.py --server.address 0.0.0.0 --server.port 8501` → `/_stcore/health` ok, page HTTP 200.
- `git status` → `models/` and `data/runtime/` are ignored.

### Commands (run from `/workspaces/projectpulse-mvp` with `source .venv/bin/activate`)

```bash
pip install -r requirements-semantic.txt && python scripts/download_embedding_model.py   # optional, once
python scripts/build_synthetic_data.py --check
python scripts/validate_data.py
pytest
python scripts/evaluate_retrieval.py            # add --sweep or --detail hybrid for more
python scripts/pulse_demo.py 12 13 14 15
python -m streamlit run app.py --server.address 0.0.0.0 --server.port 8501
```

### Design decisions and deviations

- ONNX Runtime + tokenizers instead of sentence-transformers/torch (user decision). This avoids ~700 MB+ of torch and gives the same model and embeddings (mean pooling + L2 norm).
- Embeddings are not persisted, which avoids inversion risk and stale caches. The cost is a 7–12 s cold first semantic query per process. Mitigated by the preview's "Prepare semantic index" button.
- Default `hybrid`, chosen from the measured results (spec §13.6). Hybrid is not better everywhere (synonym hit rate 0.80 vs BM25 1.00).
- The deployment-SOP anchor was added after the Orion demo showed hybrid ranking the access SOP above the release SOP. It uses manifest governance (structured data) and never widens a view.
- The deployment approval **request** workflow (in the old roadmap) is deferred. The Navigator states that it submits nothing.
- No FAISS, Chroma, LangChain, LlamaIndex or vector database (not needed at ≤ 350 units per view).

### Limitations

- The cold semantic index takes 7–12 s per process and view on a 2-CPU Codespace.
- Paraphrases such as "who do I go to when something is stuck" are missed by every mode (PHX-10, PHX-12).
- The Phase 2 general-evidence path lists weak lexical matches for off-topic questions (for example the football question). The Navigator path does not, because it applies a support check.
- The approval store is a local JSON file: a single process only, not suitable for a production multi-worker deployment (unchanged from Phase 3).
- The persona selector is a simulation, not authentication.

## Session 4: Phase 3 (export gatekeeper)

### Completed

**Phase 2 follow-ups**
- **Source redaction** in the generator (`scripts/synthetic_content/phoenix.py`, `atlas.py`, `orion.py`), then regenerated. Removed the vault path, salt and key names, token-lookup table name, break-glass group name, the near-miss staging-file path, the Atlas supplier key name and the Orion client-registration name. SOP-ENV-02, SOP-PII-01, WIKI-PHX-05, TR-PHX-KT-03 (segments 2 and 5), INC-PHX-2026-005, SOP-ATL-DQ-01 and TR-ORN-KT-01 were rewritten generically while keeping the technical meaning ("keyed HMAC-SHA256 in an EU-region managed key vault", "EU-only token mapping table"); versions bumped. The hidden-fixture fingerprint `phx_rekey_backfill` was kept on purpose (it is not a credential and the gap tests depend on it).
- **Validator** (`data/validation.py`) now rejects vault paths, credential-like identifiers (two or more prefix segments ending in `-kv`, `-key`, `-salt`, `-secret`, `-client` or `-breakglass`, so "re-key" and "signing-key" pass) and internal file paths.
- Retrieval remains uncached. Summary-only behaviour for non-restricted identifiers is unchanged.
- **Hybrid RAG readiness:** none of it existed before (retrieval was BM25 only). Added interfaces only: `core/ranking.py` (`RankingStrategy` and `Encoder` protocols, `SemanticRetriever`, `HybridRetriever` with RRF), a shared security boundary in `RetrievalService.search`, and authorised traversal `RetrievalService.related()`. No model or dependency. See spec §13.

**Phase 3**
- `services/compliance.py`: deterministic fail-closed engine, frozen `ComplianceDecision`, ruleset hashing, stable decision IDs, `project_decision` role-aware projection.
- `services/export_params.py`: explicit-alias parameter extraction with clarification questions.
- `services/approvals.py`: simulated approval workflow with an atomic JSON store under `data/runtime/`.
- `skill.py`: export placeholder replaced; explicit actions `submit_export_approval`, `decide_export_approval`, `export_approval_requests`; `authorised_projects`, `provider_name`; chat "approve"/"request" explains and records nothing.
- `core/session.py`: `select_project` (membership-checked) and pass-throughs for the explicit actions.
- `core/intent.py`: approval-request IDs (`APR-XXX-NNNN`) count as export context, so "Approve APR-PHX-0001" in chat reaches the explain-only path.
- `llm/offline.py`: `export_decision` template (explains only).
- `app.py`: Streamlit developer preview (spec §12.6).
- `scripts/pulse_demo.py`: scenario 5 now shows real decisions; new scenarios 9 (three outcomes, Atlas), 10 (Phoenix approval flow) and 11 (role-aware disclosure). The demo writes approvals to a temp dir.
- New tests: `test_export_gatekeeper.py` (83), `test_export_approvals.py` (52), `test_ranking_and_traversal.py` (15), `test_streamlit_preview.py` (14, headless AppTest).

### Changes to existing tests (necessary, explained)

| Test | Change | Why |
|---|---|---|
| `test_intent_and_facade.py::test_capabilities_are_honest_placeholders` | export row removed | export is no longer a placeholder; the other three rows are unchanged |
| `test_export_placeholder_parses_but_never_decides` | replaced by `test_export_check_is_no_longer_a_placeholder` | the placeholder contract no longer applies; the new test asserts a real decision |
| action rows in the "actions never record" test | CO "Approve this export" → SUCCESS (explains, records nothing); DE "request approval for the EU to IN transfer" → CLARIFICATION_REQUIRED (no tier); new DE row with full parameters → SUCCESS | the body still asserts `recorded` is never true, so the guarantee is the same or stronger |
| provider-override test | fixed clock and `tmp_path` store | avoids real-clock flakiness and writing to `data/runtime/` |
| `test_validation_negative.py` summary-leak case | sample text "Salt is phx-tok-salt-v3." → "Tokens use HMAC-SHA256." | the old sample is now caught by the new credential pattern first; the new text still exercises the summary-leak check |
| `conftest.py` | shared `skill` uses a temp approvals path and fixed clock; autouse `PULSE_RUNTIME_DIR` → tmp | tests never touch `data/runtime/` |

### Verification results

- `python scripts/build_synthetic_data.py --check` → In sync: 62 files.
- `python scripts/validate_data.py` → VALID, 0 issues.
- `pytest` → 557 passed (about 31 s), offline.
- `python scripts/pulse_demo.py 9 10 11` → ALLOWED (T0 EU→IN, POL-EXP-03), APPROVAL_REQUIRED (T3 EU→IN, POL-EXP-09, Ananya Rao, 48h), BLOCKED (T3 EU→US, POL-EXP-11), clarification for "PII"; Atlas T2 UK→APAC APPROVAL_REQUIRED (Clara Dubois, 72h); approval flow: unacknowledged → refused, submit → PENDING, PO approve → refused, chat approve → nothing recorded, CO approve → APPROVED (no transfer), re-approve → ALREADY_DECIDED.
- `python -m streamlit run app.py --server.address 0.0.0.0 --server.port 8501` → `/_stcore/health` ok, page HTTP 200.

### Commands (run from `/workspaces/projectpulse-mvp` with `source .venv/bin/activate`)

```bash
python scripts/build_synthetic_data.py --check
python scripts/validate_data.py
pytest
python scripts/pulse_demo.py 9 10 11
python -m streamlit run app.py --server.address 0.0.0.0 --server.port 8501   # then open port 8501 in the Ports tab
```

### Design decisions and deviations

- All in-project tier/region combinations already have rules, so "unsupported combination" tests use out-of-project regions and tiers plus stub-repository misconfigurations (duplicate, contradictory, missing policy, missing or inconsistent approver, missing authority).
- Full Stack Developer has `export.check:execute_check` under the approved matrix, so it can run checks (with no request action); UI/UX Developer, Factory Lead and People Manager cannot.
- The approver name and SLA are shown to anyone with `project.overview:read_full` (the governance roster is already visible to them), including the Product Owner.
- Requests are de-duplicated per (decision, requester). After a rejection a new request may be submitted.
- `ApprovalRequest` view shows the policy ID to the requester; only roles that can read the policy in full can request, so nothing new is disclosed.
- The preview shows status, intent and the decision ID but never `error_code`, raw objects or denial reasons.
- `RankingStrategy` and `Encoder` are `runtime_checkable` so contract tests can check conformance.

### Limitations

- The approval store is a local JSON file with an in-process lock: fine for one Streamlit process, not for multiple workers. No tamper-proof audit trail; a hand-edited file is re-validated (staleness, designated approver, self-approval) but not signed.
- Parameter extraction is rule-based. Unusual phrasing gets a clarification question rather than a guess, by design.
- The persona selector is a simulation, not authentication (spec §11.7).
- The preview is deliberately plain; history, favourites, search and styling arrive in Phase 7.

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

1. Review the Phase 4 commit on `feat/phase-4-navigator-hybrid-rag`. Push and open a PR only when approved.
2. **Phase 5, after approval:** Azure DevOps Sprint Pulse (mock client by default; blockers, dependency chains, grouping by role and assignee).
3. Optional follow-ups: the deployment approval request workflow (Phase 3 explicit-action pattern); a support check on the general-evidence path.

## Open issues

- Resolved: source redaction of the vault path and other sensitive-looking identifiers (Session 4).
- Python 3.10 check is deferred to Phase 9.
- Multi-process safety of the approval store (file lock or database) if the demo is ever served by several workers.
- General-evidence path (Phase 2) answers off-topic questions with weak matches; consider applying the Navigator support check there.
- Cold semantic-index time (7–12 s) per process.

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
