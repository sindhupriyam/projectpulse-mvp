# ProjectPulse v1.0.0-mvp: release-readiness checklist (Phase 9)

**Release candidate:** v1.0.0-mvp (`projectpulse.__version__`; package version `1.0.0+mvp`). This is an **MVP prototype on synthetic data. It is not production-ready.** No git tag, push, merge or remote release has been made. Each of those needs the owner's approval.

Status key: ✅ verified in Phase 9 · ⚠️ verified with a stated limitation · ⏳ the owner's decision or action

## 1. Functional

| Check | Status | Evidence |
|---|---|---|
| All four capabilities work offline, without keys or the internet | ✅ | `verify_phase9.py`: 64/64 steps (hybrid and BM25) and 32/32 without the model, with 0 network attempts |
| `/pulse` discovery and membership-filtered project commands | ✅ | Scene 0; helper menu screenshots |
| Navigator: procedure, RACI, approver, SLA, escalation, with citations | ✅ | Scene B |
| Export Gatekeeper: APPROVAL_REQUIRED (T3 EU→IN), BLOCKED (T3 EU→US), clarification, fail-closed | ✅ | Scene C; `tests/test_export_gatekeeper.py` |
| Sprint Pulse: items %, points %, #4015 → #4018, resolve-first, mock label | ✅ | Scene D; `tests/test_sprint_*.py` |
| Handover: package, KT preparation, gotchas, checklist, 3-question quiz | ✅ | Scene E |
| Flagship knowledge loop under v2, repeatable after a reset | ✅ | Scene F; `test_flagship_can_be_repeated_after_a_deliberate_reset` |

## 2. Quality gates

| Check | Status | Evidence |
|---|---|---|
| Full test suite with the model | ✅ | 1356 passed (Phase 8 baseline 1319 + 37 new Phase 9 tests) |
| Full test suite without the model | ✅ | 1349 passed, 7 skipped |
| Generator in sync / data valid | ✅ | 62 files in sync; validator VALID, 0 issues |
| `pulse_demo.py` (all scenarios, temporary runtime) | ✅ | exit 0 |
| `verify_phase8.py` (network blocked) | ✅ | exit 0, 0 network attempts |
| UI start-up with external network blocked | ✅ | `check_streamlit_offline.py`: healthy, 0 attempts |
| Browser review at 1280 and 1440 px | ✅ | No horizontal scroll and no overflowing elements on 8 screens per width; 0 external browser requests |
| Verification leaves `data/runtime` untouched | ✅ | Checksums equal before and after |
| Security assertions unchanged or strengthened | ✅ | 6 existing test cases (3 files) now set `PULSE_LLM_ENABLED=true` explicitly, and the live-ADO test environment gained the sandbox confirmation. No assertion was removed or weakened (`docs/handoff.md` Session 11). |

## 3. Security and hygiene

| Check | Status | Evidence |
|---|---|---|
| Security audit, 19 areas | ✅ | `docs/phase9_plan.md` §13.2 |
| Fix: links and images in generated text (exfiltration) | ✅ | `VALIDATION_LINK` + UI `md_safe()`, with tests |
| Fix: a key alone could enable a cloud provider | ✅ | `PULSE_LLM_ENABLED` must be set explicitly, with tests |
| Fix: live ADO reachable through simulated personas | ✅ | Sandbox confirmation required, with tests |
| Fix: UI start-up made external requests (favicon CDN, public-IP lookup) | ✅ | Local icon, `server.address = localhost`, with tests |
| No secrets, PATs, private keys or real endpoints in tracked files or history | ✅ | Scan in `docs/phase9_plan.md` §13.3 (paths and types only) |
| No model weights, venv, runtime data, caches or `.env` tracked | ✅ | Same scan |
| Only synthetic screenshots and data tracked | ✅ | Same scan |

## 4. Portability

| Check | Status | Evidence |
|---|---|---|
| Python 3.12.3 (Linux), full app and suite | ✅ | This environment |
| Python 3.13.8 and 3.14.2, stdlib core and demo scripts | ✅ | `pulse_demo`, `verify_phase8`, `verify_phase9` (BM25) exit 0 |
| Python 3.10 | ⚠️ | All 121 source files parse with `feature_version=(3, 10)`. **The runtime has not been tested**, because no interpreter was available. The UI needs 3.11 or later (Streamlit 1.68). |
| Python 3.11 | ⚠️ | Not tested; no interpreter available |
| Clean checkout (no `.venv`, `models/` or runtime) | ✅ | Local clone: suite 1347 passed + 7 skipped before the last 2 tests were added; data valid |
| Clean install from PyPI | ⚠️ | Not run: it needs network access, which was not approved. `constraints-tested.txt` pins the tested versions. |
| Windows PowerShell instructions | ⚠️ | Documented, not executed (Linux only) |

## 5. Owner actions before any merge or push ⏳

1. Review the Phase 9 commits on `feat/phase-9-release-readiness`.
2. **Confirm the GitHub repository's visibility** (public or private) and that publishing this content complies with your organisation's policy. This was **not** verified in Phase 9.
3. Approve, or decline, the fast-forward merge into `main` and the push (commands are in the Phase 9 completion report and `docs/handoff.md`).
4. Decide on a `v1.0.0-mvp` tag. None has been created.

## 6. Known limitations

**Release blockers: none known** for an MVP demonstration on synthetic data.

**Acceptable MVP limitations:**
- Simulated identity: the persona switcher is not authentication.
- Single-process JSON runtime stores.
- The single-approver separation-of-duties exception (labelled).
- Fictional policies.
- More false abstention under v2 (probe set 0.50 in hybrid; 40 % in BM25-only on the Phase 8 set).
- PHX-10 and PHX-12 vocabulary gaps, and the P-ORN-04 false abstention.
- The first hybrid query for a persona takes about 4–7 s until it is warmed up.
- Python 3.10 and 3.11 and Windows untested.
- The published app must be restarted after a reset.

**Future production requirements:**
- Entra ID with delegated (on-behalf-of) authorisation.
- Directory-backed memberships and roles.
- Real connectors behind approved APIs, and data-owner approval.
- A managed secret store.
- An audit trail.
- A durable, concurrent workflow store.
- Independent KB approval.
- Freshness monitoring.
- A persistent per-project index that filters by authorisation first.
- Legally reviewed export rules.
- Security review, penetration testing and red-teaming.
- Live verification of the LLM and ADO adapters in an approved sandbox.
- Multi-user performance testing.
