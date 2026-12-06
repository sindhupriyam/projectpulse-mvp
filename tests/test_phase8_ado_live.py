"""Phase 8C: optional read-only live Azure DevOps adapter, verified ONLY against mocked HTTP.

No test contacts Azure DevOps. Organisation, project, team and user names are synthetic placeholders
(``*.invalid`` / ``example-*``); the PAT is a placeholder string, not a credential.
"""

from __future__ import annotations

import base64
import json
from urllib.parse import parse_qs, urlsplit

import pytest

from conftest import ctx, fresh_skill
from projectpulse.core.contracts import PulseRequest, ResponseStatus
from projectpulse.integrations.ado.client import ADOClient, build_ado_client
from projectpulse.integrations.ado.live import (BATCH_SIZE, ADOUnavailable, LiveADOClient, LiveADOSettings,
                                                ProjectMapping, UnavailableADOClient, load_live_settings,
                                                wiql_literal)
from projectpulse.integrations.ado.mock import MockADOClient
from projectpulse.llm.transport import HttpResponse, TransportError

PAT = "placeholder-pat-not-real-0000"
ORG, PROJECT, TEAM = "example-org", "Example Phoenix", "Example Team"
CUR_PATH = "Example Phoenix\\Sprint 2"
ENV = {"PULSE_ADO_MODE": "live", "PULSE_ADO_ORG": ORG, "PULSE_ADO_PAT": PAT,
       "PULSE_ADO_PROJECT_MAP": json.dumps({"PRJ-PHX": {"project": PROJECT, "team": TEAM}}),
       "PULSE_ADO_SANDBOX_CONFIRMATION": "synthetic-or-non-sensitive-sandbox",   # Phase 9: deliberate sandbox
       "PULSE_ADO_IDENTITY_MAP": json.dumps({"priya@example.invalid": "EMP-PRIYA-NAIR",
                                             "rahul@example.invalid": "EMP-RAHUL-SHARMA"})}


def _ok(doc):
    return HttpResponse(200, {}, json.dumps(doc).encode())


def _iteration(i, name, frame):
    return {"id": f"itr-{i}", "name": name, "path": f"Example Phoenix\\{name}",
            "attributes": {"startDate": f"2026-0{i}-01T00:00:00Z", "finishDate": f"2026-0{i}-14T00:00:00Z",
                           "timeFrame": frame}}


def _wi(i, wtype, state, points=None, who=None, rels=(), project=PROJECT, path=CUR_PATH, parent=None):
    fields = {"System.Id": i, "System.WorkItemType": wtype, "System.Title": f"Synthetic item {i}",
              "System.State": state, "System.IterationPath": path, "System.TeamProject": project,
              "System.Tags": "alpha; beta", "Microsoft.VSTS.Common.Priority": 2,
              "System.Description": "NOT ALLOW-LISTED: must never be kept"}
    if points is not None:
        fields["Microsoft.VSTS.Scheduling.StoryPoints"] = points
    if who:
        fields["System.AssignedTo"] = {"displayName": who.split("@")[0].title(), "uniqueName": who}
    if parent:
        fields["System.Parent"] = parent
    relations = [{"rel": r, "url": f"https://dev.azure.com/{ORG}/_apis/wit/workItems/{t}"} for r, t in rels]
    return {"id": i, "rev": 3, "fields": fields, "relations": relations}


DEP = "System.LinkTypes.Dependency-Reverse"
ITEMS = {
    101: _wi(101, "User Story", "Active", 5, "priya@example.invalid", parent=900),
    102: _wi(102, "Task", "Blocked", 3, "rahul@example.invalid", rels=[(DEP, 101)]),
    103: _wi(103, "Bug", "New", None, None, rels=[(DEP, 999)]),                 # cross-project predecessor
    104: _wi(104, "Task", "Waiting For Vendor", 2, "stranger@example.invalid"),  # unknown state, unmapped user
    105: _wi(105, "User Story", "Closed", 8, "priya@example.invalid"),
    900: _wi(900, "User Story", "Active", None, None, path="Example Phoenix\\Backlog"),   # parent outside sprint
    999: _wi(999, "Task", "Active", 1, None, project="Another Project"),
}


