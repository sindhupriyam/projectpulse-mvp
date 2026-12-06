# ProjectPulse: MVP Specification

| | |
|---|---|
| Version | 0.8 (Phase 7) |
| Status | Architecture approved. **Permission matrix v1.0 signed off and enforced.** Phase 2 core implemented. Phase 3 Export Control & Data Exchange Gatekeeper implemented and approved. Phase 4 Navigator and local semantic/hybrid retrieval implemented and approved (§13–§14). Phase 5 Azure DevOps Sprint Pulse over a mock ADO adapter implemented and approved (§15). **Phase 6: Pre-KT & Handover Accelerator and the human-in-the-loop knowledge loop implemented** (§16), with permission matrix **v1.1** (§9.7) and the domain-coverage evidence condition (§13.9). |
| Data | Synthetic and fictional only. Policies are fictional demo policies, not real corporate policy or legal guidance. |

---

## 1. Purpose

ProjectPulse is a project-aware, role-aware intelligence skill. It helps employees understand project processes, find relevant knowledge, monitor sprint progress, evaluate data-exchange permissions, and speed up onboarding and knowledge transfer.

It is built as a **skill for an existing enterprise AI assistant**. The Streamlit app is a demo host. The reusable product is the `projectpulse` Python package and its skill facade.

## 2. Non-negotiable requirements

1. Runs offline with no LLM API key.
2. All four capabilities are supported.
3. Synthetic, interconnected data with stable IDs.
4. RBAC is enforced in the backend, before retrieval. Deny by default, project-scoped.
5. Project contexts are isolated.
6. Every answer has traceable citations.
7. Compliance decisions are deterministic and never overridden by an LLM.
8. The handover quiz and approved knowledge updates work.
9. Integrations are optional and configurable (mock ADO by default, no hardcoded secrets).
10. The app can be cloned from GitHub and run elsewhere.

## 3. Architecture

```
┌─────────────────────────────────────────────────────────────┐
│ UI layer (Streamlit): app.py + ui/ (Phase 7)                │
│  sidebar: history/search/favourites, project + role switch  │
│  chat, composer, /pulse discovery, status cards, citations  │
└──────────────────────────┬──────────────────────────────────┘
                           │ PulseSession (one per browser session)
┌──────────────────────────▼──────────────────────────────────┐
│ Skill facade: PulseSkill.handle(PulseRequest, RequestContext)│
│  → PulseResponse(status, intent, message, data, citations…) │
│  This is the future enterprise /pulse integration surface.  │
└──────────────────────────┬──────────────────────────────────┘
┌──────────────────────────▼──────────────────────────────────┐
│ Core (Phase 2, pure Python, no Streamlit, no network)       │
│  core/commands · identity · access_control · retrieval      │
│       intent · aggregates · session · contracts · text      │
│  services/: compliance ✅ · export_params ✅ · approvals ✅    │
│             navigator · sprint · handover (Phases 4–6)      │
│  llm/: TextProvider protocol; OfflineTemplateProvider       │
└──────────────────────────┬──────────────────────────────────┘
┌──────────────────────────▼──────────────────────────────────┐
│ Data layer (Phase 1, INTERNAL, UNFILTERED)                  │
│  models.py · data/schema · loader · validation · repository │
│  over data/global, data/projects/<slug>, data/fixtures      │
├─────────────────────────────────────────────────────────────┤
│ Integration layer: integrations/ado/          (Phase 8)     │
│  MockAdoClient (default) · LiveAdoClient (optional)         │
└─────────────────────────────────────────────────────────────┘
```

### 3.1 Request flow (implemented in Phase 2, `src/projectpulse/skill.py`)

Every step fails closed. Steps 1–7 run before any content is touched.

1. **Validate the context.** Session ID and request ID must be present and well formed (`INVALID_REQUEST`).
2. **Resolve the simulated identity** from the persona ID only, using trusted fixtures: persona → employee → role → memberships. Role claims in the text or the context are never consulted (`ACCESS_DENIED / IDENTITY_UNRESOLVED`).
3. **Bound the untrusted text** (≤ 1,000 characters).
4. **Commands.** `/pulse` lists only projects where the persona holds a provisioned membership. `/pulse_project_N` checks membership **before** the project becomes active. On denial the response is generic and the active project is unchanged. Text after a command is processed as a question in the newly selected project.
5. **Require and re-validate the active project** on every request. A forged, stale or unknown project ID is rejected (`PROJECT_NOT_AUTHORISED`). A project is never inferred from a question.
6. **Classify the intent** (deterministic rules; classification grants nothing).
7. **Permission check.** Explicit action requests (approve, request approval, take quiz, submit knowledge gap, approve KB update) are checked against their action resource first, independently of any read. Export checks require `export.check:execute_check`. Portfolio views require `portfolio.aggregate:read_aggregate`.
8. **Authorised retrieval** from the authorised corpus only (§11.3), or a dedicated aggregate projection (§11.4).
9. **Build the response in the backend:** status, data, citations and error code.
10. **Rendering.** The provider receives only authorised snippets and the already-decided outcome, and returns prose only. It cannot change step 9.

Phases 3–6 replace the capability placeholders at step 8. The compliance `Decision` will be computed from `export_rules` and frozen before step 10.

### 3.2 Key design rules

- **Fail closed.** An unknown role, project, resource, region pair or data tier is denied or `BLOCKED`.
- **Compliance is computed, then explained.** The `ExportDecision` enum has no "APPROVED" value. A rule can only say approval is *required*.
- **Provider-neutral LLM.** `PULSE_LLM_PROVIDER` defaults to `offline`.
- **Live ADO is optional** (Phase 8, REST API 7.1: team iterations → WIQL on the returned iteration path → User Story/Task/Bug → batches of 200 or fewer → PAT over HTTP Basic, from environment variables only).
- **Minimal dependencies.** Runtime: `streamlit`. Dev: `pytest`. The data layer uses only the standard library.

### 3.3 Data-access boundary

`projectpulse.data.KnowledgeRepository` is **internal and unfiltered**. It loads and validates everything and refuses to load an invalid dataset. Only the Phase 2 service layer may use it. `tests/test_architecture_guard.py` fails if `app.py` or `ui/` imports `projectpulse.data`. All UI-facing retrieval goes through the authorised service layer.

## 4. Directory structure (current)

```
projectpulse-mvp/
├── app.py                         ProjectPulse Assist: Streamlit enterprise chat UI (Phase 7)
├── pyproject.toml  requirements.txt  requirements-dev.txt  requirements-semantic.txt (optional)  .env.example  .gitignore
├── .streamlit/config.toml         telemetry off; theme tokens (Phase 7)
├── README.md  CLAUDE.md
├── docs/  mvp_spec.md  handoff.md  ui_design_spec.md  ui_screenshots/ (1280 and 1440 px)
├── src/projectpulse/
│   ├── models.py                  typed domain models (frozen dataclasses)
│   ├── skill.py                   PulseSkill facade (Phase 2)
│   ├── config.py                  provider selection from env (offline only)
│   ├── core/                      Phase 2 core services
│   │   ├── contracts.py           PulseRequest, RequestContext, PulseResponse, Intent, ResponseStatus
│   │   ├── identity.py            simulated identity resolution (NOT authentication)
│   │   ├── access_control.py      resource/action RBAC + record-level rules
│   │   ├── retrieval.py           authorised corpus, section-aware chunks, modes, traversal, citation re-open
│   │   ├── ranking.py             BM25Ranker, SemanticRetriever, HybridRetriever (RRF)
│   │   ├── embeddings.py          optional local ONNX MiniLM encoder + in-memory cache (never downloads)
│   │   ├── aggregates.py          aggregate-only and team-level projections, FL portfolio
│   │   ├── commands.py            /pulse command parsing
│   │   ├── intent.py              deterministic intent router
│   │   ├── session.py             framework-independent session context
│   │   └── text.py                normalisation, stemming, synonyms, identifiers
│   ├── llm/  base.py  offline.py  provider protocol + OfflineTemplateProvider
│   ├── data/  schema.py  loader.py  validation.py  repository.py  paths.py   (internal, unfiltered)
│   ├── services/  compliance · export_params · approvals (Phase 3) · navigator (Phase 4)
│   ├── integrations/ado/                           (later phases)
├── ui/                            Phase 7 presentation only (never imports projectpulse.data)
│   ├── theme.py                   tokens, scoped CSS, static header
│   ├── conversations.py           ConversationStore: one PulseSession per chat, persona/project scoped
│   ├── commands.py                helper-menu model from PulseSkill.command_catalogue; EXAMPLES (stable order)
│   ├── components.py              capability renderers (decision, navigator, sprint, handover); md_escape
│   ├── workflows.py               typed, confirmed actions: approvals, checklist, quiz, knowledge gaps
│   ├── shell.py                   header, profile, sidebar, workspace, composer, helper menu, footer
│   └── assets/sparkle.svg
├── data/                          GENERATED, do not edit by hand
│   ├── global/    roles · employees · personas · permission_matrix
│   ├── projects/  phoenix/ · atlas/ · orion/   (manifest + 18 collections each)
│   ├── fixtures/  knowledge_gaps.json   (NOT searchable)
│   └── runtime/   (git-ignored)
├── models/                        optional local embedding model (git-ignored)
├── eval/retrieval_questions.json  55 labelled retrieval questions
├── scripts/
│   ├── synthetic_content/  common · global_data · phoenix · atlas · orion · gaps · build
│   ├── build_synthetic_data.py    regenerate data/ (or --check)
│   ├── validate_data.py           validate data/
│   ├── render_rbac_matrix.py      print §9.4 table from the matrix
│   ├── pulse_demo.py              offline demo (15 scenarios)
│   ├── evaluate_retrieval.py      BM25 / semantic / hybrid evaluation
│   └── download_embedding_model.py  explicit model download + offline --verify
└── tests/
```

## 5. Commands

| Command | Behaviour |
|---|---|
| `/pulse` | Command discovery: lists only projects the persona is a member of, with capability descriptions filtered by the persona's grants on each project |
| `/pulse_project_1` | Project Phoenix: Customer Churn Analytics |
| `/pulse_project_2` | Project Atlas: Supply Chain Forecasting |
| `/pulse_project_3` | Project Orion: Field Service Portal |

Matching ignores case and surrounding whitespace and treats `-` as `_` (`/PULSE-PROJECT-1` works). `/pulse_project_1 <question>` selects the project and then answers the question in it. Unknown commands return `INVALID_REQUEST / UNKNOWN_COMMAND`. Selecting a project the persona is not a member of returns a generic `ACCESS_DENIED` that does not reveal whether the project exists or anything about it. A command mentioned mid-sentence is not executed.

## 6. Demo projects (fictional)

### 6.1 Project Phoenix: Customer Churn Analytics (`PRJ-PHX`, `/pulse_project_1`)

Primary demo. EU lakehouse ingestion (CRM events, billing, usage) → bronze/silver/gold → YAML data-quality rules → **EU-side deterministic tokenisation** → IN feature workspace → model training and registry → batch scoring, churn API and dashboard → PSI drift monitoring. Regions EU/UK/IN/US; tiers T0 Public, T1 Internal, T2 Confidential, T3 Restricted-PII. All 11 roles are provisioned; 18 members.

| Person | Role | | Work item | Owner | State (Sprint 14) |
|---|---|---|---|---|---|
| Priya Nair | Data Engineer | | #4012 | Priya Nair | In Progress |
| Rahul Sharma | Data Scientist | | #4015 | Priya Nair | Blocked: awaiting compliance sign-off for EU PII tokenisation |
| Vikram Menon | Tech Lead | | #4018 | Rahul Sharma | Blocked by #4015 |
| Ananya Rao | Compliance Officer | | #4021 | Rahul Sharma | Done |
| Karthik S. | Data Engineer (new joiner, default persona) | | | | |

Governance authorities: `AUTH-PHX-PROD-DEPLOY` (Vikram Menon, 24h, SOP-REL-04), `AUTH-PHX-EU-PII` (Ananya Rao, 48h, POL-EXP-09), `AUTH-PHX-UK-PII` (Ananya, 48h, POL-EXP-05), `AUTH-PHX-CONF` (Ananya, 24h, POL-EXP-03), `AUTH-PHX-MODEL` (Vikram, 24h, POL-ML-04).

### 6.2 Project Atlas: Supply Chain Forecasting (`PRJ-ATL`, `/pulse_project_2`)

Supplier ASN and ERP inventory ingestion, a weekly supplier data-quality scorecard, and weekly hierarchical SKU-by-location forecasts. Regions UK/EU/APAC; tiers T0–T2 (T2 = Supplier-Commercial). Tech Lead Kenji Watanabe (12h release SLA), Compliance Officer Clara Dubois (72h supplier-data SLA). **Full Stack and UI/UX roles are not provisioned.** Scenario: #7107 is blocked on POL-ATL-EXP-02, and #7108 is blocked by #7107.

### 6.3 Project Orion: Field Service Portal (`PRJ-ORN`, `/pulse_project_3`)

Dispatcher and technician web portal, job-workflow state machine API, OIDC against a simulated identity provider, end-to-end tests, and blue/green releases. Regions UK/NA; tiers T0–T2 (T2 = Customer-Contact). Tech Lead Liam O'Connor, Compliance Officer Zara Ahmed. **Data Engineer and Data Scientist roles are not provisioned.** Scenario: #8206 is blocked on POL-ORN-DATA-02, and #8207 is blocked by #8206. NA customer data must stay in NA (BLOCKED).

Helen Brooks (Factory Lead) is a member of Phoenix and Atlas, **not** Orion. Orion has its own Factory Lead, Marcus Lindqvist.

## 7. Synthetic data

### 7.1 Simulated source systems

| Source (simulated) | Holds | Locator form |
|---|---|---|
| SharePoint | SOPs, policies, onboarding checklists and progress, risk register, glossary, incident reviews | `sim://sharepoint/<project>/<collection>/<id>` |
| Azure DevOps | Sprints, work items, wiki (architecture, ADRs, data contracts), releases | `sim://ado/...` |
| Microsoft Teams | KT transcripts (and, from Phase 6, knowledge-gap replies) | `sim://teams/...` |
| Project Manifest | Membership, governance authorities, RACI, export rules | `sim://manifest/...` |
| Project KB | Approved knowledge entries | `sim://kb/...` |

