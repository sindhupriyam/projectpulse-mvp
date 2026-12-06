# ProjectPulse: enterprise integration blueprint (Phase 9)

**Status of this document: a proposal.** ProjectPulse is an MVP on synthetic data. Nothing here claims that ProjectPulse has access to any enterprise assistant (including AiRR Assist), its APIs, or SharePoint, Teams or Azure DevOps tenants. Nor does it claim that any such assistant already has that access. No integration with a host assistant has been implemented or tested. Every capability is classified as one of:

| Label | Meaning |
|---|---|
| **IMPLEMENTED** | Implemented and tested locally in this repository (synthetic data, offline) |
| **MOCK-TESTED** | Implemented, but verified only against mocked HTTP or mock data. Never run against a real service. |
| **SIMULATED** | A stand-in that demonstrates the behaviour, not the real mechanism (for example personas instead of authentication) |
| **PROPOSED** | Design only; not implemented |

## 1. The integration surface (what a host would call)

ProjectPulse is built as a **skill**: a Python service layer with a single facade, plus a thin Streamlit UI that is only one possible client.

| Interface | Location | Purpose | Status |
|---|---|---|---|
| `PulseSkill.handle(PulseRequest, RequestContext) -> PulseResponse` | `src/projectpulse/skill.py` | One conversational turn: command, question or project selection | IMPLEMENTED |
| `PulseSkill.command_catalogue(context)` | `skill.py` | The `/pulse` and `/pulse_project_n` commands this persona may use (read-only) | IMPLEMENTED |
| `PulseSkill.open_citation(record_id, context)` | `skill.py` | Re-authorises and returns one cited record | IMPLEMENTED |
| Typed actions: `submit_export_approval`, `decide_export_approval`, `update_onboarding_item`, `submit_quiz`, `submit_knowledge_gap`, `respond_to_knowledge_gap`, `review_knowledge_gap` | `skill.py`, `handover_facade.py` | The **only** way state changes. Each needs explicit parameters, and most need `confirm=True`. Each is authorised independently. | IMPLEMENTED |
| Read views: `export_approval_requests`, `knowledge_gap_requests`, `onboarding_progress`, `quiz_results`, `handover_package`, `readiness_quiz` | same | Role-filtered queues and views | IMPLEMENTED |
| `provider_status()`, `retrieval_status()`, `prepare_retrieval(context)`, `semantic_ready(context)` | `skill.py` | Operational status and permission-scoped warm-up | IMPLEMENTED |
| `PulseSession` | `core/session.py` | A per-conversation convenience wrapper that holds the persona, project and history | IMPLEMENTED |
| `config.effective_configuration()` | `config.py` | Secret-free effective configuration (defaults, retrieval, provider, ADO mode) | IMPLEMENTED |
| `PulseResponse.to_dict()` | `core/contracts.py` | A JSON-friendly contract: `status`, `intent`, `message`, `data`, `citations`, `follow_ups`, `clarification`, `error_code`, `generation` | IMPLEMENTED |
| Protocols: `ADOClient`, `TextProvider`, `HttpTransport`, `Encoder`, `RankingStrategy` | `integrations/ado/client.py`, `llm/base.py`, `llm/transport.py`, `core/ranking.py` | Replaceable adapters | IMPLEMENTED |

**Contract rules a host must keep:**
- `PulseRequest.text` is untrusted. It is never treated as identity, role, project or configuration.
- `RequestContext.persona_id` is the only identity input, and the backend re-derives role and memberships from trusted records.
- Generated prose (`message`) can never trigger an action. The host must call a typed action explicitly, after a user confirmation in its own UI.

## 2. Capability-by-capability blueprint

