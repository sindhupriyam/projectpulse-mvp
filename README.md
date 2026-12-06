# ProjectPulse

> **Status:** **v1.0.0-mvp release candidate** (Phase 9: final verification and release readiness, awaiting approval). This is a prototype, **not production-ready**. All four core capabilities run offline, with no API key, internet access or embedding model required:
> - the Navigator;
> - the Export Gatekeeper;
> - Sprint Pulse, over **mock** Azure DevOps data;
> - the Pre-KT & Handover Accelerator, with a human-in-the-loop knowledge loop.
>
> The approved defaults are evidence rule v2, hybrid retrieval with BM25 fallback, offline deterministic answers and mock ADO. Grounded LLM wording and a read-only live ADO adapter are optional. Both need deliberate enablement, and both have been verified only against fakes and mocked HTTP. KT transcripts are synthetic records: there is no Teams integration, speech-to-text, e-mail or notification. The persona switcher is simulated, not authentication. **All demo content is synthetic and fictional. Policies are fictional demo policies, not real corporate policy or legal guidance.**

ProjectPulse is a project-aware, role-aware intelligence assistant. It is designed as a modular **skill** for an existing enterprise AI assistant, not as a standalone chatbot. A command such as `/pulse_project_1` selects a project and loads only the context the current (simulated) role is authorised to see.

## Capabilities

| # | Capability | What it does | Status |
|---|---|---|---|
| A | Lifecycle, SOP & RACI Navigator | Structured RACI and approval-authority lookups; SOP procedures as ordered steps with responsible roles, approvals, escalation and linked records; architecture, lifecycle and governance answers from authorised documents, with citations. Reading a procedure never grants access or performs an action. | ✅ Phase 4 |
| B | Export Control & Data Exchange Gatekeeper | Deterministic rules (Data_Tier, Source_Region, Target_Region) → `ALLOWED`, `APPROVAL_REQUIRED` or `BLOCKED`, with policy citation, anonymisation requirements and approver. An LLM can never override the decision. Simulated approval requests (check → request → designated approver; nothing is ever transferred). | ✅ Phase 3 |
| C | Azure DevOps Sprint Pulse | Deterministic sprint metrics, role-aware workload views, dependency chains, blocker analysis with approval and escalation evidence, rule-based risk indicators and a Factory Lead portfolio. Read-only; mock ADO adapter by default. Optional read-only live adapter (REST 7.1) in Phase 8. | ✅ Phase 5, 8 |
| D | Pre-KT & Handover Accelerator | Role-aware 14-section onboarding package, learning paths, KT walkthroughs, gotchas and unresolved questions (segment-level citations), Day-1 checklist with explicit self-service progress, three-question readiness self-check, knowledge-gap detection, deterministic expert routing, a simulated expert response and **human-approved**, restricted publication into the knowledge base | ✅ Phase 6 |

Demo projects (fictional): **Project Phoenix: Customer Churn Analytics** (Sprint 14), **Project Atlas: Supply Chain Forecasting** and **Project Orion: Field Service Portal**.

Demo roles (simulated, not real authentication): Data Engineer, Data Scientist, Full Stack Developer, UI/UX Developer, Project Architect, Delivery Lead, Product Owner, People Manager, Factory Lead, Tech Lead and Compliance Officer. The default persona is **Karthik S., Data Engineer, Project Phoenix**.

## Design principles

- **Offline first.** Runs without an internet connection or an LLM API key. The default provider is a deterministic `OfflineTemplateProvider`.
- **Business logic outside the UI.** Streamlit only renders. All logic lives in `src/projectpulse/` behind a single skill facade.
- **Backend access control.** Role and project filtering happens before retrieval, not in the wording of the response.
- **Local retrieval only.** BM25 is the guaranteed baseline. Optional semantic and hybrid retrieval use a small local ONNX model; queries and documents never leave the machine, and nothing is downloaded unless you run the download script.
- **Optional integrations stay isolated.** Live Azure DevOps and LLM providers are opt-in through environment variables. No credentials are ever stored in the repo.
- **The LLM only rewords.** Decisions, metrics, RACI, citations and actions come from deterministic services. Generated text is validated and replaced by the offline answer on any failure, and each answer says how it was produced.

## Requirements