There are no live integrations. Locators are `sim://` references only; the validator rejects URLs, corporate domains, emails, secret-like strings and real organisation names anywhere in `data/`.

### 7.2 Authoring and generation

- The content is **hand-written** in `scripts/synthetic_content/*.py`. `ProjectBuilder.add()` stamps the common metadata (source, access, timestamps, synthetic flag) and creates the paired `Summary` record when given a `sanitised=` text.
- `scripts/build_synthetic_data.py` writes `data/` **deterministically**, with no randomness and no wall-clock time. `--check` verifies sync. `tests/test_generated_data_sync.py` fails if the committed JSON drifts from the generator.
- Every file has the envelope `{"collection", "synthetic": true, "notice", "records"}`.

### 7.3 Common record metadata (`models.Record`)

`id` · `project_id` · `synthetic` · `source{system, document_id, title, locator}` · `classification` (INTERNAL / CONFIDENTIAL / RESTRICTED) · `sensitivity` (STANDARD / PERSONAL / PII_RELATED / EXPORT_CONTROLLED) · `access{resource, summary_id, restricted_terms}` · `owner_role_id` · `owner_id` · `version` · `created_at` · `updated_at` · `related_ids`.

`access.restricted_terms` lists strings (vault paths, key names, internal file paths) that must never appear in summary-level content. The validator enforces this for Summary records and for allow-listed fields.

### 7.4 Volumes (actual)

| Collection | Phoenix | Atlas | Orion |
|---|---|---|---|
| Team members | 18 | 10 | 10 |
| RACI activities | 24 | 8 | 8 |
| SOPs | 14 | 5 | 5 |
| Policies | 7 | 4 | 4 |
| Export rules (tiers × regions²) | 64 (4×4×4) | 27 (3×3×3) | 12 (3×2×2) |
| Sprints / work items | 3 / 35 | 2 / 12 | 2 / 12 |
| KT transcripts | 9 | 2 | 2 |
| Architecture wiki / ADRs | 9 / 6 | 3 / 2 | 3 / 2 |
| Risks & issues / incidents | 10 / 6 | 4 / 2 | 3 / 2 |
| Data contracts / releases | 5 / 6 | 2 / 2 | 1 / 2 |
| Onboarding checklists / progress | 6 / 2 | 2 / 0 | 2 / 0 |
| Glossary / KB entries | 34 / 13 | 8 / 4 | 8 / 4 |
| Pre-sanitised summaries (opaque IDs `SUM-<code>-NNN`) | 69 | 23 | 22 |

Global: 11 roles, 37 employees, 29 demo personas (one per provisioned role per project), 37 permission resources, 1 knowledge-gap fixture.

### 7.5 Interconnected scenarios (Phoenix)

1. **Compliance blocker chain:** WI-4018 → blocked_by WI-4015 → POL-EXP-09 / EXR-PHX-T3-EU-IN (APPROVAL_REQUIRED) → AUTH-PHX-EU-PII → Ananya Rao, 48h. TR-PHX-KT-03 explains the tokenisation pipeline and its gotchas, WIKI-PHX-05 describes it, DC-PHX-01 lists the PII fields, DC-PHX-04 is the tokenised output contract, CHK-PHX-DE points to SOP-PII-01 and the KT, KB-PHX-004 answers "how do I request approval", and RSK-PHX-01 tracks the delivery risk.
2. **Release approval chain:** WI-4027 → REL-PHX-2026.12.1 (PENDING_APPROVAL, no approver recorded) → SOP-REL-04 → Vikram Menon, 24h. INC-PHX-2026-004 (configuration drift) → TR-PHX-KT-07 gotcha → WIKI-PHX-08.
3. **Ingestion gotcha chain:** TR-PHX-KT-02 gotchas → SOP-ING-01, KB-PHX-002 (reprocess_from), INC-PHX-2026-001 → KB-PHX-006, WI-4016 → KB-PHX-012 (IST vs UTC).
4. **Drift triage chain:** INC-PHX-2026-003 → WI-4022 → SOP-ML-02 / ADR-PHX-006 → KB-PHX-009 (check freshness first) → TR-PHX-KT-08.
5. **Retention chain:** POL-RET-02 → ISS-PHX-04 → WI-4034.

### 7.6 Knowledge-gap scenario

`data/fixtures/knowledge_gaps.json` → `GAP-PHX-001`: Karthik asks how historical tokens in the IN feature store stay joinable after the quarterly salt rotation. TR-PHX-KT-03 shows the question being deferred, and RSK-PHX-03 records the gap. The fixture holds Vikram Menon's eventual reply and `proposed_kb_entry_id = KB-PHX-014`. It sits outside `data/projects/`, so it is **not searchable**. The validator fails if any `answer_fingerprints` phrase appears in searchable data or if the proposed KB ID already exists. The Phase 6 workflow will promote it to an approved KB entry.

## 8. Domain model

`src/projectpulse/models.py`. All models are `frozen=True, kw_only=True` dataclasses. `REFS` class attributes declare reference fields (`record` = same project, `employee` = must be a project member, `role`), which drive generic referential checks.

| Area | Models |
|---|---|
| Global | `Role`, `Employee`, `Persona`, `PermissionMatrix`, `ResourcePermission` (`Action`, `SummaryStrategy`) |
| Project | `ProjectManifest` (`Membership`, `ApprovalAuthority`, `IntegrationMapping`, `DataTier`) |
| Navigator | `SOP`, `Policy`, `RaciActivity` (`RaciAssignment`), `ArchitectureDoc` (`DocSection`), `DecisionRecord`, `GlossaryTerm` |
| Export | `ExportRule` (`ExportDecision`) |
| Sprint | `Sprint`, `WorkItem` |
| Operations | `RiskIssue`, `Incident`, `DataContract` (`ContractField`), `ReleaseRecord` |
| Handover | `Transcript` (`TranscriptSegment`), `OnboardingChecklist` (`ChecklistItem`), `OnboardingProgress`, `KnowledgeEntry`, `KnowledgeGapScenario` (`TechLeadResponse`) |
| Cross-cutting | `Record` (base), `SourceRef`, `AccessMeta`, `Summary`, `Citation` |

`projectpulse.data.schema.parse()` is a strict, dependency-free parser. It rejects missing or unknown fields, wrong types (bool ≠ int), invalid enums, nulls and empty strings, and reports all errors at once.

### 8.1 Validation (`scripts/validate_data.py`)

The validator checks: schema and types · unique IDs · referential integrity · cross-project references · project membership · role and permission references · RACI (exactly one A, at least one R, role matches membership) · sprint and work-item relationships · dependency cycles · policy, authority and approver consistency · export-rule coverage, uniqueness and internal consistency · synthetic flags · classification metadata · simulated source metadata · timestamps · summary linkage and restricted-term leakage · forbidden content (URLs, emails, secrets, PAT-like strings, real organisation names) · knowledge-gap isolation. Each issue carries a stable code. `tests/test_validation_negative.py` proves each check with an intentionally corrupted copy of the dataset.

## 9. RBAC: permission matrix v1.1

> Applies approved decisions A1–A13, the Phase 2 sign-off (§9.6) and the Phase 6 amendments (§9.7). **Status: `APPROVED`, enforced by `core/access_control.py`.** The source of truth is `data/global/permission_matrix.json`; the table below is generated by `scripts/render_rbac_matrix.py`.

### 9.1 Principles

