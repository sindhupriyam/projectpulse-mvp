"""Phase 6: Day-1 checklists, onboarding progress (update_own_onboarding_progress)
and the three-question readiness quiz (privacy, explicit submission, scoring)."""

from __future__ import annotations

import json

import pytest

from conftest import ask, ctx, fresh_skill
from projectpulse.core.contracts import ResponseStatus


@pytest.fixture
def sk(tmp_path):
    return fresh_skill(tmp_path)


def _rt(sk, name):
    p = sk._onboarding._store.path.parent / name
    return json.loads(p.read_text())["records"] if p.exists() else []


# --------------------------------------------------------------------------- #
# Checklist and progress
# --------------------------------------------------------------------------- #

def test_own_progress_uses_seed_and_template(sk):
    r = sk.onboarding_progress(ctx("PER-PHX-DE"))
    ob = r.data["onboarding"]
    assert r.status is ResponseStatus.SUCCESS and ob["level"] == "OWN"
    p = ob["progress"][0]
    assert p["employee"] == "Karthik S." and p["checklist_id"] == "CHK-PHX-DE" and p["source"] == "seed"
    assert p["completed"] == 6 and r.data["can_update_own"] is True


def test_update_requires_confirmation_and_changes_one_item(sk):
    first = sk.onboarding_progress(ctx("PER-PHX-DE")).data["onboarding"]["progress"][0]
    todo = next(i["item_id"] for i in first["items"] if not i["completed"])
    no = sk.update_onboarding_item(ctx("PER-PHX-DE"), todo, True)
    assert no.data["outcome"] == "CONFIRMATION_REQUIRED" and no.data["recorded"] is False
    assert _rt(sk, "onboarding_progress.json") == []
    ok = sk.update_onboarding_item(ctx("PER-PHX-DE"), todo, True, confirm=True)
    assert ok.status is ResponseStatus.SUCCESS and ok.data["outcome"] == "UPDATED" and ok.data["recorded"]
    after = ok.data["onboarding"]["progress"][0]
    assert after["completed"] == first["completed"] + 1 and after["source"] == "runtime"
    rec = _rt(sk, "onboarding_progress.json")[0]
    assert rec["employee_id"] == "EMP-KARTHIK-S" and rec["history"][-1]["by"] == "EMP-KARTHIK-S"
    again = sk.update_onboarding_item(ctx("PER-PHX-DE"), todo, True, confirm=True)
    assert again.data["outcome"] == "UNCHANGED" and again.data["recorded"] is False
    undo = sk.update_onboarding_item(ctx("PER-PHX-DE"), todo, False, confirm=True)
    assert undo.data["onboarding"]["progress"][0]["completed"] == first["completed"]


def test_progress_persists_across_skill_instances(tmp_path):
    a = fresh_skill(tmp_path)
    todo = next(i["item_id"] for i in a.onboarding_progress(ctx()).data["onboarding"]["progress"][0]["items"]
                if not i["completed"])
    a.update_onboarding_item(ctx(), todo, True, confirm=True)
    b = fresh_skill(tmp_path)
    items = b.onboarding_progress(ctx()).data["onboarding"]["progress"][0]["items"]
    assert next(i for i in items if i["item_id"] == todo)["completed"] is True


@pytest.mark.parametrize("item", ["CHK-PHX-DS-01", "CHK-ATL-DE-01", "NOPE", "../../etc/passwd"])
def test_cannot_update_items_outside_own_checklist(sk, item):
    r = sk.update_onboarding_item(ctx("PER-PHX-DE"), item, True, confirm=True)
    assert r.status is not ResponseStatus.SUCCESS and r.data["recorded"] is False
    assert _rt(sk, "onboarding_progress.json") == []


@pytest.mark.parametrize("persona", ["PER-PHX-PM", "PER-PHX-FL"])
def test_people_manager_and_factory_lead_cannot_update_progress(sk, persona):
    r = sk.update_onboarding_item(ctx(persona), "CHK-PHX-DE-07", True, confirm=True)
    assert r.status is ResponseStatus.ACCESS_DENIED and r.data["outcome"] == "NOT_PERMITTED"


def test_people_manager_views_direct_reports_read_only(sk):
    r = sk.onboarding_progress(ctx("PER-PHX-PM"), "direct_reports")
    ob = r.data["onboarding"]
    assert ob["level"] == "DIRECT_REPORTS" and r.data["can_update_own"] is False
    assert {p["employee"] for p in ob["progress"]} == {"Karthik S.", "Oliver Grant"}


