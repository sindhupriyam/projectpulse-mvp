# ProjectPulse: demonstration script (Phase 9)

**Synthetic data only.** Every project, person, policy, work item and transcript is fictional. The export decisions are fictional demo rules, not legal, regulatory or export-control guidance. The persona switcher is a simulated demo feature, not authentication.

Every prompt below was run through the backend by `scripts/verify_phase9.py`, under hybrid and BM25 retrieval. That run used a temporary runtime directory, with the network blocked, and passed 64 of 64 steps. The screens were checked in the Streamlit UI at 1280 and 1440 px. The expected results are what those runs returned. Re-run `python scripts/verify_phase9.py` before any demonstration. If a result differs, trust the run, not this page.

Legend:
- **[STATE]** marks a step that writes a synthetic runtime record. Reset afterwards: see "Reset" below.
- *Hybrid/BM25* notes the only place where the two retrieval modes differ visibly.

---

## 0. Before you present (about 3 minutes)

1. **Check readiness.** Run `python scripts/preflight.py`. Expect every line `[OK]`: retrieval "configured hybrid, effective hybrid", provider offline, ADO mock, evidence rule v2, and finally "READY for an offline demonstration."
2. **Check the scenes.** Run `python scripts/verify_phase9.py`. Expect: "64/64 steps passed", 0 network attempts, `data/runtime` unchanged.
3. **Start fresh** (only if you demonstrated before): stop the app, run `python scripts/reset_demo.py --confirm reset-synthetic-demo`, then restart it.
4. **Start the app.** Run `python -m streamlit run app.py`. In Codespaces, open the forwarded port 8501.
5. **Warm up semantic retrieval.** The first hybrid question for a persona and project embeds that persona's authorised corpus once. Measured: about 6 s on the 2-CPU Codespace, and up to about 10 s through the UI. Choose one:
   - Open the profile avatar → Settings → tick **Prepare automatically for this persona and project**, then wait for "Semantic index: ready".
   - Or ask one throwaway hybrid question, for example "Where does the feature store live?", as Karthik, and then click **New Chat**.

   Warm-up embeds only the current persona's authorised records (`tests/test_phase5_retrieval.py::test_warm_up_embeds_only_the_authorised_corpus`). Repeat it for Vikram Menon if you will use him in Scene F after a restart.
6. **Confirm the default persona.** The profile menu should show **Karthik S., Data Engineer (PHX)**, active project **Project Phoenix**.

**What the screen always shows.**
- The context strip: project, role, `Retrieval: Hybrid` and "SYNTHETIC DEMO: fictional data".
- Under each answer: "Answer: offline deterministic" and the retrieval mode actually used.
- The footer: `prototype v1.0.0-mvp · synthetic demo · offline`.

**Switching persona.** Use the profile avatar → **Demo persona**. A persona or project change in a non-empty chat opens a new chat; chats of other personas are never listed.

---

## 1. Scene list (the full 10-minute version)

### Scene 0: Discovery, as Karthik (DE)

| Step | Action or prompt | Expected (verified) | Screen | Narration |
|---|---|---|---|---|
| 0.1 | Click **+** in the composer | The helper menu lists `/pulse` and `/pulse_project_1` only | Two-column helper: commands on the left, details on the right | "ProjectPulse shows only what this persona may open. Karthik is a member of Phoenix only, so Atlas and Orion don't even appear." |
| 0.2 | Type `/pulse` | SUCCESS; lists Phoenix with Karthik's role and capabilities | Project list card | "`/pulse` is the discovery command a host assistant would expose." |
| 0.3 | Type `/pulse_project_1` | SUCCESS; the Phoenix context is loaded | Context strip shows Phoenix · Data Engineer | "One command selects a project and loads only its authorised context." |

### Scene A: Onboarding, as Karthik (DE)

| Step | Prompt | Expected (verified) | Citations | Narration |
|---|---|---|---|---|
| A.1 | What are the project objectives? | SUCCESS (Navigator document answer) | PRJ-PHX | "Every answer is traceable to a source record." |
| A.2 | What are my responsibilities as a Data Engineer? | SUCCESS (role responsibilities from RACI) | RACI-PHX-03 … RACI-PHX-08 | "Responsibilities come from structured RACI records, not from an LLM's guess." |
| A.3 | I am new to this project. Where should I start? | SUCCESS (role-specific handover package) | WIKI-PHX-01 … | "A Day-1 package tailored to the Data Engineer role." |
| A.4 | Explain the data pipeline architecture | SUCCESS (architecture walkthrough) | WIKI-PHX-01 … | "The walkthrough a new joiner would normally get from a busy tech lead." |