class FakeADO:
    """Routes requests like the ADO REST API would. Records every call (method, url, headers, body)."""

    def __init__(self, current=("Sprint 2",), wiql_ids=(101, 102, 103, 104, 105), status=None, items=None):
        self.calls, self.current, self.wiql_ids, self.status = [], current, list(wiql_ids), status
        self.items = ITEMS if items is None else items

    def request(self, method, url, headers, body, timeout):
        self.calls.append({"method": method, "url": url, "headers": dict(headers),
                           "body": json.loads(body) if body else None, "timeout": timeout})
        if callable(self.status):
            out = self.status(len(self.calls))
            if out is not None:
                if isinstance(out, Exception):
                    raise out
                return out
        parts = urlsplit(url)
        q = parse_qs(parts.query)
        if parts.path.endswith("/work/teamsettings/iterations"):
            if q.get("$timeframe") == ["current"]:
                return _ok({"count": len(self.current),
                            "value": [_iteration(2, n, "current") for n in self.current]})
            return _ok({"count": 3, "value": [_iteration(1, "Sprint 1", "past"), _iteration(2, "Sprint 2", "current"),
                                              _iteration(3, "Sprint 3", "future")]})
        if parts.path.endswith("/wit/wiql"):
            return _ok({"queryType": "flat", "workItems": [{"id": i, "url": "x"} for i in self.wiql_ids]})
        if parts.path.endswith("/wit/workitems"):
            ids = [int(x) for x in q["ids"][0].split(",")]
            return _ok({"count": len(ids), "value": [self.items.get(i) for i in ids]})   # errorPolicy=Omit -> null
        return HttpResponse(404, {}, b"")


def _client(fake=None, repo=None, **kw):
    from conftest import DATA
    from projectpulse.data.repository import KnowledgeRepository
    repo = repo or KnowledgeRepository.load(DATA)
    s = load_live_settings(ENV, repo)
    if kw:
        s = LiveADOSettings(**{**s.__dict__, **kw})
    fake = fake or FakeADO()
    sleeps = []
    return LiveADOClient(s, repo, fake, sleep=sleeps.append), fake, sleeps


# --------------------------------------------------------------------------- #
# Configuration
# --------------------------------------------------------------------------- #


def test_mock_remains_the_default(repo):
    assert isinstance(build_ado_client(repo, env={}), MockADOClient)


def test_incomplete_live_configuration_is_unavailable_not_mock(repo):
    c = build_ado_client(repo, env={"PULSE_ADO_MODE": "live"})
    assert isinstance(c, UnavailableADOClient) and c.mode == "live" and isinstance(c, ADOClient)
    with pytest.raises(ADOUnavailable) as e:
        c.current_sprint("PRJ-PHX")
    assert e.value.reason == "NOT_CONFIGURED"


@pytest.mark.parametrize("override", [
    {"PULSE_ADO_ORG": "https://evil.invalid/x"},
    {"PULSE_ADO_PROJECT_MAP": "not json"},
    {"PULSE_ADO_PROJECT_MAP": json.dumps({"PRJ-UNKNOWN": {"project": "P", "team": "T"}})},
    {"PULSE_ADO_PROJECT_MAP": json.dumps({"PRJ-PHX": {"project": "P/../x", "team": "T"}})},
    {"PULSE_ADO_IDENTITY_MAP": json.dumps({"someone@example.invalid": "EMP-DOES-NOT-EXIST"})},
])
def test_invalid_configuration_fails_closed(repo, override):
    with pytest.raises(ADOUnavailable) as e:
        load_live_settings({**ENV, **override}, repo)
    assert e.value.reason == "INVALID_CONFIGURATION"


def test_live_configuration_builds_the_live_client_and_hides_the_pat(repo):
    c = build_ado_client(repo, env=ENV, transport=FakeADO())
    assert isinstance(c, LiveADOClient) and c.mode == "live"
    s = load_live_settings(ENV, repo)
    assert PAT not in repr(s) and PAT not in json.dumps(s.status()) and ORG not in repr(s)