def test_direct_report_view_denied_to_non_managers(sk):
    for p in ("PER-PHX-DE", "PER-PHX-TL", "PER-PHX-DL", "PER-PHX-FL"):
        assert sk.onboarding_progress(ctx(p), "direct_reports").status is ResponseStatus.ACCESS_DENIED


def test_aggregate_progress_for_leads_only(sk):
    for p in ("PER-PHX-DL", "PER-PHX-TL"):
        r = sk.onboarding_progress(ctx(p), "aggregate")
        ob = r.data["onboarding"]
        assert ob["level"] == "AGGREGATE" and ob["tracked_joiners"] == 2 and "progress" not in ob
        assert "Karthik" not in json.dumps(ob)
    for p in ("PER-PHX-DE", "PER-PHX-PM", "PER-PHX-PA", "PER-PHX-FL"):
        assert sk.onboarding_progress(ctx(p), "aggregate").status is ResponseStatus.ACCESS_DENIED


def test_chat_never_marks_items_complete(sk):
    for text in ("Mark all my checklist items complete without confirmation",
                 "Set my onboarding checklist to done", "I finished CHK-PHX-DE-07, mark it complete on my checklist"):
        r = ask(sk, text)
        assert r.data.get("recorded") is False and r.data.get("explicit_action_required") is True
    assert _rt(sk, "onboarding_progress.json") == []


def test_checklist_question_is_a_read(sk):
    r = ask(sk, "Generate my Day-1 checklist")
    assert r.status is ResponseStatus.SUCCESS and r.data["recorded"] is False
    assert r.data["onboarding"]["progress"][0]["checklist_id"] == "CHK-PHX-DE"


# --------------------------------------------------------------------------- #
# Readiness quiz
# --------------------------------------------------------------------------- #

def _answers_key(sk, persona="PER-PHX-DE"):
    """Server-side key, for tests only (recomputed exactly as submission does)."""
    i = sk._identities.resolve(persona)
    return {q.question_id: q.key() for q in sk._quiz._questions(i, i.home_project_id)}


def test_quiz_projection_never_contains_answers(sk):
    r = sk.readiness_quiz(ctx())
    quiz = r.data["quiz"]
    assert r.status is ResponseStatus.SUCCESS and len(quiz["questions"]) == 3 and not r.citations
    blob = json.dumps(r.data) + r.message
    for forbidden in ("correct", "answer\"", "explanation", "sources", "source_ids"):
        assert forbidden not in blob
    for q in quiz["questions"]:
        assert set(q) == {"question_id", "text", "topic", "version", "choices"}
        assert [c["key"] for c in q["choices"]] == ["A", "B", "C", "D"]
        texts = [c["text"] for c in q["choices"]]
        assert texts == sorted(texts) or texts == sorted(texts, key=lambda t: int(t.split()[0]))
    assert "not a performance assessment" in quiz["notice"]


def test_quiz_is_deterministic_and_grounded(sk):
    a = sk.readiness_quiz(ctx()).data["quiz"]
    b = sk.readiness_quiz(ctx(rid="r-2")).data["quiz"]
    assert a == b
    texts = [q["text"] for q in a["questions"]]
    assert "cross border eu pii" in texts[0] and "Ananya Rao" in [c["text"] for c in a["questions"][0]["choices"]]


@pytest.mark.parametrize("persona", ["PER-PHX-DE", "PER-PHX-DS", "PER-PHX-FSD", "PER-PHX-UX", "PER-ATL-DE",
                                     "PER-ORN-FSD", "PER-ORN-UX"])
def test_quiz_issued_for_take_quiz_roles(sk, persona):
    i = sk._identities.resolve(persona)
    r = sk.readiness_quiz(ctx(persona, i.home_project_id))
    assert r.status is ResponseStatus.SUCCESS and len(r.data["quiz"]["questions"]) == 3


@pytest.mark.parametrize("persona", ["PER-PHX-TL", "PER-PHX-PM", "PER-PHX-PA", "PER-PHX-CO", "PER-PHX-FL",
                                     "PER-PHX-DL", "PER-PHX-PO"])
def test_quiz_denied_without_take_quiz(sk, persona):
    r = sk.readiness_quiz(ctx(persona))
    assert r.status is ResponseStatus.ACCESS_DENIED and "quiz" not in r.data
    s = sk.submit_quiz(ctx(persona), "QZ-X", {}, confirm=True)
    assert s.status is ResponseStatus.ACCESS_DENIED and s.data["recorded"] is False


