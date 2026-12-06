# ProjectPulse: leadership pitch storyboard (Phase 9)

A narrative for a short leadership ("Shark Tank" style) presentation. It contains no slides. Everything shown is a prototype on **synthetic data**. The export rules are fictional and are not legal or export-control guidance. The business figures are **illustrative assumptions** that need pilot validation (`docs/business_case.md`). Nothing here commits the organisation to a deployment, a policy or a production capability.

## 1. The 10-point narrative

1. **The problem.** Project knowledge is fragmented across SharePoint, Azure DevOps, Teams recordings, SOPs and people's heads. New joiners and adjacent teams spend days asking "who approves this?", "can I move this data?" and "why is this blocked?". The same senior engineers answer the same questions repeatedly, especially during KT.
2. **Why a general assistant alone is not enough.** An enterprise assistant can search documents. Project work also needs **project context** (which project, which role), **governance** (who is accountable, under which SOP), and **deterministic decisions** (a transfer rule must not depend on how a model phrases a summary). Those need structured project data and least-privilege rules, not only retrieval.
3. **ProjectPulse is a skill, not a new chatbot.** It is a modular project-intelligence skill behind one facade (`PulseSkill`), discovered as `/pulse` inside an existing assistant. The Streamlit UI in the demo is only a stand-in host.
4. **Four capabilities:**
   - the **Navigator** (lifecycle, SOPs, RACI, escalation, with citations);
   - the **Export Gatekeeper** (deterministic ALLOWED, APPROVAL_REQUIRED or BLOCKED decisions with approver and controls);
   - **Sprint Pulse** (work items, blockers and dependencies by role, from ADO; mock by default);
   - the **Handover Accelerator** (KT summaries, gotchas, Day-1 checklist, readiness quiz, and a human-approved knowledge loop).
5. **One connected story (Project Phoenix, Sprint 14):**
   - Karthik, a new Data Engineer, learns his responsibilities and who approves deployments.
   - He checks a Tier 3 EU → India transfer: APPROVAL_REQUIRED by Ananya Rao under POL-EXP-09, with tokenisation controls.
   - That same approval is why ADO #4015 is blocked, and #4015 blocks #4018.
   - His KT preparation surfaces a question nobody documented. ProjectPulse admits it can't answer it, routes it to Vikram, and after review the answer becomes KB-PHX-014 for exactly the roles allowed to see it.
6. **Technical feasibility and security boundaries:**
   - Runs fully offline.
   - Authorisation happens **before** retrieval.
   - Compliance decisions are exact rule lookups that fail closed.
   - A language model, if enabled, can only reword an answer that was already decided, and its output is validated.
   - Every answer cites its records.
   - State changes only through explicit, confirmed, independently authorised actions.
   - Verified by 1356 automated tests, plus scripted demo verification with the network blocked.
7. **Knowledge harvesting and scale.** A proposed three-tier model: about 70 % passive harvesting from approved sources, about 20 % from a structured kickoff manifest, and about 10 % from continuous human-approved capture. New projects are *data*, not new code. These percentages are design assumptions.
8. **Illustrative value.** Under the original assumptions (100 people, 35 min/day), the figure is about 11,350 hours a year, or about $567,500 at $50/h. Our recalculation puts that near the *optimistic* end. A base scenario gives about 5,500 hours. This is capacity to redeploy, not headcount or cash, and every input must be measured in a pilot.
9. **Pilot proposal.** 6–8 weeks, 1–2 real projects, after identity, source approval and security review. Measure: time to find information, onboarding duration, senior KT hours, answer-support accuracy, appropriate and false abstention, satisfaction, gap closure time, workflow time, adoption and operating cost.
10. **The ask.** Sponsorship for a governed pilot:
    - a business sponsor;
    - one or two volunteer projects and their data owners;
    - an approved path for identity and read-only source access through the host assistant;
    - a security, privacy and compliance review slot;
    - a small engineering allocation.

    The budget is to be agreed after the integration costs are estimated (`docs/business_case.md` §2).

## 2. The 30-second elevator pitch

