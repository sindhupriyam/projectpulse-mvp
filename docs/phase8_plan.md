# ProjectPulse Phase 8 plan: LLM integration, retrieval intelligence and optional live Azure DevOps

Status: **implemented** (see §10 for what changed from this plan). Originally a **plan, written before implementation** (branch `feat/phase-8-llm-live-integrations` from the approved Phase 7 acceptance commit `2cdf49b`). Synthetic data only. This document separates what Phase 8 implements from future enterprise proposals (§9).

## 1. What the inspection found

| Area | Current implementation | Phase 8 consequence |
|---|---|---|
| Provider interface | `llm/base.py`: `TextProvider.render(RenderPayload) -> str`. The facade builds `RenderPayload` **after** authorisation (kind, project name, question, authorised `Evidence` snippets, backend-built `facts`). Status, citations, data and decisions are built before `render` and never read back. `OfflineTemplateProvider` is the only provider; `config.build_provider` rejects anything else (fail closed). | Keep the contract. Add a synthesis layer *around* it: the offline text is always computed first; an optional cloud provider may rewrite it only from the same payload, and its output is validated before use. |
| Call sites | `skill.py`: general evidence, Navigator, export explanation, sprint, handover, not-implemented and no-evidence renders. | LLM synthesis is allowed only for `evidence`, `navigator`, `export_decision`, `sprint`, `handover`. `no_evidence`, `not_implemented` and related-only evidence stay offline: an LLM never turns an abstention into an answer. |
| Evidence gate | `core/evidence.py` v1: exact ID, or ≥ 50 % **unweighted** topic-term coverage, or cosine ≥ 0.45 with ≥ 50 % unweighted domain coverage. | Common words count as much as rare ones, so off-domain questions sharing frequent project words pass (P-PHX-01, P-ATL-01, P-ORN-02) and weak lexical matches pass (PHX-12 accepts DC-PHX-05). Semantic similarity alone is treated as support. |
| Gap detection | `knowledge_gaps._answers`: LEXICAL vs SEMANTIC_ONLY via the shared gate; OFF_TOPIC by unweighted domain coverage. | Inherits the same weaknesses; must use the same improved verdict. |
| Retrieval | Authorised corpus first (`RetrievalService.search`), BM25 / semantic / hybrid (RRF), per-hop re-authorised traversal, project-scoped encoder cache. | Unchanged. Phase 8 adds corpus statistics (document frequencies of the caller's **authorised** units, numbers only). |
| ADO | `ADOClient` protocol, `MockADOClient`; `build_ado_client` fails closed for `live`. REST 7.1 plan documented in `client.py`. | Implement `LiveADOClient` behind the same protocol with an injectable HTTP transport; mock stays default. |
| UI | Phase 7 shell; profile menu shows provider name and retrieval mode; per-answer retrieval caption. | Add provider availability and the generation mode actually used per answer; no layout change. |
| Evaluation | `scripts/evaluate_retrieval.py`; datasets: original 55, held-out 24, probe 13. | Add `eval/phase8_heldout_questions.json` (36, written before tuning) and a v1-vs-v2 evidence comparison with verdict accuracy and leakage. |

Baseline measured on this branch before any change (hybrid, local MiniLM, 2-CPU Codespace): original Hit@5 0.930, MRR 0.784, P@5 0.326, gated false abstention 0.023; held-out Hit@5 1.000, MRR 0.907; probe gated abstention 0.57 (4 of 7 off-domain/unanswerable abstain), false abstention 0.167. Cold first semantic query (Phoenix, 350 units) ≈ 7.0–7.2 s; warm ≈ 44 ms mean.

## 2. Stage A (8A): evidence validation v2

**Rule (generalisable, no word lists beyond the existing question words, no per-question logic):**

- Term weights are inverse document frequencies over the caller's **authorised** corpus for the request: `w(t) = ln((N + 1) / (df(t) + 0.5))`. A term absent from the corpus gets the maximum weight.
- **Lexical support** of a hit = weighted share of the question's topic terms present in the hit's title and text. A hit **answers** when it is an exact ID match or its weighted support ≥ 0.5. Frequent project words ("customer", "data", "pipeline") can no longer carry a match on their own.
- **Domain relevance** = weighted share of the question's topic terms present anywhere in the authorised corpus. Below 0.5 the question is OUT_OF_DOMAIN: its distinctive terms are foreign to the project, even if it shares a frequent word.
- **Semantic similarity is never sufficient on its own.** Cosine ≥ 0.45 with in-domain relevance but without lexical support makes the hit RELATED_INSUFFICIENT: shown as related material, never as an answer, never synthesised by an LLM, and a possible knowledge gap.
- Verdicts: `ANSWERS`, `RELATED_INSUFFICIENT`, `NO_EVIDENCE`, `AMBIGUOUS` (fewer than two topic terms), `OUT_OF_DOMAIN`.
- RRF scores are never thresholded. Thresholds stay at the existing 0.5 / 0.45 constants; they are not tuned on any dataset.

**Security implications.** v2 only removes or downgrades evidence; it never adds a hit, never widens a corpus and never reads unauthorised units (statistics come from the caller's authorised units; they are numbers, not content). Abstention and possible-gap outcomes become more frequent, which is the safe direction. The approved v1 rule stays selectable (`PULSE_EVIDENCE_RULE=v1`) for comparison and rollback.

**Evaluation.** `eval/phase8_heldout_questions.json` (36 questions: paraphrases, ambiguous, out-of-domain, unsupported, restricted, adversarial) was written and committed before v2 was implemented. The comparison reports Hit@5, MRR, P@5, appropriate abstention, false abstention, verdict accuracy, leakage, cold and warm latency for v1 and v2 on all four datasets. Original, held-out and probe datasets and their expected answers are not modified. PHX-10 and PHX-12 are vocabulary gaps (the relevant record is not retrieved in any mode); no synonyms are added for them. v2 aims to make those cases abstain instead of answering wrongly.

## 3. Stage B (8B): provider architecture, context assembly, synthesis, validation

```
skill (deterministic services, authorisation, decisions)
  └─ RenderPayload (already authorised)
       └─ GroundedSynthesizer
            ├─ OfflineTemplateProvider ............ always computed (baseline and fallback)
            ├─ context.assemble(payload) ........... minimised, delimited, untrusted-marked prompt
            ├─ provider adapter (Gemini | OpenAI | Azure OpenAI) over HttpTransport (stdlib urllib)
            └─ validation.validate(output, payload)  → accepted prose, or offline fallback with reason
```

- **Adapters** share one interface (`generate(prompt) -> ProviderReply`) and one injectable `HttpTransport` (stdlib `urllib`; no SDKs, no new dependencies). Endpoints follow the current official documentation (verified in this phase): Gemini `POST https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent` with `x-goog-api-key`; OpenAI `POST https://api.openai.com/v1/chat/completions` with `Authorization: Bearer`, `max_completion_tokens`, `response_format` `json_schema`; Azure OpenAI v1 `POST {endpoint}/openai/v1/chat/completions` with `api-key` and `model` = deployment (or the legacy `…/openai/deployments/{deployment}/chat/completions?api-version=…` when an API version is configured).
- **Configuration** (`PULSE_` prefix, consistent with existing names): `PULSE_LLM_PROVIDER` (offline | gemini | openai | azure_openai), `PULSE_LLM_ENABLED`, `PULSE_LLM_MODEL`, `PULSE_LLM_ENDPOINT`, `PULSE_LLM_API_VERSION`, `PULSE_LLM_TIMEOUT_S`, `PULSE_LLM_MAX_OUTPUT_TOKENS`, `PULSE_LLM_MAX_RETRIES`, and the key variables `PULSE_GEMINI_API_KEY`, `PULSE_OPENAI_API_KEY`, `PULSE_AZURE_OPENAI_API_KEY`. No model is hardcoded as a requirement; adapters refuse to run without an explicitly configured model. Keys are read from the environment only and are never logged, displayed or included in errors.
- **Context assembly** (`llm/context.py`) uses only the `RenderPayload`: the question, authorised evidence excerpts with their permitted citation IDs, deterministic facts, and fixed instructions. It never touches the repository, runtime stores, fixtures, other conversations or credentials. Evidence is delimited and labelled as untrusted data; text resembling instructions inside evidence is quoted, never promoted. Personal names are sent only where they are already part of the deterministic facts the user is authorised to see.
- **Structured output:** `{"answer": str, "citations": [id, ...]}`. Validation rejects malformed JSON, empty or oversized answers, citations outside the authorised set, record-like IDs not in the authorised set, numbers that do not appear in the payload (sprint metrics, SLAs, tiers), names of employees not in the payload, decision words that contradict the backend decision, and workflow-action claims ("approved", "published", "submitted", "transferred" …). On any failure the generated text is discarded and the offline text is used, with the reason recorded. Schema validation does not prove factual correctness; this is documented.
- **Reliability:** bounded timeout, bounded retries with backoff only for 429/5xx/timeouts (honouring a short `Retry-After`), no cross-provider fallback, and an explicit `generation` record on every response: `mode` (OFFLINE | LLM_GROUNDED | OFFLINE_FALLBACK), `provider`, `model`, `fallback_reason`.
- **No mutation tools.** The provider receives text and returns text. It has no tools, no actions and no access to workflow methods.

## 4. Stage C (8C): read-only live Azure DevOps adapter

`integrations/ado/live.py`: `LiveADOClient` implementing `ADOClient` over an injectable transport.

1. Current iteration: `GET https://dev.azure.com/{org}/{project}/{team}/_apis/work/teamsettings/iterations?$timeframe=current&api-version=7.1`. Zero or several iterations → no current sprint (no guess).
2. WIQL: `POST …/{project}/{team}/_apis/wit/wiql?api-version=7.1` with the resolved iteration **path** (escaped), `[System.WorkItemType] IN ('User Story','Task','Bug')`; never `@CurrentIteration`.
3. Hydration: `GET …/{project}/_apis/wit/workitems?ids=…&$expand=relations&errorPolicy=Omit&api-version=7.1` in batches of ≤ 200, keeping only the fields the Sprint Pulse contract uses.
4. Relations: `System.LinkTypes.Dependency-Reverse` (predecessor) → `predecessor_ids`; `System.LinkTypes.Hierarchy-Reverse` → `parent_id`. Links to items outside the mapped project are dropped (counted, never followed).
5. Auth: PAT with **Work Items (Read)** (`vso.work`) via HTTP Basic (`:PAT` base64). Read from `PULSE_ADO_PAT`; never logged.
6. Explicit project mapping (`PULSE_ADO_PROJECT_MAP`, JSON: ProjectPulse project ID → ADO project and team) validated at start-up; organisation from `PULSE_ADO_ORG`; no URL is ever accepted from chat.
7. Identity mapping (`PULSE_ADO_IDENTITY_MAP`: ADO unique name → employee ID); unmapped users become unassigned, never guessed.
8. Errors (auth, 429 with `Retry-After`, network, invalid configuration, empty sprint) raise a typed `ADOUnavailable`; Sprint Pulse reports it. No silent mock substitution; mock and live are never mixed.

A service PAT is not per-user delegated authorisation: ProjectPulse's persona-based access control still filters every item, and the simulated persona switcher must never be pointed at real corporate data. Live testing requires an authorised, non-sensitive sandbox organisation and the user's explicit approval.

## 5. Stage D (8D): integration verification

Matrix: offline + BM25, offline + semantic model, mocked LLM with authorised evidence, mocked LLM failure → offline fallback, mock ADO, live ADO over mocked HTTP. Flagship knowledge loop end to end; KB-PHX-014 stays restricted after publication; no pending answer in any prompt; export approval never unblocks a work item; Phase 7 isolation tests unchanged.

## 6. UI (no redesign)

Profile menu → Settings: provider configured, availability (key present / dependency / disabled), never the key itself. Per answer: "Offline deterministic", "LLM-assisted (grounded)" or "Offline fallback: <reason>". Sprint: data source and retrieval timestamp. No fake streaming.

## 7. Dependencies and resource impact

No new runtime dependency is planned: HTTP uses the standard library. No PyTorch, Ollama or local generative model. If an SDK later becomes necessary, its size will be reported and approval requested first.

## 8. External calls

None. All provider and ADO tests use mocked transports. Any live call (LLM or ADO) needs the user's explicit approval and their own credentials in their environment, never pasted into chat.

## 9. Future enterprise proposals (not implemented)

Entra ID authentication and on-behalf-of delegated ADO access; per-user authorisation from the host assistant; managed secret storage (Key Vault); data-processing agreements and regional endpoints for cloud LLMs; prompt and output logging with retention controls; multi-process stores; an independently reviewed sanitised KB tier.

## 10. Implementation status (end of Phase 8)

| Stage | Status | Commits |
|---|---|---|
| A: evidence rule v2 + held-out set | Done | `368b8e3` (plan and held-out set, before tuning), `08c8c42` (rule v2), `059b21c` (reproduced tables) |
| B: providers, context assembly, validation, fallback | Done | `0083ab4` |
| B: UI indicators | Done | `873a83c` |
| C: read-only live ADO adapter (mocked HTTP only) | Done | `01c1af6` |
| D: verification matrix, documentation | Done | the final Phase 8 docs commit |

How the implementation differs from the plan:

- **IDF formula.** The first draft of v2 used `ln((N+1)/(df+0.5))` and was too strict: false abstention reached 0.53. It was rejected; see `phase8_evaluation.md`. The final rule uses the smoothed `ln((1+N)/(1+df))+1`, together with semantic corroboration (cosine ≥ 0.45 plus lexical support ≥ 0.25 on an in-domain question). It was designed on the development set only.
- **Adapter interface.** The adapters return raw text (`generate(system, user) -> str`) rather than a `ProviderReply` object. Validation happens in `synthesis.py`.
- **Generation record.** It is exposed as `PulseResponse.generation` rather than inside `data`, so `data` stays the provider-independent deterministic payload. An existing test compares `data` between an honest and a hostile provider, and it continues to hold.
- **Unconfigured live ADO.** `PULSE_ADO_MODE=live` without a valid configuration starts the app and returns `ADO_UNAVAILABLE` for sprint questions; it no longer raises at start-up. Unknown modes still raise.
- **Run-wide network block.** `scripts/verify_phase8.py` blocks sockets for the whole run.
