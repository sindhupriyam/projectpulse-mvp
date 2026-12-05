"""Deterministic Export Control & Data Exchange Gatekeeper (Phase 3).

FICTIONAL DEMO DECISIONS over synthetic rules. This is not legal or
export-control guidance.

The decision is an exact lookup of ONE project-specific ``ExportRule`` keyed by
(data_tier, source_region, target_region). It never uses retrieval scores,
document similarity or an LLM. It is computed before any explanation is
generated, and is an immutable ``ComplianceDecision``.

Fail-closed behaviour (always BLOCKED, never ALLOWED):

* tier or region not defined for the project      -> UNSUPPORTED_TIER / UNSUPPORTED_REGION
* no rule for the exact combination                -> NO_MATCHING_RULE
* duplicate or contradictory rules                 -> CONFIGURATION_ERROR (DUPLICATE_RULE / CONTRADICTORY_RULES)
* rule's policy missing or in another project      -> CONFIGURATION_ERROR (MISSING_POLICY)
* APPROVAL_REQUIRED rule without a consistent
  authority, approver, membership or SLA           -> CONFIGURATION_ERROR (MISSING_APPROVER)

Another project's rules are never consulted. Evaluation is read-only and never
executes, schedules or records a transfer. ``ALLOWED`` means the synthetic rule
permits the scenario subject to its controls; it is not proof that a real
transfer was authorised or executed. ``APPROVAL_REQUIRED`` is never approval.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Callable

from projectpulse.core.access_control import AccessControlService, View
from projectpulse.core.identity import Identity
from projectpulse.data.repository import KnowledgeRepository
from projectpulse.models import Action, Classification, ExportDecision, ExportRule, Policy

Clock = Callable[[], datetime]

DISCLAIMER = ("Fictional demo decision from synthetic rules. Not legal, regulatory or "
              "export-control guidance, and no data has been transferred.")


class DecisionBasis(str, Enum):
    RULE_MATCH = "RULE_MATCH"
    NO_MATCHING_RULE = "NO_MATCHING_RULE"
    UNSUPPORTED_TIER = "UNSUPPORTED_TIER"
    UNSUPPORTED_REGION = "UNSUPPORTED_REGION"
    CONFIGURATION_ERROR = "CONFIGURATION_ERROR"


class TransferAuthorisation(str, Enum):
    """What the DECISION says about authorisation. Nothing is ever executed."""

    PERMITTED_SUBJECT_TO_CONTROLS = "PERMITTED_SUBJECT_TO_CONTROLS"   # ALLOWED
    NOT_AUTHORISED_APPROVAL_REQUIRED = "NOT_AUTHORISED_APPROVAL_REQUIRED"
    PROHIBITED = "PROHIBITED"                                         # BLOCKED


class ComplianceAccessDenied(Exception):
    """The caller may not run an export check on this project (reason is internal)."""

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


@dataclass(frozen=True)
class ExportQuery:
    data_tier: str
    source_region: str
    target_region: str

    @staticmethod
    def normalise(data_tier: str, source_region: str, target_region: str) -> "ExportQuery":
        tier = (data_tier or "").strip().upper().replace(" ", "")
        if tier and not tier.startswith("T"):
            tier = "T" + tier
        return ExportQuery(tier, (source_region or "").strip().upper(), (target_region or "").strip().upper())


@dataclass(frozen=True)
class ComplianceDecision:
    """The underlying deterministic decision (internal; see ``project_decision``)."""

    decision_id: str
    project_id: str
    data_tier: str
    source_region: str
    target_region: str
    status: ExportDecision
    basis: DecisionBasis
    transfer_authorisation: TransferAuthorisation
    approval_required: bool
    required_controls: tuple[str, ...]
    rule_id: str | None
    rule_version: str | None
    policy_id: str | None
    policy_version: str | None
    approval_authority_id: str | None
    approver_id: str | None
    approver_name: str | None
    approval_sla_hours: int | None
    rationale: str
    ruleset_version: str
    evaluated_at: str
    configuration_error: str | None = None

    @property
    def query(self) -> ExportQuery:
        return ExportQuery(self.data_tier, self.source_region, self.target_region)


class ComplianceService:
    def __init__(self, repo: KnowledgeRepository, access: AccessControlService, clock: Clock | None = None):
        self._repo = repo
        self._access = access
        self._clock = clock or (lambda: datetime.now(timezone.utc))
        self._ruleset_versions: dict[str, str] = {}

    # -- public -------------------------------------------------------- #

    def evaluate(self, identity: Identity, project_id: str, query: ExportQuery) -> ComplianceDecision:
        """Permission-checked evaluation (identity, membership, execute_check first)."""
        decision = self._access.check(identity, project_id, "export.check", Action.EXECUTE_CHECK)
        if not decision.allowed:
            raise ComplianceAccessDenied(decision.reason.value)
        return self.decide(project_id, query)

    def decide(self, project_id: str, query: ExportQuery) -> ComplianceDecision:
        """The pure rule lookup. Callers must have authorised the request already."""
        q = ExportQuery.normalise(query.data_tier, query.source_region, query.target_region)
        manifest = self._repo.manifest(project_id)
        ruleset = self.ruleset_version(project_id)
        if q.data_tier not in {t.id for t in manifest.data_tiers}:
            return self._blocked(project_id, q, ruleset, DecisionBasis.UNSUPPORTED_TIER,
                                 f"Tier {q.data_tier or '(none)'} is not defined for {manifest.name}; "
                                 "unsupported combinations are blocked by default.")
        if q.source_region not in manifest.regions or q.target_region not in manifest.regions:
            return self._blocked(project_id, q, ruleset, DecisionBasis.UNSUPPORTED_REGION,
                                 f"{q.source_region} to {q.target_region} is not a supported route for "
                                 f"{manifest.name}; unsupported combinations are blocked by default.")
        matches = [r for r in self._repo.collection(project_id, "export_rules")
                   if isinstance(r, ExportRule) and r.project_id == project_id
                   and (r.data_tier, r.source_region, r.target_region) == (q.data_tier, q.source_region, q.target_region)]
        if not matches:
            return self._blocked(project_id, q, ruleset, DecisionBasis.NO_MATCHING_RULE,
                                 "No rule covers this exact combination; it is blocked by default.")
        if len(matches) > 1:
            code = "CONTRADICTORY_RULES" if len({m.decision for m in matches}) > 1 else "DUPLICATE_RULE"
            return self._config_error(project_id, q, ruleset, code)
        rule = matches[0]
        policy = self._repo.get(rule.policy_id)
        if not isinstance(policy, Policy) or policy.project_id != project_id:
            return self._config_error(project_id, q, ruleset, "MISSING_POLICY", rule)

        approver_name = authority_id = approver_id = sla = None
        if rule.decision is ExportDecision.APPROVAL_REQUIRED:
            authority = next((a for a in manifest.governance if a.id == rule.approval_authority_id), None)
            emp = self._repo.employees.get(rule.approver_id or "")
            member = authority is not None and any(
                m.employee_id == authority.approver_id and m.role_id == authority.approver_role_id
                for m in manifest.memberships)
            if (authority is None or emp is None or not member or authority.approver_id != rule.approver_id
                    or rule.sla_hours is None or rule.sla_hours != authority.sla_hours):
                return self._config_error(project_id, q, ruleset, "MISSING_APPROVER", rule)
            approver_name, authority_id, approver_id, sla = emp.display_name, authority.id, emp.id, rule.sla_hours

        auth = {ExportDecision.ALLOWED: TransferAuthorisation.PERMITTED_SUBJECT_TO_CONTROLS,
                ExportDecision.APPROVAL_REQUIRED: TransferAuthorisation.NOT_AUTHORISED_APPROVAL_REQUIRED,
                ExportDecision.BLOCKED: TransferAuthorisation.PROHIBITED}[rule.decision]
        return self._make(project_id, q, ruleset, status=rule.decision, basis=DecisionBasis.RULE_MATCH,
                          transfer_authorisation=auth,
                          approval_required=rule.decision is ExportDecision.APPROVAL_REQUIRED,
                          required_controls=tuple(rule.required_controls) if rule.decision is not ExportDecision.BLOCKED else (),
                          rule_id=rule.id, rule_version=rule.version, policy_id=policy.id, policy_version=policy.version,
                          approval_authority_id=authority_id, approver_id=approver_id, approver_name=approver_name,
                          approval_sla_hours=sla, rationale=rule.rationale)

    def ruleset_version(self, project_id: str) -> str:
        """Content hash of the project's rules and the policies they cite."""
        if project_id not in self._ruleset_versions:
            rows = []
            for r in sorted(self._repo.collection(project_id, "export_rules"), key=lambda x: x.id):
                pol = self._repo.get(r.policy_id)
                rows.append([r.id, r.version, r.data_tier, r.source_region, r.target_region, r.decision.value,
                             r.policy_id, getattr(pol, "version", None), list(r.required_controls),
                             r.approval_authority_id, r.approver_id, r.sla_hours])
            digest = hashlib.sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest()
            self._ruleset_versions[project_id] = digest[:12]
        return self._ruleset_versions[project_id]

    # -- construction --------------------------------------------------- #

    def _blocked(self, pid: str, q: ExportQuery, ruleset: str, basis: DecisionBasis, rationale: str) -> ComplianceDecision:
        return self._make(pid, q, ruleset, status=ExportDecision.BLOCKED, basis=basis,
                          transfer_authorisation=TransferAuthorisation.PROHIBITED, approval_required=False,
                          required_controls=(), rule_id=None, rule_version=None, policy_id=None, policy_version=None,
                          approval_authority_id=None, approver_id=None, approver_name=None, approval_sla_hours=None,
                          rationale=rationale)

    def _config_error(self, pid: str, q: ExportQuery, ruleset: str, code: str,
                      rule: ExportRule | None = None) -> ComplianceDecision:
        d = self._blocked(pid, q, ruleset, DecisionBasis.CONFIGURATION_ERROR,
                          "The export rules for this combination are misconfigured, so the request is blocked "
                          "until the rule set is corrected.")
        from dataclasses import replace
        return replace(d, configuration_error=code, decision_id=_decision_id(pid, q, d.status, d.basis, None, None,
                                                                             None, None, ruleset, code))

    def _make(self, pid: str, q: ExportQuery, ruleset: str, **kw: Any) -> ComplianceDecision:
        did = _decision_id(pid, q, kw["status"], kw["basis"], kw["rule_id"], kw["rule_version"],
                           kw["policy_id"], kw["policy_version"], ruleset, None)
        return ComplianceDecision(decision_id=did, project_id=pid, data_tier=q.data_tier, source_region=q.source_region,
                                  target_region=q.target_region, ruleset_version=ruleset,
                                  evaluated_at=self._clock().astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                                  **kw)


