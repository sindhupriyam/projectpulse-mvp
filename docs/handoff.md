# ProjectPulse: Handoff Log

## Current status

| | |
|---|---|
| Date | 2026-12-06 |
| Branch | `feat/phase-9-release-readiness`, created from the approved Phase 8 commit `00b6077`. Local only: not pushed, not merged, no PR, no tag. |
| Phase | **9: release candidate v1.0.0-mvp, awaiting the owner's final approval.** Phases 0–8 approved. No further phase has started. |
| Tests | **1356 passed** with the local model. Without it: **1349 passed, 7 skipped**. The Phase 8 baseline was 1319 (+37 new tests). |
| Verification | `verify_phase9.py`: 64/64 (hybrid and BM25) and 32/32 without the model. `verify_phase8.py`: exit 0. `check_streamlit_offline.py`: healthy, 0 attempts. All with 0 network attempts, and `data/runtime` unchanged. |
| Data validator | VALID, 0 issues; generator in sync (62 files) |
| Permission matrix | **v1.1** (unchanged) |
| Defaults (approved) | Evidence rule **v2** (v1 configurable), **hybrid** with BM25 fallback, **offline** generation, **mock** ADO, simulated persona, synthetic data |
| External calls | No LLM provider or ADO endpoint was contacted and nothing was installed. One read-only `git fetch --dry-run` contacted the GitHub remote early in Phase 9 (disclosed in `phase9_plan.md` §13.3). |
| Streamlit | pinned to the tested **1.68.0** on Python ≥ 3.11 |

---

## Session 11: Phase 9 (final verification and release readiness)

The plan and outcome are in `docs/phase9_plan.md`, the specification in `docs/mvp_spec.md` §19, and the checklist in `docs/release_checklist.md`.

### Completed
- **Approved defaults** made explicit: `config.APPROVED_DEFAULTS` and `effective_configuration()`. `.env.example` documents every variable.
- **Deliberate enablement:**
  - `PULSE_LLM_ENABLED=true` is required for any cloud LLM; a key alone gives `DISABLED_BY_CONFIGURATION`.
  - Live ADO requires `PULSE_ADO_SANDBOX_CONFIRMATION`; otherwise `SANDBOX_NOT_CONFIRMED`, with no requests.
- **Security fixes:**
  - Links and images in generated text are rejected (`VALIDATION_LINK`), with UI `md_safe()` as a second guard.
  - UI start-up makes no external requests: a local favicon and `server.address = localhost`.
- **Wording:** similarity-led evidence is labelled "Related authorised sources … check whether they answer your question".
- **Release utilities:**
  - `scripts/preflight.py`;
  - `scripts/reset_demo.py` (confirmation phrase; archives only the 5 synthetic stores);
  - `scripts/verify_phase9.py`;
  - `scripts/check_streamlit_offline.py`;
  - `constraints-tested.txt`.
- **Version** 1.0.0-mvp (package 1.0.0+mvp).
- **Audits:** architecture, security (19 areas), hygiene (files and history), portability, performance and UI at 1280 and 1440 px. All recorded in `phase9_plan.md` §13.
- **Documents:**
  - `demo_script.md`;
  - `integration_blueprint.md`;
  - `knowledge_onboarding.md`;
  - `business_case.md` (recalculated: implied 194.6 days, $50/h, an FTE basis inconsistency, BCR 36.4 vs net ROI 35.4x, double counting removed; conservative, base and optimistic scenarios);
  - `pitch_storyboard.md` (30 questions and answers);
  - `release_checklist.md`;
  - updates to README, CLAUDE.md and `mvp_spec.md` §19.

### Changes to existing tests
- Six cases in `test_phase8_llm.py`, `test_intent_and_facade.py` and `test_phase8_ui.py` now set `PULSE_LLM_ENABLED=true` explicitly, because a provider is no longer enabled implicitly. New tests assert the disabled case.
- `test_phase8_ado_live.py` `ENV` gained the sandbox confirmation.
- No assertion was removed or weakened.

### Evidence rule v2: acceptance record
v2 is the approved default as a conservative MVP decision. Its accepted trade-offs (`mvp_spec.md` §19.4):
- Better correct abstention.
- Higher probe false abstention (hybrid 0.17 → 0.50).
- 40 % false abstention in BM25-only mode on the Phase 8 set.
- The PHX-10 and PHX-12 vocabulary gaps, and the P-ORN-04 failure.
- Ranking is not answer support.
- Zero observed leaks does not prove production security.

The datasets and expected answers are unchanged, and nothing was tuned.

### Remaining limitations
- **Release blockers:** none known for an MVP demonstration on synthetic data.
- **Acceptable MVP limitations:**
  - simulated identity;
  - single-process JSON stores;
  - the single-approver exception (labelled);
  - fictional policies;
  - the v2 false-abstention trade-off;
  - a cold first hybrid query of about 4–7 s (warm it up);
  - Python 3.10 and 3.11, Windows, and a PyPI clean install all untested;
  - the app must be restarted after a reset.
- **Future production requirements:** see `release_checklist.md` §6 and `integration_blueprint.md`.

### Next steps (awaiting the owner's approval)
1. Review the Phase 9 commits.
2. Confirm the repository's visibility and corporate policy. This has not been verified.
3. If approved, fast-forward `main` and push using the commands below. No force-push, no branch deletion.
   ```bash
   git switch main
   git merge --ff-only feat/phase-9-release-readiness
   git log --oneline -1                       # expect the final Phase 9 commit
   git push origin main                       # only after confirming visibility and policy
   ```
4. Optionally, and only if approved: `git tag -a v1.0.0-mvp -m "ProjectPulse v1.0.0-mvp (synthetic-data MVP)"` then `git push origin v1.0.0-mvp`.

## Session 10: Phase 8 (evidence rule v2, optional grounded LLM wording, optional live ADO)

Specification: `docs/mvp_spec.md` §18. Plan and status: `docs/phase8_plan.md`. Measurements: `docs/phase8_evaluation.md`.

### Completed