### Scene B: Process Navigator, as Karthik (DE)

| Step | Prompt | Expected (verified) | Citations | Narration |
|---|---|---|---|---|
| B.1 | What is the process for deploying to production? | SUCCESS (procedure) | SOP-REL-04, RACI-PHX-16, GLS-PHX-31, KB-PHX-005 | "The procedure, with its source. Reading a procedure is not permission: ProjectPulse never deploys anything." |
| B.2 | Who approves production deployments? | SUCCESS: "Production deployment approvals: Vikram Menon (Tech Lead), 24-hour SLA, under SOP-REL-04." The RACI table shows A and R Tech Lead (Vikram Menon), C Delivery Lead (Arjun Desai), and I Compliance Officer and Product Owner. | PRJ-PHX, RACI-PHX-16, SOP-REL-04 | "Who is accountable, who does the work, who is consulted and who is informed, straight from the project's RACI." |
| B.3 | What is the escalation process? | SUCCESS | SOP-GEN-03 | "And where to go when it's stuck." |

### Scene C: Export Control Gatekeeper, as Karthik (DE)

| Step | Prompt or action | Expected (verified) | Citations | Narration |
|---|---|---|---|---|
| C.1 | Can I transfer Tier 3 data from EU to India? | **APPROVAL_REQUIRED** · T3 · EU → IN. Transfer authorised? **No**. Approval required? **Yes**. Policy POL-EXP-09. Approver **Ananya Rao**, SLA 48 hours (target). Required controls: deterministic keyed tokenisation of direct identifiers in the EU before transfer; re-identification capability stays in the EU; log the transfer against the approval reference. Footer: "no data has been transferred". | POL-EXP-09, EXR-PHX-T3-EU-IN | "This decision is a deterministic lookup of the project's rule. No language model decides it, and nothing can override it." |
| C.2 **[STATE]** | In the **Request approval** card, tick the controls confirmation, then click **Submit simulated approval request** | SUCCESS; request PENDING; `transfer_executed: false` | none | "Checking is not approving. This only records a simulated request for the designated approver. Nothing is sent or transferred." |
| C.3 **[STATE]** *(optional, 10-minute version)* | Switch persona to **Ananya Rao, Compliance Officer (PHX)**. Open **Workflow items · action needed**, then click **Approve (simulated)** | SUCCESS; simulated approval only; nothing is transferred | none | "Only the designated approver sees the Approve button, and the backend checks it again. A simulated approval is not a transfer." |
| C.4 *(optional)* | As Karthik: Is moving Tier 3 data from EU to US allowed? | **BLOCKED** | POL-EXP-11, EXR-PHX-T3-EU-US | "A different rule, a different answer, and still deterministic." |

**Avoid** "Tier 4" in the demo. No Tier 4 rule is configured, so the engine correctly fails closed with BLOCKED and no policy citation. That is the right behaviour, but it is hard to explain on stage. "Can I send PII from EU to IN?" returns CLARIFICATION_REQUIRED (it asks for the tier). It is a good optional example of the gatekeeper refusing to guess.

### Scene D: Sprint Pulse (mock Azure DevOps), as Vikram Menon (TL)

Switch persona to **Vikram Menon, Tech Lead (PHX)**. The Tech Lead has the full sprint view.

| Step | Prompt | Expected (verified) | Citations (first) | Narration |
|---|---|---|---|---|
| D.1 | How is the current sprint progressing? | Sprint 14: **17 items** (4 done, 8 in progress, 2 blocked, 3 to do). **23.5 %** of items done; **6 of 57 points (10.5 %)**. 2 child estimates excluded. Blockers #4015 and #4018. Dependency chain diagram. Risk indicators ACTIVE_BLOCKERS 2, CROSS_ROLE_DEPENDENCY 1 and OUTSTANDING_APPROVAL_DEPENDENCY 1 (OBSERVED_FACT). Recommended next actions. Labelled mock data. | SPR-PHX-14, POL-EXP-09, SOP-GEN-03, EXR-PHX-T3-EU-IN, DC-PHX-04, WI-4015 (+3) | "Item completion and point completion are different numbers, and we show both. Every metric is deterministic arithmetic; no AI estimates progress." |
| D.2 | Why is ADO #4018 blocked? | "blocked by #4015". Notes that a simulated approval "does not unblock" the item. | WI-4018, POL-EXP-09, SOP-GEN-03, SOP-ML-01, RSK-PHX-01 | "#4018 (Data Science) waits on #4015 (Data Engineering), which waits on the compliance sign-off. The dependency comes from structured `blocked_by` fields, not similarity." |
| D.3 | What dependencies exist between Data Engineering and Data Science? | The cross-role dependency | SPR-PHX-14, WI-4015, WI-4018 | "The cross-team dependency a Delivery Lead needs to see on Monday morning." |
| D.4 | What should the Data Engineering team resolve first? | RESOLVE_FIRST, ordered #4015, #4031, #4012 | SPR-PHX-14, POL-EXP-09, WI-4015, WI-4031, WI-4012 | "A documented rule ranks this. It is not a prediction." |

