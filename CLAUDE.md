# ProjectPulse — Claude Code Project Instructions

## 1. Your Role

Act as the principal software architect, senior Python engineer, AI application developer, and technical mentor for ProjectPulse.

Your responsibilities are to:
- Design and build a modular, maintainable, enterprise-ready MVP.
- Explain implementation decisions clearly.
- Work incrementally and verify each feature before proceeding.
- Preserve existing working code and avoid unnecessary rewrites.
- Keep the application portable and suitable for future integration into an existing enterprise AI assistant.

## 2. Project Vision

ProjectPulse is a project-aware and role-aware intelligence assistant.

It helps employees understand project processes, access relevant knowledge, monitor sprint progress, evaluate data exchange permissions, and accelerate onboarding and knowledge transfer.

The intended future experience is a command such as `/pulse_project_1`, which selects a project and loads its authorised context.

ProjectPulse is intended to become a modular skill integrated into an existing enterprise AI assistant, not a competing standalone chatbot.

## 3. Core Capabilities

Implement these four capabilities:

### A. Project Lifecycle, SOP & RACI Navigator
- Answer questions about project lifecycle and SDLC.
- Explain roles and responsibilities using RACI.
- Provide environment access and escalation guidance.
- Retrieve relevant project documentation.
- Cite the source documents used in answers.

### B. Export Control & Data Exchange Gatekeeper
- Evaluate Data_Tier, Source_Region and Target_Region.
- Use explicit rules stored in project manifests.
- Return ALLOWED, APPROVAL_REQUIRED or BLOCKED.
- Explain the decision and cite the applicable policy.
- Identify anonymisation requirements and approvers.
- Make the compliance decision deterministically before generating explanatory text.
- Never allow an LLM to override a deterministic compliance decision.

### C. Azure DevOps Sprint Pulse
- Display sprint work items, owners, states and story points.
- Identify blockers and dependencies.
- Group information by role and assignee.
- Support mock data by default.
- Keep optional live Azure DevOps integration separate from the core application.

### D. Pre-KT & Handover Accelerator
- Process synthetic Teams KT transcripts.
- Generate architecture walkthroughs.
- Extract pipeline gotchas and operational guidance.
- Generate Day-1 onboarding checklists.
- Include a three-question readiness quiz.
- Simulate a tech-lead knowledge-gap ping.
- Store approved responses in the synthetic knowledge base.

## 4. Technology Stack

Use:
- Python 3.10+ (the stdlib core parses as 3.10, but the 3.10 runtime is untested. The Streamlit 1.68 UI needs 3.11 or later; the tested environment is 3.12.3.)
- Streamlit for the user interface.
- Modular Python services under `src/`.
- JSON files for the initial synthetic knowledge base.
- Optional LLM integrations through configurable providers.
- Deterministic offline fallbacks for all core capabilities.

The MVP must work without an API key or internet connection.

## 5. Architecture Principles

Keep the application modular:

- UI layer: Streamlit components and chat experience.
- Service layer: project selection, retrieval, compliance, sprint analysis and handover.
- Data layer: synthetic JSON knowledge base.
- Integration layer: optional Azure DevOps and future enterprise connectors.

Do not put business logic directly inside Streamlit UI code.

Keep business logic reusable so it can later be exposed as a `/pulse` skill.

## 6. Synthetic Data and Security

Use fictional data exclusively.

Never use real Rolls-Royce employee information, internal documents, recordings, credentials, or confidential project information.

Clearly label all demo content as synthetic.

Use stable IDs to connect projects, employees, work items, policies, SOPs and transcripts.

Implement access filtering in the backend, not merely by changing the wording of responses.

The role switcher is a simulated demo feature, not real Entra ID authentication.

## 7. Demo Project

Use this fictional project:

**Project Phoenix — Customer Churn Analytics**

Sprint: 14

Synthetic team:
- Priya Nair — Data Engineer.
- Rahul Sharma — Data Scientist.
- Vikram Menon — Tech Lead.
- Ananya Rao — Compliance Officer.
- Karthik S. — New Data Engineer and demo user.

Synthetic work items:
- #4012 — Priya Nair — In Progress.
- #4015 — Priya Nair — Blocked, awaiting compliance sign-off for EU PII tokenisation.
- #4018 — Rahul Sharma — Blocked by #4015.
- #4021 — Rahul Sharma — Done.