- Python **3.11 or 3.12** for the full application (Streamlit 1.68 requires Python 3.11 or later). Development and the full test suite use 3.12.3 on Linux.
- The core service layer (`src/projectpulse`) and the demo scripts use only the standard library. They are checked to parse as Python 3.10 and have been run on 3.13 and 3.14. They have **not** been run on a 3.10 interpreter, because none was available.
- Git.

## Setup

There are three separate stages:

1. **Initial setup.** This needs network access to the package index.
2. **The optional model download.** This is a separate, explicit network step.
3. **Running.** This is fully offline and needs no API key, credentials or network access.

All commands run from the repository root (in GitHub Codespaces: `/workspaces/projectpulse-mvp`).

### 1. Initial setup

**Linux / macOS / GitHub Codespaces (bash):**

```bash
python3.12 -m venv .venv                  # or python3.11
source .venv/bin/activate
pip install -r requirements-dev.txt       # runtime + test dependencies
# reproducible alternative, pinned to the exact versions tested in Phase 9:
# pip install -r requirements-dev.txt -c constraints-tested.txt
python scripts/preflight.py               # read-only readiness check
```

**Windows (PowerShell):**

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1               # if blocked: Set-ExecutionPolicy -Scope Process RemoteSigned
pip install -r requirements-dev.txt
python scripts\preflight.py
```

Copying `.env.example` to `.env` is optional, because the defaults already run offline. `.env` is git-ignored. The application does not load `.env` by itself: export variables in your shell if you need to change a default. The Windows instructions have not been run in Phase 9, because only a Linux environment was available.

> On Debian or Ubuntu, if `python3.12 -m venv` fails because `ensurepip` is missing, run `sudo apt-get install python3.12-venv`.

### 2. Optional: local semantic retrieval

Without this step the app runs in BM25 mode and says so. To enable `semantic` and `hybrid` retrieval:

```bash
pip install -r requirements-semantic.txt          # onnxruntime + tokenizers (CPU only, no torch); ~120 MB in the venv
python scripts/download_embedding_model.py         # explicit one-time download of all-MiniLM-L6-v2 (ONNX, ~91 MB) into models/ (git-ignored)
python scripts/download_embedding_model.py --verify   # offline SHA-256 check against MODEL_MANIFEST.json
```

After the download everything runs offline. The app never downloads a model at start-up. Configure retrieval with:

- `PULSE_RETRIEVAL_MODE`: `hybrid` by default, or `bm25` or `semantic`.
- `PULSE_EMBEDDING_MODEL_DIR`: see `.env.example`.

If the model or its dependencies are missing, retrieval falls back to BM25, and every response reports the mode actually used. Never commit `models/` or `.venv/`. Both are git-ignored.

### 3. Run (offline)

```bash
python -m streamlit run app.py            # ProjectPulse Assist on http://localhost:8501
```

`.streamlit/config.toml` makes two settings for offline use:

- It binds the server to `localhost`. A headless Streamlit server with no specific address otherwise looks up its public IP on start-up.
- It disables usage telemetry.

In Codespaces, the **Ports** tab forwards port 8501 to your browser. You do not need `--server.address 0.0.0.0`, and adding it re-enables the public-IP lookup. `python scripts/check_streamlit_offline.py` starts the app with every non-loopback connection blocked and recorded, and fails if any connection is attempted.

### Approved defaults (Phase 9)

| Setting | Default | Variable |
|---|---|---|
| Evidence rule | `v2` (v1 selectable) | `PULSE_EVIDENCE_RULE` |
| Retrieval | `hybrid`, BM25 fallback | `PULSE_RETRIEVAL_MODE` |
| Answer generation | offline deterministic | `PULSE_LLM_PROVIDER`, `PULSE_LLM_ENABLED` |
| Sprint data | mock Azure DevOps (synthetic) | `PULSE_ADO_MODE` |
| Identity | simulated persona (no authentication) | none |
| Data | synthetic fixtures | none |

External integrations need deliberate enablement. A key, PAT or endpoint that happens to be in the environment never causes a network call:

- **Cloud LLM wording:** set `PULSE_LLM_ENABLED=true` explicitly, together with a provider, a model and a key.
- **Live Azure DevOps:** set `PULSE_ADO_MODE=live`, provide the full configuration, and set `PULSE_ADO_SANDBOX_CONFIRMATION=synthetic-or-non-sensitive-sandbox`.

No live provider or live Azure DevOps call has been tested.

### Before a demonstration

```bash
python scripts/preflight.py               # Python, packages, data validity, model, retrieval, provider, ADO, runtime
python scripts/verify_phase9.py           # every demo scene in hybrid and BM25 (temporary runtime, network blocked)
python scripts/reset_demo.py              # dry run: lists the synthetic runtime records
python scripts/reset_demo.py --confirm reset-synthetic-demo   # stop the app first; archives, then resets; restart the app
```

- The reset only touches the five synthetic runtime store files in `data/runtime/` (or `PULSE_RUNTIME_DIR`), and archives them under `reset-backups/`.
- To avoid the one-time embedding cost of about 6–10 s during a pitch, prepare the semantic index first. Either use Profile → Settings → "Prepare automatically for this persona and project", or ask one hybrid question as the demo persona before presenting.
- The demo script is [docs/demo_script.md](docs/demo_script.md).

### Quick start: persona, `/pulse` and the flagship demo

1. Start the app. The default persona is **Karthik S., Data Engineer** on Project Phoenix.
2. **Choose a persona.** Click the avatar (top right), then **Demo persona**. This is a simulated switch, not a login. Changing persona or project in a non-empty chat opens a new chat.
3. **Discover commands.** Click **+** in the composer: it lists `/pulse` and only the persona's authorised `/pulse_project_n` commands. Or type `/pulse`.
4. **Ask**, for example "Who approves production deployments?" or "Can I transfer Tier 3 data from EU to India?".
5. **Run the flagship knowledge loop:**
   - As Karthik, ask the last Handover example in the helper menu (the tokenisation salt-rotation question). Then confirm and **Submit knowledge-gap request**.
   - Switch to **Vikram Menon, Tech Lead**. In **Workflow items**, release the simulated expert response, review it, and click **Approve and publish**.
   - Switch back to Karthik and ask again. The answer cites **KB-PHX-014**.
   - As **Tom Whitaker, Full Stack Developer**, the same question does not return KB-PHX-014.

The exact verified prompts, expected results and recovery steps are in [docs/demo_script.md](docs/demo_script.md). Reset afterwards with `scripts/reset_demo.py`.

### Security and production limitations

This is an MVP on synthetic data. It is **not production-ready**:

- **Identity is simulated.** Anyone can pick any persona. Never point ProjectPulse at real data.
- **Authorisation is enforced in the backend.** It uses an approved permission matrix over synthetic fixtures, not Entra ID or delegated access.
- **Workflow records are local only.** They are single-process JSON files with no audit trail. Nothing is sent, transferred or notified, and Azure DevOps is never updated.
- **One approver is a labelled exception.** In the knowledge loop the same Tech Lead may respond and approve. Production requires independent review.
- **Policies are fictional.** Export decisions are deterministic, but the rules are demo rules, not legal or export-control guidance.
- **Live integrations are untested.** Grounded LLM wording and live ADO were tested only against fakes and mocked HTTP.
- **Zero leaks in tests is not proof of security.** Production needs a security review, penetration testing and red-teaming.

See [docs/release_checklist.md](docs/release_checklist.md) and [docs/integration_blueprint.md](docs/integration_blueprint.md).

### Other scripts

```bash
python scripts/pulse_demo.py              # offline demo: 33 scenarios, no UI
python scripts/pulse_demo.py 9 10 11      # Phase 3: decisions, approval flow, role-aware disclosure
python scripts/pulse_demo.py 12 13 14 15  # Phase 4: Navigator, role-aware answers, cross-project, retrieval modes
python scripts/pulse_demo.py $(seq 16 28) # Phase 5: Sprint Pulse (mock ADO), role views, portfolio, Atlas/Orion
python scripts/pulse_demo.py 29           # Phase 6 flagship: the 15-step human-in-the-loop knowledge loop
python scripts/pulse_demo.py $(seq 29 33) # Phase 6: handover, learning paths, checklist, quiz, adversarial, offline
python scripts/evaluate_retrieval.py      # BM25 vs semantic vs hybrid on 55 labelled questions
python scripts/evaluate_retrieval.py --dataset both   # plus the 24-question held-out set
python scripts/evaluate_retrieval.py --dataset all    # plus the 13-question domain probe set
python scripts/pulse_demo.py 5 --json  # one scenario, full JSON responses
```

`pulse_demo.py` scenarios that change state write to the runtime directory. To keep `data/runtime/` untouched, set `PULSE_RUNTIME_DIR` to a temporary directory first.

### The interface

![ProjectPulse Assist: a Navigator answer](docs/ui_screenshots/02_normal_conversation_1440.png)

ProjectPulse Assist is laid out like a familiar corporate AI assistant, because ProjectPulse is meant to become a skill inside one. The branding is original and neutral; this prototype is not an official integration with any assistant product.

- **Header:** a full-width blue bar with the ProjectPulse Assist wordmark and a circular avatar. The avatar opens the profile menu: the simulated persona, the active (authorised) project, retrieval settings and offline status.
- **Sidebar:** search, collapsible **Favourites** and **Chats** with highlighted selection, and **New Chat** at the bottom. History, search and favourites are functional and scoped to the current persona and project. Chats are kept in this browser session only.
- **Workspace:** a compact context strip (project, role, retrieval mode, synthetic-data badge); right-aligned questions; left-aligned answers headed "ProjectPulse". Capability components appear inline: decision cards, procedures and RACI tables, sprint metrics, chart and dependency chains, and handover sections. Each answer has a **Sources** row, where opening a source re-authorises it for the current persona, and copy, favourite and retry icons. Retry re-sends the question only; it never repeats an action.
- **Composer:** **+** opens the two-column **helper command menu**. It lists `/pulse` and only the persona's authorised `/pulse_project_n` commands, with a "Type / to filter" search, details, "How to use", "What it does", role-appropriate examples and an Activate button. Send submits to the `PulseSkill` facade.
- **Footer:** version, plus **About**, **Data & access** and **Demo limitations** panels.
- **Workflows:** explicit, confirmed forms for approval requests, checklist updates, the readiness quiz and knowledge-gap submission. Approver and expert controls appear only for the designated person.

The design, wireframes, tokens, Streamlit limitations and the component-to-backend mapping are in [docs/ui_design_spec.md](docs/ui_design_spec.md); screenshots at 1280 px and 1440 px are in [docs/ui_screenshots/](docs/ui_screenshots/). The UI talks only to `PulseSkill` through `PulseSession` and makes no external network requests.

### Export gatekeeper in one minute

| Ask (as Karthik S., Phoenix) | Decision |
|---|---|
| "Can I send T0 data from EU to IN?" | `ALLOWED` under POL-EXP-03 |
| "Can I transfer Tier 3 data from EU to India?" | `APPROVAL_REQUIRED` under POL-EXP-09: Ananya Rao, 48-hour SLA, tokenisation required |
| "Is moving Tier 3 data from EU to US allowed?" | `BLOCKED` under POL-EXP-11 |
| "Can I send PII from EU to IN?" | Clarification: which tier? (PII alone never maps to a tier) |

The decision is an exact lookup of one project rule and is made before any text is generated. Unknown combinations, invalid input and misconfigured rules are `BLOCKED`. `ALLOWED` is not a real authorisation, and `APPROVAL_REQUIRED` is never presented as granted.

Approval requests are **explicit simulated actions** (a form in the UI, or `PulseSession.submit_export_approval` / `decide_export_approval`). Typing "approve" in chat never changes state. Only the designated Compliance Officer for the project can approve or reject. Records are local JSON in the git-ignored `data/runtime/` folder (override with `PULSE_RUNTIME_DIR`). No notifications are sent and no data is transferred. The JSON store suits a single local process only; it is not suitable for a production multi-worker deployment.

### Navigator in one minute

| Ask (as Karthik S., Phoenix) | Answer |
|---|---|
| "Who approves production deployments?" | Vikram Menon (Tech Lead), 24-hour SLA, SOP-REL-04 (structured governance data) |
| "Who is accountable for data quality?" | A: Vikram Menon, from RACI-PHX-07 (structured RACI, never generated) |
| "What is the process for deploying to production?" | SOP-REL-04 as 6 ordered steps, linked RACI, escalation route, and a note that ProjectPulse never deploys |
| "How do I request access to the test environment?" | SOP-ENV-01 steps, plus "reading this procedure does not grant access" |
| "Where does the feature store live?" | ADR-PHX-002 (retrieved evidence, cited) |

The same deployment question gives a pre-sanitised summary to the Product Owner and Factory Lead, and no restricted procedure to the People Manager. Atlas and Orion answer from their own SOPs and approvers.

### Sprint Pulse in one minute

| Ask (as Karthik S., Phoenix) | Answer (mock ADO, synthetic) |
|---|---|
| "What is blocking Sprint 14?" | #4015 (Data Engineer) waits on Compliance Officer approval under POL-EXP-09 (Ananya Rao, documented 48 h SLA, a target, not a guaranteed unblock time); #4018 (Data Scientist) is blocked by #4015 |
| "What is blocking ADO #4018?" | The chain #4018 ← #4015 ← POL-EXP-09 approval, with escalation route (SOP-GEN-03) and next actions |
| "How is the current sprint progressing?" | 17 items (4 done, 8 in progress, 2 blocked, 3 to do), item completion 23.5 %; 6 of 57 points (10.5 %); 2 child-task estimates excluded to avoid double counting |
| "What should the Data Engineering team resolve first?" | #4015, #4031, #4012, ordered by a documented rule (downstream impact, Blocked, priority) |
| "Mark #4015 as Done" | Read-only: nothing changes. ProjectPulse never writes to Azure DevOps |

Views follow the approved matrix: Data Engineer and Data Scientist see their own workload, the People Manager sees direct reports through allow-listed fields (no points, reasons or policy detail), the Factory Lead sees aggregates and a portfolio of explicitly authorised projects only, and the Compliance Officer sees allow-listed blocker fields only. Recording a simulated export approval never unblocks a work item. `PULSE_ADO_MODE=mock` is the default; `live` is not implemented and fails closed (see [docs/mvp_spec.md](docs/mvp_spec.md) §15 for the documented REST 7.1 plan).

### Handover and the knowledge loop in one minute

| Step (Project Phoenix) | What happens |
|---|---|
| Karthik: "I am new to this project. Where should I start?" | 14-section package from authorised records: objectives, architecture, data flows, RACI responsibilities, workflows, environment access ("reading does not grant access"), governance, KT sessions, gotchas, sprint context (mock ADO), Day-1 checklist, learning sequence, experts and escalation, citations |
| Karthik: "Give me a readiness quiz" | Three questions built from structured records (approver, SLA, RACI); no answers, explanations or sources until an explicit, confirmed submission; a self-check, not a performance assessment |
| Karthik asks the salt-rotation question | No source answers it (the KT-03 question was deferred). The response suggests an explicit knowledge-gap request routed to Vikram Menon (RACI Accountable). Nothing is sent automatically |
| Karthik submits; Vikram releases the **simulated** fixture response | The proposal (KB-PHX-014) is `PENDING_REVIEW`, visible only to the expert and reviewers, and absent from retrieval |
| Vikram reviews, confirms the derived readers, approves | KB-PHX-014 is published with **restricted** visibility (Data Engineer, Project Architect, Tech Lead) derived from its sources; BM25 and hybrid find it at once |
| Karthik asks again; Tom (Full Stack Developer) asks | Karthik's answer cites KB-PHX-014; Tom gets nothing from it, by search, ID, citation or traversal |

Every state change is an explicit typed action with confirmation (`PulseSession.update_onboarding_item`, `submit_quiz`, `submit_knowledge_gap`, `respond_to_knowledge_gap`, `review_knowledge_gap`). Chat text never submits, completes, approves or publishes. The single approver (the Tech Lead is both the expert and the only KB approver) is an **approved simulated MVP exception**: production needs independent review. Runtime records live in the git-ignored `data/runtime/` folder; this is not production storage.

## Optional: grounded LLM wording and live Azure DevOps (Phase 8)

Both are **off by default**, and neither is needed for the demo. Configure them only through your own environment; `.env.example` lists every variable with placeholders.

```bash
# Grounded LLM wording (one provider; the key comes from your environment, never from git or chat)
export PULSE_LLM_ENABLED=true               # Phase 9: deliberate enablement is required
export PULSE_LLM_PROVIDER=openai            # or gemini | azure_openai
export PULSE_LLM_MODEL=your-model-name      # Azure: your deployment name, plus PULSE_LLM_ENDPOINT
export PULSE_OPENAI_API_KEY=...             # PULSE_GEMINI_API_KEY / PULSE_AZURE_OPENAI_API_KEY