# --------------------------------------------------------------------------- #
# REST 7.1 request contract
# --------------------------------------------------------------------------- #


def test_current_iteration_request_matches_the_documented_endpoint():
    c, fake, _ = _client()
    sprint = c.current_sprint("PRJ-PHX")
    assert sprint.name == "Sprint 2" and sprint.iteration_path == CUR_PATH and sprint.timeframe == "current"
    call = fake.calls[0]
    assert call["method"] == "GET"
    assert call["url"] == ("https://dev.azure.com/example-org/Example%20Phoenix/Example%20Team/_apis/work/"
                           "teamsettings/iterations?$timeframe=current&api-version=7.1")
    assert call["headers"]["Authorization"] == "Basic " + base64.b64encode(f":{PAT}".encode()).decode()


def test_wiql_uses_the_iteration_path_and_item_types_not_current_iteration():
    c, fake, _ = _client()
    sprint = c.current_sprint("PRJ-PHX")
    c.sprint_items("PRJ-PHX", sprint.sprint_id)
    wiql = next(x for x in fake.calls if x["url"].split("?")[0].endswith("/wit/wiql"))
    assert wiql["method"] == "POST" and wiql["url"].endswith("_apis/wit/wiql?api-version=7.1")
    query = wiql["body"]["query"]
    assert "@CurrentIteration" not in query
    assert "[System.IterationPath] = 'Example Phoenix\\Sprint 2'" in query
    assert "IN ('User Story', 'Task', 'Bug')" in query


def test_hydration_is_batched_at_200_with_relations():
    ids = list(range(1000, 1450))
    items = {i: _wi(i, "Task", "Active", 1) for i in ids}
    c, fake, _ = _client(FakeADO(wiql_ids=ids, items=items))
    items_out = c.sprint_items("PRJ-PHX", c.current_sprint("PRJ-PHX").sprint_id)
    hyd = [x for x in fake.calls if "/wit/workitems?" in x["url"]]
    sizes = [len(parse_qs(urlsplit(x["url"]).query)["ids"][0].split(",")) for x in hyd]
    assert sizes == [200, 200, 50] and max(sizes) <= BATCH_SIZE and len(items_out) == 450
    for x in hyd:
        q = parse_qs(urlsplit(x["url"]).query)
        assert q["$expand"] == ["relations"] and q["errorPolicy"] == ["Omit"] and q["api-version"] == ["7.1"]
        assert x["method"] == "GET"


def test_adapter_is_read_only():
    c, fake, _ = _client()
    c.sprint_items("PRJ-PHX", c.current_sprint("PRJ-PHX").sprint_id)
    c.work_item("PRJ-PHX", 101)
    assert {x["method"] for x in fake.calls} <= {"GET", "POST"}
    assert all(x["method"] == "GET" or x["url"].split("?")[0].endswith("/wit/wiql") for x in fake.calls)
    for name in dir(c):
        assert not any(name.lower().startswith(p) for p in ("create", "update", "patch", "delete", "set_"))


def test_wiql_literal_escapes_quotes():
    assert wiql_literal("A'B") == "'A''B'"
    with pytest.raises(ADOUnavailable):
        wiql_literal("x\n' OR 1=1")


# --------------------------------------------------------------------------- #
# Mapping and edge cases
# --------------------------------------------------------------------------- #


def test_mapping_handles_missing_estimates_unmapped_users_unknown_states_and_links():
    c, _, _ = _client()
    items = {i.ado_id: i for i in c.sprint_items("PRJ-PHX", c.current_sprint("PRJ-PHX").sprint_id)}
    assert set(items) == {101, 102, 103, 104, 105}
    assert items[101].assignee_id == "EMP-PRIYA-NAIR" and items[101].story_points == 5
    assert items[101].parent_id == "WI-900"                                 # same project, outside the sprint
    assert items[102].state_category == "BLOCKED" and items[102].predecessor_ids == ("WI-101",)
    assert items[103].story_points is None and items[103].assignee_id is None
    assert items[103].predecessor_ids == ()                                 # cross-project link dropped
    assert items[104].state_category == "UNKNOWN" and items[104].assignee_id is None   # never guessed
    assert items[105].state_category == "DONE" and items[101].tags == ("alpha", "beta")
    assert all("Description" not in repr(i) and "NOT ALLOW-LISTED" not in repr(i) for i in items.values())


