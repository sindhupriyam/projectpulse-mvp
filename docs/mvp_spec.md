# ProjectPulse: MVP Specification

| | |
|---|---|
| Version | 0.2 (Phase 1) |
| Status | Architecture approved. RBAC decisions A1–A13 applied. **Permission matrix v0.2 awaits final sign-off before Phase 2 enforcement.** |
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
│ UI layer (Streamlit): app.py + ui/                          │
│  sidebar: history/search/favourites, project + role switch  │
│  chat, composer, /pulse discovery, status cards, citations  │
└──────────────────────────┬──────────────────────────────────┘
                           │ one entry point only
┌──────────────────────────▼──────────────────────────────────┐
│ Skill facade: PulseSkill.handle(command, query, ctx)        │
│  → typed PulseResponse (text, cards, citations, decision)   │
│  This is the future enterprise /pulse integration surface.  │
└──────────────────────────┬──────────────────────────────────┘
┌──────────────────────────▼──────────────────────────────────┐
│ Service layer (pure Python, no Streamlit imports)           │
│  core/: command_router · project_context · access_control   │
│         retrieval · intent_router              (Phase 2)    │
│  services/: navigator · compliance · sprint_pulse · handover│
│  llm/: provider interface; OfflineTemplateProvider default  │
└──────────────────────────┬──────────────────────────────────┘
┌──────────────────────────▼──────────────────────────────────┐
│ Data layer (Phase 1, INTERNAL, UNFILTERED)                  │
│  models.py · data/schema · loader · validation · repository │
│  over data/global, data/projects/<slug>, data/fixtures      │
├─────────────────────────────────────────────────────────────┤
│ Integration layer: integrations/ado/                        │
│  MockAdoClient (default) · LiveAdoClient (optional)         │
└─────────────────────────────────────────────────────────────┘
```

### 3.1 Request flow (Phase 2+)

1. **Command routing.** `/pulse` lists the projects the current persona is a member of. `/pulse_project_N` selects one.
2. **Membership gate (deny by default).** The persona must hold a membership on the project, with a role the project provisions. Otherwise the request is refused and **nothing is retrieved**.
3. **Intent routing.** Deterministic keyword and command rules choose a capability.
4. **Authorised retrieval.** Candidates are the project's records whose `access.resource` grants the persona's role a read action:
   - `read_full`: the record itself
   - `read_summary`: the pre-sanitised `Summary` record (`access.summary_id`) or only the resource's allow-listed fields. The raw record is never passed on.
   - `read_own` / `read_direct_reports` / `read_aggregate`: filtered or aggregated by the service; no document text.
5. **Capability service.** Produces structured results. For compliance, the `Decision` is computed from `export_rules` first and frozen.
6. **Rendering.** The LLM provider (offline templates by default) receives only authorised content and the read-only decision.
7. **Response.** `PulseResponse` with cards and citations built from each record's `source` metadata.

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
├── app.py                         Streamlit placeholder (Phase 0)
├── pyproject.toml  requirements.txt  requirements-dev.txt  .env.example  .gitignore
├── .streamlit/config.toml         telemetry off
├── README.md  CLAUDE.md
├── docs/  mvp_spec.md  handoff.md
├── src/projectpulse/
│   ├── models.py                  typed domain models (frozen dataclasses)
│   ├── data/  schema.py  loader.py  validation.py  repository.py  paths.py
│   ├── core/  services/  llm/  integrations/ado/     (empty until later phases)
├── ui/                            (Phase 7)
├── data/                          GENERATED, do not edit by hand
│   ├── global/    roles · employees · personas · permission_matrix
│   ├── projects/  phoenix/ · atlas/ · orion/   (manifest + 18 collections each)
│   ├── fixtures/  knowledge_gaps.json   (NOT searchable)
│   └── runtime/   (git-ignored)
├── scripts/
│   ├── synthetic_content/  common · global_data · phoenix · atlas · orion · gaps · build
│   ├── build_synthetic_data.py    regenerate data/ (or --check)
│   ├── validate_data.py           validate data/
│   └── render_rbac_matrix.py      print §9.4 table from the matrix
└── tests/
```

## 5. Commands