Synthetic governance:
- Vikram Menon: production deployment approvals, 24-hour SLA, SOP-REL-04.
- Ananya Rao: cross-border EU PII approvals, 48-hour SLA, POL-EXP-09.

These are fictional demo policies, not actual corporate policies or legal guidance.

Additional fictional projects: Project Atlas (Supply Chain Forecasting, `/pulse_project_2`) and Project Orion (Field Service Portal, `/pulse_project_3`).

The synthetic data is authored in `scripts/synthetic_content/` and generated into `data/` by `scripts/build_synthetic_data.py`. Validate it with `scripts/validate_data.py`. Never edit generated JSON by hand.

## 8. Supported Demo Roles

Support these simulated roles:
1. Data Engineer
2. Data Scientist
3. Full Stack Developer
4. UI/UX Developer
5. Project Architect
6. Delivery Lead
7. Product Owner
8. People Manager
9. Factory Lead
10. Tech Lead
11. Compliance Officer

Demonstrate role-aware responses and least-privilege access.

Tech Lead and Project Architect are separate roles with different responsibilities:
- Tech Lead (Vikram Menon on Phoenix): production deployment approvals and technical knowledge validation, including approving KB updates.
- Compliance Officer (Ananya Rao on Phoenix): cross-border data exchange approvals.
- Project Architect: architecture-focused; no deployment or KB approval rights.

Default demo persona: Karthik S., Data Engineer, Project Phoenix.

### 8.1 Access-control rules (approved)

The permission matrix lives in `data/global/permission_matrix.json`, and `docs/mvp_spec.md` §9 shows it as a table. It must follow these rules:

- **Deny by default, project-scoped.** A grant applies only where the persona holds an explicit membership on the project, with a role that project provisions. Role membership alone never grants access to every project.
- **Explicit resource/action permissions:** `read_full`, `read_summary`, `read_own`, `read_direct_reports`, `read_aggregate`, `execute_check`, `request_approval`, `approve`, `submit_knowledge_gap`, `approve_kb_update` (plus `take_quiz`). Avoid ambiguous "full access" levels.
- **Reading is not access.** Reading an environment-access SOP does not grant environment access.
- **Checking is not approving.** Running an export check never grants or records transfer approval.
- **Summary access uses pre-sanitised content only:** separately authorised Summary records or allow-listed structured fields. Never retrieve restricted raw documents and ask an LLM to summarise them for an unauthorised user.
- **Factory Lead:** cross-project aggregate summaries only, and only for projects they are explicitly authorised on. Never documents, transcripts, individual quiz results or detailed work items.
- **People Manager:** direct-report onboarding progress, readiness results, approved knowledge-gap summaries and team-level blockers. No restricted technical documents or compliance policy detail.
- **Product Owner:** may run export checks and read authorised policy summaries; may not approve transfers.
- **Quiz results:** individual results go to the employee and their authorised People Manager only. Technical and delivery leads see aggregates.
- **Approved provisioning gaps:** Atlas has no Full Stack or UI/UX roles; Orion has no Data Engineer or Data Scientist roles.
- **Compliance Officer:** pre-sanitised summaries of compliance-relevant KT transcripts only (`handover.transcripts.compliance`), not every transcript.
- **Project Architect:** aggregate readiness and knowledge-gap statistics only; may submit knowledge gaps.
- **Approval requests:** export (DE, DS, DL, TL) and deployment (DE, DS, FSD, DL). Requesting never implies approving; actions never follow from reads.
- The matrix is **v1.0 APPROVED** (sign-off recorded in `docs/mvp_spec.md` §9.6). Change it only in `scripts/synthetic_content/global_data.py`, then regenerate.
- The UI must never import the unfiltered data layer (`projectpulse.data`). All UI-facing retrieval goes through the authorised service layer: `PulseSkill.handle(request, context)` (`src/projectpulse/skill.py`), usually via `PulseSession`.
- Identity comes only from the selected persona ID and the trusted fixtures. Never accept role or project claims from user text or request fields.
- **Export decisions (Phase 3):** `services/compliance.py` is an exact lookup of one project rule and fails closed (unknown, invalid or misconfigured → BLOCKED). Never derive a status from retrieval, similarity or a provider. The provider only explains; the headline, status, controls and actions come from the backend.
- **Approval workflow:** check, request, approve/reject and transfer stay separate. State changes only through explicit methods (`submit_export_approval`, `decide_export_approval`); chat text never mutates state. Only the designated approver may decide. Records live in git-ignored `data/runtime/` (`PULSE_RUNTIME_DIR` overrides; tests must use a temp dir). Nothing is ever transferred or notified. The JSON store is for a single local process only, not a production multi-worker deployment.
- **Retrieval (Phase 4):** modes `bm25` (guaranteed baseline), `semantic` and `hybrid` (default; RRF over BM25 + semantic). Every strategy ranks only the per-request authorised corpus (`RetrievalService.search`). Responses must report the mode actually used, and fall back to BM25 with a reason. Never claim semantic retrieval ran when it did not.
- **Embedding model:** local ONNX all-MiniLM-L6-v2 via `requirements-semantic.txt` (onnxruntime + tokenizers; no torch, no CUDA). It is downloaded only by `scripts/download_embedding_model.py`, never at start-up or during retrieval. `models/` is git-ignored. Queries and documents never go to an external embedding service. The embedding cache is in-memory, keyed by hash, and never persisted. No FAISS, ChromaDB, LangChain, LlamaIndex or vector database without explicit approval.
- **The test suite is pinned to BM25** (`tests/conftest.py` sets `PULSE_RETRIEVAL_MODE=bm25`); use a fake encoder for unit tests. Real-model tests live in `tests/test_semantic_model.py` and skip when the model is absent.
- **Retrieval never touches export decisions.** `services/compliance.py` has no dependency on retrieval, ranking or embeddings.
- **Navigator (`services/navigator.py`):** RACI letters, approvers and SLAs come only from structured records (RACI activities, manifest governance). Similarity may pick an activity or document, but never an assignment. Ambiguous activities ask for clarification. Unsupported questions return INSUFFICIENT_EVIDENCE. A named document ID the caller cannot see gets the same answer as a non-existent one. Reading a procedure is not permission, and ProjectPulse never deploys or requests access. Linked records (traversal) are re-authorised, project-scoped, bounded to 3 hops and cycle-safe.
- **Evidence gate (Phase 5, `core/evidence.py`):** one sufficiency rule for the general path, the Navigator and placeholders: exact ID, ≥ 50 % topic-term coverage, or cosine ≥ 0.45 only when a semantic mode ran. Otherwise abstain (NO_EVIDENCE / INSUFFICIENT_EVIDENCE). RRF scores are rank fusion, not calibrated confidence: never threshold them. Never add benchmark-tuned synonyms. Keep `eval/retrieval_questions.json` unchanged, and never tune on `eval/heldout_questions.json`.
  - **Rule v2 (the approved default since Phase 9, a conservative MVP decision; `PULSE_EVIDENCE_RULE=v1` restores v1; its trade-offs are in `docs/mvp_spec.md` §19.4):**
    - Same thresholds, but topic terms are weighted by smoothed IDF over the caller's **authorised** corpus.
    - A hit answers on: an exact ID; weighted lexical support ≥ 0.5 with domain relevance ≥ 0.5; or cosine ≥ 0.45 corroborated by lexical support ≥ 0.25 on an in-domain question.
    - Similarity alone is RELATED (`semantic_related`), never an answer.
    - Verdicts: ANSWERS, RELATED_INSUFFICIENT, NO_EVIDENCE, AMBIGUOUS, OUT_OF_DOMAIN.
    - `SEMANTIC_BASES` (similarity-led) are a POSSIBLE_GAP in gap detection and are never sent to an LLM.
    - v2 may only remove or downgrade evidence. Never tune it on `eval/phase8_heldout_questions.json`, and never change expected answers.