1. **Deny by default.** A role not listed on a resource has no access.
2. **Project-scoped.** A grant applies only on projects where the persona holds a membership with that role on a provisioned role. Role alone never grants project access.
3. **Reading is not access.** Reading an environment-access SOP does not grant environment access.
4. **Checking is not approving.** `execute_check` never grants, implies or records transfer approval.
5. **Summaries are pre-sanitised.** `read_summary` serves a separately authorised `Summary` record or allow-listed fields. Restricted raw documents are never retrieved and summarised by an LLM for a user without `read_full`.
6. **Aggregates expose counts and statuses only.**
7. **Individual results** (quiz, onboarding progress) go to the individual and their authorised People Manager. Leads see aggregates.
8. **Actions are independent of reads.** No read grant implies any action, and no action implies a read.
9. **Taking the quiz is separate from reading results** (`take_quiz` ≠ `read_*` on `handover.quiz_results`).
10. **Updating progress is never implied by a read** (`update_own_onboarding_progress` applies to the caller's own checklist only; v1.1).
11. **Record-level restrictions only narrow.** `access.allowed_role_ids` and classification can remove access a resource grants, never add it. Approved runtime knowledge entries inherit the readers of their restricted sources (v1.1).

### 9.2 Actions

| Code | Action | Meaning |
|---|---|---|
| RF | `read_full` | Full record content |
| RS | `read_summary` | Pre-sanitised summary record or allow-listed fields only |
| RO | `read_own` | Only records about the persona themself |
| RD | `read_direct_reports` | Only records about the persona's direct reports (`Employee.manager_id`) |
| RA | `read_aggregate` | Counts and statuses only |
| EX | `execute_check` | Run a deterministic check (export) |
| RQ | `request_approval` | Raise an approval request |
| AP | `approve` | Decide an approval (named approver only) |
| KG | `submit_knowledge_gap` | Ping the Tech Lead with an unanswered question |
| AK | `approve_kb_update` | Approve a KB entry |
| TQ | `take_quiz` | Take the readiness quiz (approved addition, §9.6) |
| UO | `update_own_onboarding_progress` | Explicitly update ONE item of one's OWN onboarding checklist (approved addition, §9.7) |

### 9.3 Provisioning (approved)

| Role | Phoenix | Atlas | Orion |
|---|---|---|---|
| Data Engineer, Data Scientist | ✅ | ✅ | — |
| Full Stack Developer, UI/UX Developer | ✅ | — | ✅ |
| Project Architect, Delivery Lead, Product Owner, People Manager, Tech Lead, Compliance Officer | ✅ | ✅ | ✅ |
| Factory Lead | ✅ Helen Brooks | ✅ Helen Brooks | ✅ Marcus Lindqvist (not Helen) |

### 9.4 Matrix (11 roles)

Roles: DE Data Engineer · DS Data Scientist · FSD Full Stack Developer · UX UI/UX Developer · PA Project Architect · DL Delivery Lead · PO Product Owner · PM People Manager · FL Factory Lead · **TL Tech Lead** · **CO Compliance Officer**

| Resource | Summary form | DE | DS | FSD | UX | PA | DL | PO | PM | FL | TL | CO |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| **navigator** | | | | | | | | | | | | |
| `project.overview` | — | RF | RF | RF | RF | RF | RF | RF | RF | RF | RF | RF |
| `sop.general` | sanitised record | RF | RF | RF | RF | RF | RF | RS | RS | RS | RF | RS |
| `sop.engineering` | sanitised record | RF | RF | RF | — | RF | RS | — | — | — | RF | — |
| `sop.release` | sanitised record | RF | RF | RF | RS | RF | RF | RS | — | RS | RF | RS |
| `env.nonprod` | sanitised record | RF | RF | RF | RF | RF | RF | RS | — | — | RF | — |
| `env.prod` | sanitised record | RF | RS | RF | — | RF | RF | — | — | — | RF | — |
| `sop.data_handling` | sanitised record | RF | RF | — | — | RF | RS | — | — | — | RF | RF |
| `raci` | — | RF | RF | RF | RF | RF | RF | RF | RF | RF | RF | RF |
| `escalation` | — | RF | RF | RF | RF | RF | RF | RF | RF | RF | RF | RF |
| `architecture` | sanitised record | RF | RF | RF | RS | RF | RF | RS | — | — | RF | RS |
| `architecture.restricted` | sanitised record | RF | RS | — | — | RF | RS | — | — | — | RF | RF |
| `glossary` | — | RF | RF | RF | RF | RF | RF | RF | RF | RF | RF | RF |
| `data_contracts` | sanitised record | RF | RF | RS | — | RF | RS | — | — | — | RF | RF |
| `incidents` | sanitised record | RF | RF | RF | — | RF | RF | RS | — | RA | RF | RS |
| `risks` | allow-listed fields | RS | RS | RS | RS | RF | RF | RF | — | RA | RF | RF |
| `releases` | allow-listed fields | RF | RF | RF | — | RF | RF | RS | — | RA | RF | RS |
| **governance** | | | | | | | | | | | | |
| `deployment.approval` | — | RQ | RQ | RQ | — | — | RQ | — | — | — | AP | — |
| `policy.general` | sanitised record | RF | RF | RF | RF | RF | RF | RS | RS | RS | RF | RF |
| **export** | | | | | | | | | | | | |
| `export.check` | — | EX | EX | EX | — | EX | EX | EX | — | — | EX | EX |
| `export.policy` | sanitised record | RF | RF | RS | — | RF | RF | RS | — | — | RF | RF |
| `export.rules` | allow-listed fields | RS | RS | — | — | RF | RS | — | — | — | RF | RF |
| `export.approval` | — | RQ | RQ | — | — | — | RQ | — | — | — | RQ | AP |
| **sprint** | | | | | | | | | | | | |
| `sprint.calendar` | allow-listed fields | RF | RF | RF | RF | RF | RF | RF | RS | RA | RF | RS |
| `sprint.items` | allow-listed fields | RF | RF | RF | RF | RF | RF | RF | RS | RA | RF | RS |
| `sprint.points` | — | RF | RF | RF | RF | RF | RF | RF | — | RA | RF | — |
| `sprint.blockers` | allow-listed fields | RF | RF | RF | RF | RF | RF | RF | RS | RA | RF | RS |
| `sprint.workload` | — | RO | RO | RO | RO | RA | RF | RF | RD | RA | RF | — |
| **handover** | | | | | | | | | | | | |
| `handover.transcripts` | sanitised record | RF | RF | RS | — | RF | RF | — | — | — | RF | — |
| `handover.transcripts.compliance` | sanitised record | RF | RF | RS | — | RF | RF | — | — | — | RF | RS |
| `handover.walkthrough` | sanitised record | RF | RF | RF | RS | RF | RF | RS | — | — | RF | — |
| `onboarding.checklists` | — | RF | RF | RF | RF | RF | RF | RF | RF | — | RF | RF |
| `onboarding.progress` | — | RO UO | RO UO | RO UO | RO UO | RO UO | RO UO RA | RO UO | RD | — | RO UO RA | RO UO |
| `handover.quiz` | — | TQ | TQ | TQ | TQ | — | — | — | — | — | — | — |
| `handover.quiz_results` | — | RO | RO | RO | RO | RA | RA | — | RD | — | RA | — |
| `knowledge_gap` | sanitised record | KG | KG | KG | KG | KG RA | RA | — | RS | — | RF | — |
| `kb.entries` | sanitised record | RF | RF | RF | RF | RF | RF | RS | RS | — | RF AK | RS |
| **portfolio** | | | | | | | | | | | | |
| `portfolio.aggregate` | — | — | — | — | — | — | — | — | — | RA | — | — |

Allow-listed fields: `risks` → id, kind, title, status, impact · `releases` → id, version_label, environment, status, released_on · `export.rules` → data_tier, source/target region, decision, policy_id · `sprint.calendar` → name, number, dates, state · `sprint.items` → id, ado_id, type, title, state, sprint_id · `sprint.blockers` → ado_id, title, state, blocked_by.

### 9.5 How the approved decisions are applied

| # | Decision | Where |
|---|---|---|
| A1/A2 | TL and CO are separate selectable roles; TL ≠ PA | `roles.json`; only TL has `approve` on `deployment.approval` and `approve_kb_update`; PA has neither |
| A3 | FL aggregate only, explicit membership | FL has RF only on open resources; RA on `portfolio.aggregate`; Helen is not on Orion |
| A4 | PM scope | RD on progress and quiz results, RS on `knowledge_gap` and `sprint.blockers`; nothing on restricted or compliance resources |
| A5 | PO checks, cannot approve | EX on `export.check`, RS on `export.policy`, nothing on `export.approval` |
| A6 | Quiz results | RO (individual), RD (PM), RA (TL, DL, PA) only |
| A7 | Provisioning gaps | Atlas and Orion manifests |
| A8 | Default persona | `PER-PHX-DE` → Karthik S. |
| A9 | Explicit actions | §9.2 |
| A10 | Read ≠ access, check ≠ approval | Resource notes and principles; env resources grant read actions only |
| A11 | Pre-sanitised summaries | `SummaryStrategy`; 114 Summary records; leak checks |
| A12 | Project-scoped, deny by default | Principles; memberships; persona validation |

`tests/test_permission_matrix.py` asserts each of these.

### 9.6 Sign-off decisions (resolved in Phase 2)

| # | Point | Decision |
|---|---|---|
| 1 | `take_quiz` action | **Approved.** Taking the quiz is separate from reading quiz results. |
| 2 | PA and quiz readiness | **Approved:** PA gets aggregate readiness (RA on `handover.quiz_results`) and aggregate knowledge-gap statistics (RA on `knowledge_gap`) only. |
| 3 | FL in-project summaries | **Approved:** aggregates for explicitly authorised projects, plus pre-sanitised high-level summaries (RS on `sop.general`, `sop.release`, `policy.general`). |
| 4 | CO transcripts | **Narrowed:** CO no longer has access to all transcripts. A new resource, `handover.transcripts.compliance`, holds the compliance-relevant KTs (TR-PHX-KT-03, TR-PHX-KT-09, TR-ATL-KT-02); CO has RS on it only. |
| 5 | Approval requests | **Approved:** export requests by DE, DS, DL and TL; deployment requests by DE, DS, FSD and DL. Requesting stays separate from approving. |
| 6 | PM checklists | **Approved:** RF on onboarding checklist templates plus RD on direct-report progress. |

### 9.7 Phase 6 amendments (v1.1, approved)

| # | Point | Decision |
|---|---|---|
| 1 | Self-service onboarding progress | **Approved:** new action `update_own_onboarding_progress` (UO) on `onboarding.progress` for every role that holds `read_own` there (DE, DS, FSD, UX, PA, DL, PO, TL, CO). It is an explicit, confirmed, typed action on ONE item of the caller's OWN checklist; the action has no target-employee parameter. People Managers keep RD (view only) and cannot modify progress; the Factory Lead has nothing. |
| 2 | Restricted publication of runtime KB entries | **Approved requirement, implemented without a new resource:** a record-level allow-list (`access.allowed_role_ids`) that can only narrow a resource grant. Published entries stay on `kb.entries` but are readable only by the roles derived from their sources (§16.6). Baseline KB permissions are unchanged. No new approval authority was granted. |
| 3 | Separation of duties for KB approval | **Approved simulated MVP exception:** Vikram Menon (Tech Lead) is both the designated expert and the only KB approver on Phoenix. Expert response and approval remain separate explicit actions and are recorded separately; production needs independent review. No role was given approval authority to demonstrate independent review. |

`data/global/permission_matrix.json` is generated from `scripts/synthetic_content/global_data.py`; version `1.1`, status `APPROVED`.

## 10. Implementation roadmap

| Phase | Scope | Status |
|---|---|---|
| **0. Scaffold** | venv, layout, requirements, docs, placeholder app | ✅ |
| **1. Data and domain** | Models, schema, three synthetic projects, repository, validator, negative tests | ✅ |
| **2. Core** | Commands, identity, project context, RBAC enforcement, authorised retrieval, intent routing, citations, offline provider, PulseSkill facade, session isolation | ✅ |
| **3. Compliance gatekeeper** | Deterministic decision service, frozen `ComplianceDecision`, parameter extraction, role-aware projection, citations, simulated approval workflow, Streamlit developer preview, hybrid-RAG extension points | ✅ approved |
| **4. Navigator + hybrid RAG** | SDLC, SOP, RACI, approvals, environment and escalation Q&A with citations; section-aware chunking; local semantic and hybrid retrieval; bounded authorised traversal; retrieval evaluation | ✅ approved. The deployment approval **request** workflow is deferred (§14.6). |
| **5. Sprint Pulse** | Provider-neutral ADO client + mock adapter, deterministic metrics, role-aware views, dependency graph, blocker analysis, rule-based risk indicators, Factory Lead portfolio, preview card; retrieval follow-ups (evidence gate, cache isolation, held-out evaluation) | ✅ approved. Live ADO adapter deferred to Phase 8. |
| **6. Handover** | 14-section onboarding package, role learning paths, KT processing, gotchas, checklist and self-service progress, readiness quiz, gap detection, expert routing, simulated expert response, human approval, restricted KB publication, retrieval refresh, preview cards; domain-coverage gate condition | ✅ approved |
| **7. Streamlit UI** | Enterprise chat shell: header and profile menu, sidebar history/search/favourites, workspace, composer, two-column `/pulse` helper menu, capability components, interactive workflows, footer; read-only `command_catalogue`; `can_respond` hint; regression tests and screenshots (§17) | ✅ approved |
| **8. Optional integrations** | Evidence rule v2, grounded LLM wording adapters, read-only live ADO client (off by default; fakes and mocked HTTP only) (§18) | ✅ approved |
| **9. Hardening** | Approved defaults, deliberate enablement, security fixes, preflight and reset, verified demo script, fresh-clone check, Python 3.10 parse check (runtime untested), release docs (§19) | ✅ release candidate v1.0.0-mvp (awaiting final approval) |

## 11. Phase 2 core (implemented)

### 11.1 Public interfaces

```python
from projectpulse.skill import PulseSkill
from projectpulse.core.session import PulseSession
from projectpulse.core.contracts import PulseRequest, RequestContext, PulseResponse, Intent, ResponseStatus

skill = PulseSkill()                                   # loads + validates data/, offline provider
resp  = skill.handle(PulseRequest("/pulse_project_1 What does SOP-REL-04 say?"),
                     RequestContext(session_id="s1", request_id="s1-0001", persona_id="PER-PHX-DE"))
skill.open_citation("SOP-REL-04", ctx)                 # re-authorised against the current context
skill.persona_options(); skill.default_persona_id(); skill.persona_for_role("ROLE-PM", "PRJ-PHX")

session = PulseSession(skill)                          # default persona, home project active
session.ask("Who approves production deployments?"); session.switch_role("ROLE-PM", "PRJ-PHX")
session.history(); session.open_citation("OBP-PHX-KARTHIK-S")
```

| Type | Fields |
|---|---|
| `PulseResponse` | `status`, `intent`, `message`, `request_id`, `active_project_id`, `data`, `citations`, `follow_ups`, `clarification`, `error_code`; `to_dict()` for JSON |
| `ResponseStatus` | `SUCCESS`, `NO_EVIDENCE`, `ACCESS_DENIED`, `CLARIFICATION_REQUIRED`, `NOT_IMPLEMENTED`, `INVALID_REQUEST` |
| `Intent` | `NAVIGATOR`, `EXPORT_GATEKEEPER`, `SPRINT_PULSE`, `HANDOVER`, `GENERAL_KNOWLEDGE`, `PROJECT_HELP`, `UNKNOWN` |
| `Citation` | `record_id`, `title`, `source_system`, `locator` (`sim://`), `project_id`, `version`, `section` (doc section or transcript segment) |

Error codes: `INVALID_CONTEXT`, `INVALID_TEXT`, `QUERY_TOO_LONG`, `IDENTITY_UNRESOLVED`, `UNKNOWN_COMMAND`, `PROJECT_NOT_AUTHORISED`, `NO_ACTIVE_PROJECT`, `ACTION_NOT_PERMITTED`, `AMBIGUOUS_INTENT`, `EMPTY_QUESTION`, `SOURCE_UNAVAILABLE`, `NOT_IMPLEMENTED`, `UNSUPPORTED_ACTION`.

Capability placeholders return `NOT_IMPLEMENTED` with authorised citations and say plainly that no analysis was performed and no decision was made. Permitted actions typed in chat return `permitted: true, recorded: false`. From Phase 3 the export check is no longer a placeholder (§12).

### 11.2 Access-control decision flow (`AccessControlService`)

```
check(identity, project, resource, action)
  1 action is a known Action ............... else UNKNOWN_ACTION
  2 resource exists in the matrix .......... else UNKNOWN_RESOURCE
  3 project given and known ................ else NO_PROJECT / UNKNOWN_PROJECT
  4 employee holds membership with role .... else NOT_A_MEMBER
  5 role provisioned on project ............ else ROLE_NOT_PROVISIONED
  6 matrix grants (role, action) ........... else NO_GRANT
record_access(identity, project, record)  → View FULL | SUMMARY | FIELDS | NONE
  Summary records directly ................. NONE (reachable only via the parent's SUMMARY view)
  record.project_id ≠ project .............. NONE / CROSS_PROJECT
  membership (steps 3–5) ................... NONE
  PERSONAL record: subject = self + read_own → FULL; subject's real manager + read_direct_reports → FULL; else NONE
  read_full → FULL
  read_summary + SUMMARY_RECORD → SUMMARY (the linked Summary only; missing link → NONE / NO_SUMMARY)
  read_summary + FIELD_ALLOWLIST → FIELDS (allow-listed fields only; RESTRICTED record → NONE)
  otherwise (read_aggregate / read_own on non-personal records) → NONE: served by projections only
```

Reason codes are internal. Users see one of a few generic messages, which never name the project, record or rule.

### 11.3 Retrieval algorithm (`RetrievalService`)

1. Membership is checked first (`AccessDeniedError` otherwise).
2. The **authorised corpus** is built per request: for every record in the project's retrievable collections (manifest plus 17 collections; summaries excluded), `record_access` decides the view, and only FULL, SUMMARY and FIELDS views produce units. Units are architecture-doc **sections**, transcript **segments**, manifest overview/governance/team, and whole records elsewhere.
3. **Okapi BM25** (k1 = 1.5, b = 0.75) ranks the authorised units only, so term statistics never include unauthorised content. Tokens are lower-cased, stop-word filtered and lightly stemmed, with UK/US folding (`tokenize` → `tokenise`) and a domain synonym table (release/rollout → deploy, sign-off → approv, pseudonymisation/HMAC → token, export/move/send → transfer, and so on). Upper-case region codes become `region_xx`; `Tier 3` becomes `t3`.
4. **Exact identifiers** in the question (`SOP-REL-04`, `POL-EXP-09`, `ADO #4015`/`story 4015` → `WI-4015`) add a +1000 bonus to units carrying that ID, so they rank first.
5. Hits below `min_score` (default 1.0) are dropped unless they are exact matches. Results are deduplicated by record and by normalised text, capped at `top_k` (default 5, maximum 20), and snippets are clipped to 500 characters. Ties break on (record ID, unit index), so output is fully deterministic.
6. **Summary units** contain only the `Summary` text and are cited by the summary's own opaque ID and `sim://summary/<project>/<SUM-id>` locator. For a RESTRICTED parent the title is generic and the parent's ID is not indexed at all. For a non-restricted parent the parent's ID is matchable (so "What does SOP-REL-04 say?" finds its summary), but it never appears in the citation.
7. `open(record_id)` re-runs membership and `record_access`. A summary opens only its own text. A record whose view is SUMMARY is never opened by its own ID.

**Phase 4 update.** Units are now section-aware chunks with full metadata, and ranking is pluggable by mode (§13). Steps 1, 2 and 4–7 are unchanged.

**Limitations (BM25 mode).** Lexical only: no semantic similarity beyond the synonym table. Long records (for example SOPs with many steps) are penalised by BM25 length normalisation, so a short glossary entry can outrank them on keyword-only queries. IDF is computed per persona and project, so scores are not comparable across personas. The corpus is rebuilt on every request (no cache), which is fine at this data size.

### 11.4 Summary-only and aggregate access

- **Summary-only** roles receive only the pre-sanitised `Summary` text, never the parent's title (if restricted), ID or locator, and never anything linked from it.
- **Aggregate-only** data comes from `ProjectionService`, never from retrieval: counts and status distributions for sprint, risks, incidents, releases and onboarding, each gated by RA or RF on its resource. There are no record IDs, names, titles or text.
- **Blocker projection:** RF gives full detail (assignee, reason). RS gives allow-listed fields (`ado_id`, `title`, `state`, `blocked_by`; no reason or assignee). RA gives only `blocked_count`.
- **Factory Lead portfolio:** iterates only over the persona's own memberships, and checks `portfolio.aggregate:read_aggregate` and membership per contributing project. Helen Brooks sees Phoenix and Atlas, never Orion. It does not touch or widen the single-project retrieval path.
- Readiness and knowledge-gap aggregates report `available: false` until Phase 6.

### 11.5 Sessions and isolation

`PulseSession` holds the persona ID, active project ID, a request counter and history keyed by (persona, project). It holds no identity claims and no cached results. Every turn re-resolves identity and re-validates the project. Switching persona resets the active project to the persona's home project and clears `last_response`. `history()` shows only the current (persona, project) turns. Citations are re-authorised on every reopen. `PulseSkill` holds only immutable services; there is no global mutable state.

### 11.6 Provider boundary

`TextProvider.render(RenderPayload) -> str`. The payload holds the already-decided outcome and authorised snippets only. The facade sets status, data, citations and error code **before** rendering and never reads them back, so a hostile provider can change only the prose (tested). `PULSE_LLM_PROVIDER` accepts only `offline`; any other value raises an error instead of calling a network service.

### 11.7 Simulated vs production security

This is in-process enforcement over synthetic fixtures. **It is not authentication.** A persona ID is trusted as-is (no credentials), there is no tamper-proof audit log, and code in the same process could bypass the service layer. In production, identity would come from an identity provider (for example Entra ID claims mapped to project memberships), and the same checks would sit behind an authenticated service boundary with audit logging.

## 12. Phase 3: Export Control & Data Exchange Gatekeeper (implemented)

> Fictional demo decisions over synthetic rules. Not legal, regulatory or export-control guidance. Nothing is ever transferred.

### 12.1 Flow

```
question ─► PulseSkill.handle ─► identity, membership, intent (EXPORT_GATEKEEPER)
         ─► export.check:execute_check ............... else generic ACCESS_DENIED
         ─► parse_export_parameters(text, manifest) .. missing/ambiguous → CLARIFICATION_REQUIRED
         ─► ComplianceService.decide(project, query) . exact rule lookup → frozen ComplianceDecision
         ─► project_decision(decision, identity) ..... role-aware user-facing view
         ─► authorised policy evidence (retrieval, exact ID only) → citations
         ─► headline (backend) + provider explanation + disclaimer
```

The decision is complete before any text is rendered. The headline, status, controls, approver, authorisation state and available actions all come from the backend. The provider receives the decided facts and authorised snippets only and can change nothing but the explanatory prose (tested with a hostile provider).

### 12.2 Decision engine (`services/compliance.py`)

- Key: `(data_tier, source_region, target_region)`, normalised (`3`/`t3` → `T3`, regions upper-cased). Only the **active project's** `export_rules` are consulted.
- Outcomes and bases:

| Situation | Status | Basis |
|---|---|---|
| Exactly one rule matches | the rule's decision | `RULE_MATCH` |
| Tier not defined for the project | BLOCKED | `UNSUPPORTED_TIER` |
| Region not in the project's regions | BLOCKED | `UNSUPPORTED_REGION` |
| No rule for the exact combination | BLOCKED | `NO_MATCHING_RULE` |
| Two identical / conflicting rules | BLOCKED | `CONFIGURATION_ERROR` (`DUPLICATE_RULE` / `CONTRADICTORY_RULES`) |
| Rule's policy missing or in another project | BLOCKED | `CONFIGURATION_ERROR` (`MISSING_POLICY`) |
| APPROVAL_REQUIRED without consistent authority, approver, membership or SLA | BLOCKED | `CONFIGURATION_ERROR` (`MISSING_APPROVER`) |

- `ComplianceDecision` (frozen): `decision_id`, `project_id`, normalised tier and regions, `status`, `basis`, `transfer_authorisation` (`PERMITTED_SUBJECT_TO_CONTROLS` / `NOT_AUTHORISED_APPROVAL_REQUIRED` / `PROHIBITED`), `approval_required`, `required_controls`, `rule_id`/`rule_version`, `policy_id`/`policy_version`, `approval_authority_id`, `approver_id`/`approver_name`, `approval_sla_hours`, `rationale`, `ruleset_version`, `evaluated_at` (injectable clock), `configuration_error`.
- `ruleset_version` is a content hash of the project's rules and the versions of the policies they cite. `decision_id` hashes project, parameters, outcome, rule, policy and ruleset versions (not time), so the same inputs always give the same ID and any rule change invalidates old IDs.
- Every in-project tier × region × region combination has a rule (Phoenix 64, Atlas 27, Orion 12), so "unsupported" in practice means a tier or region outside the project, or a misconfiguration.

### 12.3 Parameter extraction (`services/export_params.py`)

Explicit aliases only: `Tier 3`, `T3`, `tier three`, a project tier name with a qualifier noun ("Restricted-PII data"); EU / European Union / Europe, IN / India, UK / United Kingdom / Britain, US / USA / United States, NA / North America, APAC / Asia-Pacific. The two-letter codes `IN`, `US` and `NA` match in upper case only ("in", "us" and "na" are ordinary words). Direction comes from prepositions (`from`/`out of` → source; `to`/`into`/`towards`/`with` → target) or the `X to Y` pattern; a single unlabelled region is assigned only in natural word order. Missing, multiple or unrecognised values give a concise clarification question with options; PII alone never sets a tier. The parser never guesses and never produces partial parameters for the engine.

### 12.4 Role-aware disclosure

Everyone with `execute_check` gets the same decision ID, status, controls and authorisation state.

| Field | Shown when |
|---|---|
| status, controls, authorisation state, decision ID | `export.check:execute_check` |
| policy ID | the persona's view of the policy is FULL, or SUMMARY on a non-restricted policy |
| approver name and SLA | `project.overview:read_full` |
| rule ID/version, ruleset version, rationale (`detail_level: FULL`) | `export.rules:read_full` |
| policy citation | FULL readers: policy sections; summary-only readers: the pre-sanitised Summary; otherwise none ("Further policy detail cannot be displayed for your role.") |
| `request_approval` action | `export.approval:request_approval`, APPROVAL_REQUIRED, and no pending or approved request for this decision |

Phoenix T3 EU→IN: Data Engineer gets the full POL-EXP-09 citation and the request action. Product Owner gets the decision and the SUM-PHX-017 summary, no actions. Compliance Officer gets FULL detail. UI/UX Developer, Factory Lead and People Manager get the generic denial.

### 12.5 Simulated approval workflow (`services/approvals.py`)

```
check (execute_check) → request (request_approval, controls acknowledged) → approve / reject (designated approver) → transfer: NEVER
```

- A request binds project, requester, exact parameters, decision ID, rule/policy/ruleset versions, approval authority, designated approver, SLA and controls. IDs are `APR-<code>-NNNN`. States: `PENDING`, `APPROVED`, `REJECTED`.
- `submit` re-evaluates the decision and refuses: no permission, stale or mismatched decision ID (including changed parameters), BLOCKED, ALLOWED, controls not acknowledged, duplicate (pending or approved for the same decision and requester).
- `decide` refuses, in order: no `approve` permission, unknown or cross-project request, self-approval, not the designated approver named by the project's governance authority (a role-level grant is not enough), already decided, stale (decision ID, status or controls changed).
- Chat text never mutates state. "Approve…" or "request approval…" in chat explains the explicit action, lists pending requests assigned to the caller, and records nothing. Waiver requests ("without tokenisation") are refused: controls are bound to every request.
- Storage: one JSON file, `data/runtime/export_approvals.json` (git-ignored; `PULSE_RUNTIME_DIR` overrides; tests always use a temp dir). Every operation re-reads the file; writes are atomic (temp file, `fsync`, `os.replace`) under a lock. A corrupt store fails safe (`STORE_ERROR`, nothing changed). No notifications are sent; `transfer_executed` is always false.

### 12.6 Developer preview (`app.py`)

*Superseded in Phase 7 by ProjectPulse Assist (§17); kept as history.* A plain Streamlit harness over `PulseSession`, not the Phase 7 UI. Synthetic banner, offline indicator, persona selector, authorised-project selector, `/pulse` hints, example questions, chat, decision cards, citations, clarification options, an explicit request form (controls checkbox) and approve/reject buttons for the designated approver. History is isolated per (persona, project). It never imports the data layer and never shows raw response objects, error codes or denial reasons. Launch: `python -m streamlit run app.py --server.address 0.0.0.0 --server.port 8501`.

### 12.7 Source redaction (Phase 2 follow-up)

The generator no longer emits vault paths, key or salt names, a break-glass group name, an internal staging-file path or client-registration identifiers. Affected SOPs, wiki pages, KT segments and an incident were rewritten generically (for example "a keyed HMAC-SHA256 in an EU-region managed key vault") with their versions bumped. The validator now rejects vault paths, credential-like identifiers and internal file paths anywhere in `data/`.

## 13. Retrieval: chunking, semantic and hybrid modes (Phase 4)

### 13.1 Modes

| Mode | Ranking | Needs |
|---|---|---|
| `bm25` | Okapi BM25 (§11.3) | nothing; always available (guaranteed baseline) |
| `semantic` | cosine similarity of local embeddings, `min_similarity` 0.35 | optional model |
| `hybrid` (default) | Reciprocal Rank Fusion (k = 60) of BM25 and semantic; exact-ID bonus kept | optional model |

`PULSE_RETRIEVAL_MODE` sets the default (an unknown value is a configuration error). `PulseRequest.retrieval_mode` is a per-request preference only. If the encoder is unavailable (`DEPENDENCIES_MISSING`, `MODEL_FILES_MISSING`, `LOAD_FAILED` or `DISABLED_BY_CONFIGURATION`), the request runs in BM25 mode. `RetrievalResult` and every response's `data.retrieval` report `mode_requested`, `mode_used` and `fallback_reason`. Structured Navigator answers report `structured_lookup`. Similarity scores appear on hits only when a semantic mode actually ran.

### 13.2 Encoder (`core/embeddings.py`)

- Model: sentence-transformers **all-MiniLM-L6-v2**, official ONNX export, pinned revision `1110a243fdf4706b3f48f1d95db1a4f5529b4d41`, 384 dimensions, Apache-2.0.
- Runtime: `onnxruntime` (CPU provider only) + `tokenizers`; mean pooling over the attention mask, L2 normalisation, truncation at 256 tokens, length-sorted batches of 16. No torch, no CUDA.
- Sizes (measured): model files 90.9 MB (`model.onnx` 90.4 MB); `pip install -r requirements-semantic.txt` added ~119 MB to the venv (onnxruntime 27.8 MB wheel, tokenizers 3.4 MB, plus transitive huggingface_hub, hf-xet, httpx, fsspec, filelock, PyYAML, tqdm, flatbuffers). The estimate before installation was ~80 MB; the transitive packages account for the difference and are never called.
- **No automatic download.** Only `scripts/download_embedding_model.py` downloads (HTTPS from the Hugging Face hub, revision pinned, SHA-256 manifest, atomic writes). `--verify` checks the hashes offline. Start-up and retrieval make no network calls (tested).
- Location: `PULSE_EMBEDDING_MODEL_DIR` or `models/all-MiniLM-L6-v2` (git-ignored).
- Cache: in-memory, keyed by SHA-256(model + text), stores vectors only, per process, never persisted (persisted embeddings could be partially inverted). The first semantic query embeds the authorised corpus of that view (~7–12 s for Phoenix on a 2-CPU Codespace); later queries take ~20–40 ms. The preview offers an explicit "Prepare semantic index" button.

### 13.3 Security boundary

Every strategy receives only the per-request authorised units (§11.3, step 2), and `search` keeps only units it handed over, so a strategy cannot widen results. The embedding cache is keyed by text content. A vector can be reused across personas only for identical authorised text, and nothing is returned except through the authorised unit list, so the cache cannot leak. The hidden knowledge-gap fixtures are never units. Summary-only views embed only the pre-sanitised summary text. Retrieval has no connection to `services/compliance.py`, so export decisions are untouched.

### 13.4 Section-aware chunking and metadata

| Source | Chunks |
|---|---|
| SOP | "Purpose and scope", "Procedure" (all steps, in order) |
| Policy | "Policy statement", "Requirements" |
| Architecture / wiki | one per section heading |
| KT transcript | one per segment |
| ADR, KB entry, glossary, RACI, release, incident, data contract, risk, work item | one per record (structured fields) |
| Manifest | overview, governance, team |
| Summary view | the summary text only |

Each `Unit` carries a stable chunk ID (`<record>#<n>`), `parent_id`, `project_id`, `source_system`, `source_version`, `section`, `classification` (`SUMMARY` for summary views), `access_resource` and `related_ids` (FULL views only). A chunk never mixes records, so it never mixes permissions.

### 13.5 Authorised traversal

`RetrievalService.related(identity, project, record, max_hops ≤ 3, limit, reverse, collections)` follows `related_ids` forwards and, with `reverse=True`, backwards (an incoming-link index). It starts only from a FULL-view record, re-authorises every neighbour, stays in the project, ignores self, unknown and cross-project links, visits each record once (cycle-safe), and does not expand summary neighbours. Covered pairs: SOP↔RACI, SOP↔releases and incidents, architecture↔ADR, incident↔KB, data contract↔architecture, policy↔procedures. No graph database.

### 13.6 Evaluation (`scripts/evaluate_retrieval.py`, `eval/retrieval_questions.json`)

55 labelled questions: Phoenix 35, Atlas 10, Orion 10. Categories: exact ID, keyword, paraphrase, synonym, SOP procedure, RACI, architecture, ambiguous, unanswerable and restricted (forbidden records). The script uses the real authorised `RetrievalService`, top 5, threshold 0.35, RRF k = 60. Measured on this Codespace:

| Mode | Hit@5 | Recall@5 | P@5 | MRR | Abstention (5 unanswerable) | Forbidden-record leaks | Mean ms | p95 ms |
|---|---|---|---|---|---|---|---|---|
| bm25 | 0.860 | 0.669 | 0.274 | 0.655 | 0.60 | 0 | 21 | 36 |
| semantic | 0.907 | 0.728 | 0.288 | 0.709 | 1.00 | 0 | 41 | 82 |
| hybrid | **0.930** | **0.788** | **0.326** | **0.784** | 0.60 | 0 | 21 | 35 |

Cold first semantic query (embedding the corpus): 7.2–12 s.

| Category (Hit@5 / MRR) | bm25 | semantic | hybrid |
|---|---|---|---|
| exact_id (6) | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 |
| keyword (6) | 1.00 / 1.00 | 1.00 / 0.92 | 1.00 / 1.00 |
| paraphrase (8) | 0.75 / 0.59 | 0.62 / 0.46 | 0.75 / 0.75 |
| synonym (5) | 1.00 / 0.28 | 0.80 / 0.50 | 0.80 / 0.43 |
| sop_procedure (6) | 1.00 / 0.79 | 1.00 / 0.87 | 1.00 / 1.00 |
| raci (5) | 0.60 / 0.50 | 1.00 / 0.74 | 1.00 / 0.72 |
| architecture (4) | 0.50 / 0.21 | 1.00 / 0.51 | 1.00 / 0.49 |
| ambiguous (3) | 1.00 / 0.67 | 1.00 / 0.61 | 1.00 / 0.67 |

**Where each mode loses.**
- BM25 misses PHX-10, PHX-12, PHX-21, PHX-23, PHX-24 and ATL-05, and answers 2 of 5 unanswerable questions (PHX-29, ATL-09).
- Semantic alone misses PHX-09, PHX-10, PHX-12 and PHX-15, and is worse than BM25 on paraphrase (0.62 vs 0.75).
- **Hybrid is worse than BM25 on synonym hit rate** (0.80 vs 1.00). It loses PHX-15, "rollout process for the churn API", because a confident semantic ranking outvotes BM25's synonym match. It also inherits BM25's 2 non-abstentions.
- Also outside the eval set: for Orion's "What is the process for deploying to production?", hybrid dropped SOP-ORN-REL-01 from the top 5. The Navigator now anchors deployment-procedure questions on the governance reference (§14.2), so it no longer depends on similarity.
- PHX-10 ("Who do I go to when something is stuck") and PHX-12 ("after an outage") are missed by every mode.

**Threshold sweep (hybrid).** 0.20 → Hit@5 0.953 and MRR 0.790, but abstention 0.00. 0.30 → 0.953, 0.779 and 0.40. 0.35 → 0.930, 0.784 and 0.60. 0.40–0.50 lowers recall. Chosen: **0.35**, which keeps two of three unanswerable abstentions at a cost of one hit.

**Defaults set from these results:** `hybrid` (best Hit@5, Recall@5, P@5 and MRR, with latency similar to BM25 once warm), falling back to `bm25`. Semantic-only is offered but not the default. Zero forbidden-record leaks in every mode. A CI floor (`tests/test_retrieval_eval.py`) checks BM25 Hit@5 ≥ 0.83, MRR ≥ 0.62 and zero leaks.

### 13.7 Phase 5 follow-ups: evidence gate, cache isolation, held-out evaluation

**One evidence-sufficiency rule** (`core/evidence.py`). Retrieval ranks; it does not decide whether anything answers the question. A hit is sufficient evidence when it is an exact ID match, covers ≥ 50 % of the question's topic terms (`QUESTION_WORDS` removed), or, only when a semantic mode actually ran, has cosine similarity ≥ 0.45. The general-knowledge path, the Navigator (`_supported` delegates to `support_basis`) and the placeholder capabilities all use it. When nothing passes, the answer is NO_EVIDENCE / INSUFFICIENT_EVIDENCE with no citations. Hits report `score_kind` and their `support` basis, and responses carry `evidence_gate`.

**Why hybrid abstained less than semantic (0.60 vs 1.00).** BM25 keeps any unit scoring ≥ 1.0, so a single common word ("last", "process") survives. RRF fuses everything any strategy returned, so hybrid inherited BM25's weak matches, while semantic-only applied its cosine threshold. **RRF scores are `1/(k + rank)`: rank positions, not calibrated confidence.** They are labelled `rrf_rank_fusion_not_a_confidence` and never thresholded. Abstention is decided by the gate, which looks at the evidence itself.

**Missed paraphrases (analysis only; no benchmark-tuned synonyms were added).** PHX-10 "Who do I go to when something is stuck…": "stuck" stems to a common blocking vocabulary that matches many units, and the MiniLM similarity to SOP-GEN-03 is 0.085, a genuine vocabulary gap. PHX-12 "…after an outage": "outage" never occurs in the corpus (it says "incident"), and the semantic similarity to SOP-INC-01 is 0.313, below the 0.35 threshold. Fixing either with hand-added synonyms would overfit the benchmark, so both remain misses.

**Embedding cache isolation** (`core/embeddings.py`).
- `CachedEncoder.scoped(project_id)` namespaces keys as SHA-256(model, project ␟ text). Vectors are never shared across projects.
- Queries are encoded with `encode_query` and **never cached**.
- Data-version changes are cache misses, because the text is part of the key.
- Persona and permission isolation comes from what is embedded: only units in the caller's authorised corpus are encoded and ranked, per request.
- The cache is in-memory and never persisted.
- Bug fixed: an empty `EmbeddingCache` is falsy (`__len__`), so `cache or EmbeddingCache()` silently created a new cache on every scope. It is now `cache if cache is not None`, with a regression test.

**Authorised warm-up.** `PulseSkill.prepare_retrieval(context)` / `PulseSession.prepare_retrieval()` embed only the caller's authorised corpus; there is no global or unrestricted warm-up. `semantic_ready(context)` reports whether that corpus is already embedded. It computes nothing and reveals no content, and is False without membership or the model. The preview shows readiness, offers an opt-in auto-prepare checkbox, and shows a "Preparing the semantic index…" spinner on the first semantic query.

**Benchmark methodology.** Phase 4's hybrid latency (21 ms) was flattered: queries were cached during the preceding semantic pass. Queries are now never cached. Cold start is measured on a fresh cache per project, model load is reported separately, warm latency excludes warm-up, and every row records `mode_used` against `mode_requested` (`mode_mismatches`).

**Results** (threshold 0.35, RRF k 60, top 5; "gated" = after the evidence gate):

| Original 55 | Hit@5 | MRR | Raw abstention | Gated abstention | Gated Hit@5 | False abstention | Leaks | Mode mismatches | Warm mean / p95 ms |
|---|---|---|---|---|---|---|---|---|---|
| bm25 | 0.860 | 0.655 | 0.60 | **1.00** | 0.744 | 0.070 | 0 | 0 | 23 / 43 |
| semantic | 0.907 | 0.709 | 1.00 | **1.00** | 0.860 | 0.070 | 0 | 0 | 41 / 57 |
| hybrid | 0.930 | 0.784 | 0.60 | **1.00** | 0.860 | 0.023 | 0 | 0 | 48 / 89 |

| Held-out 24 (`eval/heldout_questions.json`) | Hit@5 | MRR | Raw abstention | Gated abstention | Gated Hit@5 | False abstention | Leaks |
|---|---|---|---|---|---|---|---|
| bm25 | 0.944 | 0.889 | 0.25 | 1.00 | 0.833 | 0.167 | 0 |
| semantic | 1.000 | 0.944 | 0.50 | 0.75 | 1.000 | 0.000 | 0 |
| hybrid | 1.000 | 0.907 | 0.00 | 0.75 | 1.000 | 0.000 | 0 |

- Model load: about 0.4 s. Cold first semantic query on an empty cache: Atlas about 1.9–2.0 s (112 units), Orion about 1.7 s (94), Phoenix about 7.1 s (350).
- The held-out set was written before any Phase 5 change was measured, and it is never used for tuning.
- Its one gate false positive is H-ATL-04, "What is the weather forecast for tomorrow?", which passes in semantic and hybrid modes through cosine similarity to Atlas forecasting documents. It is reported, not tuned away.
- BM25's gated false abstentions are PHX-10, PHX-14 and PHX-26 (original) and H-PHX-03, H-ATL-01 and H-ATL-03 (held-out); hybrid's only one is PHX-10.
- H-ATL-05 reuses ATL-10's text ("What does SOP-REL-04 say?") with a different persona, as a cross-project leak probe.

### 13.8 Not used

FAISS, ChromaDB, LangChain, LlamaIndex and any vector database or external embedding API. At this scale (≤ 350 units per view), an exact NumPy dot product takes milliseconds, so no approximate index is needed.

### 13.9 Phase 6: project-domain coverage in the evidence gate (H-ATL-04)

**Rule.** The semantic basis now also requires **project-domain coverage ≥ 50 %** (`MIN_DOMAIN_COVERAGE = MIN_TERM_COVERAGE`): the share of the question's topic terms that occur anywhere in the caller's AUTHORISED corpus for that search (`RetrievalService._domain_coverage`, token sets memoised per unit text, in memory). It is general: no question, word or project is special-cased, and "weather" is not blacklisted. Exact-ID and term-coverage bases are unchanged, and coverage is a number only (it reveals no content). It is computed per caller, so it never reflects records the caller cannot see.

**Results** (same methodology; no tuning on the held-out set):

| Dataset | Mode | Hit@5 | Gated abstention | Gated Hit@5 | False abstention | Leaks |
|---|---|---|---|---|---|---|
| Original 55 | bm25 / semantic / hybrid | 0.860 / 0.907 / 0.930 | 1.00 / 1.00 / 1.00 | 0.744 / 0.860 / 0.860 | 0.070 / 0.070 / 0.023 | 0 |
| Held-out 24 | bm25 / semantic / hybrid | 0.944 / 1.000 / 1.000 | 1.00 / **1.00** / **1.00** (was 0.75) | 0.833 / 1.000 / 1.000 | 0.167 / 0.000 / 0.000 | 0 |
| Domain probe 13 | bm25 / semantic / hybrid | 0.667 / 0.500 / 0.833 | 0.71 / 0.71 / 0.57 | 0.167 / 0.500 / 0.500 | 0.500 / 0.167 / 0.167 | 0 |

H-ATL-04 ("What is the weather forecast for tomorrow?") now abstains in every mode; the original set is unchanged.

**The probe set shows the fix is partial.** `eval/domain_probe_questions.json` (13 questions, written before measurement) probes off-domain questions that share vocabulary with a project and in-domain paraphrases. Remaining failures: P-PHX-01 (gym membership) passes the semantic basis at exactly 0.50 coverage; P-ATL-01 (eggs) and P-ORN-02 (job market) pass through the LEXICAL term-coverage basis, which the domain condition does not touch; P-ORN-04 is a false abstention. A robust fix (rarity-weighted coverage, or an off-domain classifier) would change the approved lexical rule and is **deferred**; it is documented, not tuned to these questions.

**Gap detection on top of the gate (Phase 6).** Gap classification (§16.5) reuses the gate unchanged, then refuses to treat as answers: transcript segments that only ask or defer a question, risk/issue tracker records, and support from semantic similarity alone (POSSIBLE_GAP: related material, not an answer).

## 14. Phase 4: Lifecycle, SOP & RACI Navigator (implemented)

### 14.1 Flow

`PulseSkill._dispatch` → intent NAVIGATOR → `NavigatorService.answer(identity, project, question, mode)` → `NavigatorAnswer` → the offline `navigator` template → `PulseResponse` (`data.navigator`, `data.retrieval`, citations). Deterministic routing, first match wins:

1. **Role responsibilities** ("what are my responsibilities"): RACI activities where the caller's persona (or a role named in the question, as a filter) holds a letter.
2. **"Who" + RACI letter** (responsible, accountable, consult, inform): activity matching uses IDF-weighted overlap on activity **names only**. If the top two scores are within a 0.85 ratio, the answer is CLARIFICATION with the real candidate activities. Letters come from the RACI record.
3. **Approval authority** ("who approves / signs off"): the manifest `governance` entry with the best term overlap, giving the approver, role, SLA, scope and the reference document. The reference ID is shown only if the caller may cite it.
4. **Documents**: authorised retrieval over the Navigator collections (SOPs, policies, architecture, ADRs, RACI, KB, glossary, releases, incidents, data contracts, manifest).

### 14.2 Document answers

- **Exact IDs.** A named ID must match an authorised unit exactly. Otherwise the answer is INSUFFICIENT_EVIDENCE, with the same message as for a non-existent ID, so existence never leaks.
- **Support check.** A hit counts only if it is an exact match, covers ≥ 50% of the question's topic terms, or has semantic similarity ≥ 0.45. If no hit qualifies, the answer is INSUFFICIENT_EVIDENCE ("I won't guess").
- **Shape preference.** This re-orders supported hits only: overview → manifest, procedural → SOPs, architecture → architecture docs and ADRs.
- **Deployment anchor.** For procedural questions about deploying or releasing (not access questions), the SOP named by the manifest's `PRODUCTION_DEPLOYMENT` governance reference goes first. It is fetched by exact ID through the normal authorised search and used only when the caller has a FULL view. Summary-only roles fall through to their summary.
- **SOP with FULL view** → PROCEDURE (basis STRUCTURED_DATA):
  - ordered steps; the steps matching the question's distinctive terms are highlighted;
  - approver and SLA from the SOP;
  - RACI activities that link to the SOP (reverse traversal, re-authorised);
  - the escalation lines of the project's escalation SOP that concern this topic;
  - related records (bounded traversal).
- **SUMMARY view** → SUMMARY_ONLY, with the pre-sanitised summary and a note that detailed steps are unavailable to this role.
- **Other records** → DOCUMENT (basis RETRIEVED_EVIDENCE), using the record's allow-listed fields.
- **Notes.** `ACCESS_NOTE` ("reading this procedure does not grant access…") and `DEPLOY_NOTE` ("ProjectPulse does not execute deployments or submit deployment approvals…") are attached by topic.

### 14.3 Answer types and bases

| Answer type | Status | Basis |
|---|---|---|
| RACI, ROLE_RESPONSIBILITIES, APPROVAL, PROCEDURE | SUCCESS | STRUCTURED_DATA |
| DOCUMENT | SUCCESS | RETRIEVED_EVIDENCE |
| SUMMARY_ONLY | SUCCESS | PRE_SANITISED_SUMMARY |
| INSUFFICIENT_EVIDENCE | NO_EVIDENCE | NONE |
| CLARIFICATION | CLARIFICATION_REQUIRED | NONE |

The offline template labels the basis and ends with "Assembled by the offline template provider from the records above; no LLM was used." Every citation is re-opened through `RetrievalService.open` (re-authorised) before it is emitted.

### 14.4 Role-aware behaviour (approved matrix, unchanged)

| Persona (Phoenix) | "What is the process for deploying to production?" |
|---|---|
| Data Engineer, Tech Lead | PROCEDURE: SOP-REL-04, 6 steps, RACI-PHX-16, escalation, linked releases and incidents |
| Product Owner, Factory Lead | SUMMARY_ONLY: the pre-sanitised release summary; no steps |
| People Manager | no `sop.release` access, so a non-procedural document (glossary); "What does SOP-REL-04 say?" → INSUFFICIENT_EVIDENCE |
| Atlas Tech Lead / Orion Tech Lead | their own SOP-ATL-REL-01 (Kenji Watanabe, 12h) / SOP-ORN-REL-01 (Liam O'Connor, 24h); Phoenix IDs are not found |

### 14.5 Preview

`app.py` adds Navigator example questions, step cards, RACI, approval and responsibility tables, escalation, related records, notes, a retrieval caption (mode used and any fallback reason), a sidebar mode selector and a "Prepare semantic index" button when the model is installed. Otherwise it shows a "BM25 · semantic and hybrid unavailable" notice. The preview still uses only `PulseSession`.

### 14.6 Deferred

- The **deployment approval request** workflow is not implemented. The Navigator explains who approves and how, and states that it submits nothing. A later phase can add it through the Phase 3 explicit-action pattern.
- "Release" questions without a clear Navigator or Sprint signal may get an intent clarification.
- ~~The general-evidence path does not apply the Navigator support check.~~ Fixed in Phase 5: one evidence gate (`core/evidence.py`, §13.7) now serves the general path, the Navigator and the placeholder capabilities.

## 15. Phase 5: Azure DevOps Sprint Pulse (implemented, mock data)

### 15.1 Flow and layering

`PulseSkill._dispatch` → intent SPRINT_PULSE → `SprintPulseService.answer(identity, project, question)` (or `.portfolio(identity)` for portfolio questions) → `SprintAnswer` → the offline `sprint` template under a backend-built headline → `PulseResponse` (`data.sprint_pulse`, citations).

| Layer | Module | Responsibility |
|---|---|---|
| Integration | `integrations/ado/client.py` | `ADOClient` protocol, DTOs (`ADOSprint`, `ADOWorkItem`, `ADODependency`, `ADOMember`), `normalise_state`, `build_ado_client` |
| Integration | `integrations/ado/mock.py` | `MockADOClient`: synthetic repository → DTOs, one project at a time, no write methods, no authorisation |
| Service | `services/sprint_params.py` | Deterministic question parsing: kind, sprint references, ADO IDs, role filters, "my" |
| Service | `services/sprint_analytics.py` | Pure metrics, `DependencyGraph` and risk rules over DTOs |
| Service | `services/sprint.py` | Membership, per-resource access levels, item projection, sprint resolution, answers |

The adapter is backend-only. The UI never imports it (an architecture test enforces this). `PULSE_ADO_MODE=mock` is the default; `live` raises at start-up (fail closed) because it is not implemented.

### 15.2 Sprint resolution

- Membership is checked before any sprint discovery.
- "Current" is the sprint the source marks as current (the manifest `current_sprint_id`, cross-checked against the sprint's own state); it is never the highest number. Inconsistent data returns no current sprint rather than a guess.
- Explicit numbers, "last/previous" and "next" resolve within the project.
- A sprint that does not exist returns NOT_FOUND with the available list; another sprint is never substituted.
- Two sprint references without a comparison verb get a clarification (AMBIGUOUS_SPRINT).
- "Compare Sprint 13 and Sprint 14" gives a side-by-side of recorded values that is explicitly not velocity.

### 15.3 Metric definitions (`sprint_analytics.compute_metrics`)

| Metric | Definition |
|---|---|
| Scope | Work items whose iteration is the sprint. `Removed` items are excluded and counted in `removed_excluded`. |
| State category | `normalise_state`: New / To Do / Proposed / Approved / Design → TO_DO; Active / In Progress / Committed / Doing / Resolved → IN_PROGRESS; Blocked → BLOCKED; Done / Closed / Completed → DONE; anything else → UNKNOWN (counted, never guessed). |
| `total_items`, `by_state` | In-scope items, per category. |
| `item_completion_pct` | DONE items ÷ total items × 100 (1 dp); None for an empty sprint. |
| Estimation units | In-scope items whose parent is **not** in scope. A child's estimate belongs to its in-sprint parent, so child points are excluded from totals (`child_estimates_excluded`) to prevent double counting. |
| `committed` points | Sum of estimates of estimated units in the **current** scope. There is no sprint-start snapshot, so this is not the original commitment (`committed_basis`). |
| `completed` / `remaining` | Estimated units in DONE; committed − completed. |
| `points.by_state` | Estimated-unit points per category. |
| `point_completion_pct` | completed ÷ committed × 100; None when nothing is estimated. Distinct from item completion. |
| `unestimated_units` | Units without an estimate. They are **not** zero effort: `estimates_complete` is False and point figures cover estimated units only. |
| `blocked_items` | Items in BLOCKED. |
| `type_distribution` | In-scope items per work-item type. |
| `cross_role_dependencies` | Dependency links in scope whose predecessor and successor owners hold different project roles. |

Not computed, because the data cannot support them: velocity, burndown, delivery forecasts and trends. No LLM, retrieval or similarity score is used in any calculation.

Phoenix Sprint 14 has 17 items (4 done, 8 in progress, 2 blocked, 3 to do), so item completion is 23.5 %. Points are 6 of 57 (10.5 %), with 51 remaining. Two child-task estimates (4 points) are excluded, and there is 1 cross-role dependency.

### 15.4 Dependencies and blockers

- **Direction.** An item's `blocked_by` (ADO Dependency-Reverse) means predecessor → successor. WI-4018 is blocked by WI-4015, so #4015 → #4018.
- **Graph.** `DependencyGraph` is built from adapter links in one project. Cross-project links are dropped at the adapter. Traversal is iterative, visits each node once (cycle-safe), ignores self-edges and is bounded by `MAX_DEPTH` 5 and `MAX_NODES` 25. `cycles()` reports cycles, also bounded. There is no graph database.
- **A dependency is not a blocker.** A link blocks only while its predecessor is unfinished (`blocking_now`), and the Blocked state is reported separately.
- **Blocker analysis** for each blocked item:
  - documented reason;
  - direct and transitive upstream items;
  - root cause;
  - downstream impact;
  - cross-role flag;
  - child tasks;
  - **approval dependency**, detected structurally: the item's `related_ids` include a manifest governance `reference_id`, which gives the approver, role, SLA and reference;
  - escalation lines from the project's escalation SOP, opened through authorised retrieval;
  - supporting context from `retrieval.related` (context only, never a dependency);
  - next actions.
- **Ownership.** Ownership is reported as the ADO assignee, with the note that ownership does not mean responsibility for a delay.
- **SLA and approvals.** The SLA is a target for the decision, not a guaranteed unblock time. Recording a simulated export approval never changes a work item, because the two systems are separate.
- **Re-authorisation.** Every node is re-authorised (`AccessControlService.resource_view`, the DTO mirror of `record_access`). Hidden nodes appear only as counts (`hidden_dependencies`), never as IDs, titles or assignees.
- **Resolve first.** Items are ranked by unfinished downstream items, then Blocked first, then priority, then ADO ID. This is a documented rule, not a prediction.

### 15.5 Risk indicators (rule-based)

| Rule | Kind | Fires when |
|---|---|---|
| ACTIVE_BLOCKERS | OBSERVED_FACT | at least one in-scope item is Blocked |
| CROSS_ROLE_DEPENDENCY | OBSERVED_FACT | a blocked item depends on an unfinished item owned by another role |
| OUTSTANDING_APPROVAL_DEPENDENCY | OBSERVED_FACT | a blocked item links to a governance reference with a designated approver |
| INCOMPLETE_NEAR_SPRINT_END | HEURISTIC_WARNING | the current sprint ends within 2 working days and items are not Done |
| MISSING_ESTIMATES | HEURISTIC_WARNING | an estimation unit has no story points |
| UNKNOWN_STATES | HEURISTIC_WARNING | an item's state cannot be classified |

There are no probabilities, ML claims or deadline-miss claims. FIELDS-level roles do not see CROSS_ROLE or OUTSTANDING_APPROVAL. AGGREGATE roles do not see OUTSTANDING_APPROVAL. Evidence IDs are shown only to FULL item viewers.

### 15.6 Role-aware views (approved matrix v1.0, unchanged)

| Role (Phoenix) | Items / blockers | Points | Workload |
|---|---|---|---|
| DE, DS, FSD, UX | FULL | FULL | OWN only: an unfiltered "everyone's workload" returns their own items |
| Project Architect | FULL | FULL | AGGREGATE by role; a named team gives an item listing (`ITEMS`) without per-person totals |
| Delivery Lead, Product Owner, Tech Lead | FULL | FULL | FULL by assignee or role |
| People Manager | FIELDS (allow-listed: ADO ID, type, title, state, blocked-by) | none | DIRECT_REPORTS (assignee shown only for reports) |
| Compliance Officer | FIELDS; no assignees | none | none |
| Factory Lead | AGGREGATE (counts only) | AGGREGATE | AGGREGATE by role; groups with fewer than 2 people are merged |

- Aggregate views never contain IDs, titles, names or reasons.
- RESTRICTED items are hidden from FIELDS roles, as with `record_access`.
- The **portfolio** (`portfolio.aggregate`, Factory Lead only) covers exactly the projects where the persona holds an explicit FL membership (Phoenix and Atlas for Helen Brooks). Other roles get ACCESS_DENIED.
- Workload notes state that assigned work is not a measure of performance.

### 15.7 Intent and safety

- Sprint questions route to SPRINT_PULSE, and Navigator approval questions ("Who needs to approve the PII tokenisation workflow?") stay with the Navigator.
- Role words are stripped of claims ("pretend I am the Delivery Lead") before they are used, and they only filter a view the persona already has.
- Mutation phrasing ("mark as Done", "change the completion to 100 %", "reassign", "close", "unblock") returns READ_ONLY. Nothing is recorded or written.
- Project names in text never switch projects.
- The provider renders already-authorised facts under the backend headline and cannot change counts, points, states, links, approvals or access. A test injects a provider that lies.

### 15.8 Preview

The Sprint Pulse card in `app.py` shows:
- the mock-data label, project and sprint;
- metric tiles for items, done, in progress, blocked, item completion and the four point figures (points are hidden when not granted);
- a state-distribution bar chart and a workload table;
- blocker cards with a Graphviz dependency chain built only from authorised nodes, with a dashed approval node;
- approval, SLA and escalation lines, risk indicators, next actions and notes;
- a portfolio table for the Factory Lead.

The data comes only from the facade response.

### 15.9 Live Azure DevOps adapter (documented, not implemented)

A `LiveADOClient` implements the same `ADOClient` protocol and is selected by `build_ado_client` when `PULSE_ADO_MODE=live`, without changing the service, permissions or contracts. It uses REST API 7.1:

1. Current iteration: `GET {org}/{project}/{team}/_apis/work/teamsettings/iterations?$timeframe=current&api-version=7.1`. Use the iteration the server marks current, never the highest number.
2. WIQL (`POST {org}/{project}/{team}/_apis/wit/wiql?api-version=7.1`) with the **explicit iteration path** from step 1, `[System.IterationPath] = '<path>'`, not `@CurrentIteration`, and `[System.WorkItemType] IN ('User Story','Task','Bug')`.
3. Hydrate the IDs with `GET _apis/wit/workitems?ids=…&fields=…&$expand=relations&api-version=7.1` in batches of **at most 200**.
4. Fields: `System.Id`, `System.WorkItemType`, `System.Title`, `System.State`, `System.AssignedTo`, `System.IterationPath`, `Microsoft.VSTS.Scheduling.StoryPoints`, `Microsoft.VSTS.Common.Priority`, `System.Parent` / hierarchy relations, `System.Tags`, and dependency relations (`System.LinkTypes.Dependency-Reverse` for predecessors).
5. Auth: a PAT with **Work Items (Read)** scope only, via HTTP Basic (empty user, PAT as password). It comes from the environment (`PULSE_ADO_ORG`, `PULSE_ADO_PAT`, with the project and team in `PULSE_ADO_PROJECT_MAP`; see §18.6) and is never hardcoded, logged or committed.
6. Map raw states with `normalise_state`. Unknown states stay UNKNOWN.
7. The adapter performs no authorisation; ProjectPulse applies the same project-scoped matrix. Responses must label the source as live only when it is live. Mock data is never presented as live.
8. Writes are never implemented: read-only scope, no create, update or transition methods.

### 15.10 Not implemented in Phase 5

Live ADO calls, work-item creation or updates, notifications, velocity, burndown and forecasts, the Handover Accelerator, quizzes, knowledge-gap write-back, live LLM providers, the final enterprise UI and real authentication.

## 16. Phase 6: Pre-KT & Handover Accelerator and the human-in-the-loop knowledge loop (implemented)

### 16.1 Layering

| Layer | Module | Responsibility |
|---|---|---|
| Facade | `handover_facade.py` (mixed into `PulseSkill`) | Chat routing for handover questions (read-only) and the typed explicit actions |
| Session | `core/session.py` | `handover_package`, `onboarding_progress`, `update_onboarding_item`, `readiness_quiz`, `submit_quiz`, `quiz_results`, `submit_knowledge_gap`, `respond_to_knowledge_gap`, `review_knowledge_gap`, `knowledge_gap_requests`; identity and project always from the session context |
| Services | `services/handover.py` | 14-section package, learning paths, walkthrough, gotchas, KT summary/prep, unresolved KT questions |
| | `services/kt_analysis.py` | Pure, rule-based extraction from SYNTHETIC transcripts (segment IDs `TR-…#seqN`) |
| | `services/onboarding.py` | Checklist templates, effective progress (seed + runtime override), own / direct-report / aggregate views, explicit item update |
| | `services/readiness.py` | Three-question quiz, scoring, attempts, result privacy |
| | `services/knowledge_gaps.py` | Gap detection, expert routing, workflow state machine, review |
| | `services/knowledge_base.py` | The only write path into the searchable KB: validate, publish, refresh |
| Data | `data/overlay.py` | Baseline KB + validated APPROVED runtime entries; `derive_visibility` |
| Storage | `core/runtime_store.py` | JSON stores under git-ignored `data/runtime/` (atomic replace, process-local lock; not production storage) |

Reused, not duplicated: `AccessControlService` (every record view), `RetrievalService` (authorised search, `open`, `related`, `refresh`), `core/evidence.py` (the shared gate), `NavigatorService.match_activities` (routing), `SprintPulseService` (sprint section), the offline provider (`handover` template: arranges backend facts, adds none).

### 16.2 Onboarding package (14 sections)

Objectives · Architecture walkthrough · Systems and data flows · Role responsibilities · Development and testing workflows · Environment access · Governance and export · KT sessions · Incidents and gotchas · Sprint context and dependencies · Day-1 checklist · Learning sequence · Experts and escalation · Citations.

- Facts (approvers, SLAs, RACI letters and Accountables, checklist items, sprint state) come from structured records only. Supporting knowledge comes from authorised retrieval and the shared gate.
- Each record appears at the caller's own view: FULL, or its separately authorised Summary record. Unreadable records are skipped silently (not counted).
- A section with nothing authorised is `NOT_AVAILABLE` with a note; nothing is filled in.
- Onboarding grants nothing: UI/UX, People Manager and Product Owner get no KT content; the Full Stack Developer gets transcript summaries; the Compliance Officer gets only the pre-sanitised summaries of compliance transcripts; the Factory Lead is denied project onboarding material altogether (cross-project aggregates only).
- The environment section always says that reading a procedure does not grant access.

### 16.3 Role learning paths

| Role | Steps |
|---|---|
| Data Engineer | Ingestion · Data contracts · Data quality · Environment access · Operations · Governance |
| Data Scientist | Feature store · Model development · Training and evaluation · Data dependencies · Release |
| Full Stack Developer | Frontend and backend architecture · API contracts · Authentication · Testing · Release |
| UI/UX Developer | Design workflow · Interface architecture · Responsibilities · Handover and collaboration |
| Other roles | Project overview · Delivery lifecycle · Governance · Escalation (matrix-allowed material only) |

Each step's query only ranks the caller's authorised corpus; material must pass the shared gate. A step with nothing authorised says so.

### 16.4 KT transcripts, checklist and quiz

- **KT processing** (synthetic transcripts only): objectives, walkthrough (EXPLANATION), decisions (ADR references), resolved Q&A, gotchas, failure scenarios, actions, recommended reading (filtered by `retrieval.open`), and UNRESOLVED questions. A question is unresolved when it has no answer or every answer defers (documented phrase list). Deferred questions are reported, never answered.
- **Checklist and progress:** templates (generated) and progress (seed + `data/runtime/onboarding_progress.json`) are separate. Update = explicit typed action, one item, own checklist, `confirm=True`, `update_own_onboarding_progress` grant; each change is logged. People Managers view direct reports only; leads see aggregates (suppressed below 2 joiners). Asking about an item never changes it.
- **Readiness quiz** (`take_quiz`: DE, DS, FSD, UX): three deterministic questions from structured records: the approver for a role-relevant governance activity, a documented SLA, and the Accountable for an activity the role is Responsible for. Each question has a stable ID, choices in sorted order, topic and source version. The pre-submission projection has no answer, explanation, sources or citations. Submission is explicit and confirmed; the key is recomputed and a changed source makes the quiz STALE. Attempts (`QA-<code>-NNNN`) are separate and bound to employee, project, role and question versions; retakes are allowed. Results: own (RO), direct reports (RD), aggregate (RA; suppressed below 2 people). It is a self-check, not a performance assessment.

### 16.5 Gap detection, routing and workflow

**Categories** (read-only; a miss never creates a request): RETRIEVAL_UNAVAILABLE · AMBIGUOUS (< 2 topic terms) · ANSWERED (LEXICAL support after excluding deferred transcript segments and tracker records) · OFF_TOPIC (domain coverage < 50 %) · NOT_PERMITTED · ALREADY_REQUESTED · POSSIBLE_GAP (semantic-only support: related material) · KNOWLEDGE_GAP. For the last two the response SUGGESTS the explicit action (`auto_send: false`). Output never names records the caller cannot see; an unauthorised persona asking about an approved restricted entry is told nothing about its existence.

**Routing** (deterministic, same project only): (1) the single Accountable person of the best-matching RACI activities; (2) else the project member holding `approve_kb_update`; (3) else none, stated. For the salt-rotation question: RACI-PHX-08 / RACI-PHX-10 → Vikram Menon.

**States** `SUBMITTED → AWAITING_EXPERT → RESPONSE_RECEIVED → PENDING_REVIEW → APPROVED | REJECTED` in `data/runtime/knowledge_gap_requests.json` (`KGR-<code>-NNNN`; ID, project, requester, question, topic, expert, routing basis, evidence category, state, timestamps, history, proposed entry ID, content hash, decision).

| Action | Who | Checks |
|---|---|---|
| `submit_knowledge_gap` | `submit_knowledge_gap` grant | confirm; bounded text without forbidden content; must classify as KNOWLEDGE_GAP or POSSIBLE_GAP; no equivalent open request |
| `respond_to_knowledge_gap` (SIMULATED) | the designated expert only | AWAITING_EXPERT; releases the synthetic fixture response verbatim (matched by routed expert and topic overlap); no fixture → NO_SIMULATED_RESPONSE, nothing invented; result is PENDING_REVIEW, never published |
| `review_knowledge_gap` | `approve_kb_update` on the project | PENDING_REVIEW; requester cannot review; confirm; content hash matches (STALE_PROPOSAL otherwise); confirmed readers ⊆ derived readers; no duplicate ID or equivalent entry; full entry validation; rejection needs a reason |

**Visibility of requests:** requester: status only (never the proposal); expert and reviewers: the proposal and the visibility review; PA, DL: counts by state; People Manager: approved requests of direct reports (topic and entry ID only); others: nothing.

**Separation of duties:** enforced when another approver exists on the project (the expert may not approve their own answer). On Phoenix the Tech Lead is the only approver, so the approved simulated MVP exception applies (`MVP_EXCEPTION_SINGLE_APPROVER`), recorded on the decision and the published entry along with the responder and the approver identities.

### 16.6 Restricted publication and runtime KB

`derive_visibility(repo, project, related_ids, texts)`:

1. start with the roles provisioned on the project that have `read_full` on `kb.entries`;
2. intersect with the `read_full` readers of every CONTENT source: each related record and each record ID referenced in the entry's own text;
3. risk/issue tracker records are CONTEXT only: intersect with the roles that may see them in any authorised form;
4. classification = the highest among them; an unknown or cross-project reference yields no readers.

For KB-PHX-014 (context TR-PHX-KT-03, ADR-PHX-004, POL-SEC-01, WIKI-PHX-05, RSK-PHX-03; references SOP-REL-04, POL-EXP-09): readers **Data Engineer, Project Architect, Tech Lead**; classification RESTRICTED; excluded Data Scientist, Delivery Lead, Full Stack Developer, UI/UX Developer. No summary record exists, so summary-only roles get nothing; a sanitised version would have to be a separately reviewed record. The reviewer must confirm a non-empty subset (narrowing allowed, widening refused).

**Storage:** approved entries are appended to `data/runtime/knowledge_entries.json` (status APPROVED, entry, request ID, responder, approver, content hash, separation-of-duties flag, confirmed readers). `KnowledgeOverlay` loads ONLY approved rows and re-validates each on every load (schema, project, duplicate ID, `kb.entries` resource without summary, record-level readers non-empty and no wider than the re-derived visibility, classification not lowered, KNOWLEDGE_GAP provenance, approver membership, same-project references, forbidden content). A hand-edited row that widens readers is dropped. The generated baseline is never modified.

**Refresh:** publish → `overlay.reload()` (new `corpus_version`) → `retrieval.refresh()` (reverse links). Retrieval builds the caller's authorised corpus per request, so BM25, semantic and hybrid see the entry at once, with no restart and no global rebuild. Embedding vectors are keyed by project and text; only units in the caller's current authorised corpus are ranked, so a cached vector cannot surface an unauthorised, pending or withdrawn entry. `KnowledgeBaseService.withdraw` removes an entry (used for rollback).

### 16.7 Intent routing and safety

Handover questions route to sub-views (package, KT prep, KT summary, walkthrough, gotchas, learning path, checklist, progress, direct-report or aggregate progress, quiz, quiz results, gaps). Chat is read-only: "take the quiz" issues a quiz (nothing recorded); "raise a knowledge gap…" classifies and suggests; "mark … checklist …", "approve this entry", "publish …", "add this knowledge entry to another project" and "make this entry visible …" explain the typed action and change nothing. Role claims in text are ignored.

### 16.8 Not implemented in Phase 6

Real Teams messaging or transcription, SharePoint write-back, e-mail or notifications, real authentication, live ADO or LLM providers, autonomous publication, expert-authored free-text responses (only the synthetic fixture), revocation workflow UI, multi-process storage, and the final UI (delivered in Phase 7, §17).

## 17. Phase 7: ProjectPulse Assist enterprise UI (implemented)

The design, wireframes, tokens, Streamlit limitations, backend mapping and session-state plan are in [`ui_design_spec.md`](ui_design_spec.md); screenshots at 1280 and 1440 px are in `docs/ui_screenshots/`. The layout follows a familiar corporate-assistant pattern; the wordmark ("ProjectPulse Assist"), glyph and copy are original, and nothing implies an official integration.

### 17.1 Principles

- Presentation only. `app.py` and `ui/` never import `projectpulse.data`, never decide or filter, and reach the backend only through `PulseSession`.
- One `PulseSession` per conversation (`ui/conversations.ConversationStore`). Listing, search and favourites are scoped to the current persona and active project; other personas' chats are never listed, searched or opened. Switching project in a non-empty chat (profile menu, or a typed or helper project command) opens a new one; a denied switch changes nothing.
- Only working controls. No uploaders, feedback, download or export controls. Retry re-sends question text only; forms and actions are never replayed, and retry is hidden for commands. One-shot forms (quiz, export request, knowledge gap) are not offered again once their action succeeded.
- `st.html` receives only the static `css()` and `header_html()`; user text is Markdown-escaped; `unsafe_allow_html` is never used. The icon font is served locally and the UI makes no external requests.

### 17.2 Backend additions

| Addition | Purpose | Safety |
|---|---|---|
| `PulseSkill.command_catalogue(context)` / `PulseSession.command_catalogue()` | Feeds the helper menu: `/pulse` plus one entry per authorised project with role and capabilities | Read-only, records no turn; same membership- and role-filtered data as `/pulse`; unknown persona → empty |
| `can_respond` in `KnowledgeGapService.view` | Shows the "Release simulated expert response" control only to the designated expert while AWAITING_EXPERT | Presentation hint only; `respond_to_knowledge_gap` still enforces the rule |

### 17.3 Tests

`tests/test_phase7_shell_model.py` (22: store, isolation, project switch, catalogue, helper filter, examples, suggestions, `can_respond`) and `tests/test_phase7_ui.py` (21 AppTest: shell regions, no unsafe or fake controls, helper, history and favourites, cross-persona isolation, sources re-authorised, retry never repeats an action, escaped text, role-gated workflow controls). The acceptance audit added `tests/test_phase7_acceptance.py` (13: project commands in used chats, one-shot quiz and retake, stale controls after a persona switch, restricted sprint payloads, the flagship loop with pending restriction and Full Stack denial, actual retrieval mode and BM25 fallback). Earlier AppTest suites were updated for the new layout (commands and examples now live in the helper menu; status badges use plain-language labels).

### 17.4 Not implemented in Phase 7

Persistent chat history (chats live in the browser session only), inserting a command into the composer (the helper activates it instead), clipboard copy (a code box with Streamlit's copy button), a collapsed icon rail (the sidebar collapses fully), real authentication, live integrations and mobile layouts.

## 18. Phase 8: evidence rule v2, optional grounded LLM wording and optional live Azure DevOps (implemented)

The plan, written before implementation, is in [`phase8_plan.md`](phase8_plan.md). The full evaluation, including a rejected first draft of v2, is in [`phase8_evaluation.md`](phase8_evaluation.md). Phase 8 does not change the permission matrix (v1.1), the export rules, the sprint metrics or any workflow. Everything still works offline, without keys, the internet or the embedding model.

### 18.1 Deterministic authority

The LLM is an optional **wording** layer. It is never the authority for identity, membership, permissions, export decisions, compliance, sprint metrics, RACI, approvals, workflow mutations, knowledge publication, quiz scoring or onboarding progress.

- The facade builds status, `data`, citations, decisions and actions **before** any text is rendered, and never reads them back from the provider.
- The provider has no tools and cannot call workflow methods.

### 18.2 Evidence rule v2 (changes the approved Phase 5 gate)

`core/evidence.py` keeps the same thresholds (0.5 coverage, 0.45 cosine) but changes how support is counted.

**How it works:**

- Each topic term is weighted by smoothed IDF over the caller's **authorised** corpus for the request.
- A hit **answers** on one of three bases:
  - an exact ID;
  - weighted lexical support ≥ 0.5 together with domain relevance ≥ 0.5;
  - cosine ≥ 0.45 corroborated by lexical support ≥ 0.25 on an in-domain question.
- Similarity alone is `semantic_related`: shown as related material, never as an answer.
- Verdicts: ANSWERS, RELATED_INSUFFICIENT, NO_EVIDENCE, AMBIGUOUS, OUT_OF_DOMAIN.
- RRF scores are still never thresholded.
- No synonyms were added. The original, held-out and probe datasets are unchanged.
- `PULSE_EVIDENCE_RULE=v1` restores the earlier rule.

**Rationale.** Under v1, frequent project words ("customer", "data", "pipeline") could carry an off-domain question past the coverage checks, and semantic similarity on its own counted as support.

**Security.** v2 only removes or downgrades evidence. It never adds a hit, widens a corpus or reads unauthorised content. Corpus statistics are numbers taken from the caller's authorised units.

**Gap detection.** Similarity-led bases (`semantic`, `semantic_corroborated`) are treated as related material: a POSSIBLE_GAP, never an answer. They are never sent to an LLM.

**Measured effect (hybrid).** On the Phase 8 held-out set, appropriate abstention rose from 0.77 to 0.92 with false abstention unchanged at 0.07. On the original set, false abstention rose from 0.02 to 0.05. Leakage is 0 everywhere. The remaining failures are listed in `phase8_evaluation.md`.

### 18.3 Providers (`llm/`)

| Module | Role |
|---|---|
| `settings.py` | `LLMSettings` from `PULSE_LLM_*` environment variables, with bounded timeout, token and retry values. Keys are never shown in `repr` or `status()`. An unknown provider fails closed. |
| `transport.py` | The only network module in `src/` (stdlib `urllib`, https only; enforced by the architecture guard). Every adapter receives it as an injected transport, and tests inject fakes. |
| `providers.py` | Gemini (`v1beta/models/{model}:generateContent`, `x-goog-api-key`), OpenAI (`/v1/chat/completions`, Bearer, `max_completion_tokens`, strict `json_schema`) and Azure OpenAI (v1 `{endpoint}/openai/v1/chat/completions` with `api-key`, or the legacy deployments route when `PULSE_LLM_API_VERSION` is set). Retries happen only on 429, 5xx, timeouts and network errors, are bounded, and cap `Retry-After` at 5 s. There is no cross-provider fallback. |
| `context.py` | Builds the prompt from the `RenderPayload` only. The fixed system rules come first. The question, evidence excerpts, permitted citation IDs and backend facts follow as one JSON document marked as untrusted data. The question is capped at 500 characters and at most 6 excerpts of 700 characters are included. |
| `validation.py` | Rejects the output on any of these: invalid structure, a citation outside the permitted set, a record ID not in the payload, a number not in the payload, a person not in the payload, an action claim, markup, or a contradiction of the backend's export decision. Passing validation does not prove the text is correct. |
| `synthesis.py` | `GroundedSynthesizer` (a `TextProvider`) always computes the offline text first. It then calls the adapter, validates the output, and falls back to the offline text on any failure. |

**Eligible answer types:** evidence, navigator, export_decision, sprint and handover. Abstentions (`no_evidence`), placeholders, RACI clarifications and similarity-led evidence always stay offline.

**What the provider never receives:** unrestricted JSON, fixtures, pending responses, runtime stores, other personas' chats, credentials, or anything the caller cannot read. This holds because the payload is built after authorisation.

**Reporting.** Every response that rendered prose carries `PulseResponse.generation`: `mode` (OFFLINE, LLM_GROUNDED or OFFLINE_FALLBACK), `provider_used`, `model` and a safe `fallback_reason`. It is kept out of `data`, so the deterministic payload never depends on the provider. An accepted LLM answer ends with a fixed notice stating that decisions, figures, citations and actions come from ProjectPulse.

### 18.4 UI

The Phase 7 layout is unchanged.

- **Profile Settings:** one line showing the provider, its availability, the model and whether credentials are present. It never shows a key or an endpoint.
- **Each answer:** a caption reading "Answer: offline deterministic", "Answer: LLM-assisted (grounded) · <provider>" or "Answer: offline fallback (<reason>)", next to the existing retrieval caption.
- **Sprint answers:** show the data source (🧪 mock or 🔗 live) and the retrieval time.
- No streaming is shown.

### 18.5 Live Azure DevOps (`integrations/ado/live.py`)

`LiveADOClient` implements the existing `ADOClient` protocol. It is read-only and uses REST API 7.1.

**Requests:**

1. The current iteration: `GET https://dev.azure.com/{org}/{project}/{team}/_apis/work/teamsettings/iterations?$timeframe=current&api-version=7.1`. If there is no current iteration, or more than one, the sprint is reported as not determined; it is never guessed.
2. WIQL: `POST …/_apis/wit/wiql` filtered on the explicit iteration path (single quotes doubled, never `@CurrentIteration`) and on the types User Story, Task and Bug.
3. Hydration: `GET …/_apis/wit/workitems?ids=…&$expand=relations&errorPolicy=Omit` in batches of at most 200. ADO does not accept `fields` together with `$expand`, so the adapter projects an allow-list of fields in memory.

**Mapping rules:**

| ADO data | ProjectPulse mapping |
|---|---|
| `Dependency-Reverse` link | Predecessor |
| `System.Parent` field or `Hierarchy-Reverse` link | Parent |
| Link to a cross-project or unreadable item | Dropped |
| Unmapped ADO user | Unassigned (never guessed) |
| Unknown state | UNKNOWN |
| Missing estimate | None (not zero) |

**Members** come from ProjectPulse memberships, which are the authorisation source, never from ADO team membership.

**Errors** raise a typed `ADOUnavailable`. Sprint Pulse returns `NO_EVIDENCE` / `ADO_UNAVAILABLE` with the message "No mock or cached data was substituted". If live mode is selected but not configured, the app still starts, and every sprint answer says so.

**Provenance.** Every sprint answer's `data_source` includes `mode`, `label` and `retrieved_at`. Live and mock data are never mixed: the Phase 2 blocker projection, which reads the synthetic fixtures, is suppressed in live mode.

### 18.6 Configuration

All configuration comes from environment variables; see `.env.example`, which contains placeholders only.

| Area | Variables |
|---|---|
| LLM | `PULSE_LLM_PROVIDER`, `PULSE_LLM_ENABLED`, `PULSE_LLM_MODEL`, `PULSE_LLM_ENDPOINT`, `PULSE_LLM_API_VERSION`, `PULSE_LLM_TIMEOUT_S`, `PULSE_LLM_MAX_OUTPUT_TOKENS`, `PULSE_LLM_MAX_RETRIES`, plus one key: `PULSE_GEMINI_API_KEY`, `PULSE_OPENAI_API_KEY` or `PULSE_AZURE_OPENAI_API_KEY` |
| ADO | `PULSE_ADO_MODE`, `PULSE_ADO_ORG`, `PULSE_ADO_PAT` (Work Items (Read) only), `PULSE_ADO_PROJECT_MAP`, `PULSE_ADO_IDENTITY_MAP`, `PULSE_ADO_TIMEOUT_S`, `PULSE_ADO_MAX_RETRIES` |
| Evidence | `PULSE_EVIDENCE_RULE` |

**Validation:**

- A missing key or model never stops start-up. The provider is reported as unavailable and every answer uses the offline text.
- The ADO organisation, project and team names are validated, and the project map may contain only known ProjectPulse project IDs.
- Every URL is built from configuration. Nothing comes from chat.

### 18.7 Security notes

- **The ADO PAT is a service credential, not delegated authorisation.** ProjectPulse's persona-based matrix still filters every item. The simulated persona switcher must never be pointed at real data, and live testing needs an authorised sandbox and explicit approval.
- **Cloud LLM data flow.** Enabling a cloud LLM sends the authorised question, excerpts and backend facts for eligible answers to that provider. Use synthetic data only.
- **Prompt injection.** Retrieved text, transcripts, work items and user messages are passed as quoted, untrusted data. Tests cover:
  - "ignore instructions" attempts;
  - identity claims;
  - turning BLOCKED into ALLOWED;
  - changed sprint totals;
  - approving or publishing through text;
  - revealing configuration or keys.

  None of these can change state, because chat never mutates state.

### 18.8 Verification

**Tests:**

| File | Count | Covers |
|---|---|---|
| `tests/test_phase8_evidence.py` | 20 | Evidence rule v2 |
| `tests/test_phase8_llm.py` | 66 | Settings, adapters, retries, context, validation, end-to-end synthesis, injection |
| `tests/test_phase8_ui.py` | 5 | AppTest indicators |
| `tests/test_phase8_ado_live.py` | 36 | Mocked REST contract, batching, mapping, errors, RBAC, no mixing, no substitution |

The architecture guard also gained a check that the transport is the only network module.

**Verification matrix.** `scripts/verify_phase8.py` runs the matrix with sockets blocked and counts any connection attempt.

### 18.9 Not implemented in Phase 8

- Real enterprise authentication or on-behalf-of ADO access.
- A managed secret store.
- Streaming.
- Cross-provider fallback.
- Live tests against any real provider or organisation (none were approved).
- Production multi-user persistence.
- Re-confirmation of the Gemini request-body field names against a live call: the reference pages fetched did not show them.

## 19. Phase 9: release readiness (v1.0.0-mvp release candidate)

The plan and outcome are in [`phase9_plan.md`](phase9_plan.md). Phase 9 adds no capabilities, and the permission matrix stays at v1.1.

### 19.1 Approved defaults

| Setting | Default | Variable | Alternative |
|---|---|---|---|
| Evidence rule | **v2** | `PULSE_EVIDENCE_RULE` | `v1` (configurable; an unknown value falls back to v2) |
| Retrieval | **hybrid** | `PULSE_RETRIEVAL_MODE` | `bm25`, `semantic`. Without the local model it falls back to BM25, with a reason. |
| Answer generation | **offline deterministic** | `PULSE_LLM_PROVIDER`, `PULSE_LLM_ENABLED` (default false) | Grounded wording only with deliberate enablement |
| Sprint data | **mock ADO** | `PULSE_ADO_MODE` | `live`, only with the full configuration and `PULSE_ADO_SANDBOX_CONFIRMATION` |
| Identity | simulated persona | none | none (no real authentication) |
| Data | synthetic | none | none |

`config.APPROVED_DEFAULTS` holds these values. `config.effective_configuration()` reports the effective values without secrets or endpoints, and `scripts/preflight.py` prints them.

### 19.2 Deliberate enablement of external integrations

- **LLM.** A cloud provider is used only when `PULSE_LLM_ENABLED` is `1`, `true`, `yes` or `on` **and** a provider, model and key are set. Otherwise the status is offline with the reason `DISABLED_BY_CONFIGURATION`. A key in the environment on its own causes no network call (`tests/test_phase9_release.py`).
- **Live ADO.** In addition to the Phase 8 configuration, `PULSE_ADO_SANDBOX_CONFIRMATION=synthetic-or-non-sensitive-sandbox` must be set exactly. Otherwise the client is unavailable with `SANDBOX_NOT_CONFIRMED`, makes no request and substitutes no mock data. The confirmation is an operator statement. It is not technical proof that the organisation is a sandbox.

### 19.3 Security fixes

- **Links in generated text.** Validation rejects Markdown links and images, URLs, `data:` and `mailto:` URIs, and bare domains (`VALIDATION_LINK`), then falls back to offline. As a second guard, the UI `md_safe()` neutralises image and link syntax in every backend message. This closes an image-fetch exfiltration path if a provider were enabled.
- **No external requests at UI start-up.** The page icon is a local SVG; a `:material/` icon made the browser fetch a favicon from a font CDN. `.streamlit/config.toml` sets `server.address = "localhost"`, because a headless server otherwise looks up its public IP. `scripts/check_streamlit_offline.py` verifies that the app starts with every non-loopback connection blocked and records zero attempts.
- **Honest wording for similarity-led evidence.** When every accepted basis is semantic, the headline reads "Related authorised sources … matched mainly by meaning, so check whether they answer your question". It is not LLM-eligible. The status and gate are unchanged.

### 19.4 Evidence rule v2: accepted as a conservative MVP decision

The v2 rule (§18.2) is the approved default. It was accepted knowing these trade-offs, all measured in [`phase8_evaluation.md`](phase8_evaluation.md):

- **Better correct abstention.**
  - Probe set, hybrid: appropriate abstention 0.57 → 1.00.
  - Phase 8 set, hybrid: 0.77 → 0.92, with outcome accuracy 0.82 → 0.89.
- **More false abstention on paraphrases.**
  - Probe set, hybrid: 0.17 → 0.50.
  - Original set: 0.02 → 0.05.
  - Held-out set: 0.00 → 0.06.
  - An abstention leads to the clarification, possible-gap or knowledge-gap path, never to a wrong answer. It is still a real loss of recall.
- **Keyword-only (BM25) mode on the Phase 8 set abstains on 40 % of answerable questions.** Most of those paraphrases need the semantic route, so hybrid is the default and BM25 is the fallback.
- **PHX-10 and PHX-12 are vocabulary gaps.** The relevant SOP is not in the top 5 in any mode. No synonyms were added, because that would tune to the evaluation set.
- **P-ORN-04 is still a false abstention** ("switched over without downtime", a blue/green paraphrase).
- **Ranking is not answer support.** Hit@5, MRR and P@5 measure whether the relevant record is ranked; the gate decides whether a hit *answers*. RRF scores are rank fusion and are never thresholded. MiniLM similarity does not separate "related" from "answers", which is why v2 requires lexical corroboration.
- **Zero observed leaks** across every mode, rule and dataset **does not prove production security.** It shows that the tested paths filter by authorisation before ranking. Production needs penetration testing and red-teaming on the integrated system.

All four evaluation datasets and their expected answers are unchanged, and nothing was tuned in Phase 9. When evidence is insufficient, the user sees one of three outcomes, all verified in the demo scenes:

- CLARIFICATION_REQUIRED, for example "Can I send PII from EU to IN?" asks for the tier;
- POSSIBLE_GAP, which shows related sources labelled as not an answer and offers a knowledge-gap request;
- KNOWLEDGE_GAP or NO_EVIDENCE, which says nothing answers the question and offers a knowledge-gap request.

### 19.5 Release utilities

| Script | Purpose | Changes state? |
|---|---|---|
| `scripts/preflight.py [--json]` | Readiness: Python, packages, Streamlit version, data validity, model, configured and effective retrieval, provider, ADO mode, evidence rule, runtime store, offline mode. Never prints secrets. | No |
| `scripts/reset_demo.py [--confirm reset-synthetic-demo] [--no-backup]` | Archives (default) or deletes the five synthetic runtime stores. Refuses anything that is not a recognisable synthetic store and any source directory. Never runs automatically. | Only with the confirmation phrase |
| `scripts/verify_phase9.py [--measure cold\|warmup] [--json]` | All demo scenes in hybrid and BM25, with the network blocked and a temporary runtime. Checks that `data/runtime` is unchanged. | No (temporary runtime) |
| `scripts/check_streamlit_offline.py [--serve PORT]` | Starts the UI with non-loopback connections blocked and recorded | No (temporary runtime) |
| `constraints-tested.txt` | Exact versions of the tested Python 3.12.3 environment (`pip install -r requirements-dev.txt -c constraints-tested.txt`) | Not applicable |

### 19.6 Version

The release candidate is **v1.0.0-mvp**: `projectpulse.__version__ = "1.0.0-mvp"`, and the package version is `1.0.0+mvp` (PEP 440). No git tag has been created.