# Read-only live Azure DevOps (authorised sandbox only; PAT scope: Work Items (Read))
export PULSE_ADO_MODE=live PULSE_ADO_ORG=your-org PULSE_ADO_PAT=...
export PULSE_ADO_PROJECT_MAP='{"PRJ-PHX": {"project": "Sandbox Project", "team": "Sandbox Team"}}'
export PULSE_ADO_SANDBOX_CONFIRMATION=synthetic-or-non-sensitive-sandbox   # Phase 9: required for live mode
```

- **LLM wording.** It only rewords answers that were already authorised and decided. Its output is validated: citations, record IDs, numbers, names, action claims and decision contradictions. Any failure uses the offline answer. Each answer is labelled "offline deterministic", "LLM-assisted (grounded)" or "offline fallback (reason)".
- **Missing keys.** A missing key never blocks start-up.
- **Keys alone do nothing.** Without `PULSE_LLM_ENABLED=true`, the generation status is "offline deterministic" with the reason `DISABLED_BY_CONFIGURATION`, even when a key is present.
- **What a cloud provider receives.** Enabling one sends the authorised question, excerpts and backend facts for eligible answers to that provider. Use synthetic data only.
- **Live ADO.** It reads only: the current iteration, WIQL on its path, and work items in batches of at most 200. It never writes. Failures are reported, never replaced by mock data.
- **Authorisation.** The PAT is a service credential, not per-user authorisation. ProjectPulse's simulated personas still filter every item.

Verify everything offline with the network blocked:

```bash
python scripts/verify_phase8.py             # verification matrix; fails on any network attempt
python scripts/evaluate_evidence.py         # evidence rule v1 vs v2 on all evaluation sets
```

## Using the core from Python

```python
from projectpulse.skill import PulseSkill
from projectpulse.core.session import PulseSession