def _decision_id(pid, q, status, basis, rule_id, rule_version, policy_id, policy_version, ruleset, err) -> str:
    """Stable ID: same project, parameters, rule and versions -> same ID (time is NOT included)."""
    key = "|".join(str(x) for x in (pid, q.data_tier, q.source_region, q.target_region, status.value, basis.value,
                                    rule_id, rule_version, policy_id, policy_version, ruleset, err))
    return "EXD-" + hashlib.sha256(key.encode()).hexdigest()[:16].upper()


# --------------------------------------------------------------------------- #
# Authorised projection: what a given persona may see of a decision
# --------------------------------------------------------------------------- #


def project_decision(decision: ComplianceDecision, identity: Identity, access: AccessControlService,
                     repo: KnowledgeRepository) -> dict[str, Any]:
    """User-facing projection. Every persona allowed to run the check sees the
    outcome, the required controls and whether the transfer is authorised.

    * Policy reference: only if the persona can see that policy (full, or a
      summary of a non-restricted policy).
    * Approver name and SLA: only with ``project.overview`` read access (the
      governance roster).
    * Rule internals (rule ID and version, ruleset version, rationale, authority
      ID): only with ``read_full`` on ``export.rules``.
    """
    pid = decision.project_id
    out: dict[str, Any] = {
        "decision_id": decision.decision_id,
        "project_id": pid,
        "data_tier": decision.data_tier,
        "source_region": decision.source_region,
        "target_region": decision.target_region,
        "status": decision.status.value,
        "basis": decision.basis.value,
        "approval_required": decision.approval_required,
        "transfer_authorisation": decision.transfer_authorisation.value,
        "transfer_executed": False,
        "required_controls": list(decision.required_controls),
        "evaluated_at": decision.evaluated_at,
        "configuration_error": decision.configuration_error is not None,
        "disclaimer": DISCLAIMER,
        "policy_id": None,
        "policy_detail_available": False,
        "approver_name": None,
        "approval_sla_hours": None,
        "detail_level": "STANDARD",
    }
    if decision.policy_id:
        policy = repo.get(decision.policy_id)
        if policy is not None:
            view = access.record_access(identity, pid, policy).view
            if view is View.FULL or (view is View.SUMMARY and policy.classification is not Classification.RESTRICTED):
                out["policy_id"] = decision.policy_id
                out["policy_detail_available"] = True
    if decision.approval_required and Action.READ_FULL in access.granted_actions(identity, pid, "project.overview"):
        out["approver_name"] = decision.approver_name
        out["approval_sla_hours"] = decision.approval_sla_hours
    if Action.READ_FULL in access.granted_actions(identity, pid, "export.rules"):
        out.update(detail_level="FULL", rule_id=decision.rule_id, rule_version=decision.rule_version,
                   policy_version=decision.policy_version, ruleset_version=decision.ruleset_version,
                   rationale=decision.rationale, approval_authority_id=decision.approval_authority_id,
                   configuration_error_code=decision.configuration_error)
    return out
