# ProjectPulse

> **Status:** Phase 2 (core intelligence infrastructure: commands, simulated identity, RBAC, authorised retrieval, intent routing, PulseSkill facade). Prototype. The four capabilities are honest placeholders until Phases 3–6. **All demo content is synthetic and fictional. Policies are fictional demo policies, not real corporate policy or legal guidance.**

ProjectPulse is a project-aware, role-aware intelligence assistant. It is designed as a modular **skill** for an existing enterprise AI assistant, not as a standalone chatbot. A command such as `/pulse_project_1` selects a project and loads only the context the current (simulated) role is authorised to see.

## Capabilities (planned)

| # | Capability | What it does |
|---|---|---|
| A | Lifecycle, SOP & RACI Navigator | Answers SDLC, SOP, RACI, environment-access and escalation questions, with source citations |
| B | Export Control & Data Exchange Gatekeeper | Deterministic rules (Data_Tier, Source_Region, Target_Region) → `ALLOWED`, `APPROVAL_REQUIRED` or `BLOCKED`, with policy citation, anonymisation requirements and approver. An LLM can never override the decision. |
| C | Azure DevOps Sprint Pulse | Sprint items, owners, states, story points, blockers and dependencies. Mock data by default. |
| D | Pre-KT & Handover Accelerator | KT transcript → architecture walkthrough, gotchas, Day-1 checklist, 3-question quiz, knowledge-gap ping, approved KB updates |

Demo projects (fictional): **Project Phoenix: Customer Churn Analytics** (Sprint 14), **Project Atlas: Supply Chain Forecasting** and **Project Orion: Field Service Portal**.

Demo roles (simulated, not real authentication): Data Engineer, Data Scientist, Full Stack Developer, UI/UX Developer, Project Architect, Delivery Lead, Product Owner, People Manager, Factory Lead, Tech Lead and Compliance Officer. The default persona is **Karthik S., Data Engineer, Project Phoenix**.

## Design principles

- **Offline first.** Runs without an internet connection or an LLM API key. The default provider is a deterministic `OfflineTemplateProvider`.
- **Business logic outside the UI.** Streamlit only renders. All logic lives in `src/projectpulse/` behind a single skill facade.
- **Backend access control.** Role and project filtering happens before retrieval, not in the wording of the response.
- **Optional integrations stay isolated.** Live Azure DevOps and LLM providers are opt-in through environment variables. No credentials are ever stored in the repo.

## Requirements

- Python **3.10+** (development uses 3.12)
- Git

## Setup

All commands run from the repository root (in GitHub Codespaces: `/workspaces/projectpulse-mvp`).

```bash
python3.12 -m venv .venv            # or any Python >= 3.10
source .venv/bin/activate           # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt # runtime + test dependencies
cp .env.example .env                # optional; defaults already work offline
```

> On Debian or Ubuntu, if `python3.12 -m venv` fails with `ensurepip` missing, run `sudo apt-get install python3.12-venv`.
>
> Streamlit usage telemetry is disabled in `.streamlit/config.toml` (`gatherUsageStats = false`), because this is an offline enterprise prototype.

## Run

```bash
streamlit run app.py                 # Streamlit placeholder (the chat UI arrives in Phase 7)
python scripts/pulse_demo.py         # offline Phase 2 core demo: 8 scenarios, no UI
python scripts/pulse_demo.py 5 --json  # one scenario, full JSON responses
```

Open the URL Streamlit prints (Codespaces forwards port 8501 automatically).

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
pytest                    # full suite, offline (includes a no-network test)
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

> The data layer (`projectpulse.data`) is internal and **unfiltered**. The UI must never import it. All UI-facing retrieval goes through `PulseSkill` (Phase 2), which enforces project membership and the signed-off permission matrix v1.0.

## Repository layout

```
app.py                       Streamlit entry point (placeholder until Phase 7)
src/projectpulse/models.py   Typed domain models
src/projectpulse/skill.py    PulseSkill facade: the single entry point for UI / host assistant
src/projectpulse/core/       Commands, identity, access control, retrieval, intent, aggregates, session
src/projectpulse/llm/        Provider protocol + deterministic OfflineTemplateProvider (default)
src/projectpulse/data/       Schema parser, loader, validator, repository (internal, unfiltered)
src/projectpulse/...         services, integrations (later phases)
ui/                          Streamlit presentation components
data/global/                 Roles, employees, demo personas, permission matrix (generated)
data/projects/<slug>/        Per-project synthetic knowledge base (generated)
data/fixtures/               Knowledge-gap fixtures, NOT searchable (generated)
data/runtime/                Local chat history, favourites, approved KB updates (git-ignored)
scripts/                     Data builder, validator, matrix renderer, pulse_demo.py; synthetic_content/ authoring
tests/                       pytest suite (incl. negative validation tests)
docs/                        mvp_spec.md (spec and architecture), handoff.md (status)
```

## Documentation

- [docs/mvp_spec.md](docs/mvp_spec.md): functionality, architecture, roadmap, RBAC matrix v1.0 and the Phase 2 core design
- [docs/handoff.md](docs/handoff.md): current status, verification results and next steps
- [CLAUDE.md](CLAUDE.md): engineering instructions for the AI pair-programmer

## Disclaimer

This is an independent prototype that uses fictional data only. It is not affiliated with, endorsed by or integrated into any company's systems or AI assistant. The role switcher is a simulated demo feature, not real authentication.