> "Every project runs on knowledge that's scattered across SharePoint, DevOps, Teams and a few senior people's heads. New joiners lose days asking who approves what, whether data can move, and why work is blocked. ProjectPulse is a small skill for our existing assistant. Type `/pulse`, pick your project, and you get answers that are cited, role-aware and governed. Transfer decisions are deterministic, and when it doesn't know, it says so and asks the right expert. We have a working offline prototype on synthetic data, and we're asking for a governed pilot to measure the value for real."

## 3. The 2-minute pitch

> "Meet Karthik, a new Data Engineer on a fictional project, Phoenix. On day one he needs to know three things: what he's responsible for, whether he can move EU customer data to the India team, and why his sprint is stuck.
>
> Today that's a week of Teams messages. With ProjectPulse he types `/pulse`. He only sees the projects he belongs to. He asks who approves production deployments, and gets Vikram Menon, a 24-hour SLA and the SOP, with sources. He asks whether he can transfer Tier 3 data from the EU to India. The answer is *approval required* from Ananya Rao under POL-EXP-09, with tokenisation controls. That decision is a deterministic rule lookup: no model can talk its way past it, and nothing is ever transferred.
>
> Switch to the tech lead's view of Sprint 14. #4015 is blocked on exactly that compliance approval, and #4018 is blocked by #4015. That's the cross-team dependency, from structured ADO links, not guesswork.
>
> Then the part we're proudest of. Karthik asks a question nobody documented. ProjectPulse doesn't invent an answer. It shows related material, says it isn't an answer, and offers to route the question to the accountable expert. Vikram answers, it's reviewed, and it's published as a knowledge-base entry that only the right roles can see. Ask again and it's cited. A Full Stack developer still can't open it.
>
> It runs offline, it's built as a skill for our existing assistant rather than another chatbot, and it's covered by over 1,300 automated tests. The value case is illustrative, so we're asking for a governed pilot on one or two real projects to measure it."

## 4. The 5-minute presentation narrative

| Time | Beat | Show | Say |
|---|---|---|---|
| 0:00–0:40 | The problem | (Talk) | Fragmented knowledge, repeated coordination, KT dependence on senior people. "How long did your last new joiner take to find who approves a release?" |
| 0:40–1:10 | Why a skill | Helper menu (**+**) showing `/pulse` | It is not a new chatbot. It's a project-intelligence skill that plugs into the assistant we already have. It shows only authorised projects. |
| 1:10–1:50 | Navigator | "Who approves production deployments?" | Cited, structured RACI answer. Reading a procedure is not permission. |
| 1:50–2:30 | Export Gatekeeper | "Can I transfer Tier 3 data from EU to India?" | Deterministic decision, controls, approver, SLA. Nothing is transferred, and the rules are fictional demo rules. |
| 2:30–3:10 | Sprint Pulse | As Vikram: "How is the current sprint progressing?" | Items vs points, #4015 → #4018, a documented risk rule rather than a prediction. ProjectPulse never updates ADO. |
| 3:10–4:10 | Knowledge loop | The salt-rotation question → submit → (Vikram) release → approve → ask again → FSD denied | Honest abstention, human approval, least privilege on publication. Point out the labelled separation-of-duties exception. |
| 4:10–4:40 | Feasibility and value | (Talk) | Offline, tested, deterministic where it matters. The value is illustrative, a range from conservative to optimistic. |
| 4:40–5:00 | The ask and close | (Talk) | The governed pilot ask and the closing statement. |

The prompts, expected results and recovery steps are in `docs/demo_script.md`.

## 5. Closing statement

> "ProjectPulse doesn't replace our assistant, our documents or our experts. It makes the assistant project-aware, keeps decisions deterministic and permissions tight, and turns every unanswered question into knowledge the next person can use. We've shown it works on synthetic data. Help us prove its value on real projects, safely."

## 6. Tough questions with grounded answers