| # | Area | MVP today | Status | Production proposal |
|---|---|---|---|---|
| 1 | **`/pulse` discovery** | `/pulse`, `/pulse_project_1..3` and the helper menu. Filtered by membership. | IMPLEMENTED | Register `/pulse` as a host skill command. The host calls `command_catalogue` for its own autocomplete, and never lists commands the user cannot use. |
| 2 | **Identity propagation** | A simulated persona ID chosen in the UI | SIMULATED | The host passes a verified user identity (for example the Entra ID object ID from a validated token) in place of `persona_id`. ProjectPulse maps it to an employee record and never trusts a claim in the request body. |
| 3 | **Entra ID and delegated authorisation** | None. The permission matrix is evaluated against fixtures. | PROPOSED | On-behalf-of (OBO) token exchange so each source call uses the **user's** delegated permissions. ProjectPulse's matrix narrows further but never widens. Group or role claims feed role mapping (row 5). |
| 4 | **Project selection** | Membership-scoped `/pulse_project_n`, re-validated on every request. A thread never mixes projects. | IMPLEMENTED | Project memberships come from an authoritative source (for example security groups or the ADO team membership), not from a local file. |
| 5 | **Role mapping** | 11 synthetic roles, project-scoped memberships, and the approved permission matrix v1.1 | IMPLEMENTED (on fixtures) | Map directory groups to project roles through a governed, reviewed mapping table owned by each project. Deny by default for unmapped users. |
| 6 | **SharePoint adapter** | Records carry simulated `sim://sharepoint/...` locators. No connector exists. | SIMULATED | A read-only ingestion connector (for example Microsoft Graph) that indexes only registered libraries, keeps source ACLs and stores `allowed_role_ids` that can only narrow access. Re-check access at retrieval time using delegated permissions. |
| 7 | **Azure DevOps adapter** | `MockADOClient` (default). `LiveADOClient`: read-only REST 7.1 (current iteration, then WIQL on the explicit path, then batches of at most 200 IDs), allow-listed fields. It needs explicit enablement and a sandbox confirmation. | MOCK-TESTED (live code tested only against mocked HTTP) | Replace the service PAT with per-user delegated access or a managed identity that has read-only scope. Keep the projection and allow-list. Never write to ADO. |
| 8 | **Teams adapter** | KT transcripts and expert responses are synthetic fixtures. No Teams calls exist. | SIMULATED | (a) Transcript ingestion only from recordings the meeting owner has registered, with consent, retention and classification honoured. (b) Expert prompts through a Teams bot, where the reply comes back as a *proposal* into the existing review workflow, never directly into the KB. |
| 9 | **KB ingestion** | A deterministic generator builds synthetic JSON. Approved runtime KB entries are overlaid and re-validated on every load. | IMPLEMENTED (synthetic) | See `docs/knowledge_onboarding.md`: source registration, ownership, classification, stable IDs, freshness and versioning. |
| 10 | **Citations** | Each answer cites record IDs. `open_citation` re-authorises them. A hidden ID gets the same answer as a non-existent one. | IMPLEMENTED | Citations point to the source system URL **only after** a delegated access check. Keep the "same answer for hidden or missing" rule. |
| 11 | **Deterministic policy** | The export gatekeeper is an exact rule lookup that fails closed. RACI, approvers, SLAs and sprint metrics come from structured records. | IMPLEMENTED | Policy rules are owned by Compliance and versioned. ProjectPulse displays and cites them, and never generates or overrides them. Legal review of every rule before use. |
| 12 | **LLM abstraction** | Offline deterministic by default. Optional grounded wording (Gemini, OpenAI, Azure OpenAI) through an injected transport. Output is validated, with fallback to offline. Explicit `PULSE_LLM_ENABLED=true` is required. | IMPLEMENTED (offline). Cloud providers MOCK-TESTED with fake transports only. | Use the host assistant's own approved model endpoint through the `TextProvider` protocol. Keep "the LLM only rewords; it never decides". Keep the prompt limited to the post-authorisation payload. |
| 13 | **Secrets** | Environment variables only. No secrets in the repository (Phase 9 scan). Keys alone never enable a provider. | IMPLEMENTED | A managed secret store (for example Key Vault) with managed identity, rotation and no secrets in application settings. |
| 14 | **Audit** | Runtime records keep requester, approver, timestamps and content hashes. There is no central audit log. | PROPOSED (partial) | An append-only audit trail for every decision, action and disclosure (who, what, when, which records), with no content beyond IDs. Ship it to the enterprise SIEM. |
| 15 | **Durable workflow** | Local JSON stores for a single process | IMPLEMENTED (local only) | A transactional store or workflow engine with idempotency keys, concurrency control and retention. The JSON store is not for multi-worker production use. |
| 16 | **Independent approval** | KB approval needs the Tech Lead's `approve_kb_update` permission. Self-approval is blocked. The single expert-and-approver situation is a labelled **MVP exception**. | SIMULATED (exception) | Require an approver who is different from the responding expert (four-eyes), enforced by the backend. Remove `MVP_EXCEPTION_SINGLE_APPROVER`. |
| 17 | **Data residency** | All processing is local. Embeddings are local ONNX, and queries and documents never leave the machine. | IMPLEMENTED (local) | Host the service, index and any model endpoint in approved regions. Record a data-flow diagram per deployment. Never send content to an embedding or LLM service outside the approved boundary. |
| 18 | **Export control** | Fictional demo rules (POL-EXP-*), deterministic decisions, simulated approvals, and nothing ever transferred | SIMULATED (fictional policy) | Real rules come only from the organisation's export-control function. ProjectPulse remains a **decision-support and request** tool. It never performs a transfer, and any real approval stays in the system of record. |

## 3. Proposed request flow inside a host assistant

```
User ──▶ Host assistant (authenticated session)
          │  /pulse_project_1 "Who approves production deployments?"
          ▼
   Host skill router ──▶ PulseSkill.handle(PulseRequest(text), RequestContext(verified user, project))
                           │ 1. resolve identity + memberships (trusted directory)       [PROPOSED source]
                           │ 2. authorise project and resources (matrix v1.1)            [IMPLEMENTED]
                           │ 3. deterministic services (navigator / compliance / sprint)  [IMPLEMENTED]
                           │ 4. retrieval over the AUTHORISED corpus only + evidence gate [IMPLEMENTED]
                           │ 5. optional grounded wording + validation + offline fallback [IMPLEMENTED/MOCK]
                           ▼
                     PulseResponse(status, data, citations, available actions)
          ◀───────────────┘
   Host renders it. Actions → explicit typed calls after the user confirms in the host UI.
```

## 4. Prerequisites before any real integration

1. A named business owner, a data protection impact assessment and a security review.
2. Approval from each source data owner, covering scope, classification and retention.
3. Delegated authorisation (row 3) **in place of** simulated personas. Personas must never be used with real data.
4. An approved model endpoint and region, if LLM wording is used.
5. Audit (row 14) and a durable workflow (row 15).
6. Compliance sign-off on every export rule. The current rules are fictional.
7. Penetration testing and red-team testing of prompt injection and cross-project isolation on the integrated system.

## 5. What has and has not been verified

**Verified locally (Phase 9):**
- The facade, authorisation, the evidence gate and the deterministic services, by 1356 tests.
- Every demo scene in hybrid and BM25 modes with the network blocked (`scripts/verify_phase9.py`).
- A UI start-up that makes no external connections (`scripts/check_streamlit_offline.py`).

**Not verified:**
- Any host-assistant integration.
- Any real identity provider.
- SharePoint or Teams.
- Live Azure DevOps.
- Any live LLM provider.
- Multi-user concurrency.
- Production performance or availability.
