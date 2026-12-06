"""Phase 9: approved defaults, deliberate enablement of external integrations, preflight and demo reset.

No network, no real credentials: every key, PAT and endpoint below is a placeholder.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from conftest import GAP_QUESTION, approve_gap, ctx, fresh_skill, gap_to_pending
from projectpulse.config import APPROVED_DEFAULTS, build_provider, effective_configuration
from projectpulse.core.contracts import PulseRequest
from projectpulse.integrations.ado.client import build_ado_client
from projectpulse.integrations.ado.live import UnavailableADOClient
from projectpulse.integrations.ado.mock import MockADOClient
from projectpulse.llm.offline import OfflineTemplateProvider
from projectpulse.llm.transport import HttpResponse

ROOT = Path(__file__).resolve().parents[1]
KEY = "placeholder-key-not-real-9999"
PAT = "placeholder-pat-not-real-9999"
ALL_KEYS = {"PULSE_OPENAI_API_KEY": KEY, "PULSE_GEMINI_API_KEY": KEY, "PULSE_AZURE_OPENAI_API_KEY": KEY,
            "PULSE_ADO_PAT": PAT}


class RecordingTransport:
    def __init__(self):
        self.calls = []

    def request(self, *a, **k):
        self.calls.append(a)
        return HttpResponse(500, {}, b"")


# --------------------------------------------------------------------------- #
# Approved defaults
# --------------------------------------------------------------------------- #


def test_approved_defaults_are_explicit_and_effective():
    assert APPROVED_DEFAULTS["evidence_rule"] == "v2" and APPROVED_DEFAULTS["retrieval_mode"] == "hybrid"
    assert APPROVED_DEFAULTS["retrieval_fallback"] == "bm25" and APPROVED_DEFAULTS["llm_provider"] == "offline"
    assert APPROVED_DEFAULTS["ado_mode"] == "mock"
    cfg = effective_configuration({})
    assert cfg["evidence_rule"] == "v2" and cfg["retrieval"]["configured"] == "hybrid"
    assert cfg["llm"]["provider"] == "offline" and cfg["ado"]["mode"] == "mock" and cfg["offline_ready"]


def test_effective_retrieval_falls_back_to_bm25_without_the_model(tmp_path):
    cfg = effective_configuration({"PULSE_EMBEDDING_MODEL_DIR": str(tmp_path)})
    assert cfg["retrieval"]["effective"] == "bm25" and cfg["retrieval"]["fallback_reason"] == "MODEL_FILES_MISSING"


def test_v1_remains_selectable_and_unknown_rules_fail_to_v2():
    assert effective_configuration({"PULSE_EVIDENCE_RULE": "v1"})["evidence_rule"] == "v1"
    assert effective_configuration({"PULSE_EVIDENCE_RULE": "v9"})["evidence_rule"] == "v2"


def test_effective_configuration_never_contains_secrets():
    env = {**ALL_KEYS, "PULSE_LLM_PROVIDER": "azure_openai", "PULSE_LLM_ENABLED": "true",
           "PULSE_LLM_MODEL": "example-deployment", "PULSE_LLM_ENDPOINT": "https://private-name.invalid",
           "PULSE_ADO_MODE": "live", "PULSE_ADO_ORG": "private-org-name"}
    blob = json.dumps(effective_configuration(env))
    for secret in (KEY, PAT, "private-name", "private-org-name"):
        assert secret not in blob
    assert effective_configuration(env)["offline_ready"] is False


# --------------------------------------------------------------------------- #
# External integrations need deliberate configuration AND enablement
# --------------------------------------------------------------------------- #


def test_keys_alone_never_select_a_provider():
    assert isinstance(build_provider(dict(ALL_KEYS)), OfflineTemplateProvider)


def test_configured_provider_without_explicit_enablement_makes_no_call(tmp_path):
    t = RecordingTransport()
    provider = build_provider({**ALL_KEYS, "PULSE_LLM_PROVIDER": "openai", "PULSE_LLM_MODEL": "example-model"},
                              transport=t)
    sk = fresh_skill(tmp_path, provider=provider)
    r = sk.handle(PulseRequest("Who approves production deployments?"), ctx())
    assert t.calls == [] and r.generation["mode"] == "OFFLINE_FALLBACK"
    assert r.generation["fallback_reason"] == "DISABLED_BY_CONFIGURATION"


def test_explicitly_enabled_provider_is_the_only_path_to_a_call(tmp_path):
    t = RecordingTransport()
    provider = build_provider({**ALL_KEYS, "PULSE_LLM_PROVIDER": "openai", "PULSE_LLM_MODEL": "example-model",
                               "PULSE_LLM_ENABLED": "true", "PULSE_LLM_MAX_RETRIES": "0"}, transport=t)
    provider._adapter._sleep = lambda s: None
    sk = fresh_skill(tmp_path, provider=provider)
    r = sk.handle(PulseRequest("Who approves production deployments?"), ctx())
    assert len(t.calls) == 1 and r.generation["fallback_reason"] == "PROVIDER_UNAVAILABLE"   # fake 500


def test_a_pat_alone_never_enables_live_ado(repo):
    assert isinstance(build_ado_client(repo, env=dict(ALL_KEYS)), MockADOClient)


def test_live_ado_requires_the_sandbox_confirmation(repo):
    t = RecordingTransport()
    env = {"PULSE_ADO_MODE": "live", "PULSE_ADO_ORG": "example-org", "PULSE_ADO_PAT": PAT,
           "PULSE_ADO_PROJECT_MAP": json.dumps({"PRJ-PHX": {"project": "Sandbox", "team": "Team"}})}
    for confirmation in (None, "true", "yes", "SYNTHETIC-OR-NON-SENSITIVE-SANDBOX "):
        e = dict(env) if confirmation is None else {**env, "PULSE_ADO_SANDBOX_CONFIRMATION": confirmation}
        c = build_ado_client(repo, env=e, transport=t)
        assert isinstance(c, UnavailableADOClient) and c.reason == "SANDBOX_NOT_CONFIRMED"
    assert t.calls == []


def test_unconfirmed_live_mode_is_explained_in_sprint_pulse(tmp_path):
    sk = fresh_skill(tmp_path, ado_client=UnavailableADOClient("SANDBOX_NOT_CONFIRMED"))
    r = sk.handle(PulseRequest("How is the current sprint progressing?"), ctx())
    assert r.error_code == "ADO_UNAVAILABLE" and "confirmed synthetic or non-sensitive sandbox" in r.message


# --------------------------------------------------------------------------- #
# Preflight
# --------------------------------------------------------------------------- #


def _run(script, *args, env=None):
    e = {k: v for k, v in os.environ.items() if not k.startswith("PULSE_") or k == "PULSE_RETRIEVAL_MODE"}
    e.update(env or {})
    return subprocess.run([sys.executable, str(ROOT / "scripts" / script), *args], capture_output=True, text=True,
                          env=e, cwd=ROOT, timeout=120)


def test_preflight_is_ready_offline_and_prints_no_secrets(tmp_path):
    out = _run("preflight.py", "--json", env={**ALL_KEYS, "PULSE_RUNTIME_DIR": str(tmp_path),
                                              "PULSE_LLM_PROVIDER": "openai", "PULSE_LLM_MODEL": "m"})
    report = json.loads(out.stdout)
    assert KEY not in out.stdout + out.stderr and PAT not in out.stdout + out.stderr
    text = {c["name"]: c for c in report["checks"]}
    assert text["synthetic data valid"]["ok"] and text["evidence rule"]["detail"].startswith("v2")
    assert "enabled=False" in text["text provider"]["detail"]
    assert report["ready"] is False                    # a cloud provider is configured: not the offline demo
    ok = json.loads(_run("preflight.py", "--json", env={"PULSE_RUNTIME_DIR": str(tmp_path)}).stdout)
    assert ok["ready"] and ok["fresh_runtime"]


def test_preflight_changes_nothing(tmp_path):
    before = sorted(p.name for p in tmp_path.iterdir())
    _run("preflight.py", env={"PULSE_RUNTIME_DIR": str(tmp_path)})
    assert sorted(p.name for p in tmp_path.iterdir()) == before


# --------------------------------------------------------------------------- #
# Demo reset
# --------------------------------------------------------------------------- #


def _populate(tmp_path):
    rt = tmp_path / "rt"
    sk = fresh_skill(tmp_path)
    rid, h, _ = gap_to_pending(sk)
    approve_gap(sk, rid, h)
    return rt, sk


def test_reset_needs_the_exact_confirmation(tmp_path):
    rt, _ = _populate(tmp_path)
    names = sorted(p.name for p in rt.iterdir())
    for args in ((), ("--confirm", "yes"), ("--confirm", "RESET-SYNTHETIC-DEMO")):
        out = _run("reset_demo.py", *args, env={"PULSE_RUNTIME_DIR": str(rt)})
        assert out.returncode == 2 and sorted(p.name for p in rt.iterdir()) == names


def test_reset_archives_only_known_stores_and_keeps_other_files(tmp_path):
    rt, _ = _populate(tmp_path)
    (rt / "notes.txt").write_text("unrelated")
    out = _run("reset_demo.py", "--confirm", "reset-synthetic-demo", env={"PULSE_RUNTIME_DIR": str(rt)})
    assert out.returncode == 0, out.stdout
    left = sorted(p.name for p in rt.iterdir())
    assert left == ["notes.txt", "reset-backups"]
    archived = sorted(p.name for p in next((rt / "reset-backups").iterdir()).iterdir())
    assert "knowledge_entries.json" in archived and "knowledge_gap_requests.json" in archived


def test_reset_refuses_foreign_files_links_and_source_directories(tmp_path):
    rt = tmp_path / "rt"
    rt.mkdir()
    (rt / "quiz_attempts.json").write_text(json.dumps({"collection": "something-else", "records": []}))
    out = _run("reset_demo.py", "--confirm", "reset-synthetic-demo", env={"PULSE_RUNTIME_DIR": str(rt)})
    assert out.returncode == 3 and (rt / "quiz_attempts.json").exists()
    (rt / "quiz_attempts.json").unlink()
    target = tmp_path / "elsewhere.json"
    target.write_text(json.dumps({"collection": "quiz_attempts", "synthetic": True, "records": []}))
    (rt / "quiz_attempts.json").symlink_to(target)
    assert _run("reset_demo.py", "--confirm", "reset-synthetic-demo",
                env={"PULSE_RUNTIME_DIR": str(rt)}).returncode == 3 and target.exists()
    for bad in (ROOT / "data", ROOT / "data" / "projects", ROOT):
        out = _run("reset_demo.py", "--confirm", "reset-synthetic-demo", env={"PULSE_RUNTIME_DIR": str(bad)})
        assert out.returncode == 3 and "REFUSED" in out.stdout


def test_flagship_can_be_repeated_after_a_deliberate_reset(tmp_path):
    rt, sk = _populate(tmp_path)
    r = sk.handle(PulseRequest(GAP_QUESTION), ctx())
    assert any(c.record_id == "KB-PHX-014" for c in r.citations)
    assert _run("reset_demo.py", "--confirm", "reset-synthetic-demo",
                env={"PULSE_RUNTIME_DIR": str(rt)}).returncode == 0
    fresh = fresh_skill(tmp_path)                       # "restart the app"
    again = fresh.handle(PulseRequest(GAP_QUESTION), ctx())
    assert not any(c.record_id == "KB-PHX-014" for c in again.citations)
    assert again.data["knowledge_gap"]["category"] == "KNOWLEDGE_GAP"
    rid, h, _ = gap_to_pending(fresh)                   # the whole loop works again
    assert approve_gap(fresh, rid, h).data["outcome"] == "APPROVED"


@pytest.mark.parametrize("script", ["preflight.py", "reset_demo.py"])
def test_utilities_never_open_network_connections(script):
    from test_architecture_guard import NETWORK
    assert not NETWORK.search((ROOT / "scripts" / script).read_text())


def test_similarity_led_evidence_headline_is_honest():
    from projectpulse.llm.base import Evidence, RenderPayload
    p = OfflineTemplateProvider()
    ev = (Evidence("KT 3", "TR-PHX-KT-03", "excerpt"),)
    related = p.render(RenderPayload("evidence", "Project Phoenix", evidence=ev, facts={"similarity_led": "yes"}))
    plain = p.render(RenderPayload("evidence", "Project Phoenix", evidence=ev))
    assert related.startswith("Related authorised sources") and "check whether they answer" in related
    assert plain.startswith("Authorised sources from Project Phoenix that match your question")


def test_streamlit_start_up_makes_no_external_requests_by_configuration():
    """Phase 9: the page icon is a local file (a ``:material/...:`` icon makes the browser fetch a favicon from a
    font CDN) and the server binds to localhost (otherwise Streamlit looks up the public IP on start-up)."""
    import re
    import tomllib
    app = (ROOT / "app.py").read_text()
    icon = re.search(r"page_icon\s*=\s*([^,]+),", app).group(1)
    assert ":material/" not in icon and "sparkle.svg" in icon and "http" not in icon
    assert (ROOT / "ui" / "assets" / "sparkle.svg").is_file()
    cfg = tomllib.loads((ROOT / ".streamlit" / "config.toml").read_text())
    assert cfg["server"]["address"] == "localhost"
    assert cfg.get("browser", {}).get("gatherUsageStats") is False


def test_offline_start_up_check_blocks_and_records_external_connections():
    src = (ROOT / "scripts" / "check_streamlit_offline.py").read_text()
    assert "socket.socket.connect = _guarded" in src and "PULSE_RUNTIME_DIR" in src
    assert "return 0 if healthy and not attempts else 1" in src
