# ProjectPulse

> **Status:** Phase 0 (scaffold). Prototype. **All demo content is synthetic and fictional.**

ProjectPulse is a project-aware, role-aware intelligence assistant. It is designed as a modular **skill** for an existing enterprise AI assistant, not as a standalone chatbot. A command such as `/pulse_project_1` selects a project and loads only the context the current (simulated) role is authorised to see.

## Capabilities (planned)

| # | Capability | What it does |
|---|---|---|
| A | Lifecycle, SOP & RACI Navigator | Answers SDLC, SOP, RACI, environment-access and escalation questions, with source citations |
| B | Export Control & Data Exchange Gatekeeper | Deterministic rules (Data_Tier, Source_Region, Target_Region) → `ALLOWED`, `APPROVAL_REQUIRED` or `BLOCKED`, with policy citation, anonymisation requirements and approver. An LLM can never override the decision. |
| C | Azure DevOps Sprint Pulse | Sprint items, owners, states, story points, blockers and dependencies. Mock data by default. |
| D | Pre-KT & Handover Accelerator | KT transcript → architecture walkthrough, gotchas, Day-1 checklist, 3-question quiz, knowledge-gap ping, approved KB updates |

Demo projects (fictional): **Project Phoenix: Customer Churn Analytics** (Sprint 14), **Project Atlas: Supply Chain Forecasting** and **Project Orion: Field Service Portal**.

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

## Run

```bash
streamlit run app.py
```

Open the URL Streamlit prints (Codespaces forwards port 8501 automatically).

## Test

```bash
pytest
```

## Repository layout

```
app.py                 Streamlit entry point (thin)
src/projectpulse/      Skill package: core, services, llm, data, integrations
ui/                    Streamlit presentation components
data/projects/         Synthetic knowledge base (per-project JSON)
data/runtime/          Local chat history, favourites, approved KB updates (git-ignored)
scripts/               Utility scripts (e.g. data validation)
tests/                 pytest suite
docs/                  mvp_spec.md (spec and architecture), handoff.md (status)
```

## Documentation

- [docs/mvp_spec.md](docs/mvp_spec.md): functionality, architecture, roadmap and draft RBAC matrix
- [docs/handoff.md](docs/handoff.md): current status, verification results and next steps
- [CLAUDE.md](CLAUDE.md): engineering instructions for the AI pair-programmer

## Disclaimer

This is an independent prototype that uses fictional data only. It is not affiliated with, endorsed by or integrated into any company's systems or AI assistant. The role switcher is a simulated demo feature, not real authentication.
