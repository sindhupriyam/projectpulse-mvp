# ProjectPulse: knowledge harvesting and project onboarding (Phase 9)

**Status: a proposed design.** The MVP's knowledge base is generated from synthetic content by `scripts/build_synthetic_data.py`. No production ingestion exists. The tier percentages below are **proposed design assumptions, not measured adoption results**.

## 1. The three-tier harvesting model (proposed)

| Tier | Proposed share of project knowledge | Source | Effort |
|---|---|---|---|
| **Tier 1: passive harvesting** | ~70 % | Approved existing project sources: SOPs and architecture documents in registered SharePoint libraries, ADO work items and wiki, registered KT recordings and transcripts | Low. A one-time source registration, then automated, read-only indexing. |
| **Tier 2: structured manifest at kickoff** | ~20 % | A short, structured project manifest completed at kickoff: roles, memberships, RACI, governance approvers and SLAs, export rules, data tiers and regions | Medium. About half a day for the delivery lead and the compliance officer, then maintained as the project changes. |
| **Tier 3: continuous human-approved capture** | ~10 % | Knowledge gaps raised by users, answered by the routed expert, reviewed and published as KB entries | Small but continuous. Each entry needs an expert answer and an explicit review. |

The reasoning behind the split:

- Most knowledge already exists, so ProjectPulse should not ask people to rewrite it (Tier 1).
- Authoritative *decisions*, such as who approves what and which transfer rule applies, must not be inferred from documents, so they come from a small structured manifest (Tier 2).
- The remaining tacit knowledge is captured only when someone actually needs it (Tier 3).

## 2. What exists today, compared with production

| Concern | MVP (implemented, synthetic) | Production (proposed) |
|---|---|---|
| Tier 1 sources | Synthetic records with `sim://` locators for SharePoint, ADO, Teams, the manifest and the KB | Read-only connectors behind approved APIs and delegated permissions (`docs/integration_blueprint.md`) |
| Tier 2 manifest | `manifest.json`, `raci.json` and `export_rules.json` per project, generated from `scripts/synthetic_content/` | Project-owned manifest, edited through a reviewed change process |
| Tier 3 capture | The knowledge loop: SUBMITTED → AWAITING_EXPERT → RESPONSE_RECORDED/PENDING_REVIEW → APPROVED or REJECTED. Expert replies come from synthetic fixtures. | The same states, with expert replies from a Teams bot or form, independent review and a durable store |
| Validation | `scripts/validate_data.py` checks schema, IDs, references, classification, access metadata and forbidden content | The same checks as an ingestion gate. Invalid records are quarantined, never indexed. |
| Generation | A deterministic generator. Generated JSON is never edited by hand. | No generator. Ingestion pipelines write the same record schema. |

## 3. Onboarding a new project (proposed procedure)

1. **Sponsor and owner.** Name a business owner (the delivery lead) and a compliance owner.
2. **Tier 2 manifest** (minimum content, section 4). The delivery lead completes it, the compliance owner completes the export rules, and both are reviewed.
3. **Command.** Allocate the next `/pulse_project_n` command and a stable project code (for example `PHX`).
4. **Memberships and roles.** Map the people to provisioned roles (section 5). Deny by default: a role that is not provisioned on the project grants nothing.
5. **Source registration** (Tier 1, section 7). Register each source with an owner, a classification and an access mapping.
6. **Initial ingestion and validation.** Index only the registered sources and run the validator gate. Only records that pass are indexed.
7. **Smoke test.** Run a fixed set of role-by-role questions, mirroring `scripts/verify_phase9.py`. Answers must be cited, abstentions honest, and the cross-project and least-privilege checks must pass.
8. **Go live for members.** The project appears in `/pulse` only for its members.
9. **Tier 3 runs from day one.** Knowledge gaps route to the RACI Accountable, then to the project's KB approver.

No new business logic is written per project. Steps 2–6 are **data**. The services (navigator, compliance, sprint, handover, knowledge loop) are generic and read the project's records.