Say explicitly: **"ProjectPulse never updates Azure DevOps."** Even after the simulated approval in C.3, #4015 stays Blocked: the item owner changes the state in ADO. Ownership is not blame, and SLAs are targets.

*(Optional)* Switch to **Helen Brooks, Factory Lead (PHX)** and ask "How is the current sprint progressing?". The answer is aggregate only, with no titles, names or IDs. This shows least privilege.

### Scene E: Pre-KT and handover, as Karthik (DE)

| Step | Prompt | Expected (verified) | Citations | Narration |
|---|---|---|---|---|
| E.1 | Prepare me for my first KT session | KT preparation | TR-PHX-KT-01 … | "Synthetic KT transcripts, turned into a briefing." |
| E.2 | What technical gotchas should I know? | Pipeline gotchas | TR-PHX-KT-01 … | "The things that usually take a new joiner three weeks to learn the hard way." |
| E.3 | Generate my Day-1 checklist | Onboarding checklist (the seeded demo progress shows 6 of 9 complete) | none (structured) | "Only Karthik can tick his own items, through an explicit confirmed action." |
| E.4 | Give me a readiness quiz | 3 questions; no answers are sent before submission | none | "A readiness self-check, not a performance assessment." |
| E.5 **[STATE]** | Answer and submit the quiz | SUCCESS; explanations with sources | PRJ-PHX, POL-EXP-09, SOP-REL-04, RACI-PHX-05 | "Individual results go only to Karthik and his People Manager. Leads see aggregates." |

"Summarise the relevant KT sessions" (KT summary) and "What should I learn on my first day?" (checklist) are verified alternatives.

### Scene F: The self-healing knowledge loop (flagship)

Question **Q** (copy exactly; it is also the last Handover example in the helper menu):

> After the quarterly tokenisation salt rotation, how do we keep historical customer tokens in the IN feature store joinable without re-identifying anyone outside the EU?

| Step | Persona | Action | Expected (verified) | Narration |
|---|---|---|---|---|
| F.1 | Karthik (DE) | Ask **Q** | *Hybrid:* SUCCESS. The answer opens "Related authorised sources from Project Phoenix… They were matched mainly by meaning, so check whether they answer your question". It cites TR-PHX-KT-03, ADR-PHX-004 and SOP-PII-01, and carries the notice "Only related material was found (by semantic similarity); no authorised source answers this directly…", category **POSSIBLE_GAP**. *BM25:* **NO_EVIDENCE**, category **KNOWLEDGE_GAP**. Both route to **Vikram Menon (Tech Lead)**, the RACI Accountable. | "ProjectPulse found related material, but nothing that actually answers the question. It says so instead of making something up." |
| F.2 **[STATE]** | Karthik | Tick "I confirm I want to submit this question", then click **Submit knowledge-gap request** | SUBMITTED → AWAITING_EXPERT | "Nothing is sent automatically. No Teams message, e-mail or notification." |
| F.3 **[STATE]** | **Vikram Menon (TL)** | Open **Workflow items · action needed**, then click **Release simulated expert response (designated expert only)** | RESPONSE_RECORDED → PENDING_REVIEW. The proposal KB-PHX-014 is shown with its derived readers. | "In production this would be the expert's reply in Teams. Here it is a synthetic fixture." |
| F.4 | Karthik | Ask **Q** again | The pending answer stays **hidden**: no KB-PHX-014, and the category is ALREADY_REQUESTED | "Unreviewed content never reaches anyone." |
| F.5 **[STATE]** | Vikram Menon | Under the proposal, keep the readers (Data Engineer, Project Architect, Tech Lead) and tick "I have reviewed…". Note the warning "Simulated MVP exception…", then click **Approve and publish** | APPROVED; published as KB-PHX-014 | "**Separation-of-duties exception:** in this MVP the responding expert is also the only authorised approver. That is labelled in the UI and recorded separately. Production would require an independent reviewer." |
| F.6 | Karthik | Ask **Q** again | SUCCESS; **KB-PHX-014 is the first citation** (hybrid: then TR-PHX-KT-03, ADR-PHX-004, SOP-PII-01) | "The organisation just learned something, and the next person gets the answer immediately." |
| F.7 | **Tom Whitaker (FSD)** | Ask **Q** | KB-PHX-014 is **not** cited, and opening it is refused (ACCESS_DENIED) | "Publishing never widens visibility. The entry inherits the restrictions of its sources, so a Full Stack Developer can't see it." |