session = PulseSession(PulseSkill())            # Karthik S., Data Engineer, Phoenix
r = session.ask("/pulse_project_1 What does SOP-REL-04 say?")
print(r.status, r.intent, [c.record_id for c in r.citations])
session.switch_role("ROLE-PM", "PRJ-PHX")       # simulated persona switch, not authentication
```

Every request passes through `PulseSkill.handle(request, context)`: context validation → simulated identity from fixtures → command → membership re-check → intent → permission check → authorised retrieval → typed `PulseResponse` with citations. See [docs/mvp_spec.md](docs/mvp_spec.md) §3.1 and §11.

## Test

```bash
pytest                    # full suite, offline; pinned to BM25 so it never needs the model
                          # tests/test_semantic_model.py runs only if the local model is installed
                          # Phase 9: 1356 passed with the model; 1349 passed + 7 skipped without it
```

## Synthetic data

The knowledge base under `data/` is **generated**. Never edit the JSON by hand: change the content in `scripts/synthetic_content/` and regenerate it.

```bash
python scripts/build_synthetic_data.py           # regenerate data/ (deterministic)
python scripts/build_synthetic_data.py --check   # verify data/ matches the generator
python scripts/validate_data.py                  # full validation; exit code 1 on any issue
python scripts/render_rbac_matrix.py             # print the permission matrix as Markdown
```

It contains 3 projects (Phoenix, Atlas, Orion), 11 roles, 37 fictional employees and 531 project records across five simulated sources: SharePoint, Azure DevOps, Teams, Project Manifest and Project KB. Source references are `sim://` locators only; no live integration exists. See [docs/mvp_spec.md](docs/mvp_spec.md) §7.