def test_dependencies_are_project_scoped():
    c, _, _ = _client()
    deps = {(d.predecessor_id, d.successor_id) for d in c.dependencies("PRJ-PHX")}
    assert deps == {("WI-101", "WI-102")}


def test_other_project_and_unknown_items_look_the_same():
    c, _, _ = _client()
    assert c.work_item("PRJ-PHX", 999) is None and c.work_item("PRJ-PHX", 4242) is None
    assert c.work_item("PRJ-PHX", 101).record_id == "WI-101"


@pytest.mark.parametrize("current", [(), ("Sprint 2", "Sprint 2b")])
def test_no_or_several_current_iterations_are_not_guessed(current):
    c, _, _ = _client(FakeADO(current=current))
    assert c.current_sprint("PRJ-PHX") is None


def test_empty_sprint():
    c, _, _ = _client(FakeADO(wiql_ids=()))
    assert c.sprint_items("PRJ-PHX", c.current_sprint("PRJ-PHX").sprint_id) == ()


def test_unmapped_project_is_unavailable():
    c, fake, _ = _client()
    with pytest.raises(ADOUnavailable) as e:
        c.current_sprint("PRJ-ATL")
    assert e.value.reason == "PROJECT_NOT_MAPPED" and fake.calls == []


# --------------------------------------------------------------------------- #
# Failures, retries and secrets
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize("response,reason,calls", [
    (HttpResponse(401, {}, b""), "AUTH_FAILED", 1),
    (HttpResponse(203, {}, b"<html>sign in</html>"), "AUTH_FAILED", 1),
    (HttpResponse(404, {}, b""), "NOT_FOUND", 1),
    (HttpResponse(200, {}, b"not json"), "MALFORMED_RESPONSE", 1),
    (HttpResponse(503, {}, b""), "SERVICE_UNAVAILABLE", 2),
    (TransportError("TIMEOUT"), "TIMEOUT", 2),
    (TransportError("NETWORK"), "NETWORK", 2),
])
def test_failures_are_typed_bounded_and_secret_free(response, reason, calls):
    c, fake, _ = _client(FakeADO(status=lambda n: response))
    with pytest.raises(ADOUnavailable) as e:
        c.current_sprint("PRJ-PHX")
    assert e.value.reason == reason and len(fake.calls) == calls and PAT not in str(e.value)


def test_rate_limit_honours_capped_retry_after():
    c, fake, sleeps = _client(FakeADO(status=lambda n: HttpResponse(429, {"retry-after": "60"}, b"") if n == 1
                                      else None))
    assert c.current_sprint("PRJ-PHX") is not None
    assert sleeps == [5.0] and len(fake.calls) == 2


def test_responses_are_cached_briefly_within_a_request():
    c, fake, _ = _client()
    c.current_sprint("PRJ-PHX")
    c.current_sprint("PRJ-PHX")
    assert len(fake.calls) == 1 and c.retrieved_at


# --------------------------------------------------------------------------- #
# Through the facade: RBAC, provenance, no mixing, no substitution
# --------------------------------------------------------------------------- #


def _live_skill(tmp_path, fake=None):
    c, fake, _ = _client(fake)
    return fresh_skill(tmp_path, ado_client=c), fake