The answer is not hardcoded: the evidence gate is the same for every question. Before publication the hybrid result is related-only (POSSIBLE_GAP) and the BM25 result is no evidence (KNOWLEDGE_GAP). After publication both modes cite KB-PHX-014 first.

### Isolation spot check (optional)

| Persona | Prompt | Expected (verified) |
|---|---|---|
| Karthik (DE) | `/pulse_project_2` | ACCESS_DENIED: Karthik is not a member of Atlas |
| Helen Brooks (FL) | How is the current sprint progressing? | Aggregate only, with no titles or names |

---

## 2. Timed versions

### 3-minute version: "the hook"
1. 0.1 helper menu (15 s)
2. B.2 Who approves production deployments? (30 s)
3. C.1 Tier 3 EU → India. Say "deterministic; nothing transferred" (45 s)
4. D.1 as Vikram: sprint progress; point to #4015 → #4018 (45 s)
5. F.1 as Karthik: "it found related material, not an answer, and offers to ask the right expert" (45 s). Describe the loop (submit, expert, review, publish) in one sentence, and point to the 5-minute version for the live loop.

The 3-minute version changes no state.

### 5-minute version
Scenes 0.1, A.3, B.2, C.1, C.2 **[STATE]**, D.1, D.2, then F.1, F.2 **[STATE]**, F.3 **[STATE]**, F.5 **[STATE]**, F.6 and F.7. Skip F.4 and the quiz.

### 10-minute version
Every scene in order, including C.3, E.4 and E.5, F.4, and the isolation spot check.

---

## 3. Differences between hybrid and BM25

All 32 steps pass in both modes. Two steps differ:

- **F.1 and F.4 (question Q):**
  - Hybrid returns related sources by meaning (SUCCESS, POSSIBLE_GAP, three citations).
  - BM25 returns NO_EVIDENCE (KNOWLEDGE_GAP, no citations).
  - Both offer the same knowledge-gap action and route to the same expert.
- **F.6:**
  - Hybrid cites KB-PHX-014 followed by the three related sources.
  - BM25 cites KB-PHX-014 only.

If the model is not installed, the app runs BM25 and says "Retrieval: BM25" in the context strip. Present F.1 as "no evidence, so ProjectPulse offers to ask the expert".

---

## 4. Recovery

| Symptom | Cause | Recovery |
|---|---|---|
| The first hybrid question takes 6–10 s | Cold embedding of the persona's authorised corpus | Warm up before presenting (section 0, step 5). Say "it's indexing locally; nothing leaves the machine." |
| "Retrieval: BM25" when you expected hybrid | The model or `requirements-semantic.txt` is not installed | Continue in BM25 (see section 3), or install it and run `scripts/download_embedding_model.py` before the demo |
| No **Submit** button after C.1 or F.1 | That one-shot form was already submitted in this chat | Click **New Chat**. To repeat the flagship, reset (below). |
| F.1 shows ALREADY_REQUESTED or cites KB-PHX-014 | A previous run left records | Stop the app, reset, restart |
| **Workflow items** shows nothing for Vikram | Wrong persona or project, or the gap was not submitted | Check the profile menu shows Vikram Menon (PHX). Ask Karthik to submit first. |
| An answer differs from this script | Data or configuration changed | Run `python scripts/verify_phase9.py`, which is authoritative |

## 5. Reset

```bash
# stop the Streamlit app first (Ctrl+C)
python scripts/reset_demo.py                                   # dry run: lists the store files
python scripts/reset_demo.py --confirm reset-synthetic-demo    # archives them to data/runtime/reset-backups/<UTC>/
python -m streamlit run app.py                                 # restart: published entries are cached in memory
```

- The reset touches only the five synthetic runtime stores. It never touches `data/global`, `data/projects` or `data/fixtures`, and it never runs automatically.
- `tests/test_phase9_release.py::test_flagship_can_be_repeated_after_a_deliberate_reset` verifies that the full loop works again after a reset.