| Command | Behaviour |
|---|---|
| `/pulse` | Command discovery: lists projects the persona is a member of, plus capability hints |
| `/pulse_project_1` | Project Phoenix: Customer Churn Analytics |
| `/pulse_project_2` | Project Atlas: Supply Chain Forecasting |
| `/pulse_project_3` | Project Orion: Field Service Portal |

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
| Pre-sanitised summaries | 69 | 23 | 22 |

Global: 11 roles, 37 employees, 29 demo personas (one per provisioned role per project), 36 permission resources, 1 knowledge-gap fixture.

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

## 9. RBAC: permission matrix v0.2

> Applies approved decisions A1–A13. **Status: `DRAFT_PENDING_FINAL_SIGNOFF`.** Phase 2 enforces it after sign-off. The source of truth is `data/global/permission_matrix.json`; the table below is generated by `scripts/render_rbac_matrix.py`.

### 9.1 Principles

1. **Deny by default.** A role not listed on a resource has no access.
2. **Project-scoped.** A grant applies only on projects where the persona holds a membership with that role on a provisioned role. Role alone never grants project access.
3. **Reading is not access.** Reading an environment-access SOP does not grant environment access.
4. **Checking is not approving.** `execute_check` never grants, implies or records transfer approval.
5. **Summaries are pre-sanitised.** `read_summary` serves a separately authorised `Summary` record or allow-listed fields. Restricted raw documents are never retrieved and summarised by an LLM for a user without `read_full`.
6. **Aggregates expose counts and statuses only.**
7. **Individual results** (quiz, onboarding progress) go to the individual and their authorised People Manager. Leads see aggregates.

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
| TQ | `take_quiz` | Take the readiness quiz *(addition, see 9.6)* |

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
| `handover.transcripts` | sanitised record | RF | RF | RS | — | RF | RF | — | — | — | RF | RS |
| `handover.walkthrough` | sanitised record | RF | RF | RF | RS | RF | RF | RS | — | — | RF | — |
| `onboarding.checklists` | — | RF | RF | RF | RF | RF | RF | RF | RF | — | RF | RF |
| `onboarding.progress` | — | RO | RO | RO | RO | RO | RO RA | RO | RD | — | RO RA | RO |
| `handover.quiz` | — | TQ | TQ | TQ | TQ | — | — | — | — | — | — | — |
| `handover.quiz_results` | — | RO | RO | RO | RO | RA | RA | — | RD | — | RA | — |
| `knowledge_gap` | sanitised record | KG | KG | KG | KG | KG | RA | — | RS | — | RF | — |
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

### 9.6 Points for final sign-off

1. **`take_quiz` action** was added. The approved action list had no action for taking the quiz.
2. **PA counts as a "technical lead"** for aggregate quiz readiness (RA). Remove it if only TL and DL should see readiness.
3. **FL in-project summaries.** FL has RS on `sop.general`, `sop.release` and `policy.general` (pre-sanitised summaries of non-restricted documents) besides aggregates. Remove these for a strictly aggregate-only FL.
4. **CO reads transcript summaries** (RS on `handover.transcripts`), because the Compliance Officer speaks in compliance KTs.
5. **Who may request approvals.** `request_approval` on `export.approval` is held by DE, DS, DL and TL. On `deployment.approval` it is held by DE, DS, FSD and DL.
6. **PM reads onboarding checklist templates in full** (RF; templates contain no personal data).

## 10. Implementation roadmap

| Phase | Scope | Status |
|---|---|---|
| **0. Scaffold** | venv, layout, requirements, docs, placeholder app | ✅ |
| **1. Data and domain** | Models, schema, three synthetic projects, repository, validator, negative tests | ✅ (awaiting review) |
| **2. Core** | Commands, project context, RBAC enforcement (after sign-off), authorised retrieval | Next |
| **3. Compliance gatekeeper** | Deterministic decision service, frozen `Decision`, citations, explanations | |
| **4. Navigator** | SDLC, SOP, RACI, environment and escalation Q&A with citations | |
| **5. Sprint Pulse** | Mock ADO client, blockers, dependency chains, grouping | |
| **6. Handover** | Walkthrough, gotchas, checklist, quiz, gap ping, KB approval workflow | |
| **7. Streamlit UI** | Sidebar, history, search, favourites, switches, discovery, cards | |
| **8. Optional integrations** | LLM provider adapters, live ADO client (off by default) | |
| **9. Hardening** | End-to-end demo script, docs, fresh-clone check, Python 3.10 check | |
