# ProjectPulse: illustrative business case (Phase 9)

> **Illustrative only.** These figures are planning assumptions for a pilot decision. They are not measured results, a forecast, a guaranteed headcount reduction or a cash saving. Time saved is capacity that may be redeployed; it does not reduce cost unless someone decides to act on it. Every input below should be replaced by pilot measurements (section 6). The prototype uses synthetic data, and no figure here was measured in a real organisation.

## 1. The original assumptions (as given)

| Input | Value given |
|---|---|
| People in scope | 100 |
| Projects | 10 |
| Onboarding time to productivity | 15 days → 7.5 days |
| Senior engineer KT effort per handover | 20 h → 6 h |
| Daily time saved finding answers | 35 minutes per person per day |
| Annual hours saved | ~11,350 h |
| FTE equivalent | ~5.5 FTE |
| Annual value | ~$567,500 |
| First-year implementation and hosting cost | ~$15,600 |
| Proposed Year-1 ROI | ~35x |

## 2. Recalculation: what the original figures imply

| Derivation | Result | Comment |
|---|---|---|
| 11,350 h ÷ (100 people × 35 min ÷ 60) | **194.6 days a year** | The figure equals the daily saving alone, over about 195 days. Onboarding and KT savings appear not to be included, or are included inside the 35 minutes. |
| 35 min × 100 × 220 working days | 12,833 h | With a 220-day working year, the daily saving alone would be higher than 11,350 h. 194.6 days is a reasonable "productive days" figure, but it should be stated. |
| $567,500 ÷ 11,350 h | **$50 / hour** | The fully loaded hourly value implied. It should be stated and agreed with Finance. |
| 11,350 h ÷ 5.5 FTE | **2,064 h per FTE** | An FTE year of about 258 days × 8 h. This is **inconsistent** with the 194.6-day basis used for the hours. On a consistent productive basis (194.6 days × 7.5 h ≈ 1,460 h), the same hours would be about 7.8 FTE. Use one basis for both. |
| Benefit–cost ratio (BCR) = 567,500 ÷ 15,600 | **36.4 : 1** | Gross value per dollar of cost |
| Net ROI = (567,500 − 15,600) ÷ 15,600 | **35.4x (3,538 %)** | The "~35x" in the brief is the **net ROI**, not the BCR. Label which one is meant. |

### Double-counting check

The original figures contain three benefit streams: faster onboarding, cheaper KT, and a daily saving. Two of them overlap:

1. **Onboarding days and the daily saving.** A new joiner's onboarding days are part of the daily-saving base too. Counting the 7.5 days saved and 35 minutes a day across those same days counts the same time twice. Fix: apply the daily saving only to days *outside* onboarding. The model below does this.
2. **KT hours and the daily saving.** If the 35-minute estimate came from a time study that included handover questions, the KT stream partly double counts it. Fix: measure the daily saving with KT activities excluded, or drop the KT stream.
3. **Both sides of a KT session.** Hours saved by the person giving KT and by the person receiving it are two different people's time. Count each once, and say which side is counted. The model below counts one side only, which is conservative.

**Cost.** The $15,600 is given as the *first-year implementation and hosting* cost. For a production integration it is very likely low, so it should be itemised before it is presented. Items to cover:

- identity and delegated authorisation;
- SharePoint, ADO and Teams connectors behind approved APIs;
- security, privacy and export-control review;
- data-owner onboarding;
- durable storage, audit and support.

None of this has been estimated here. A low cost inflates the ratio directly: at $50,000 the same $567,500 gives a BCR of 11.4 : 1, not 36.4 : 1. The conservative scenario therefore adds an illustrative $50,000 allowance. That allowance is a placeholder, not an estimate.

## 3. A transparent model

```
active users      = 100 × adoption
daily-saving days = active users × productive days − joiners × adoption × post-ProjectPulse onboarding days
daily hours       = daily-saving days × minutes saved ÷ 60
onboarding hours  = joiners × onboarding days saved × 7.5 h
KT hours          = handovers × KT hours saved (one side only)
total hours       = daily + onboarding + KT
value             = total hours × hourly value
FTE equivalent    = total hours ÷ (productive days × 7.5 h)        # the SAME basis as the hours
BCR               = value ÷ cost;   net ROI = (value − cost) ÷ cost
```

## 4. Scenarios