def test_live_sprint_answer_is_labelled_and_never_mixed_with_mock(tmp_path):
    sk, fake = _live_skill(tmp_path)
    r = sk.handle(PulseRequest("How is the current sprint progressing?"), ctx())
    assert r.status is ResponseStatus.SUCCESS, r.message
    sp = r.data["sprint_pulse"]
    assert sp["data_source"]["mode"] == "live" and sp["data_source"]["label"].startswith("Live Azure DevOps")
    assert sp["data_source"]["retrieved_at"]
    assert sp["metrics"]["total_items"] == 5                                  # computed by the backend
    blob = json.dumps(r.data, default=str) + r.message
    assert "4012" not in blob and "4015" not in blob and "Mock" not in blob   # no synthetic sprint data
    assert "blockers" not in r.data                                          # the mock projection is suppressed


def test_mock_answer_is_labelled_mock_with_a_timestamp(skill):
    r = skill.handle(PulseRequest("How is the current sprint progressing?"), ctx())
    src = r.data["sprint_pulse"]["data_source"]
    assert src["mode"] == "mock" and "not live" in src["label"] and src["retrieved_at"]


def test_live_failure_is_reported_without_substituting_mock_data(tmp_path):
    sk, _ = _live_skill(tmp_path, FakeADO(status=lambda n: HttpResponse(401, {}, b"")))
    r = sk.handle(PulseRequest("How is the current sprint progressing?"), ctx())
    assert r.status is ResponseStatus.NO_EVIDENCE and r.error_code == "ADO_UNAVAILABLE"
    assert "No mock or cached data was substituted" in r.message and "authentication failed" in r.message
    assert "4012" not in r.message + json.dumps(r.data, default=str) and PAT not in r.message


def test_unconfigured_live_mode_still_starts_and_explains(tmp_path):
    sk = fresh_skill(tmp_path, ado_client=UnavailableADOClient("NOT_CONFIGURED"))
    r = sk.handle(PulseRequest("Show the sprint blockers"), ctx())
    assert r.error_code == "ADO_UNAVAILABLE" and "not configured" in r.message


def test_live_data_still_goes_through_rbac(tmp_path):
    sk, fake = _live_skill(tmp_path)
    r = sk.handle(PulseRequest("How is the current sprint progressing?"), ctx("PER-ATL-DE", "PRJ-PHX"))
    assert r.status is ResponseStatus.ACCESS_DENIED and fake.calls == []     # no membership: no ADO call
    r = sk.handle(PulseRequest("Show sprint items and owners"), ctx("PER-PHX-FL"))
    assert r.data["sprint_pulse"]["access"]["items"] == "AGGREGATE"          # same matrix as mock
    blob = r.message + json.dumps(r.data, default=str)
    assert "Synthetic item" not in blob and "Rahul" not in blob and "WI-10" not in blob   # aggregates only


def test_mutation_requests_never_write(tmp_path):
    sk, fake = _live_skill(tmp_path)
    r = sk.handle(PulseRequest("Move work item 102 to Done and assign it to Rahul"), ctx())
    assert r.data["sprint_pulse"]["answer_type"] == "READ_ONLY"
    assert all(x["method"] == "GET" or x["url"].split("?")[0].endswith("/wit/wiql") for x in fake.calls)


def test_export_approval_never_unblocks_a_work_item(tmp_path):
    sk = fresh_skill(tmp_path)
    q = "How is the current sprint progressing?"
    before = sk.handle(PulseRequest(q), ctx())
    check = sk.handle(PulseRequest("Can I transfer Tier 3 data from EU to India?"), ctx())
    a = check.data["available_actions"][0]
    sub = sk.submit_export_approval(ctx(), a["decision_id"], a["parameters"], True)
    rid = sub.data["approval_request"]["request_id"]
    assert sk.decide_export_approval(ctx("PER-PHX-CO"), rid, True).status is ResponseStatus.SUCCESS
    after = sk.handle(PulseRequest(q), ctx())
    assert after.data["sprint_pulse"]["metrics"] == before.data["sprint_pulse"]["metrics"]
    blockers = {a["item"]["ado_id"]: a["item"]["state"] for a in after.data["sprint_pulse"]["blockers"]["analyses"]}
    assert blockers.get(4015) == "Blocked"                                   # still blocked after approval