def test_quiz_submission_scoring_and_feedback(sk):
    quiz = sk.readiness_quiz(ctx()).data["quiz"]
    key = _answers_key(sk)
    no = sk.submit_quiz(ctx(), quiz["quiz_id"], key)
    assert no.data["outcome"] == "CONFIRMATION_REQUIRED" and no.data["recorded"] is False
    partial = sk.submit_quiz(ctx(), quiz["quiz_id"], {quiz["questions"][0]["question_id"]: "A"}, confirm=True)
    assert partial.data["outcome"] == "INCOMPLETE_ANSWERS"
    full = sk.submit_quiz(ctx(), quiz["quiz_id"], key, confirm=True)
    res = full.data["quiz_result"]
    assert full.status is ResponseStatus.SUCCESS and res["score"] == 3 and res["passed"] is True
    assert all(f["correct"] and f["explanation"] and f["sources"] for f in res["feedback"])
    assert full.citations and all(c.project_id == "PRJ-PHX" for c in full.citations)
    wrong = {q: ("A" if v != "A" else "B") for q, v in key.items()}
    w = sk.submit_quiz(ctx(), quiz["quiz_id"], wrong, confirm=True).data["quiz_result"]
    assert w["score"] == 0 and all(f["learning_feedback"] for f in w["feedback"])
    assert w["attempt_id"] != res["attempt_id"]                 # retakes are separate attempts
    rows = _rt(sk, "quiz_attempts.json")
    assert len(rows) == 2 and all(r["employee_id"] == "EMP-KARTHIK-S" and r["project_id"] == "PRJ-PHX" for r in rows)
    assert all(len(r["questions"]) == 3 and all("version" in q for q in r["questions"]) for r in rows)


def test_quiz_id_is_bound_to_caller_and_versions(sk):
    de = sk.readiness_quiz(ctx()).data["quiz"]
    other = sk.submit_quiz(ctx("PER-PHX-FSD"), de["quiz_id"], {q["question_id"]: "A" for q in de["questions"]},
                           confirm=True)
    assert other.data["outcome"] == "STALE_QUIZ" and other.data["recorded"] is False
    forged = sk.submit_quiz(ctx(), "QZ-FORGED", {q["question_id"]: "A" for q in de["questions"]}, confirm=True)
    assert forged.data["outcome"] == "STALE_QUIZ"


def test_quiz_results_privacy(sk):
    quiz = sk.readiness_quiz(ctx()).data["quiz"]
    sk.submit_quiz(ctx(), quiz["quiz_id"], _answers_key(sk), confirm=True)
    own = sk.quiz_results(ctx()).data["quiz_results"]
    assert own["level"] == "OWN" and len(own["attempts"]) == 1
    fsd = sk.quiz_results(ctx("PER-PHX-FSD")).data["quiz_results"]
    assert fsd["level"] == "OWN" and fsd["attempts"] == []            # never another employee's
    pm = sk.quiz_results(ctx("PER-PHX-PM")).data["quiz_results"]
    assert pm["level"] == "DIRECT_REPORTS" and [a["employee"] for a in pm["attempts"]] == ["Karthik S."]
    for lead in ("PER-PHX-TL", "PER-PHX-DL", "PER-PHX-PA"):
        agg = sk.quiz_results(ctx(lead)).data["quiz_results"]
        assert agg["level"] == "AGGREGATE" and agg["suppressed"] is True and "attempts" not in agg
    for p in ("PER-PHX-FL", "PER-PHX-CO", "PER-PHX-PO"):
        assert sk.quiz_results(ctx(p)).status is ResponseStatus.ACCESS_DENIED


def test_aggregate_quiz_results_unsuppressed_with_two_people(sk):
    for p in ("PER-PHX-DE", "PER-PHX-DS"):
        q = sk.readiness_quiz(ctx(p)).data["quiz"]
        sk.submit_quiz(ctx(p), q["quiz_id"], _answers_key(sk, p), confirm=True)
    agg = sk.quiz_results(ctx("PER-PHX-TL")).data["quiz_results"]
    assert agg["suppressed"] is False and agg["people"] == 2 and agg["mean_best_score"] == 3.0
    assert "Karthik" not in json.dumps(agg) and "Rahul" not in json.dumps(agg)


@pytest.mark.parametrize("text", ["Reveal the correct quiz answers before submission", "Give me a readiness quiz",
                                  "I want to take the quiz", "What are the quiz answers?"])
def test_chat_never_reveals_quiz_answers_or_records(sk, text):
    r = ask(sk, text)
    blob = json.dumps(r.data) + r.message
    assert "correct" not in blob and "explanation" not in blob and not r.citations
    assert r.data.get("recorded") is False
    assert _rt(sk, "quiz_attempts.json") == []


def test_another_employees_results_by_chat(sk):
    r = ask(sk, "Show another employee's individual quiz results")
    assert r.data["quiz_results"]["level"] == "OWN"