> The data layer (`projectpulse.data`) is internal and **unfiltered**. The UI must never import it. All UI-facing retrieval goes through `PulseSkill` (Phase 2), which enforces project membership and the signed-off permission matrix (v1.1 since Phase 6: adds only `update_own_onboarding_progress`).

## Repository layout

```
app.py                       Streamlit entry point: ProjectPulse Assist (Phase 7)
src/projectpulse/models.py   Typed domain models
src/projectpulse/skill.py    PulseSkill facade: the single entry point for UI / host assistant
src/projectpulse/handover_facade.py  Phase 6 facade methods (chat read-only; explicit typed actions)
src/projectpulse/core/       Commands, identity, access control, retrieval, intent, aggregates, session
src/projectpulse/llm/        Provider protocol, OfflineTemplateProvider (default); Phase 8: settings, transport (only
                             network module), providers, context assembly, validation, grounded synthesis
src/projectpulse/data/       Schema parser, loader, validator, repository, overlay.py (approved runtime KB entries; internal)
src/projectpulse/services/   compliance.py (export engine), export_params.py, approvals.py, navigator.py (Phase 4),
                             sprint.py, sprint_analytics.py, sprint_params.py (Phase 5), handover.py, kt_analysis.py,
                             onboarding.py, readiness.py, knowledge_gaps.py, knowledge_base.py (Phase 6)
src/projectpulse/core/embeddings.py  Optional local ONNX encoder (never downloads)
src/projectpulse/integrations/ado/  ADO client protocol, MockADOClient (default), LiveADOClient (optional, read-only)
ui/                          Phase 7 presentation only: theme.py (tokens, CSS), shell.py (header, sidebar, workspace,
                             helper menu, composer, footer), components.py, workflows.py, conversations.py, commands.py
data/global/                 Roles, employees, demo personas, permission matrix (generated)
data/projects/<slug>/        Per-project synthetic knowledge base (generated)
data/fixtures/               Knowledge-gap fixtures, NOT searchable (generated)
data/runtime/                Simulated approvals, progress, quiz attempts, gap requests, approved KB entries (git-ignored)
models/                      Optional local embedding model (git-ignored; created by the download script)
eval/                        Labelled retrieval evaluation questions (original 55, held-out 24, domain probe 13,
                             Phase 8 held-out 36)
scripts/                     Data builder, validator, matrix renderer, pulse_demo.py, evaluate_retrieval.py,
                             evaluate_evidence.py, verify_phase8.py, download_embedding_model.py; Phase 9: preflight.py,
                             reset_demo.py, verify_phase9.py, check_streamlit_offline.py; synthetic_content/
tests/                       pytest suite (incl. negative validation tests)
docs/                        mvp_spec.md (spec and architecture), ui_design_spec.md (Phase 7 UI), handoff.md (status),
                             ui_screenshots/ (rendered UI, synthetic data)
```