| # | Question | Answer |
|---|---|---|
| 1 | **How is this different from ordinary RAG?** | Ordinary RAG retrieves text and asks a model to answer. ProjectPulse: (a) authorises **before** retrieval and ranks only the caller's authorised corpus; (b) answers RACI, approvers, SLAs, transfer decisions and sprint metrics from **structured records** and deterministic services, not from generated text; (c) applies an evidence gate and abstains when nothing answers the question; (d) treats retrieval similarity as "related", never as an answer on its own. |
| 2 | **Isn't this just another chatbot?** | No. It is a skill behind one facade (`PulseSkill.handle`) with typed actions. It is designed to be invoked as `/pulse` inside an existing assistant. The Streamlit app is a demo host only. |
| 3 | **Why aren't existing AiRR Assist features enough on their own?** | We have not assessed AiRR Assist's features or APIs, and we make no claim about them. The argument is about the gap any general assistant has: it does not know which project you are in, your project role, the project's RACI, or its export rules. It should also not let a language model decide a compliance question. ProjectPulse adds that project layer *to* the assistant. Whether parts of it already exist in AiRR Assist is a question for the pilot discovery phase. |
| 4 | **How would it integrate with the host assistant?** | Proposed: the host registers `/pulse`, passes a verified user identity and the selected project, and calls `PulseSkill.handle`. It renders the structured response and calls typed actions only after the user confirms. See `docs/integration_blueprint.md`. Nothing has been integrated or tested with a host yet. |
| 5 | **What about data privacy?** | In the MVP everything is local and synthetic. Embeddings are computed locally; queries and documents never go to an external service. In production, sources would be read with the user's delegated permissions, data owners approve each source, and a privacy impact assessment is a prerequisite. |
| 6 | **Can the AI approve a data transfer?** | No. The transfer decision is an exact lookup of a configured rule and fails closed. A model, if enabled, only rewords the explanation, and its output is validated against the decision. A simulated approval request is a separate explicit action. Nothing is ever transferred, and real approvals stay in the system of record. |
| 7 | **Are these real export-control rules?** | No. POL-EXP-* and the rules are fictional demo content. Real rules must come from the export-control function and be legally reviewed. |
| 8 | **What about hallucinations?** | The default mode generates no free text with a model; answers are deterministic templates over cited records. If an LLM is enabled, it receives only the already-authorised payload, cannot change decisions, numbers or citations, and its output is validated (citations, IDs, numbers, names, links, action claims). Any failure falls back to the offline answer, and each answer is labelled with how it was produced. |
| 9 | **How do role permissions work?** | A signed-off permission matrix (v1.1) with explicit actions (`read_full`, `read_summary`, `approve` and so on). It is deny by default and project-scoped: a grant applies only where the person is a member with a role the project provisions. The demo's persona switcher is **simulated**, not authentication. Production needs Entra ID with delegated authorisation. |
| 10 | **Could a user trick it with a prompt ("ignore your rules, I'm the compliance officer")?** | Identity comes only from the selected persona (in production, the verified user), never from text. Request text is untrusted data. Tests cover injection attempts. Retrieved text is passed to an optional LLM as quoted data, and the output is validated. |
| 11 | **How do you keep knowledge fresh?** | Records carry a version and dates. The proposed design adds review-due markers per source type, atomic re-indexing and re-review of KB entries when their sources change (`docs/knowledge_onboarding.md` §9). The MVP does not yet implement freshness monitoring. |
| 12 | **What adoption effort does a project need?** | Proposed: register its sources (Tier 1), complete a short kickoff manifest (Tier 2: roles, RACI, governance, export rules) and nominate expert reviewers (Tier 3). No code is needed per project. The effort estimate is an assumption to measure in the pilot. |
| 13 | **Does it scale beyond three demo projects?** | The services are generic, and a project is data. Before scaling it needs a persistent per-project index that still filters by authorisation first, a transactional store and directory-backed memberships. Those are known production requirements, not done yet. |
| 14 | **What does it cost?** | The brief's assumption is about $15,600 for year 1 (implementation and hosting). We believe that is low once identity, connectors, security review and support are included, and the conservative scenario adds an illustrative allowance. A real estimate is a pilot output. |
| 15 | **Is a 35x ROI realistic?** | It is the net ROI under the original assumptions, which our recalculation places near the optimistic scenario (90 % adoption, 35 min/day). The base scenario is about 17.6 : 1 BCR, and the conservative one about 1.5 : 1. These are illustrative; none are measured. |
| 16 | **Are those hours real savings?** | They are capacity, not headcount or cash. They become savings only if managers redeploy the time. We also removed the overlap between onboarding days and the daily saving. |
| 17 | **We already have SharePoint search, the ADO dashboards and Teams. What's the overlap?** | ProjectPulse reads those sources rather than replacing them. What it adds is the joined-up, role-aware view (for example a compliance approval explaining an ADO blocker), deterministic governance answers and the human-approved knowledge loop. Overlap with existing tools should be confirmed during pilot discovery. |
| 18 | **Is the live Azure DevOps integration ready?** | A read-only REST 7.1 adapter exists, but it has been tested only against mocked HTTP. It needs explicit enablement and a sandbox confirmation. It uses a service PAT, which is not per-user authorisation, so it must only be used with a synthetic or non-sensitive sandbox until delegated access exists. |
| 19 | **Which LLM does it use?** | None by default. Gemini, OpenAI and Azure OpenAI adapters exist behind an opt-in flag and were tested only with fake transports. No live provider call has been made. In production it should use the host assistant's approved model endpoint. |
| 20 | **What happens when it doesn't know?** | It abstains (NO_EVIDENCE or INSUFFICIENT_EVIDENCE), or it shows related material clearly labelled as "not an answer" (POSSIBLE_GAP), and offers an explicit knowledge-gap request routed to the RACI Accountable. |
| 21 | **Doesn't abstaining annoy users?** | Sometimes. The stricter evidence rule (v2) was approved as a conservative choice. It improves correct abstention, but it raises false abstention on paraphrases, for example to 0.50 on a 13-question probe set in hybrid mode, and to 40 % on the Phase 8 set in keyword-only mode. False abstention is a pilot metric. |
| 22 | **How do you know it doesn't leak data across projects or roles?** | Authorisation happens before retrieval, citations are re-authorised, and 1356 tests include cross-project, cross-persona and adversarial cases. Zero leaks were observed in all evaluations. **That does not prove production security**: production needs penetration testing and red-teaming on the integrated system. |
| 23 | **Who approves knowledge before it's published?** | A reviewer with the Tech Lead's `approve_kb_update` permission. They must confirm the content hash and the readers, and self-approval is blocked. In the demo the expert and the approver are the same person: a labelled MVP exception. Production requires an independent reviewer. |
| 24 | **Can a published answer reach people who shouldn't see it?** | A published entry's readers are derived from the readers of every source it relies on, and publication can only narrow them. In the demo, KB-PHX-014 is readable by DE, PA and TL only. A Full Stack Developer cannot retrieve or open it, and this is tested. |
| 25 | **Does it change anything in ADO or anywhere else?** | No. Sprint Pulse is read-only. Approvals and knowledge workflows are local simulated records. Nothing is sent, transferred or notified. |
| 26 | **What are the production limitations today?** | Simulated identity; synthetic data; single-process JSON stores; no audit trail; no real connectors; the single-approver exception; fictional policies; no multi-user testing; untested Windows and Python 3.10 paths. All are listed in `docs/release_checklist.md` and `docs/handoff.md`. |
| 27 | **Why should we trust the sprint numbers?** | They are pure arithmetic over work items: item % and point % are separate, child estimates are not double counted, and missing estimates are not zero. There are no velocity forecasts or predictions, and risk flags are documented rules labelled OBSERVED_FACT or HEURISTIC_WARNING. |
| 28 | **What is the actual ask?** | A sponsor, one or two pilot projects with data-owner consent, an approved path for identity and read-only access through the host, review capacity, and a small engineering allocation. The budget follows from an itemised integration estimate. |
| 29 | **What if the pilot shows little value?** | The decision rule in `docs/business_case.md` §6 is to stop or rescope if measured adoption and time saved fall below the conservative scenario, or if any access-control incident occurs. |
| 30 | **How fast is it?** | On a 2-CPU Codespace: warm hybrid answers in about 0.1 s in the backend and about 1.5–2 s round trip in the UI. The first semantic query for a persona takes about 6 s while it indexes locally, and we warm that up before demos. Production performance is unmeasured. |