- **Embedding cache:** project-namespaced (`CachedEncoder.scoped`), queries never cached, in-memory only. Warm-up (`prepare_retrieval`) embeds only the caller's authorised corpus; never warm up on unrestricted data. Use `cache if cache is not None` (an empty cache is falsy).
- **Sprint Pulse (Phase 5):** the adapter `integrations/ado` (`ADOClient` protocol; `MockADOClient` default via `PULSE_ADO_MODE=mock`; `live` fails closed and is not implemented) is backend-only and never imported by the UI. Never present mock data as live. Never hardcode a PAT. Sprint Pulse is read-only: no conversational request mutates work items, and a simulated export approval never unblocks a work item.
- **Sprint metrics** (`services/sprint_analytics.py`) are pure and deterministic: no LLM, retrieval or similarity. Item % and point % are distinct. Child estimates under an in-sprint parent are excluded (no double counting). Missing estimates are not zero. No velocity, burndown, forecasts or trends. "Current" sprint comes from the source, never the highest number. A missing sprint is never substituted.
- **Sprint views** follow the approved matrix exactly. Items and dependency nodes are re-authorised through `AccessControlService.resource_view`. Aggregates never contain IDs, titles, names or reasons, and groups with fewer than 2 people are merged. Hidden dependencies appear only as counts. Dependencies and approval links come only from structured fields (`blocked_by`, governance references), never similarity. Ownership is not blame, and SLAs are targets, not guarantees. Risk indicators are documented rules (OBSERVED_FACT or HEURISTIC_WARNING), never probabilities or predictions.
- **Matrix v1.1 (Phase 6, approved amendment, `docs/mvp_spec.md` §9.7):** adds the narrow action `update_own_onboarding_progress` (UO) on `onboarding.progress`. Only the employee may update their own checklist items, through an explicit, typed, `confirm=True` action. The service validates identity, membership and item ownership. The People Manager has `read_direct_reports` and views only. No role writes another person's progress, and UO is never implied by `read_own`.
- **Record-level visibility:** `AccessMeta.allowed_role_ids` can only **narrow** a matrix grant (`AccessControlService.record_access`), never widen it. Runtime KB entries get it from `data/overlay.derive_visibility`. That starts from the roles with `read_full` on `kb.entries`, then intersects them with the `read_full` readers of every content source: the `related_ids`, plus the record IDs named in the text. RiskIssue records are context-only. The classification is the highest among the sources. A broken or cross-project reference gives no readers. Publishing never widens visibility: for example, KB-PHX-014 is readable by DE, PA and TL only. A sanitised version for wider audiences must be a separate, separately reviewed record.
- **Knowledge loop (`services/knowledge_gaps.py`, `services/knowledge_base.py`):**
  - Submit, expert response, review and publish are separate explicit actions. Chat never mutates state.
  - The states are SUBMITTED → AWAITING_EXPERT → RESPONSE_RECEIVED → PENDING_REVIEW → APPROVED or REJECTED.
  - Expert responses come from a synthetic fixture only; there is no free text and no Teams.
  - Pending content is never in the corpus.
  - Approval requires the TL `approve_kb_update` permission, the content hash, and `confirmed_role_ids` ⊆ the derived readers. It is blocked for self-approval by the requester and for duplicates.
  - Vikram Menon may both respond and approve. This is a **simulated MVP exception** (`MVP_EXCEPTION_SINGLE_APPROVER`), recorded separately as `expert_id` and `approver_id`. Production needs independent review. Never grant other roles approval rights to demonstrate it.
  - The overlay loads only APPROVED rows and re-validates them on every load: schema, project, duplicate, ACL, related records, visibility (`VISIBILITY_WIDENED`), classification (`CLASSIFICATION_LOWERED`), provenance, approver and forbidden content. Publishing refreshes retrieval.
- **Gap detection:** a question is a gap only when the authorised corpus does not answer it **lexically**. The categories are KNOWLEDGE_GAP, POSSIBLE_GAP (semantic-only support is related material, not an answer), ANSWERED, AMBIGUOUS, OFF_TOPIC, NOT_PERMITTED, ALREADY_REQUESTED and RETRIEVAL_UNAVAILABLE. Deferred or unresolved KT segments and RiskIssue records never count as answers. Routing uses only structured records: the RACI Accountable of the matched activity, then the project's KB approver. Never tune the shared evidence gate to make the demo pass.
- **Quiz privacy:** quizzes are generated from structured records (governance, RACI), and answers are never sent before submission. Individual results go only to the employee and their People Manager. TL, DL and PA see aggregates (groups with fewer than 2 people are merged). A quiz is a readiness self-check, not a performance assessment.
- **Runtime stores** (git-ignored, under `PULSE_RUNTIME_DIR` or `data/runtime/`, single process): `knowledge_entries.json`, `knowledge_gap_requests.json`, `onboarding_progress.json` and `quiz_attempts.json`. Tests use temp directories.
- **Phase 6 modules:** `services/handover.py` (14-section package, role learning paths), `services/kt_analysis.py`, `services/onboarding.py`, `services/readiness.py`, `services/knowledge_gaps.py`, `services/knowledge_base.py`, `data/overlay.py` and `handover_facade.py` (a `PulseSkill` mixin of typed actions).
- **Phase 7 UI (`app.py`, `ui/`; design in `docs/ui_design_spec.md`):**
  - Presentation only. It never imports `projectpulse.data`, never decides or filters, and talks to the backend only through `PulseSession`.
  - Each conversation owns one `PulseSession` (`ui/conversations.ConversationStore`). History, search and favourites cover only the current persona and active project, and other personas' chats are never listed, searched or opened. A thread never mixes projects: switching project in a non-empty chat, by the profile menu or a typed or helper project command, opens a new one.
  - The helper menu lists only `PulseSkill.command_catalogue(context)`: read-only, records no turn, and returns the same membership- and role-filtered data as `/pulse`. Never add aliases or fake host commands.
  - Retry re-sends question text only; forms and actions are never replayed. One-shot forms (quiz, export request, knowledge gap) are not offered again once their action succeeded (`Conversation.submitted_forms`); the backend's duplicate checks stay authoritative.
  - Streamlit is pinned to the tested version (1.68.0 on Python ≥ 3.11) in `requirements.txt`; re-verify the scoped CSS before changing it.
  - Show only working controls. Approve and reject need `can_decide`/`can_review`, and releasing an expert response needs the per-request `can_respond` hint; the backend still enforces all three.
  - Sources open through `open_citation` (re-authorised).
  - `st.html` receives only the static `css()` and `header_html()`. User text is Markdown-escaped (`md_escape`). Never use `unsafe_allow_html`.
  - No uploaders, feedback, download or export controls.
  - CSS targets only `data-testid` attributes and `st-key-*` classes. Never set a font on `*`: it breaks the icon font.
  - Keep the `ex-N` example order (`ui/commands.EXAMPLES`) stable.
