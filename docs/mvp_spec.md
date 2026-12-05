# ProjectPulse: MVP Specification

| | |
|---|---|
| Version | 0.1 (draft, Phase 0) |
| Status | Architecture approved. **RBAC matrix is a DRAFT awaiting review.** |
| Data | Synthetic and fictional only |

---

## 1. Purpose

ProjectPulse is a project-aware, role-aware intelligence skill. It helps employees understand project processes, find relevant knowledge, monitor sprint progress, evaluate data-exchange permissions, and speed up onboarding and knowledge transfer.

It is built as a **skill for an existing enterprise AI assistant**. The Streamlit app is a demo host. The reusable product is the `projectpulse` Python package and its skill facade.

## 2. Non-negotiable requirements

1. Runs offline with no LLM API key.
2. All four capabilities are supported.
3. Synthetic, interconnected data with stable IDs.
4. RBAC is enforced in the backend, before retrieval.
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
│         retrieval · intent_router                           │
│  services/: navigator · compliance · sprint_pulse · handover│
│  llm/: provider interface; OfflineTemplateProvider default  │
└──────────────────────────┬──────────────────────────────────┘
┌──────────────────────────▼──────────────────────────────────┐
│ Data layer: repository over data/projects/*/ JSON           │
│  + validation; runtime writes to data/runtime/ (ignored)    │
├─────────────────────────────────────────────────────────────┤
│ Integration layer: integrations/ado/                        │
│  MockAdoClient (default) · LiveAdoClient (optional)         │
└─────────────────────────────────────────────────────────────┘
```

### 3.1 Request flow

1. **Command routing.** `/pulse` lists the available projects and commands. `/pulse_project_N` sets the active project.
2. **Context load.** The project manifest is loaded and the session is bound to `(project_id, role_id)`.
3. **Access gate.** If the role is not provisioned on the project, the request is denied and nothing is retrieved.
4. **Intent routing.** Deterministic keyword and command rules choose a capability.
5. **Filtered retrieval.** Only documents whose `project_id` matches and whose `allowed_roles` include the role are candidates.
6. **Capability service.** Produces structured results. For compliance, the `Decision` is computed first and frozen.
7. **Rendering.** The LLM provider (offline templates by default) turns structured results into text. It receives the decision as read-only input.
8. **Response.** `PulseResponse` with cards and citations (document ID, title, section).

### 3.2 Key design rules

- **Fail closed.** An unknown role, project, region pair or data tier is denied or `BLOCKED`.
- **Compliance is computed, then explained.** `compliance.evaluate()` returns an immutable `Decision`. Tests assert that the rendered response never changes `Decision.status`.
- **Provider-neutral LLM.** `PULSE_LLM_PROVIDER` defaults to `offline`. Live providers are optional adapters added in Phase 8.
- **Live ADO is optional** (Phase 8). It follows Azure DevOps REST API 7.1: team iterations endpoint (current) → WIQL using the returned iteration path (not `@CurrentIteration`) → User Story, Task and Bug items → hydrate IDs in batches of 200 or fewer → PAT (Work Items: Read) over HTTP Basic, taken from environment variables only.
- **Minimal dependencies.** `streamlit` (runtime) and `pytest` (dev). Retrieval is plain Python (keyword/BM25), with no ML stack.

## 4. Directory structure (target)

```
projectpulse-mvp/
├── app.py
├── pyproject.toml  requirements.txt  requirements-dev.txt  .env.example  .gitignore
├── README.md  CLAUDE.md
├── docs/  mvp_spec.md  handoff.md
├── src/projectpulse/
│   ├── skill.py  models.py  config.py
│   ├── core/  command_router.py  project_context.py  access_control.py  retrieval.py  intent_router.py
│   ├── services/  navigator.py  compliance.py  sprint_pulse.py  handover.py
│   ├── llm/  base.py  offline.py
│   ├── data/  repository.py  validation.py
│   └── integrations/ado/  base.py  mock_client.py  live_client.py
├── ui/  sidebar.py  chat.py  cards.py  styles.py
├── data/
│   ├── roles.json  commands.json
│   ├── projects/
│   │   ├── project_1_phoenix/  manifest.json team.json raci.json sops.json policies.json
│   │   │                       export_rules.json work_items.json transcripts/ kb_approved.json
│   │   ├── project_2_atlas/
│   │   └── project_3_orion/
│   └── runtime/   (git-ignored)
├── scripts/  validate_data.py
└── tests/
```

## 5. Commands

| Command | Behaviour |
|---|---|
| `/pulse` | Command discovery: lists projects the current role can access, plus capability hints |
| `/pulse_project_1` | Project Phoenix: Customer Churn Analytics |
| `/pulse_project_2` | Project Atlas: Supply Chain Forecasting |
| `/pulse_project_3` | Project Orion: Field Service Portal |

## 6. Demo projects (fictional)

### Project Phoenix: Customer Churn Analytics (`/pulse_project_1`), Sprint 14

| Person | Role |
|---|---|
| Priya Nair | Data Engineer |
| Rahul Sharma | Data Scientist |
| Vikram Menon | Tech Lead |
| Ananya Rao | Compliance Officer |
| Karthik S. | New Data Engineer (demo user) |

| Work item | Owner | State |
|---|---|---|
| #4012 | Priya Nair | In Progress |
| #4015 | Priya Nair | Blocked: awaiting compliance sign-off for EU PII tokenisation |
| #4018 | Rahul Sharma | Blocked by #4015 |
| #4021 | Rahul Sharma | Done |

Governance: Vikram Menon approves production deployments (24h SLA, SOP-REL-04). Ananya Rao approves cross-border EU PII exchange (48h SLA, POL-EXP-09).

### Project Atlas: Supply Chain Forecasting (`/pulse_project_2`), and Project Orion: Field Service Portal (`/pulse_project_3`)

These are smaller datasets with different teams, rules and work items. They exist mainly to show **context isolation** and role-dependent provisioning. Their content is defined in Phase 1.

## 7. Synthetic data strategy

- **Hand-authored, deterministic JSON**, with no random generators, so the demo story is reproducible.
- **Stable prefixed IDs:** `PRJ-001`, `EMP-…`, `ROLE-…`, `WI-4015`, `SOP-REL-04`, `POL-EXP-09`, `TR-KT-…`, `RACI-…`, `KB-…`.
- **Cross-references:** work items → owner and blockers; policies → approver; transcripts → covered SOPs; RACI → employee and role IDs.
- **Mandatory metadata** on every record: `synthetic: true`, `project_id`, `sensitivity`, `allowed_roles`.
- **Sensitivity labels:** `INTERNAL` (any provisioned role), `PROJECT_CONFIDENTIAL`, `RESTRICTED` (compliance/PII detail), `PERSONAL` (an individual's progress or results).
- **Export rules** are an explicit matrix in `export_rules.json`. Unmatched combinations default to `BLOCKED`.
- `scripts/validate_data.py` checks that every reference resolves, every record is synthetic, and there are no duplicate IDs.
- Only fictional names and organisations. No real company documents, branding, people or credentials.

## 8. Implementation roadmap

| Phase | Scope | Exit criteria |
|---|---|---|
| **0. Scaffold** ✅ | venv, layout, requirements, docs, placeholder app, scaffold tests | Streamlit launches; pytest passes |
| **1. Data and domain** | Models, schemas, Phoenix, Atlas and Orion data, repository, validator | Data validation passes; all references resolve |
| **2. Core** | Commands, project context, RBAC (from the approved matrix), retrieval | Isolation and least-privilege tests pass |
| **3. Compliance gatekeeper** | Rules engine, frozen `Decision`, citations, explanations | Table-driven tests over tier × region |
| **4. Navigator** | SDLC, SOP, RACI, environment and escalation Q&A with citations | Golden-question tests per role |
| **5. Sprint Pulse** | Mock ADO client, blockers, dependency chain, grouping | Sprint 14 scenario tests |
| **6. Handover** | Transcripts → walkthrough, gotchas, checklist, quiz, gap ping, KB write-back | Quiz and KB-update tests |
| **7. Streamlit UI** | Sidebar, history, search, favourites, switches, discovery, cards | Manual demo walkthrough + smoke test |
| **8. Optional integrations** | LLM provider adapters, live ADO client (off by default) | Mocked HTTP tests; offline unaffected |
| **9. Hardening** | End-to-end demo script, docs, fresh-clone check | Clean clone passes all tests |

## 9. Draft RBAC matrix: FOR REVIEW, NOT FINAL

> This matrix will **not** be implemented until it is approved. It follows least privilege: each role sees what its job needs and nothing more. Enforcement happens in `core/access_control.py` before retrieval.

### 9.1 Access levels

| Code | Meaning |
|---|---|
| **F** | Full: read and act (for example, approve) |
| **R** | Read in full |
| **S** | Summary only: aggregated or redacted, no underlying document text |
| **O** | Own records only (self, or direct reports for People Manager) |
| **—** | No access (request denied, nothing retrieved) |

Roles: **DE** Data Engineer · **DS** Data Scientist · **FSD** Full Stack Developer · **UX** UI/UX Developer · **PA** Project Architect · **DL** Delivery Lead · **PO** Product Owner · **PM** People Manager · **FL** Factory Lead

### 9.2 Matrix (within a project the role is provisioned on)

| # | Resource / action | DE | DS | FSD | UX | PA | DL | PO | PM | FL |
|---|---|---|---|---|---|---|---|---|---|---|
| **A. Navigator** |||||||||||
| A1 | Project overview, lifecycle/SDLC stages | R | R | R | R | R | R | R | R | R |
| A2 | General engineering SOPs (branching, code review, DoD) | R | R | R | R | R | R | S | S | S |
| A3 | Release SOP (SOP-REL-04) | R | R | R | S | R | R | S | — | S |
| A4 | RACI matrix | R | R | R | R | R | R | R | R | R |
| A5 | Environment access guidance: Dev/Test | R | R | R | R | R | R | S | — | — |
| A6 | Environment access guidance: Production | R | S | R | — | R | R | — | — | — |
| A7 | Escalation paths and approver contacts | R | R | R | R | R | R | R | R | R |
| **B. Export gatekeeper** |||||||||||
| B1 | Run a data-exchange check | F | F | F | — | F | F | F | — | — |
| B2 | Full policy text (POL-EXP-09 etc.) | R | R | S | — | R | R | S | — | — |
| B3 | Export rules matrix (all tier × region rules) | S | S | — | — | R | R | — | — | — |
| **C. Sprint Pulse** |||||||||||
| C1 | Sprint work items: titles, states, owners | R | R | R | R | R | R | R | S | S |
| C2 | Story points and sprint progress | R | R | R | R | R | R | R | — | S |
| C3 | Blockers and dependencies | R | R | R | R | R | R | R | S | S |
| C4 | Workload grouped by assignee | O | O | O | O | R | R | R | O | S |
| **D. Handover** |||||||||||
| D1 | Raw KT transcripts | R | R | S | — | R | R | — | — | — |
| D2 | Architecture walkthrough and pipeline gotchas | R | R | R | S | R | R | S | — | — |
| D3 | Day-1 onboarding checklist | R | R | R | R | R | R | R | R | — |
| D4 | Take readiness quiz | F | F | F | F | — | — | — | — | — |
| D5 | Quiz results | O | O | O | O | R | R | — | O | — |
| D6 | Raise knowledge-gap ping to tech lead | F | F | F | F | F | — | — | — | — |
| D7 | Approve KB updates (write to knowledge base) | — | — | — | — | F | R | — | — | — |
| **X. Cross-cutting** |||||||||||
| X1 | Cross-project portfolio health (status counts only) | — | — | — | — | — | — | — | — | S |

### 9.3 Project provisioning (draft)

| Role | Phoenix (P1) | Atlas (P2) | Orion (P3) |
|---|---|---|---|
| Data Engineer | ✅ | ✅ | — |
| Data Scientist | ✅ | ✅ | — |
| Full Stack Developer | ✅ | — | ✅ |
| UI/UX Developer | ✅ | — | ✅ |
| Project Architect | ✅ | ✅ | ✅ |
| Delivery Lead | ✅ | ✅ | ✅ |
| Product Owner | ✅ | ✅ | ✅ |
| People Manager | ✅ | ✅ | ✅ |
| Factory Lead | ✅ (summary) | ✅ (summary) | ✅ (summary) |

A role without provisioning on a project gets a clear "not authorised for this project" response, and nothing from that project is retrieved. For example, a UI/UX Developer running `/pulse_project_2` is denied.

### 9.4 Decisions requiring approval

1. **Tech Lead and Compliance Officer are not among the 9 demo roles.** Proposal: Vikram Menon (Tech Lead) is represented by **Project Architect** for KB approval (D7) and prod-release guidance. Ananya Rao (Compliance Officer) stays an **approver persona only**: she is named in decisions but is not a selectable demo role.
2. **Factory Lead cross-project view (X1).** This is the only exception to strict project isolation. It shows aggregate status counts only, never document content. Alternative: drop X1 so that the Factory Lead is project-scoped like everyone else.
3. **People Manager** gets no technical, policy or production detail. They see onboarding checklists and quiz results for direct reports only. Is that too restrictive?
4. **Product Owner** gets a compliance check result (B1) but only a policy summary (B2). Should the PO see full policy text?
5. **Quiz results (D5)** are treated as `PERSONAL`: visible to the individual, PA, DL and People Manager only.
6. **Provisioning (9.3)** deliberately excludes some roles from some projects to demonstrate isolation. Please confirm or adjust.
7. **Demo user Karthik S.** defaults to Data Engineer on Phoenix.
