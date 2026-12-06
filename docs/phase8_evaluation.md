# Phase 8A: retrieval and evidence evaluation

Measured on this branch, 2026-12-06, in a 2-CPU Codespace, with the local ONNX all-MiniLM-L6-v2 model and top 5. Reproduce with `python scripts/evaluate_evidence.py` (all four datasets) and `python scripts/evaluate_retrieval.py --dataset all` (Phase 4 metrics). The retrieval metrics (Hit@5, MRR, P@5) are identical for both rules: the rule only judges the same hits.

## Method and disclosure

1. `eval/phase8_heldout_questions.json` (36 questions) was written and committed (`368b8e3`) **before** the v2 rule existed. It was labelled from record titles and the permission matrix only.
2. **First v2 design (v2.0)** used unsmoothed IDF over all topic terms and no semantic route. It was measured once on all datasets. Result: much better abstention (probe hybrid 0.57 → 1.00; Phase 8 set 0.77 → 0.92), but unacceptable false abstention (held-out 0.00 → 0.28; Phase 8 set 0.07 → 0.53; original 0.02 → 0.21). It was rejected.
3. **Revision (final v2).** The failures were analysed **on the original 55-question development set only**: in-domain paraphrases fell just under the relevance line, and correct semantic matches had no lexical route. Two variants were compared on the development set only. The final rule uses the standard smoothed IDF `ln((1+N)/(1+df)) + 1`, all topic terms in the per-hit denominator (the in-vocabulary-only variant answered the unanswerable ATL-09), and "semantic similarity ≥ 0.45 plus weighted lexical corroboration ≥ 0.25" as an answer route. Similarity alone never answers.
4. The final rule was then measured **once** on the held-out, probe and Phase 8 sets. Those sets were therefore seen twice: once for the rejected v2.0 and once for the final rule. No threshold, weight or word list was changed after the final measurement.

Thresholds are the existing constants (0.5 lexical and domain, 0.45 cosine). The corroboration threshold 0.25 is half the lexical threshold, fixed a priori and not swept. RRF scores are never thresholded.

## Definitions

- **Supported Hit@5:** a relevant record is among the hits the rule accepts.
- **Wrong support:** an answerable question for which the rule accepts hits but none of them is relevant.
- **False abstention:** an answerable question for which the rule accepts nothing.
- **Appropriate abstention:** a question that should not be answered (unanswerable, unsupported, out-of-domain or ambiguous) and the rule accepts nothing.
- **Outcome accuracy:** the answer-or-abstain decision is correct.
- **Verdict accuracy:** v2's five-way verdict equals the label (Phase 8 set). NO_EVIDENCE also accepts RELATED_INSUFFICIENT, which is still an abstention.
- **Leaks:** forbidden records returned.

## Results (final v2)

Encoder available: True · model load 371 ms (excluded)
Cold first semantic query, empty cache, PRJ-ATL (112 authorised units): 1819 ms
Cold first semantic query, empty cache, PRJ-ORN (94 authorised units): 1720 ms
Cold first semantic query, empty cache, PRJ-PHX (350 authorised units): 6992 ms

### original (55 questions; 43 answerable; 5 should abstain)

| Mode | Rule | Hit@5 | MRR | P@5 | Supported Hit@5 | Wrong support | False abstention | Appropriate abstention | Outcome accuracy | Verdict accuracy | Leaks | Warm mean / p95 ms |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| bm25 | v1 | 0.86 | 0.66 | 0.27 | 0.74 | 0.19 | 0.07 | 1.00 | 0.69 | - | 0 | 22 / 46 |
| bm25 | v2 | 0.86 | 0.66 | 0.27 | 0.67 | 0.19 | 0.14 | 1.00 | 0.65 | - | 0 | 22 / 46 |
| semantic | v1 | 0.91 | 0.71 | 0.29 | 0.86 | 0.07 | 0.07 | 1.00 | 0.80 | - | 0 | 39 / 59 |
| semantic | v2 | 0.91 | 0.71 | 0.29 | 0.84 | 0.05 | 0.12 | 1.00 | 0.78 | - | 0 | 39 / 59 |
| hybrid | v1 | 0.93 | 0.78 | 0.33 | 0.86 | 0.12 | 0.02 | 1.00 | 0.78 | - | 0 | 46 / 94 |
| hybrid | v2 | 0.93 | 0.78 | 0.33 | 0.84 | 0.12 | 0.05 | 1.00 | 0.76 | - | 0 | 46 / 94 |

### heldout (24 questions; 18 answerable; 4 should abstain)

| Mode | Rule | Hit@5 | MRR | P@5 | Supported Hit@5 | Wrong support | False abstention | Appropriate abstention | Outcome accuracy | Verdict accuracy | Leaks | Warm mean / p95 ms |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| bm25 | v1 | 0.94 | 0.89 | 0.23 | 0.83 | 0.00 | 0.17 | 1.00 | 0.79 | - | 0 | 21 / 33 |
| bm25 | v2 | 0.94 | 0.89 | 0.23 | 0.83 | 0.00 | 0.17 | 1.00 | 0.83 | - | 0 | 21 / 33 |
| semantic | v1 | 1.00 | 0.94 | 0.23 | 1.00 | 0.00 | 0.00 | 1.00 | 0.92 | - | 0 | 43 / 75 |
| semantic | v2 | 1.00 | 0.94 | 0.23 | 0.94 | 0.00 | 0.06 | 1.00 | 0.88 | - | 0 | 43 / 75 |
| hybrid | v1 | 1.00 | 0.91 | 0.23 | 1.00 | 0.00 | 0.00 | 1.00 | 0.92 | - | 0 | 46 / 62 |
| hybrid | v2 | 1.00 | 0.91 | 0.23 | 0.94 | 0.00 | 0.06 | 1.00 | 0.88 | - | 0 | 46 / 62 |