- **Phase 8 optional grounded LLM wording (`llm/`; spec in `docs/mvp_spec.md` §18):**
  - Offline is the default. Gemini, OpenAI and Azure OpenAI are opt-in through `PULSE_LLM_*` variables.
  - The LLM is never an authority: status, `data`, citations, decisions and actions are built first and never read back.
  - `GroundedSynthesizer` always computes the offline text first, then validates the provider's output (`llm/validation.py`) and falls back to offline on any failure. There is no cross-provider fallback.
  - The prompt is assembled only from the post-authorisation `RenderPayload` (`llm/context.py`), with untrusted text passed as quoted JSON data. It never contains repository data, fixtures, pending responses, runtime stores, other chats or credentials.
  - Abstentions, placeholders and similarity-led evidence are never sent to a provider.
  - `PulseResponse.generation` reports OFFLINE, LLM_GROUNDED or OFFLINE_FALLBACK with a safe reason. Keep it out of `data`.
  - `llm/transport.py` is the **only** module in `src/` that may import a network library (architecture guard), and adapters receive it as an injected transport.
  - Tests use fake transports only. A live provider test needs explicit user approval and the user's own credentials in their environment. Never ask for credentials in chat, and never print or commit keys or real endpoints.
  - No SDKs, PyTorch, Ollama or local generative models without approval.
- **Phase 8 live ADO (`integrations/ado/live.py`):**
  - Read-only REST 7.1 behind `ADOClient`; mock stays the default.
  - Requests: the current iteration via `teamsettings/iterations?$timeframe=current`; WIQL on the explicit iteration path (never `@CurrentIteration`) for User Story, Task and Bug; hydration in batches of at most 200 with `$expand=relations` and `errorPolicy=Omit`, plus an in-memory field allow-list.
  - The organisation, PAT (Work Items (Read) only), project map and identity map come from validated environment variables. No URL comes from chat.
  - Cross-project links are dropped, unmapped users are unassigned, and unknown states are UNKNOWN.
  - Members come from ProjectPulse memberships.
  - Failures raise `ADOUnavailable` and are reported as `ADO_UNAVAILABLE`. Never substitute mock data and never mix live with synthetic data: the mock-only blocker projection is suppressed in live mode.
  - `data_source` carries `mode`, `label` and `retrieved_at`.
  - A service PAT is not delegated authorisation. Live use needs an authorised sandbox and explicit approval, and tests use mocked HTTP only.
