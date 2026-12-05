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
- Python 3.10+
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

Demonstrate role-aware responses and least-privilege access.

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