| Input | Conservative | Base | Optimistic |
|---|---|---|---|
| Adoption (share of the 100 who use it regularly) | 50 % | 70 % | 90 % |
| Minutes saved per active user per productive day | 10 | 20 | 35 (as given) |
| Productive days per year | 200 | 200 | 200 |
| Joiners or rotations per year (per 100 people) | 15 | 20 | 25 |
| Onboarding days saved per joiner (from 15) | 2.5 | 5 | 7.5 (as given) |
| Handovers per year | 10 | 15 | 20 |
| Senior engineer KT hours saved per handover (from 20) | 4 | 8 | 14 (as given) |
| Hourly value (fully loaded, to be confirmed by Finance) | $50 | $50 | $50 |
| Year-1 cost | $65,600 ($15,600 as given + an illustrative $50,000 integration allowance) | $15,600 (as given) | $15,600 (as given) |

| Result | Conservative | Base | Optimistic |
|---|---|---|---|
| Daily-saving hours | 1,651 | 4,620 | 10,402 |
| Onboarding hours | 281 | 750 | 1,406 |
| KT hours | 40 | 120 | 280 |
| **Total hours** | **1,972** | **5,490** | **12,088** |
| FTE equivalent (1,500 h basis) | 1.3 | 3.7 | 8.1 |
| **Value** | **$98,600** | **$274,500** | **$604,400** |
| BCR | 1.5 : 1 | 17.6 : 1 | 38.7 : 1 |
| Net ROI | 0.5x | 16.6x | 37.7x |

How to read this:

- The original figure (~11,350 h, ~$567,500) sits near the **optimistic** scenario. That scenario assumes 90 % adoption and the full 35 minutes a day.
- The case stays positive under conservative assumptions, but the ratio depends almost entirely on **adoption** and **minutes saved per day**. Those are exactly what a pilot must measure.
- Do not present the optimistic ratio as the expected return.

## 5. What is not claimed

- No headcount reduction, and no cash saving unless capacity is redeployed by decision.
- No compliance-risk reduction is valued. Fewer mistaken transfers would be a real benefit, but it cannot honestly be priced from a prototype.
- No benefit from LLM wording. The offline deterministic mode is the default, and the value comes from structured, cited answers.
- The figures come from no measurement on real people, and no production performance claim is made. The prototype runs on synthetic data.

## 6. Pilot measurement plan

**Design:** 6–8 weeks on 1–2 real projects, after the production prerequisites exist (identity, approved sources, data-owner sign-off). Compare with a baseline: a matched cohort or the pilot projects' own pre-pilot period.

| Metric (from the Phase 9 brief) | How to measure | Baseline |
|---|---|---|
| Time to find project information | Sampled task-timing study: the same set of real process questions, with and without ProjectPulse | Pre-pilot timing of the same questions |
| Onboarding duration | Days from start to an agreed "productive" milestone (for example first completed work item), confirmed by the lead | Previous joiners on the same projects |
| Senior engineer KT hours | Calendar hours for KT preparation and sessions, recorded by the senior engineer | Previous handovers |
| Retrieval answer-support accuracy | Weekly expert review of a random sample of answered questions: does the cited source actually support the answer? | Not applicable (new capability). Offline proxy: `scripts/evaluate_evidence.py` |
| Appropriate abstention | Share of reviewed unanswerable questions where ProjectPulse abstained (NO_EVIDENCE, POSSIBLE_GAP, KNOWLEDGE_GAP, CLARIFICATION_REQUIRED) | Offline proxy: the evaluation sets |
| False abstention | Share of reviewed answerable questions where ProjectPulse abstained | Offline proxy: the evaluation sets (see `docs/mvp_spec.md` §19 for the known v2 trade-off) |
| User satisfaction | Short survey on trust and usefulness at weeks 2 and 6 | Not applicable |
| Knowledge-gap closure time | Workflow timestamps from SUBMITTED to APPROVED or REJECTED | Current informal process (sampled) |
| Workflow completion time | Timestamps for the export-approval request and decision, and for checklist completion | Current process (sampled) |
| Adoption | Weekly active users ÷ people in scope; repeat use | Not applicable |
| Operating cost | Actual hosting, model and support cost for the pilot period | Budget |

Add one more measure that is not in the brief: **access-control incidents**, meaning any wrong-audience disclosure or wrong decision. The target is zero, and every incident is investigated.

**Decision rule (proposed):** continue beyond the pilot only if all of the following hold:
- Measured adoption and minutes saved put the case at or above the conservative scenario.
- Sampled answer correctness is acceptable to the data owners.
- No access-control incident occurred.