## 4. Minimum manifest (Tier 2)

Based on the fields the MVP actually uses (`data/projects/<slug>/manifest.json`):

| Field | Purpose | Required |
|---|---|---|
| `project_id`, `code`, `slug`, `name`, `command` | Stable identity and the `/pulse_project_n` command | Yes |
| `description`, `business_domain` | Objectives and scope (answers "what are the project objectives?") | Yes |
| `owner_id`, `owner_role_id` | Accountable owner of the manifest | Yes |
| `provisioned_role_ids` | Which of the 11 roles exist on this project (for example Atlas has no Full Stack or UI/UX roles) | Yes |
| `memberships` (`employee_id`, `role_id`, `joined_on`, `is_new_joiner`) | Who may open the project, and in which role | Yes |
| `governance` (`approval_type`, `approver_id`, SLA, policy reference) | Who approves production deployments, cross-border transfers and KB updates | Yes |
| `data_tiers`, `regions` | The vocabulary for export checks | Yes, if any data leaves a region |
| `current_sprint_id` | Which sprint is "current" (never inferred from the highest number) | If Sprint Pulse is used |
| `integrations` | Registered sources and their mode (simulated, or live in future) | Yes |
| `classification`, `version`, `updated_at` | Governance of the manifest itself | Yes |

## 5. Roles and RACI

- **Roles.** The 11 global roles are fixed. A project provisions a subset of them. The permission matrix (`data/global/permission_matrix.json`, v1.1 APPROVED) is global, but every grant is **project-scoped** through membership.
- **RACI.** Each activity has exactly one Accountable, one or more Responsible, and optional Consulted and Informed roles. Records are `RACI-<CODE>-nn`, linked to SOPs and governance records. The Navigator reads assignments only from these records; similarity may select the *activity*, never the assignment.
- **Changes.** A RACI change is a manifest change: reviewed, versioned and effective from its `updated_at`.

## 6. Export-control rule configuration

- One record for each tier, source region and target region combination: `EXR-<CODE>-<tier>-<src>-<tgt>`.
- Each record holds `decision` (ALLOWED, APPROVAL_REQUIRED or BLOCKED), `policy_id`, `required_controls`, `approver_id`, `sla_hours` and `rationale`.
- **Owner:** the Compliance Officer for the project. Sensitivity is `EXPORT_CONTROLLED`.
- The engine is an **exact lookup that fails closed**: an unconfigured combination is BLOCKED, as is any rule that is invalid or misconfigured. A rule is never derived from documents, similarity or an LLM.
- In production, rules must come from the organisation's export-control function and be legally reviewed. The MVP's POL-EXP-* policies are fictional.

## 7. Data-source registration and ownership (Tier 1)

Each source is registered with:

| Attribute | Example | Why |
|---|---|---|
| Source system and container | SharePoint library, ADO project or team, Teams meeting series | Scope: nothing outside a registered container is indexed |
| **Source owner** | A named person and role | Accountable for accuracy, access and retirement |
| **Classification** | PUBLIC, INTERNAL, CONFIDENTIAL or RESTRICTED | Drives the highest classification of any derived KB entry |
| **Access mapping** | The matrix resource (for example `docs.architecture`) plus optional `allowed_role_ids` that can only narrow access | Record-level narrowing; it never widens a matrix grant |
| Summary record | An optional, separately authorised `Summary` record | Summary-only roles read pre-sanitised summaries only, never raw content summarised by an LLM |
| Restricted terms | Terms that must never appear in wider-audience content | Validation and leakage checks |
| Refresh cadence | For example daily or weekly | Freshness (section 9) |

KT recordings and transcripts additionally need the meeting owner's consent, a retention period, and removal of personal remarks before indexing.

## 8. Classification, permissions and stable identifiers