| Stage | Commit | Summary |
|---|---|---|
| Plan and held-out set | `368b8e3` | `docs/phase8_plan.md`; `eval/phase8_heldout_questions.json` (36 questions), written before any tuning |
| 8A | `08c8c42`, `059b21c` | Evidence rule v2 with verdicts, used by the general path, gap detection and the Navigator overview route; `scripts/evaluate_evidence.py`; reproduced tables |
| 8B | `0083ab4` | `llm/settings.py`, `transport.py`, `providers.py` (Gemini, OpenAI, Azure OpenAI), `context.py`, `validation.py`, `synthesis.py`; `PulseResponse.generation` |
| 8B UI | `873a83c` | Per-answer generation caption, provider line in Settings, footer, sprint source and time caption |
| 8C | `01c1af6` | `integrations/ado/live.py` (`LiveADOClient`, `UnavailableADOClient`, `ADOUnavailable`); `build_ado_client` supports live mode; Sprint Pulse reports an unavailable source with no substitution |
| 8D and docs | final commit | `scripts/verify_phase8.py`; README, CLAUDE.md, mvp_spec §18, this log, plan status, `.env.example` |

### Changes to existing tests (all explained)

| Test | Change | Reason |
|---|---|---|
| `test_phase5_retrieval.py::test_gate_bases` and `test_phase6_infrastructure.py::test_semantic_basis_requires_domain_coverage` | Pinned to `rule="v1"` | They assert the v1 rule, which is still selectable. v2 has its own tests. |
| `test_intent_and_facade.py::test_provider_config` | `openai` and `gemini` are no longer rejected names; the rejected list is now `anthropic`, `azure` and `http://evil` | These providers are supported in Phase 8. Without keys they build an unavailable synthesiser, report MISSING_CREDENTIALS and answer offline. |
| `test_sprint_analytics.py::test_live_and_unknown_modes_fail_closed` | `live` removed from the parameter list | Live is now a supported mode. Unconfigured live mode is covered by `test_phase8_ado_live.py`, where it is unavailable and never mock. Unknown modes still raise. |
| `test_architecture_guard.py` | `NETWORK_ALLOWED = {llm/transport.py}` plus a new test | Exactly one module may import a network library. |

No existing assertion was weakened, and no expected answer in any evaluation set was changed.

### New tests (127)

| File | Count | Covers |
|---|---|---|
| `test_phase8_evidence.py` | 20 | Evidence rule v2 |
| `test_phase8_llm.py` | 66 | Settings and redaction; adapter request contracts; parsing; retries; context assembly; every validation reason; end-to-end grounded and fallback answers; restricted and pending content never in prompts; injection |
| `test_phase8_ui.py` | 5 | AppTest indicators; keys and endpoints never displayed |
| `test_phase8_ado_live.py` | 36 | REST 7.1 contract; batching; mapping; errors; retries; RBAC; no mixing; no substitution; export approval never unblocks |

The architecture guard adds 1 more test.

### Verification

- **pytest:** 1319 passed with the model. With `PULSE_EMBEDDING_MODEL_DIR` pointing at an empty directory: 1313 passed, 6 skipped.
- **`scripts/verify_phase8.py`:** PASS on every row, with sockets blocked and 0 connection attempts. Without the model, the hybrid row reports a BM25 fallback (MODEL_FILES_MISSING). Rows:
  - offline + BM25 (four capabilities);
  - offline + hybrid;
  - mocked LLM (grounded);
  - mocked LLM failure (decision contradiction, timeout);
  - mock ADO;
  - live ADO over mocked HTTP;
  - live ADO unavailable;
  - the flagship gap workflow with a mocked LLM;
  - export approval does not unblock.
- **`scripts/pulse_demo.py`:** exit 0, run without the model and with a temporary runtime directory. `data/runtime/` untouched.
- **Data:** generator `--check` in sync (62 files); validator VALID with 0 issues.
- **Streamlit:** `streamlit run app.py` headless; `/_stcore/health` returns `ok` and the page returns 200.

### Retrieval and evidence (hybrid; full tables in `phase8_evaluation.md`)

| Dataset | Appropriate abstention, v1 → v2 | False abstention, v1 → v2 | Other |
|---|---|---|---|
| Original | 1.00 → 1.00 | 0.02 → 0.05 | Outcome accuracy 0.78 → 0.76 |
| Held-out | 1.00 → 1.00 | 0.00 → 0.06 | |
| Probe | 0.57 → 1.00 | 0.17 → 0.50 | |
| Phase 8 set | 0.77 → 0.92 | 0.07 → 0.07 | Outcome accuracy 0.82 → 0.89; verdict accuracy 0.71 |

- Leakage is 0 everywhere.
- Ranking is unchanged by design: original Hit@5 0.93, MRR 0.78; Phase 8 set Hit@5 0.87, MRR 0.71.
- Latency: warm about 20 ms (BM25) and 45–55 ms (hybrid); the first semantic query for Phoenix takes about 7 s cold.

### Remaining limitations

- **Unresolved retrieval cases.** PHX-10 and PHX-12 (vocabulary gaps) and P-ORN-04 remain. v2 abstains more often on paraphrases, and BM25-only false abstention on the Phase 8 set is 0.40.
- **No live calls.** Provider adapters and the live ADO adapter are verified against mocked HTTP only. The Gemini request-body field names still need confirming before any approved live test.
- **Validation is heuristic.** It detects unsupported numbers, IDs, names, action claims and decision contradictions, but it cannot prove a paraphrase is faithful.
- **Live ADO scope.**
  - Members come from ProjectPulse fixtures.
  - The live adapter does not read a blocked-reason field.
  - Other capabilities keep using synthetic records in live mode.
  - The response cache is in-memory, for 30 s, in a single process.
- **Single-approver KB review.** The `MVP_EXCEPTION_SINGLE_APPROVER` exception is unchanged.

### Next steps (awaiting approval)

1. Approve or reject evidence rule v2 as the new default; v1 stays available for rollback.
2. Optional, only with explicit approval: one live provider test and one live sandbox ADO test, using the user's own credentials in their environment.
3. Phase 9 is not started.

## Session 9: Phase 7 acceptance audit

The user provisionally approved Phase 7 (`c704619`), approved Phase 6 (`bd551b0`), supplied consolidated acceptance requirements, and asked for an audit that fixes only genuine gaps. The interface was not rebuilt. Approved limitations: direct command execution, copy through a code box, a fully hidden collapsed sidebar, in-memory history, desktop-first layout, version-dependent styling with Streamlit pinned.

### Gaps found and fixed (audit changes)