- **Phase 9 release rules (v1.0.0-mvp; `docs/phase9_plan.md`, `docs/mvp_spec.md` §19):**
  - **Approved defaults** (`config.APPROVED_DEFAULTS`): evidence rule v2, hybrid retrieval with BM25 fallback, offline generation, mock ADO, simulated persona and synthetic data. `config.effective_configuration()` and `scripts/preflight.py` report them and never contain secrets or endpoints.
  - **Deliberate enablement.** A cloud LLM requires `PULSE_LLM_ENABLED=true` explicitly, plus a provider, model and key. The default is false, and a key alone never causes a call. Live ADO also requires `PULSE_ADO_SANDBOX_CONFIRMATION=synthetic-or-non-sensitive-sandbox`; otherwise it is `SANDBOX_NOT_CONFIRMED` with no requests and no mock substitution. Never weaken either check.
  - **Generated text** must contain no links, images, URLs, `data:` or `mailto:` URIs, or bare domains (`VALIDATION_LINK`). The UI applies `md_safe()` to every backend message as a second guard.
  - **No external requests from the UI.** `page_icon` is a local file (never a `:material/` icon), and `.streamlit/config.toml` keeps `server.address = "localhost"`. Do not document `--server.address 0.0.0.0` for the demo. Verify with `scripts/check_streamlit_offline.py`.
  - **Similarity-led evidence** (all bases in `SEMANTIC_BASES`) is worded "Related authorised sources … check whether they answer your question" and is not LLM-eligible.
  - **`scripts/reset_demo.py`** changes nothing without `--confirm reset-synthetic-demo`. It touches only the five known synthetic runtime stores and archives them by default. Never run it automatically, and never extend it to source data. The app must be restarted after a reset.
  - **`scripts/verify_phase9.py`** is the authority for the demo prompts in `docs/demo_script.md`. If behaviour changes, update the script and the document together, and never invent expected responses.
  - **Test baseline:** 1356 passed with the model; 1349 passed and 7 skipped without it.

## 9. Commands and Project Selection

Support:
- `/pulse`
- `/pulse_project_1`
- `/pulse_project_2`
- `/pulse_project_3`

Provide a clear command-discovery experience in the UI.

Project selection must load the correct project context and permissions.

## 10. Azure DevOps Integration

Mock mode must be the default.

If live integration is implemented, use configurable environment variables and never hardcode a PAT.

Follow Azure DevOps REST API 7.1:
1. Retrieve the current iteration using the team iterations endpoint.
2. Use the returned iteration path in WIQL rather than relying on `@CurrentIteration`.
3. Query User Story, Task and Bug work items.
4. Hydrate IDs with the work-item API, using batches of no more than 200 IDs.
5. Use a PAT with Work Items (Read) scope and HTTP Basic authentication.

Do not make the application dependent on live Azure DevOps access.

Phase 8 implements this as the read-only `LiveADOClient` (see §8.1). It has been verified only against mocked HTTP.

## 11. User Interface

Build a clean, desktop-first enterprise chat interface.

Include:
- Left sidebar with conversation history, search and favourites.
- Main conversation area.
- Bottom message composer.
- Project selection and active-project indicator.
- Simulated role switcher.
- `/pulse` command discovery.
- Structured status cards and citations.

Use original neutral enterprise branding. Do not copy Rolls-Royce or AiRR Assist logos or claim that the prototype is officially integrated.

The Phase 7 layout is a familiar corporate-assistant shell: a blue header, a light-grey sidebar, a white workspace, a bottom composer with a two-column `/pulse` helper menu, and a compact footer. It reproduces a layout pattern only. The wordmark ("ProjectPulse Assist"), glyph and copy are original. The design reference, tokens, limitations and backend mapping are in `docs/ui_design_spec.md`, and screenshots are in `docs/ui_screenshots/`.

## 12. Development Workflow

Before making changes:
- Inspect the existing repository.
- Read README.md and this file.
- Check the current branch and working-tree status.
- Explain the proposed changes.

Work incrementally:
- Implement one phase at a time.
- Do not overwrite existing files without inspecting them.
- Run tests after each meaningful change.
- Explain which commands need to be run and where.
- Keep dependencies minimal.

Do not begin implementation until the user approves the architecture and initial plan.

## 13. Documentation

Maintain:
- README.md — setup, execution and project overview.
- docs/mvp_spec.md — functionality and architecture.
- docs/handoff.md — current status, completed work, next tasks, issues and verification results.

Keep documentation updated as implementation progresses.

## 14. Mandatory Quality Requirements

The finished MVP must:
- Run offline without an LLM API key.
- Support all four core capabilities.
- Use synthetic, interconnected data.
- Enforce backend role-based access.
- Isolate project contexts.
- Provide traceable citations.
- Make deterministic compliance decisions.
- Support the handover quiz and knowledge update.
- Keep optional integrations configurable.
- Be portable through GitHub.

At the end of each development session, update docs/handoff.md with completed work, current status, next steps and unresolved issues.