- **Classification** is set at the source and inherited. A derived KB entry takes the highest classification among its sources, and validation rejects `CLASSIFICATION_LOWERED`.
- **Visibility of a derived entry:**
  - Start from the roles with `read_full` on `kb.entries`.
  - Intersect them with the readers of every source the entry relies on: its `related_ids` and the record IDs named in its text.
  - Publication can narrow this set but never widen it. Validation rejects `VISIBILITY_WIDENED`.
  - A wider-audience version must be a separate, separately reviewed record.
- **Stable IDs** follow the pattern `<TYPE>-<CODE>-<nn>`, for example SOP-REL-04, RACI-PHX-16, TR-PHX-KT-03 and KB-PHX-014.
  - An ID is never reused.
  - A moved document keeps its ID, and its locator changes.
  - Citations, RACI links, work-item governance references and KB provenance all use these IDs, so links survive re-ingestion.

## 9. Freshness and versioning

- Every record carries `version`, `created_at` and `updated_at` (already in the MVP schema).
- **Proposed:** a freshness policy per source type, for example SOPs reviewed every 12 months and KT material every 6 months.
  - An overdue record is shown with a "review due" marker and routed to its owner.
  - It is never silently dropped.
- **Proposed:** a new source version replaces the indexed version atomically. Earlier versions are kept for audit, and citations show the version used.
- A published KB entry records its provenance (`related_ids`, expert, approver and content hash). If a source it depends on changes, the entry is proposed for re-review.

## 10. Approval and publication (Tier 3)

Implemented in the MVP (`services/knowledge_gaps.py`, `services/knowledge_base.py`, `data/overlay.py`):

1. A user's question is a **gap** only if the authorised corpus does not answer it lexically. Semantic-only support is a POSSIBLE_GAP.
2. The user submits it explicitly. Chat never submits anything.
3. It routes to the RACI Accountable of the matched activity, then to the project's KB approver.
4. The expert responds (in the MVP, a synthetic fixture).
5. The response is held as **pending**: never in the corpus, and never shown to anyone except the reviewer.
6. A reviewer holding `approve_kb_update` approves, with the content hash and confirmed readers that are a subset of the derived readers. Self-approval and duplicates are blocked.
7. On publication the overlay re-validates every approved entry on every load, and retrieval refreshes.

**Production change required:** an independent reviewer. The MVP's single expert-and-approver case is a labelled exception (`MVP_EXCEPTION_SINGLE_APPROVER`).

## 11. Knowledge-gap feedback

- Gap categories: KNOWLEDGE_GAP, POSSIBLE_GAP, ANSWERED, AMBIGUOUS, OFF_TOPIC, NOT_PERMITTED, ALREADY_REQUESTED and RETRIEVAL_UNAVAILABLE.
- **Proposed:** a monthly per-project report of gap counts by topic, time to close and rejected requests. Roles with aggregate access (Delivery Lead, Project Architect, Tech Lead) see it with groups smaller than 2 merged.
- **Proposed:** a high gap rate on a topic is a signal to register a missing Tier 1 source or extend the Tier 2 manifest, not to tune the evidence gate.

## 12. Scaling beyond three synthetic projects

| What scales by configuration | What stays the same code |
|---|---|
| The `/pulse_project_n` command, manifest, memberships, RACI, export rules and registered sources per project | Every service: navigator, compliance, sprint analytics, handover, knowledge loop |
| The permission matrix (global, versioned, approved) | Authorisation (`AccessControlService`), evidence gate, citations |
| Per-project corpus and embedding cache namespace (`CachedEncoder.scoped`) | Retrieval (BM25, semantic, hybrid) |

Known limits that must change before scaling (future production requirements):

- **Retrieval index.** The MVP ranks each authorised corpus in memory per request. With thousands of documents per project, use a persistent per-project index that still filters by authorisation **before** ranking. Introducing a vector database needs explicit approval (CLAUDE.md).
- **Storage.** The JSON runtime stores are single-process. Use a transactional store.
- **Identity and membership.** These must come from the directory, not files.
- **Ingestion operations.** Monitoring, quarantine and owner notifications.
- **Evaluation.** A per-project question set for regression, with expected answers owned by the project, never tuned to.