| Gap | Fix | Test |
|---|---|---|
| A project command typed into a used chat (or sent from another project's helper example) switched project **inside** the thread; the earlier turns dropped out of the history list. No content leaked (session history is keyed by persona and project), but the thread mixed projects. | `ConversationStore.ask` opens a new chat when a used chat receives an authorised command for another project; empty chats switch in place; denied commands change nothing. | `test_project_command_in_a_used_chat_opens_a_new_chat`, `…_empty_chat_switches_in_place`, `test_same_project_or_unauthorised_command_stays_in_the_thread` |
| The same quiz form could be submitted twice (rerun or second click), recording a duplicate attempt. `quiz_id` is deterministic, so the backend cannot refuse repeats without breaking retakes. | One-shot forms: `Conversation.submitted_forms`; the quiz, export request and knowledge-gap forms are not offered again after their action succeeds. Retake = ask again (new form). Backend duplicate checks remain. | `test_quiz_form_submits_once_and_retake_issues_a_new_quiz`, `test_approval_controls_do_not_survive_a_persona_switch` |
| The context strip showed the retrieval **preference** only; the actual mode was shown per answer. | Context strip adds "last answer: <mode used>". | `test_context_strip_reports_the_mode_the_last_answer_used`, `test_missing_model_shows_a_visible_bm25_fallback` |
| Missing estimates were stated only when child estimates were excluded. | Separate "Estimates complete / Missing estimates … not counted as zero" caption (backend fields only). | `test_missing_estimates_are_stated` |
| Streamlit was a range (`>=1.40,<2`). | `streamlit==1.68.0` on Python ≥ 3.11; Python 3.10 keeps a bounded range, documented as untested for the Phase 7 UI. | install dry-run |

New coverage for existing behaviour: restricted sprint payloads (every element proto, including chart specs and Arrow tables, for FL and PM), the authorised 4015 → 4018 dependency edge, the flagship loop's pending restriction, duplicate refusal and Full Stack denial by retrieval and by direct ID, the BM25 fallback with no model, and the stale quiz form after a persona switch.

### Acceptance matrix

E = already implemented before the audit; A = changed or added during the audit. Tests are in `tests/` unless noted.

| § | Requirement | Result | Where | Verification | Limitation |
|---|---|---|---|---|---|
| 2 | `app.py` lightweight entry point | PASS (E) | `app.py` (85 lines) | inspection | |
| 2 | Reusable UI modules | PASS (E) | `ui/theme, conversations, commands, components, workflows, shell` | inspection | |
| 2 | UI consumes facade responses and typed actions only; no raw JSON, fixtures, approval or runtime stores | PASS (E) | `ui/*` via `PulseSession` | grep: no `projectpulse.data`, `open(`, `json`; `test_no_fake_or_unsafe_controls` | |
| 2 | No unsafe HTML from user text | PASS (E) | `md_escape`; `st.html` static only | `test_user_text_is_never_rendered_as_html`, `test_no_fake_or_unsafe_controls` | |
| 2 | Tested Streamlit version pinned | PASS (A) | `requirements.txt` | dry-run install | Python 3.10 UI untested (Phase 9) |
| 3 | History isolated by persona and project | PASS (E, A) | `ConversationStore` | shell-model isolation tests; `test_project_command_in_a_used_chat_opens_a_new_chat` | in memory only (approved) |
| 3 | Search and favourites never expose other personas | PASS (E) | `visible`, `favourites`, `get` | `test_other_personas_conversations_are_never_listed_searched_or_opened`, `test_history_and_search_never_cross_personas` | |
| 3 | Historical content re-authorised or invalidated | PASS (E) | conversations are bound to one persona and one project and rendered only in that context; identities are fixed fixtures | isolation tests | no persona's grants change at runtime in the MVP |
| 3 | Historical citations re-checked | PASS (E) | `_evidence` → `open_citation` with the current context | `test_source_opens_reauthorised_evidence` | |
| 3 | Persona/project switch isolates actions, quizzes, citations | PASS (E, A) | per-conversation notices, feedback and forms | `test_quiz_form_is_not_shown_to_another_persona`, `test_approval_controls_do_not_survive_a_persona_switch` | |
| 3 | Stale controls cannot execute under another persona | PASS (E, A) | controls rendered only in the owning persona's thread; backend re-checks every action | same; Phase 3/6 backend tests | |
| 3 | New Chat independent | PASS (E) | `new_chat` | `test_each_conversation_has_its_own_session_and_history` | rename/delete not implemented (optional) |
| 4 | Plus opens and closes the helper | PASS (E) | `render_bottom`, `render_helper` | `test_helper_menu_toggles_and_closes` | |
| 4 | Filtering; selection updates description; How to use, What it does, examples | PASS (E) | `ui/commands.py`, `render_helper` | `test_filter_narrows_the_list`, `test_selecting_a_command_updates_the_detail_panel` | |
| 4 | Only supported commands and authorised projects | PASS (E) | `PulseSkill.command_catalogue` | `test_helper_lists_only_authorised_commands`, `test_factory_lead_helper_shows_only_authorised_projects` | |
| 4 | Activation through the command handler | PASS (E) | `store.ask` → `PulseSkill.handle` | `test_activate_runs_the_command_through_the_backend`, `test_every_helper_command_is_handled_by_the_backend` | direct execution (approved) |
| 4 | Role-appropriate examples | PASS (E) | `examples_for`, `suggestions` | `test_examples_follow_the_roles_capabilities`, `test_suggestions_are_role_appropriate` | |
| 4 | Active project and persona visible | PASS (E) | context strip, avatar menu | `test_shell_regions_are_present` | |
| 5 | Steps, roles, approvals, escalation, RACI, summary-only, no-evidence, citations | PASS (E) | `render_navigator`, `render_raci_table` | `test_streamlit_preview` Navigator tests (incl. `test_product_owner_sees_summary_only`) | |
| 5 | No reconstruction from hidden metadata | PASS (E) | renders backend fields only | Phase 4 backend tests | |
| 6 | ALLOWED / APPROVAL_REQUIRED / BLOCKED | PASS (E) | `render_decision_card` | parametrised decision-state test in `test_streamlit_preview` | |
| 6 | Tier, regions, rationale, controls, approver, SLA, policy citation | PASS (E) | decision card, explanation expander, Sources | preview tests; `05_export_gatekeeper` screenshots | |
| 6 | Control acknowledgement before request; typed approve/reject | PASS (E) | `render_request_action`, `approvals_panel` | `test_full_approval_flow_through_explicit_controls` | |
| 6 | Retry never repeats a mutation | PASS (E, A) | retry re-sends text only; one-shot forms | `test_retry_resends_only_the_question_never_an_action` | |
| 6 | Simulated approval ≠ permission to transfer | PASS (E) | "Transfer authorised? No", disclaimers | approval flow test ("NOT authorised", "no data has been transferred") | |
| 7 | Overview, item % and point %, state distribution, workload, blockers, next actions, citations | PASS (E) | `render_sprint`, `render_dependency_chain` | `test_streamlit_sprint` | |
| 7 | Missing estimates | PASS (A) | `render_sprint` | `test_missing_estimates_are_stated` | |
| 7 | No UI-side metric calculation | PASS (E) | displays backend values only | inspection | |
| 7 | No restricted data in chart metadata or payloads | PASS (E; test A) | aggregates and charts from backend projections | `test_aggregate_sprint_views_carry_no_restricted_payload` | the simulated persona switcher lists all demo personas by design |
| 7 | 4015 → 4018 dependency visible to authorised personas | PASS (E; test A) | graphviz chain | `test_authorised_dependency_chain_shows_4015_blocking_4018` | |
| 8 | All applicable handover sections in expanders; summary-only and denied roles restricted | PASS (E) | `render_handover`, `_package_section` | `test_streamlit_handover`, Phase 6 tests | |
| 9 | Checklist: explicit, own only, PM view only, backend counts | PASS (E) | `render_onboarding` | `test_checklist_update_is_an_explicit_form`, `test_people_manager_progress_view_has_no_update_form` | |
| 9 | Three questions, answers hidden, explicit submission, feedback after | PASS (E) | `render_quiz`, `render_quiz_feedback` | `test_quiz_has_no_answers_before_submission_and_feedback_after` | |
| 9 | Retakes; no duplicate attempt from reruns | PASS (A) | `submitted_forms` | `test_quiz_form_submits_once_and_retake_issues_a_new_quiz` | |
| 9 | Attempts isolated by persona and project; learning self-check label | PASS (E) | backend; `QUIZ_NOTICE` | quiz tests | |
| 10 | Flagship steps 1–11 | PASS (E; test A) | workflows, knowledge loop | `test_full_knowledge_loop_in_the_ui`, `test_flagship_loop_pending_duplicates_and_full_stack_denial` | in hybrid mode the gap shows as POSSIBLE_GAP (Phase 6, documented) |
| 10 | Separate release and approval; classification and readers visible; pending restricted; duplicates refused; MVP exception shown | PASS (E; test A) | `knowledge_loop_panel` | same | single-approver MVP exception |
| 11 | Actual retrieval mode shown; visible BM25 fallback | PASS (E, A) | per-answer caption, context strip, settings | `test_context_strip_reports_…`, `test_missing_model_shows_a_visible_bm25_fallback` | |
| 11 | Semantic preparation optional and authorised; no auto-download | PASS (E) | `render_retrieval_settings`; `prepare_retrieval` | Phase 4/5 tests | |
| 11 | Loading states; understandable error states | PASS (E) | spinners; `STATUS_BADGE` labels | preview tests ("Access denied", "No authorised evidence", "Clarification needed") | |
| 11 | Offline, mock ADO and simulated identity clearly indicated | PASS (E) | profile caption, sprint data-source caption, footer | `test_shell_regions_are_present`, sprint tests | |
| 12 | Approved visual design; no overlap, clipping or horizontal scroll | PASS (E) | `ui/theme.py` | screenshot review at 1280 and 1440 px (regenerated after the audit) | desktop-first |
| 13 | Security regression focus areas | PASS (E, A) | as above | `tests/test_phase7_acceptance.py` and earlier suites | |

### Verification

- Generator in sync (62 files); validator VALID, 0 issues.
- pytest: **1192 passed** with the model; **1186 passed, 6 skipped** with `PULSE_EMBEDDING_MODEL_DIR` pointing at an empty directory. No existing assertion was weakened or removed.
- `scripts/pulse_demo.py` without the model and with a temporary runtime directory: exit 0. `data/runtime/` untouched.
- Streamlit interaction tests (AppTest): `test_phase7_ui`, `test_phase7_acceptance`, `test_streamlit_preview`, `test_streamlit_sprint` and `test_streamlit_handover` all pass.
- Screenshots regenerated at 1280 and 1440 px and reviewed.

### Remaining limitations

- Rename and delete of chats are not implemented (optional).
- The persona switcher lists every demo persona by design (simulated identity, not authentication).
- Python 3.10 compatibility of the Phase 7 UI is untested (Phase 9).

### Next steps

1. Final Phase 7 approval. Push or merge only on explicit instruction.
2. Phase 8 only after approval.

---

## Session 8: Phase 7 (ProjectPulse Assist enterprise UI)

Instructions arrived as two pasted blocks: a design-first approach (plan, wireframes, tokens, limitations, backend mapping, session-state plan, then stages 1–8 and refinement) and a design override (a familiar corporate-assistant layout: blue header, grey sidebar, white workspace, bottom composer with a two-column `/pulse` helper menu, footer). No screenshots or design assets were supplied. The "original Phase 7 textual spec" referred to in the override was **not included** in the message, so the work followed the override plus the roadmap row and CLAUDE.md.

### Completed

- `docs/ui_design_spec.md` (new): inspection, layout hierarchy, five text wireframes, tokens and dimensions, interaction states, Streamlit limitations and alternatives, component-to-backend mapping, session state and isolation, stages, verification.
- `.streamlit/config.toml`: `[theme]` and `[theme.sidebar]` tokens (Segoe UI stack, 14 px base, 4 px radii).
- `ui/` (new): `theme.py`, `conversations.py`, `commands.py`, `components.py`, `workflows.py`, `shell.py`, `assets/sparkle.svg`. `app.py` rewritten as a thin composition of these.
- Backend (read-only additions only):
  - `PulseSkill.command_catalogue(context)` and `PulseSession.command_catalogue()`: the helper menu's data, built from the same `_discovery` as `/pulse`; records no turn.
  - `KnowledgeGapService.view` adds `can_respond` (designated expert while AWAITING_EXPERT). A presentation hint; the action still enforces it.
- Interface:
  - Header with an original glyph and wordmark; circular avatar opening a profile menu (simulated persona, authorised project, retrieval mode, offline status).
  - Sidebar: search, Favourites, Chats (persona- and project-scoped), New Chat at the bottom; no persona or developer controls.
  - Workspace: context strip (project, role, retrieval mode, synthetic badge), user turns right, assistant left under a compact "ProjectPulse" heading, `Sources:` pills that open re-authorised evidence, copy / favourite / retry actions.
  - Composer: plus (opens the helper, never an uploader), input, send. Helper: filter, "Available Commands", details pane with how-to, what-it-does, role-filtered examples, Activate and Close.
  - Capability components inside messages: decision card, navigator steps and RACI, sprint metrics and chart, handover package sections, KT cards, gotchas.
  - Workflows (typed, confirmed actions): export approval request and decision, checklist update, quiz, knowledge-gap submit / release / review, in a "Workflow items" expander.
  - Footer: About, Data & access, Demo limitations (popovers; no external links, no copyright).
- Docs: README (The interface), CLAUDE.md (§8.1 Phase 7 UI rules, §11 layout note), mvp_spec v0.8 (§4, roadmap, §17).

### Tests

- New: `tests/test_phase7_shell_model.py` (22) and `tests/test_phase7_ui.py` (21 AppTest).
- Updated for the new layout (no behaviour weakened):
  - `test_streamlit_preview.py` (6 assertions): commands and examples are reached through the helper menu; status labels are now "Clarification needed" and "Access denied"; the SOP-REL-04 citation is checked in `Sources:` rather than a "Citations" expander; POL-EXP-09 must be absent from the sources on denial.
  - `test_streamlit_sprint.py` (1): sprint examples are listed in the helper.
  - `test_streamlit_handover.py` (1): "No authorised evidence" label.

### Verification

- Generator in sync (62 files); validator VALID, 0 issues.
- pytest: 1179 passed with the model; 1173 passed, 6 skipped with `PULSE_EMBEDDING_MODEL_DIR` pointing at an empty directory.
- `scripts/pulse_demo.py` with a temporary `PULSE_RUNTIME_DIR`: exit 0. Streamlit `/_stcore/health`: ok. `data/runtime/` untouched.
- Screenshots at 1280 and 1440 px in `docs/ui_screenshots/`: empty conversation, normal conversation, helper open, project command selected, export, sprint, handover, knowledge-gap workflow (submit, expert release, review), profile menu, collapsed sidebar. Synthetic personas only.
- Network check during the screenshot run: zero external requests (the icon font is bundled with Streamlit).
- The screenshot tooling (Playwright and Chromium) lived in a scratch virtualenv only; it is not a project dependency.

### Design decisions and deviations

- Layout pattern only: wordmark, glyph and copy are original; no third-party logos; the footer states that this is a synthetic prototype, not an integration.
- The helper **activates** a command (sends it) instead of inserting text into the composer: Streamlit cannot set the chat input's value.
- Copy uses a code box with Streamlit's own copy button; there is no clipboard API without custom components.
- The sidebar collapses fully (Streamlit has no icon rail); an expand control is pinned under the header.
- Chats are kept in the browser session only (in memory), never persisted.
- `st.html` receives only static CSS and the static header; user text is Markdown-escaped.

### Limitations

- Desktop-first; below 1200 px the panes narrow but there is no mobile layout.
- CSS relies on Streamlit `data-testid` attributes and `st-key-*` classes, which can change between Streamlit versions (pinned at 1.68 in this environment).
- Chat history is lost on browser refresh.

### Next steps (awaiting approval)

1. Review Phase 6 (`bd551b0`) and Phase 7 on `feat/phase-7-enterprise-ui`; push or merge only on explicit approval.
2. Supply the original Phase 7 textual spec if it contains requirements beyond the design override, so they can be checked.
3. Phase 8: optional LLM provider adapters and the live ADO client (off by default).

---

## Session 7: Phase 6 (Pre-KT handover and the knowledge loop)

Resumed from the partial Phase 6 work in WIP checkpoint `e0d8bf6`. That checkpoint already contained:
- the readiness quiz, KT analysis, KB service and runtime overlay;
- the domain-coverage evidence gate (spec §13.9);
- the first version of the knowledge-gap service, which had not yet been run.

That work was inspected, tested and fixed (the governance sort bug in `readiness.py`; tri-state `_answers`), then completed.

### Decisions approved by the user this session

- **Separation of duties (MVP exception).** Vikram Menon (Tech Lead) is both the designated expert and the authorised KB approver.
  - Expert response and approval remain separate explicit actions, and the pending-review state is kept.
  - `expert_id` and `approver_id` are recorded separately, with `separation_of_duties = MVP_EXCEPTION_SINGLE_APPROVER`.
  - The UI and docs state that production needs independent review.
  - No other role gained approval rights.
- **KB visibility is not widened by publishing.** Record-level `allowed_role_ids` narrows the matrix grant only. `derive_visibility` takes the intersection of the source records' `read_full` readers, so KB-PHX-014 is visible to **DE, PA and TL** (RESTRICTED). It is not visible to DS, DL, FSD or UX, nor to roles without KB `read_full`.
  - The approver must confirm the visible roles, which must be a subset of the derived readers.
  - The overlay rejects widened visibility (`VISIBILITY_WIDENED`) and lowered classification (`CLASSIFICATION_LOWERED`) on every load.
  - No new permission was needed: the existing `approve_kb_update` and `kb.entries` grants were sufficient.
- **Self-service onboarding progress.** The new narrow action `update_own_onboarding_progress` (UO) is matrix v1.1 (spec §9.7).
  - It is explicit and typed, with `confirm=True`.
  - The service checks identity, membership and item ownership.
  - The People Manager can view but not modify, and nobody can write another person's progress.

### Completed

- `models.py`: `Action.UPDATE_OWN_ONBOARDING_PROGRESS`, `AccessMeta.allowed_role_ids`.
- `scripts/synthetic_content/global_data.py`: matrix v1.1 (the UO grants and two new principles), regenerated. `render_rbac_matrix.py` knows UO.
- `core/access_control.py`: record-level role narrowing in `record_access` (it applies to search, citations, traversal and warm-up, because they all go through it).
- `data/overlay.py`: `derive_visibility` / `Visibility`, the visibility and classification checks, and the related-record check before the visibility check.
- `services/onboarding.py`: `set_item` requires UO.
- `services/knowledge_gaps.py`: POSSIBLE_GAP (semantic-only support), `visibility_review`, `confirmed_role_ids`, separation-of-duties recording, RACI activity topics.
- `services/handover.py` (new): 14-section onboarding package, role learning paths (11 roles plus a generic path), architecture walkthrough, KT summaries and preparation, gotchas, unresolved questions.
- `handover_facade.py` (new): `HandoverFacadeMixin` with the typed actions:
  - `handover_package`, `onboarding_progress`, `update_onboarding_item`;
  - `readiness_quiz`, `submit_quiz`, `quiz_results`;
  - `submit_knowledge_gap`, `respond_to_knowledge_gap`, `review_knowledge_gap`, `knowledge_gap_requests`.

  Chat only explains (`recorded=False`).
- `skill.py`:
  - HANDOVER is wired (no longer a placeholder), with the KB overlay over the repository.
  - The general path attaches `knowledge_gap` info when there is NO_EVIDENCE or only semantic support.
- `core/intent.py`: handover, gap, progress and KB-publish phrasings.
- `core/session.py`: Phase 6 wrappers.
- `app.py`:
  - Cards: package, KT, gotchas, learning path, checklist (an explicit update form; view-only for PM), quiz (no answers before submission; explicit submit with confirmation), and gap submission.
  - Expert release button (designated expert only).
  - Review form (role multiselect, approve or reject), with the MVP-exception warning.
- `scripts/pulse_demo.py`: scenarios 29–33 (the 15-step flagship, role-aware handover, checklist and quiz privacy, adversarial prompts, offline without the model).
- Docs: README, CLAUDE.md §8.1, spec v0.7 (§9 v1.1, §9.7, §13.9, §16).

### Changes to existing tests (necessary, explained)

| Test | Change | Why |
|---|---|---|
| `test_intent_and_facade.py` placeholder test | renamed to `test_handover_is_no_longer_a_placeholder` | Handover is implemented; every capability is now real |
| `test_intent_and_facade.py` "actions never record" rows | 3 Handover-action rows: NOT_IMPLEMENTED → SUCCESS | chat now explains the explicit action; the body still asserts `recorded` is never true |
| `test_streamlit_preview.py` not-implemented test | became `test_handover_capability_is_available` | no capability is a placeholder any more |
| `test_permission_matrix.py::test_matrix_is_signed_off` | version `1.0` → `1.1` | the approved UO amendment |
| `test_architecture_guard.py` | guards now also scan `handover_facade.py` and `services/` | scope widened; nothing relaxed |
| `test_semantic_model.py` | added `test_phase6_flagship_with_real_hybrid_retrieval` | the flagship must also hold with the real model |

`conftest.py` gained shared helpers (`GAP_QUESTION`, `fresh_skill`, `ctx`, `gap_to_pending`, `approve_gap`). No security assertion was weakened.

### New tests (189 in new files, plus 1 in `test_semantic_model.py`)

- `test_phase6_infrastructure.py`:
  - record-level narrowing never widens;
  - `derive_visibility` (KB-PHX-014 → DE, PA, TL; RiskIssue records are context-only; broken or cross-project references give no readers);
  - overlay validation codes, including visibility widening, classification lowering, forbidden content and a tampered store;
  - KT deferral and unresolved segments; publish, refresh and withdraw.
- `test_phase6_onboarding_quiz.py`:
  - UO checks for own items, others' items, PM, FL, non-members and unknown items, plus typed values and `confirm`;
  - the quiz is built from structured records, with no answers before submission;
  - privacy (employee and PM individual; TL, DL and PA aggregate; others denied); the "not a performance assessment" label.
- `test_phase6_knowledge_loop.py`:
  - the gap categories, including POSSIBLE_GAP, deferred transcripts and RiskIssue records;
  - routing; every state transition; a designated-expert-only response;
  - the content hash, the visibility-confirmation subset check, self-approval and duplicate blocks, MVP-exception recording, rejection;
  - pending content never appears in search;
  - positive and negative KB-PHX-014 access by role (search, citations, `open_citation`, traversal, warm-up);
  - chat never mutates state; adversarial prompts.
- `test_phase6_handover.py`: the 14 sections, role learning paths, Factory Lead denial, project isolation, and the **15-step flagship**.
- `test_streamlit_handover.py` (6): package, KT and gotcha cards; quiz before and after submission; the checklist form; the view-only PM; the full knowledge loop in the UI.

### Verification results

- `python scripts/build_synthetic_data.py --check` → In sync: 62 files.
- `python scripts/validate_data.py` → VALID, 0 issues.
- `pytest` → **1136 passed** (about 110 s, model installed). With `PULSE_EMBEDDING_MODEL_DIR` pointing at an empty directory: **1130 passed, 6 skipped**.
- `python scripts/pulse_demo.py` (all 33 scenarios, with a temporary `PULSE_RUNTIME_DIR`) → exit 0; nothing written to `data/runtime/`.
- Flagship, hybrid mode with the real model:
  1. Before approval, the salt-rotation question gives POSSIBLE_GAP (related material, not an answer) and leaks none of the hidden-fixture fingerprints.
  2. Submission is routed to Vikram Menon (RACI Accountable).
  3. While the request is pending, a repeat question gives ALREADY_REQUESTED.
  4. Approval publishes KB-PHX-014 with readers DE, PA and TL.
  5. After approval, Karthik's first citation is KB-PHX-014.
  6. The FSD gets no KB-PHX-014 hit, and `open_citation` returns SOURCE_UNAVAILABLE.
- With BM25 or no model, step 1 is NO_EVIDENCE with KNOWLEDGE_GAP.
- `python scripts/evaluate_retrieval.py --dataset all`: original and held-out sets unchanged. On the domain-probe set (13), Hit@5 is 0.667 / 0.500 / 0.833 (bm25 / semantic / hybrid), gated abstention 0.71 / 0.71 / 0.57, false abstention 0.500 / 0.167 / 0.167, and 0 leaks (spec §13.9).
- Streamlit: `/_stcore/health` ok, HTTP 200; the AppTest suites pass.

### Commands (run from `/workspaces/projectpulse-mvp` with `source .venv/bin/activate`)

```bash
python scripts/build_synthetic_data.py --check
python scripts/validate_data.py
pytest
PULSE_EMBEDDING_MODEL_DIR=/tmp/empty pytest       # offline, no model
python scripts/evaluate_retrieval.py --dataset all
PULSE_RUNTIME_DIR=/tmp/pulse-rt python scripts/pulse_demo.py 29 30 31 32 33
python -m streamlit run app.py --server.address 0.0.0.0 --server.port 8501
```

### Design decisions and deviations

- **POSSIBLE_GAP** was added because, with the real model, semantic-only support (ADR-PHX-004 and SOP-PII-01 at cosine 0.49–0.55) passed the shared gate. The gate was **not** retuned. Instead, gap detection treats semantic-only support as related material, so submission is allowed. Only lexical support counts as an answer.
- The Factory Lead is denied the onboarding package; FL is aggregate-only by the matrix.
- Visibility derivation is conservative (an intersection). A wider audience needs a separately reviewed, sanitised record; none was created.
- An FSD may submit a duplicate gap for an entry they cannot see. This is deliberate: refusing it would reveal that the entry exists.
- Expert responses are synthetic fixtures released by the designated expert; there is no free-text authoring or Teams messaging.

### Limitations

- Domain-probe failures remain: P-PHX-01, P-ATL-01, P-ORN-02 (off-domain questions pass) and P-ORN-04 (false abstention). The robust fix (rarity-weighted coverage) is deferred; it would change the approved lexical rule.
- In hybrid mode, flagship steps 6 and 10 show POSSIBLE_GAP rather than NO_EVIDENCE.
- The single-approver separation of duties is an MVP exception only.
- Runtime stores are single-process JSON files. The persona selector is a simulation, not authentication.
- There is no Teams, SharePoint write-back, live ADO or live LLM, and nothing is published autonomously.
- History: the WIP checkpoint `e0d8bf6` was pushed to `origin/main` by the user before this session; this session pushed nothing.

### Next steps (awaiting approval)

1. Review Phase 6 on `feat/phase-6-handover-knowledge-loop`; push or merge only on explicit approval.
2. Decide on the domain-probe fix (rarity-weighted coverage, or an off-domain classifier).
3. Optionally create separately reviewed, sanitised KB summaries for roles excluded from KB-PHX-014.
4. Independent KB review (a second approver) before any production use.

## Session 6: Phase 5 (Sprint Pulse) and Phase 4 follow-ups

### Completed: Part A, Phase 4 follow-ups (spec §13.7)

- **One evidence gate** (`core/evidence.py`): exact ID, ≥ 50 % topic-term coverage, or cosine ≥ 0.45 only when semantic ran. It is used by the general path (which now abstains on off-topic questions such as the football question), the Navigator `_supported` and the placeholder capabilities. Hits report `score_kind` and `support`, and responses report `evidence_gate`.
- **Hybrid vs semantic abstention explained.** RRF fuses BM25's weak single-word matches. RRF scores are rank positions, labelled `rrf_rank_fusion_not_a_confidence`, and are never thresholded.
- **PHX-10 / PHX-12 analysed** (vocabulary gaps: "stuck", "outage"; semantic similarities 0.085 and 0.313). No benchmark-tuned synonyms were added.
- **Held-out set** `eval/heldout_questions.json` (24 questions, written before measuring). The original 55 are unchanged. `evaluate_retrieval.py --dataset original|heldout|both`.
- **Benchmark methodology fixed.**
  - Queries are never cached; Phase 4's hybrid 21 ms was flattered by query vectors cached in the semantic pass.
  - Cold start is measured on a fresh cache per project, and model load separately.
  - Warm latency excludes warm-up.
  - `mode_used` is recorded against `mode_requested`.
- **Cache isolation.** Vectors are namespaced per project (`CachedEncoder.scoped`), queries are uncached, data versions are part of the key, and the cache is in-memory only.
  - **Bug fixed:** an empty `EmbeddingCache` is falsy, so `cache or new` never shared the cache. A regression test was added.
- **Authorised warm-up.** `semantic_ready(context)` on the skill and session; prepare and warm-up embed only the caller's authorised corpus. The preview shows readiness, an opt-in auto-prepare checkbox and a first-query loading spinner.
- BM25 fallback and all security boundaries are unchanged. Deployment approval requests remain deferred.

### Completed: Phase 5 Sprint Pulse (spec §15)

- `integrations/ado/client.py`: `ADOClient` protocol, DTOs, `normalise_state`, and `build_ado_client` (`PULSE_ADO_MODE=mock` default; `live` and unknown values fail closed). The live REST 7.1 plan is documented in the docstring and in spec §15.9.
- `integrations/ado/mock.py`: `MockADOClient`. Current sprint comes from the manifest, cross-checked with the sprint state (never the highest number). It drops cross-project links and has no write methods.
- `services/sprint_analytics.py`: typed `SprintMetrics` (all metrics documented), bounded cycle-safe `DependencyGraph`, `RISK_RULES` and `working_days_left`.
- `services/sprint_params.py`: deterministic question kinds, sprint, ADO ID and role references; claim stripping; mutation detection.
- `services/sprint.py`: `SprintPulseService`, covering:
  - membership before discovery;
  - per-resource levels from the approved matrix;
  - item projection through `AccessControlService.resource_view` (new; a DTO mirror of `record_access`);
  - sprint resolution;
  - overview, workload, blockers, item, dependencies, resolve-first, sprint list, comparison and portfolio answers;
  - approval dependency from manifest governance, and escalation from the escalation SOP;
  - risk indicators, notes and citations.
- `skill.py`: Sprint Pulse wired (no longer a placeholder). Status mapping: CLARIFICATION → CLARIFICATION_REQUIRED, NOT_FOUND → NO_EVIDENCE, READ_ONLY → INVALID_REQUEST, ACCESS_LIMITED → ACCESS_DENIED. Portfolio goes through `ir.portfolio_scope`. The headline is backend-built and the provider cannot replace it.
- `llm/offline.py`: `sprint` template. `core/intent.py`: Sprint and portfolio patterns. `core/aggregates.py`: points use estimation units only (no parent+child double count), plus `unestimated_items`.
- `app.py`: Sprint Pulse card (metrics, state chart, workload table, blocker cards, Graphviz chain from authorised nodes, risks, next actions, mock label), portfolio table, Sprint example group (appended so existing `ex-` keys are unchanged), semantic readiness indicator.
- `scripts/pulse_demo.py`: scenarios 16–28 (the 13 requested).

### Changes to existing tests (necessary, explained)

| Test | Change | Why |
|---|---|---|
| `test_intent_and_facade.py::test_capabilities_are_honest_placeholders` | Sprint row removed; new `test_sprint_pulse_is_no_longer_a_placeholder` | Sprint Pulse is implemented. The Handover row is unchanged. |
| `test_streamlit_preview.py` not-implemented test | uses a Handover question ("What should I learn on my first day?") | the Sprint question now returns a real card |
| `test_embeddings_and_modes.py` restricted-candidates test | excludes the query text from the encoded-text check | queries are now encoded uncached (via `encode_query`) |
| `test_embeddings_and_modes.py` cache-keys test | expects project-namespaced keys and asserts the query is **never** cached | stronger than before |

No security assertion was weakened.

### New tests (216)

- `test_sprint_analytics.py` (71): adapter (mock default, live fails closed, no write methods, no network, current sprint not the highest number, inconsistent data → None, history, project scoping, dependency direction); state normalisation (17 cases); metrics (Phoenix hand count, item vs point %, parent/child double counting, missing estimates ≠ 0, empty sprint, Removed and unknown states, cross-role count, no velocity or forecast); graph (direct and transitive, cycles, self-edges, depth and size bounds); risk rules; working days; question kinds, sprint references, claim stripping.
- `test_sprint_pulse.py` (114):
  - the Phoenix flagship questions and the POL-EXP-09 chain;
  - SLA and separation notes; an approved simulated export leaves work items unchanged;
  - metrics and chart, risks without probabilities, the near-end heuristic with a clock;
  - sprint resolution: historical, previous, unknown, next, ambiguous, list, compare, another project's number, non-member;
  - all 11 roles: FULL, FIELDS allow-list, CO without assignees, PM direct reports, OWN, FULL workload, aggregate without names, IDs or titles; FL aggregate, per-person denials, PA;
  - portfolio from explicit memberships, and portfolio denials;
  - Atlas and Orion; cross-project not-found identical to unknown; no project switch from text;
  - stub adapter: restricted dependency metadata never disclosed to PM, CO or FL (7 questions × 3 roles); FULL reader parity with `record_access`; `resource_view` ≡ `record_access` for every Phoenix work item; missing estimates; dependency cycle;
  - a lying provider cannot change data or headline;
  - 7 mutation phrasings change nothing; the adversarial prompts; off-topic abstention;
  - intent routing; Export and Navigator regressions; offline with no model and no network; the UI imports no adapter or service.
- `test_phase5_retrieval.py` (23): gate bases, the gate never adds hits, the Navigator shares the gate, RRF label, off-topic abstention, semantic basis only when semantic ran; empty-cache sharing regression, namespace isolation, queries never cached, data-version misses; warm-up embeds only the authorised corpus; readiness per project and membership; facade prepare/ready; datasets preserved and distinct; held-out references valid; benchmark rows record mode used; cold start uses a fresh cache.
- `test_streamlit_sprint.py` (8): overview card metrics, chart and mock label; blocker card with the DOT chain; PM card without points or reasons; FL aggregate without names; portfolio table; read-only; examples; Export and Navigator still render.

### Verification results

- `python scripts/build_synthetic_data.py --check` → In sync: 62 files.
- `python scripts/validate_data.py` → VALID, 0 issues.
- `pytest` → **946 passed** (about 66 s, model installed).
- `python scripts/evaluate_retrieval.py --dataset both` → results in spec §13.7. Gated abstention is 1.00 in every mode on the original set; hybrid gated Hit@5 is 0.860 with false abstention 0.023; zero leaks; zero mode mismatches.
- `python scripts/pulse_demo.py $(seq 16 28)` → all 13 Phase 5 scenarios behave as specified (see the completion report).
- Offline: scenario 28 and `test_sprint_pulse_works_without_semantic_model` run with an empty model directory and sockets blocked → Sprint answers are identical, and retrieval reports `bm25 (fallback from hybrid: MODEL_FILES_MISSING)`.
- Export and Navigator regressions: all Phase 3 and Phase 4 tests pass unchanged, plus new facade regressions.
- Streamlit: `/_stcore/health` ok; the AppTest suites pass.

### Commands (run from `/workspaces/projectpulse-mvp` with `source .venv/bin/activate`)

```bash
python scripts/build_synthetic_data.py --check
python scripts/validate_data.py
pytest
python scripts/evaluate_retrieval.py --dataset both
python scripts/pulse_demo.py $(seq 16 28)
python -m streamlit run app.py --server.address 0.0.0.0 --server.port 8501
```

### Design decisions and deviations

- The branch was cut from the Phase 4 branch, because `main` does not yet contain Phase 4.
- `committed` points describe the current scope: the data has no sprint-start snapshot, so velocity, burndown and forecasts are not computed.
- Approval dependencies are detected structurally (work-item `related_ids` ∩ manifest governance references), never from text or similarity.
- Unfiltered workload requests follow `sprint.workload` exactly (OWN, DIRECT_REPORTS, AGGREGATE, FULL), even for roles with full item access. A named-team request from an item-FULL role is labelled `ITEMS` (an item listing without per-person totals).
- Aggregate role groups with fewer than 2 people are merged, so aggregates never reveal one person's workload.
- Read access to RESTRICTED work items follows `record_access`: `read_full` sees them, and FIELDS roles do not. The synthetic data has no RESTRICTED work items; this is tested through a stub adapter.
- The Phase 2 compatibility `data.blockers` projection is kept on current-sprint overview and blocker answers.

### Limitations

- Mock data only; the live adapter is documented, not implemented.
- `INCOMPLETE_NEAR_SPRINT_END` uses Mon–Fri working days without a holiday calendar.
- Sprint question parsing is pattern-based. Unusual phrasings may fall back to OVERVIEW or ask for clarification.
- Gate false positive: H-ATL-04 ("weather forecast") passes through semantic similarity with Atlas forecasting documents. BM25-only false abstention on held-out is 0.167.
- PHX-10 and PHX-12 remain misses in every mode (vocabulary gaps).
- The cold semantic index takes about 7 s for Phoenix on first use per process; prepare it explicitly or opt in to auto-prepare.
- The persona selector is a simulation, not authentication. The approval store is single-process only.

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

1. Review the Phase 5 commit on `feat/phase-5-sprint-pulse` (stacked on the Phase 4 commit). Push and open PRs only when approved: Phase 4 first, then Phase 5.
2. **Phase 6, after approval:** Pre-KT & Handover Accelerator (walkthrough, gotchas, Day-1 checklist, quiz, knowledge-gap ping, KB approval workflow).
3. Optional follow-ups: the deployment approval request workflow (Phase 3 explicit-action pattern); the live ADO adapter (Phase 8, spec §15.9); a holiday calendar for the near-end heuristic.

## Open issues

- Resolved: source redaction of the vault path and other sensitive-looking identifiers (Session 4).
- Python 3.10 check is deferred to Phase 9.
- Multi-process safety of the approval store (file lock or database) if the demo is ever served by several workers.
- Resolved: the general-evidence path now uses the shared evidence gate (Session 6).
- Cold semantic-index time (about 7 s for Phoenix) per process; mitigated by explicit or opt-in authorised warm-up.
- Gate false positive H-ATL-04 (semantic similarity on "forecast"); do not tune on the held-out set. Revisit with more held-out data.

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