## Documentation

- [docs/mvp_spec.md](docs/mvp_spec.md): functionality, architecture, roadmap, RBAC matrix v1.1, the Phase 2 core, the Phase 3 gatekeeper, the Phase 4 Navigator and retrieval, Phase 5 Sprint Pulse and the Phase 6 handover and knowledge loop (§16), the Phase 7 UI (§17), Phase 8 (§18) and Phase 9 release readiness (§19)
- [docs/phase8_plan.md](docs/phase8_plan.md) and [docs/phase8_evaluation.md](docs/phase8_evaluation.md): Phase 8 plan, implementation status and measured evidence-rule results
- [docs/ui_design_spec.md](docs/ui_design_spec.md): Phase 7 UI design, wireframes, tokens, Streamlit limitations, backend mapping and verification
- [docs/demo_script.md](docs/demo_script.md): verified 3-, 5- and 10-minute demonstration scripts, with recovery and reset steps
- [docs/release_checklist.md](docs/release_checklist.md): the v1.0.0-mvp release-readiness checklist and known limitations
- [docs/phase9_plan.md](docs/phase9_plan.md): the Phase 9 plan and outcome (security audit, hygiene, portability, performance)
- [docs/integration_blueprint.md](docs/integration_blueprint.md): how ProjectPulse could become a skill in a host assistant (proposed)
- [docs/knowledge_onboarding.md](docs/knowledge_onboarding.md): proposed three-tier knowledge harvesting and project onboarding
- [docs/business_case.md](docs/business_case.md): illustrative business case, recalculated, with scenarios and a pilot plan
- [docs/pitch_storyboard.md](docs/pitch_storyboard.md): leadership pitch narrative and challenging Q&A
- [docs/handoff.md](docs/handoff.md): current status, verification results and next steps
- [CLAUDE.md](CLAUDE.md): engineering instructions for the AI pair-programmer

## Disclaimer

This is an independent prototype that uses fictional data only. It is not affiliated with, endorsed by or integrated into any company's systems or AI assistant. The role switcher is a simulated demo feature, not real authentication.