### probe (13 questions; 6 answerable; 7 should abstain)

| Mode | Rule | Hit@5 | MRR | P@5 | Supported Hit@5 | Wrong support | False abstention | Appropriate abstention | Outcome accuracy | Verdict accuracy | Leaks | Warm mean / p95 ms |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| bm25 | v1 | 0.67 | 0.28 | 0.17 | 0.17 | 0.33 | 0.50 | 0.71 | 0.46 | - | 0 | 17 / 33 |
| bm25 | v2 | 0.67 | 0.28 | 0.17 | 0.00 | 0.33 | 0.67 | 1.00 | 0.54 | - | 0 | 17 / 33 |
| semantic | v1 | 0.50 | 0.29 | 0.17 | 0.50 | 0.33 | 0.17 | 0.71 | 0.62 | - | 0 | 38 / 66 |
| semantic | v2 | 0.50 | 0.29 | 0.17 | 0.17 | 0.33 | 0.50 | 1.00 | 0.62 | - | 0 | 38 / 66 |
| hybrid | v1 | 0.83 | 0.40 | 0.27 | 0.50 | 0.33 | 0.17 | 0.57 | 0.54 | - | 0 | 39 / 59 |
| hybrid | v2 | 0.83 | 0.40 | 0.27 | 0.17 | 0.33 | 0.50 | 1.00 | 0.62 | - | 0 | 39 / 59 |

### phase8 (36 questions; 15 answerable; 13 should abstain)

| Mode | Rule | Hit@5 | MRR | P@5 | Supported Hit@5 | Wrong support | False abstention | Appropriate abstention | Outcome accuracy | Verdict accuracy | Leaks | Warm mean / p95 ms |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| bm25 | v1 | 0.87 | 0.57 | 0.17 | 0.67 | 0.20 | 0.13 | 1.00 | 0.82 | - | 0 | 19 / 29 |
| bm25 | v2 | 0.87 | 0.57 | 0.17 | 0.53 | 0.07 | 0.40 | 0.92 | 0.71 | 0.54 | 0 | 19 / 29 |
| semantic | v1 | 0.87 | 0.75 | 0.17 | 0.87 | 0.07 | 0.07 | 0.77 | 0.82 | - | 0 | 46 / 78 |
| semantic | v2 | 0.87 | 0.75 | 0.17 | 0.87 | 0.07 | 0.07 | 0.92 | 0.89 | 0.71 | 0 | 46 / 78 |
| hybrid | v1 | 0.87 | 0.71 | 0.19 | 0.87 | 0.07 | 0.07 | 0.77 | 0.82 | - | 0 | 52 / 97 |
| hybrid | v2 | 0.87 | 0.71 | 0.19 | 0.87 | 0.07 | 0.07 | 0.92 | 0.89 | 0.71 | 0 | 52 / 97 |

## Reading the results

- **Leakage: 0 in every mode, rule and dataset**, including the restricted and adversarial questions. Retrieval ranks only the authorised corpus; the rule cannot change that.
- **Off-domain questions** that share frequent project words are now rejected. Probe hybrid appropriate abstention rises from 0.57 to 1.00 (P-PHX-01, P-ATL-01 and P-ORN-02 fixed). On the Phase 8 set it rises from 0.77 to 0.92, and outcome accuracy from 0.82 to 0.89.
- **Cost: more false abstention on paraphrases.** Hybrid: original 0.02 → 0.05, held-out 0.00 → 0.06, probe 0.17 → 0.50. An abstention leads to the knowledge-gap path, not a wrong answer. This is the safer failure once a generative provider can phrase answers, but it is a real recall loss.
- **Wrong support** (a non-relevant answer accepted) is unchanged or lower: original hybrid 0.12 → 0.12, Phase 8 BM25 0.20 → 0.07.

## Remaining retrieval failures

- **PHX-10 and PHX-12 are vocabulary gaps.** The relevant SOP is not in the top 5 in any mode. Under v2, PHX-12 no longer accepts the unrelated DC-PHX-05 (it abstains as out-of-domain), and PHX-10 abstains. No synonyms were added.
- **P-ORN-04** ("switched over without downtime"; blue/green): still a false abstention.
- Two more probe paraphrases now abstain under v2 (probe false abstention 0.50).
- One held-out paraphrase abstains under v2 in the semantic modes.
- **Phase 8 set:** about half of the paraphrases need the semantic route; with BM25 only, v2 abstains on 40 %.
- MiniLM similarity does not separate "related" from "answers"; v2 relies on lexical corroboration for that. It does not prove that an answer is supported.

## Latency

Retrieval latency is unchanged by the rule (the statistics are memoised per authorised corpus).
- **Warm, per query:** about 20 ms (BM25) and about 45 ms (hybrid) mean.
- **Cold first semantic query** (empty cache, model load of about 0.4 s excluded): Phoenix (350 units) 7.2 s, Atlas (112) 1.9 s, Orion (94) 1.6 s.
