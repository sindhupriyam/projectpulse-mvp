"""Project Phoenix: Customer Churn Analytics (SYNTHETIC).

Fictional cloud data and ML platform: EU lakehouse ingestion -> medallion
transformation -> data quality -> EU tokenisation -> IN feature workspace ->
model training/registry -> batch scoring and churn API -> monitoring.

All policies here are fictional demo policies, not real corporate policy or
legal guidance.
"""

from __future__ import annotations

from .common import ADO, DOC_DISCLAIMER, KB, MANIFEST, SHAREPOINT, TEAMS, ProjectBuilder

PID = "PRJ-PHX"

# People (global employee IDs)
K = "EMP-KARTHIK-S"
P = "EMP-PRIYA-NAIR"
R = "EMP-RAHUL-SHARMA"
V = "EMP-VIKRAM-MENON"
AN = "EMP-ANANYA-RAO"
ME = "EMP-MEERA-IYER"
AR = "EMP-ARJUN-DESAI"
SO = "EMP-SOFIA-ALMEIDA"
DA = "EMP-DANIEL-OKAFOR"
HE = "EMP-HELEN-BROOKS"
TO = "EMP-TOM-WHITAKER"
LE = "EMP-LENA-FISCHER"
NI = "EMP-NIKHIL-JOSHI"
FA = "EMP-FATIMA-ZAHRA"
OL = "EMP-OLIVER-GRANT"
CH = "EMP-CHEN-WEI"
GR = "EMP-GRACE-MENSAH"
RA = "EMP-RAVI-KULKARNI"

ROLE_OF = {
    K: "DE", P: "DE", NI: "DE", OL: "DE", RA: "DE",
    R: "DS", FA: "DS", CH: "DS",
    TO: "FSD", GR: "FSD", LE: "UX",
    ME: "PA", AR: "DL", SO: "PO", DA: "PM", HE: "FL", V: "TL", AN: "CO",
}

# Restricted terms (must never appear in summary-level content)
# Phase 3 redaction: vault paths, secret names, group names and file paths are
# NOT written into the synthetic sources; the text describes them generically.
# Restricted terms are now non-credential technical details that must still
# never appear at summary level (the leak checks keep exercising them).
TOKEN_RESTRICTED = ("HMAC-SHA256", "PII-cleared group")


def build() -> ProjectBuilder:
    b = ProjectBuilder(PID, "phoenix")
    _manifest(b)
    _sops(b)
    _policies(b)
    _export_rules(b)
    _raci(b)
    _sprints_and_work_items(b)
    _transcripts(b)
    _architecture(b)
    _adrs(b)
    _risks(b)
    _incidents(b)
    _contracts(b)
    _releases(b)
    _onboarding(b)
    _glossary(b)
    _kb(b)
    return b


# --------------------------------------------------------------------------- #
def _manifest(b: ProjectBuilder) -> None:
    joined = {K: "2026-11-30", OL: "2026-07-06", FA: "2026-06-15", CH: "2026-06-15"}
    b.add(
        "manifest", PID, title="Project Phoenix: Customer Churn Analytics", system=MANIFEST,
        resource="project.overview", owner_role="ROLE-DL", owner=AR, created="2026-05-04",
        updated="2026-11-30", version="3.2",
        name="Project Phoenix: Customer Churn Analytics", code="PHX", command="/pulse_project_1",
        slug="phoenix",
        description=(
            "Predicts which subscription customers are likely to churn in the next 90 days, so "
            "the retention team can make targeted offers. Ingests CRM, billing and product-usage "
            "data in the EU, tokenises EU personal data before it leaves the EU, engineers features "
            "in the IN analytics workspace, and serves churn scores through a batch feed, an API "
            "and a retention dashboard."
        ),
        business_domain="Customer analytics / retention",
        current_sprint_id="SPR-PHX-14",
        provisioned_role_ids=[f"ROLE-{c}" for c in ("DE", "DS", "FSD", "UX", "PA", "DL", "PO", "PM", "FL", "TL", "CO")],
        memberships=[
            {"employee_id": e, "role_id": f"ROLE-{ROLE_OF[e]}", "joined_on": joined.get(e, "2026-05-04"),
             "is_new_joiner": e == K}
            for e in (K, P, R, V, AN, ME, AR, SO, DA, HE, TO, LE, NI, FA, OL, CH, GR, RA)
        ],
        governance=[
            {"id": "AUTH-PHX-PROD-DEPLOY", "approval_type": "PRODUCTION_DEPLOYMENT", "approver_id": V,
             "approver_role_id": "ROLE-TL", "sla_hours": 24, "reference_id": "SOP-REL-04",
             "scope": "All production deployments of Phoenix pipelines, models, API and dashboard."},
            {"id": "AUTH-PHX-EU-PII", "approval_type": "CROSS_BORDER_EU_PII", "approver_id": AN,
             "approver_role_id": "ROLE-CO", "sla_hours": 48, "reference_id": "POL-EXP-09",
             "scope": "Any transfer of EU-origin Restricted-PII (tier T3) outside the EU region."},
            {"id": "AUTH-PHX-UK-PII", "approval_type": "CROSS_BORDER_UK_PERSONAL_DATA", "approver_id": AN,
             "approver_role_id": "ROLE-CO", "sla_hours": 48, "reference_id": "POL-EXP-05",
             "scope": "Any transfer of UK-origin Restricted-PII (tier T3) outside the UK region."},
            {"id": "AUTH-PHX-CONF", "approval_type": "CROSS_BORDER_CONFIDENTIAL", "approver_id": AN,
             "approver_role_id": "ROLE-CO", "sla_hours": 24, "reference_id": "POL-EXP-03",
             "scope": "Confidential (T2) transfers involving IN or US, and IN-origin T3 transfers."},
            {"id": "AUTH-PHX-MODEL", "approval_type": "MODEL_PROMOTION", "approver_id": V,
             "approver_role_id": "ROLE-TL", "sla_hours": 24, "reference_id": "POL-ML-04",
             "scope": "Promotion of a churn model version to the Production registry stage."},
        ],
        integrations=[
            {"source_system": "SHAREPOINT", "mode": "simulated", "simulated_container": "sim://sharepoint/phoenix/site",
             "description": "Simulated SharePoint site: SOPs, policies, onboarding, risk register, glossary, incident reviews."},
            {"source_system": "AZURE_DEVOPS", "mode": "mock", "simulated_container": "sim://ado/phoenix/project",
             "description": "Mock Azure DevOps project 'Phoenix': work items, iterations, wiki, data contracts, releases. Live adapter optional (Phase 8)."},
            {"source_system": "TEAMS", "mode": "simulated", "simulated_container": "sim://teams/phoenix/kt-channel",
             "description": "Simulated Teams channel: KT session transcripts and knowledge-gap replies."},
            {"source_system": "PROJECT_MANIFEST", "mode": "local", "simulated_container": "sim://manifest/phoenix/manifest",
             "description": "Project manifest: membership, governance, RACI and export rules."},
            {"source_system": "PROJECT_KB", "mode": "local", "simulated_container": "sim://kb/phoenix/kb",
             "description": "Approved project knowledge-base entries."},
        ],
        data_tiers=[
            {"id": "T0", "name": "Public", "description": "Approved for public release (e.g. published product names)."},
            {"id": "T1", "name": "Internal", "description": "Internal operational data with no personal or commercial sensitivity."},
            {"id": "T2", "name": "Confidential", "description": "Commercially sensitive data (pricing, revenue, aggregated customer metrics)."},
            {"id": "T3", "name": "Restricted-PII", "description": "Customer personal data: names, emails, phone numbers, postcodes and direct identifiers."},
        ],
        regions=["EU", "UK", "IN", "US"],
        disclaimer="Synthetic demo project. Fictional data, people and policies.",
    )


# --------------------------------------------------------------------------- #
def _sops(b: ProjectBuilder) -> None:
    def sop(rid, title, category, resource, purpose, scope, steps, summary, *, owner=V, owner_role="ROLE-TL",
            approver=None, sla=None, classification="INTERNAL", sensitivity="STANDARD", restricted=(),
            related=(), version="1.0", created="2026-05-11", updated=None):
        b.add("sops", rid, title=title, system=SHAREPOINT, resource=resource, owner_role=owner_role, owner=owner,
              classification=classification, sensitivity=sensitivity, version=version, created=created,
              updated=updated, related=related, restricted=restricted, sanitised=summary,
              category=category, purpose=purpose, scope=scope, steps=steps,
              approver_id=approver, sla_hours=sla, disclaimer=DOC_DISCLAIMER)

    sop("SOP-GEN-01", "Phoenix Delivery Lifecycle (SDLC)", "lifecycle", "sop.general",
        "Define the stages every Phoenix change moves through, from idea to operation.",
        "All Phoenix pipelines, models, APIs and dashboards.",
        ["Discovery: Product Owner frames the problem and success metric; Delivery Lead logs it in the backlog.",
         "Design: Project Architect reviews the design; significant choices are captured as an ADR.",
         "Build: work happens on short-lived feature branches with peer review (SOP-GEN-02).",
         "Test: automated unit and data-quality tests run in the test environment on masked or tokenised data.",
         "Release: production deployment requires Tech Lead approval under SOP-REL-04.",
         "Operate: monitoring, drift checks and incident management follow SOP-ML-02 and SOP-INC-01.",
         "Learn: post-incident reviews and KT outcomes are captured as approved KB entries."],
        "Phoenix work flows through seven stages (discovery, design, build, test, release, operate, learn), with architecture review at design and Tech Lead approval before production.",
        owner=AR, owner_role="ROLE-DL", related=("SOP-GEN-02", "SOP-REL-04", "SOP-INC-01"), version="2.1")
    sop("SOP-GEN-02", "Branching, Code Review and Definition of Done", "engineering_practice", "sop.general",
        "Keep the main branch releasable and changes reviewable.",
        "All Phoenix repositories (pipelines, models, API, dashboard).",
        ["Branch from main using feature/<ado-id>-short-name.",
         "Open a pull request linked to the ADO work item; at least one reviewer from the owning discipline.",
         "PRs touching tokenisation or export logic need a second review by the Tech Lead.",
         "CI must pass: unit tests, linting and the data-quality smoke suite.",
         "Definition of Done: acceptance criteria met, docs/runbook updated, and DQ rules added for new tables."],
        "Feature branches named by ADO ID, peer-reviewed PRs with green CI, extra Tech Lead review for tokenisation/export changes, and a Definition of Done that includes runbook and DQ updates.",
        related=("SOP-DQ-01",), version="1.3")
    sop("SOP-GEN-03", "Escalation Procedure", "escalation", "escalation",
        "Make sure blockers reach the right decision-maker quickly.",
        "Delivery, technical, compliance and people escalations on Phoenix.",
        ["Technical blockers: raise with the Tech Lead (Vikram Menon) in stand-up; escalate if unresolved for 1 working day.",
         "Production deployment approvals: Tech Lead, 24-hour SLA (SOP-REL-04).",
         "Cross-border EU PII approvals: Compliance Officer (Ananya Rao), 48-hour SLA (POL-EXP-09).",
         "Delivery risk to the sprint goal: Delivery Lead (Arjun Desai), who updates the risk register.",
         "Cross-project or capacity escalations: Factory Lead (Helen Brooks) via the Delivery Lead.",
         "People or wellbeing concerns: your People Manager (Daniel Okafor for the data team)."],
        "Escalate technical issues to the Tech Lead, compliance approvals to the Compliance Officer, delivery risks to the Delivery Lead, and portfolio issues to the Factory Lead via the Delivery Lead.",
        owner=AR, owner_role="ROLE-DL", related=("SOP-REL-04", "POL-EXP-09"), version="1.4", updated="2026-11-02")
    sop("SOP-ENV-01", "Requesting Dev and Test Environment Access", "environment_access", "env.nonprod",
        "Explain how to request access to Phoenix dev and test workspaces.",
        "Dev (sandbox) and test workspaces in the EU and IN regions.",
        ["Raise an access request in the service portal (simulated) referencing your ADO onboarding item.",
         "Your People Manager approves the request; the Tech Lead approves workspace-level roles.",
         "Dev sandboxes contain synthetic samples only; test contains tokenised data, never raw PII.",
         "Access is granted to groups, never individuals; expect provisioning within 2 working days.",
         "Reading this SOP does not grant access."],
        "Request dev/test access through the service portal with manager and Tech Lead approval; sandboxes hold synthetic samples only and test holds tokenised data.",
        owner=RA, owner_role="ROLE-DE", related=("SOP-ONB-01",), version="1.2")
    sop("SOP-ENV-02", "Production Access and Break-Glass", "environment_access", "env.prod",
        "Control who can access Phoenix production and how emergency access works.",
        "Production lakehouse, feature workspace, API and dashboard.",
        ["Standing production access is read-only and limited to on-call engineers.",
         "Emergency write access uses the designated break-glass group (named in the access-management system, not in this SOP), activated for 4 hours maximum.",
         "Break-glass activation requires Tech Lead approval and an open incident reference.",
         "All break-glass sessions are reviewed in the next post-incident review.",
         "Reading this SOP does not grant production access."],
        "Production access is read-only for on-call engineers; time-boxed emergency write access needs Tech Lead approval and an incident reference, and is reviewed afterwards.",
        classification="CONFIDENTIAL", related=("SOP-INC-01",), version="1.2")
    sop("SOP-REL-04", "Production Deployment Approval", "release", "sop.release",
        "Make sure every Phoenix production deployment is reviewed and approved by the Tech Lead.",
        "Pipelines, model versions, the churn API and the retention dashboard.",
        ["Create a release record in ADO linking all included work items and the rollback plan.",
         "Confirm CI is green and the test-environment smoke run passed in the last 24 hours.",
         "Request approval from the Tech Lead (Vikram Menon); the approval SLA is 24 hours.",
         "Deploy only in the Tuesday/Thursday release windows unless the Tech Lead approves an exception.",
         "Run post-deployment checks (API health, scoring row counts, dashboard load) within 30 minutes.",
         "If checks fail, roll back immediately and open an incident under SOP-INC-01."],
        "Production deployments need a release record and green tests, plus Tech Lead approval within a 24-hour SLA; they run in Tuesday/Thursday windows, with post-deployment checks and immediate rollback on failure.",
        approver=V, sla=24, related=("SOP-INC-01", "SOP-GEN-01"), version="4.0", created="2026-05-18", updated="2026-10-05")
    sop("SOP-ING-01", "Ingestion Pipeline Operations", "data_engineering", "sop.engineering",
        "Operate and recover the bronze ingestion pipelines.",
        "CRM events stream, nightly billing extracts and hourly usage telemetry.",
        ["Check the orchestrator run history daily before stand-up.",
         "To reprocess billing, use the pipeline parameter reprocess_from=<date>; never re-run without it, or rows duplicate.",
         "If the CRM event stream checkpoint resets, expect up to 7 days of replay; silver deduplication handles it, but monitor bronze storage.",
         "Late billing files (after 02:00 IST) are picked up by the 06:00 catch-up run; do not trigger manual loads.",
         "Record every manual intervention in the ingestion run log."],
        "Explains daily checks, safe reprocessing of billing with a reprocess_from parameter, handling of event-stream replays and late billing files, and logging of manual interventions.",
        owner=P, owner_role="ROLE-DE", related=("WIKI-PHX-02", "INC-PHX-2026-001", "KB-PHX-002"), version="2.0", updated="2026-10-20")
    sop("SOP-DQ-01", "Data Quality Rule Management", "data_engineering", "sop.engineering",
        "Define, change and triage data-quality rules.",
        "DQ rules on silver and gold tables.",
        ["Rules live in the dq_rules folder as YAML, one file per table.",
         "Each rule has severity BLOCK (stops the gold refresh) or WARN (alerts only).",
         "Threshold changes need a PR reviewed by the platform data engineer (Ravi Kulkarni).",
         "Freshness rules are evaluated in UTC; convert source arrival times before setting thresholds.",
         "False positives must be logged as a bug with the rule ID before relaxing a threshold."],
        "DQ rules are YAML files with BLOCK or WARN severity; threshold changes need a reviewed PR, freshness is evaluated in UTC, and false positives are logged as bugs.",
        owner=RA, owner_role="ROLE-DE", related=("WIKI-PHX-04", "INC-PHX-2026-002"), version="1.5")
    sop("SOP-ML-01", "Model Training and Promotion", "ml_lifecycle", "sop.engineering",
        "Train, register and promote churn models reproducibly.",
        "All churn model versions.",
        ["Train from a tagged feature snapshot; log parameters, metrics and the data snapshot ID to the tracking server.",
         "Register candidates in the model registry; never promote through the UI.",
         "Promotion to Production requires a completed model card and Tech Lead approval (POL-ML-04).",
         "Champion/challenger: a challenger must beat the champion on AUC and calibration on the holdout month.",
         "Keep the previous champion registered for rollback for at least two release cycles."],
        "Models are trained from tagged feature snapshots and tracked; promotion goes through a pipeline with a model card and Tech Lead approval, using champion/challenger comparison.",
        owner=R, owner_role="ROLE-DS", related=("POL-ML-04", "WIKI-PHX-07", "ADR-PHX-003"), version="1.2")
    sop("SOP-ML-02", "Model Monitoring and Retraining Triggers", "ml_lifecycle", "sop.engineering",
        "Detect drift and decide when to retrain.",
        "Production churn model and its top features.",
        ["Weekly PSI is computed for the top 10 features against the training baseline.",
         "PSI above 0.2 raises a WARN; above 0.3 on any top-5 feature triggers a retraining ticket.",
         "Before acting on drift, check data freshness: late upstream data commonly causes false drift.",
         "Monthly calibration review compares predicted vs observed churn by decile."],
        "Weekly PSI drift checks warn at 0.2 and trigger retraining at 0.3; data freshness must be checked first, and calibration is reviewed monthly.",
        owner=FA, owner_role="ROLE-DS", related=("WIKI-PHX-09", "ADR-PHX-006", "INC-PHX-2026-003"), version="1.1")
    sop("SOP-PII-01", "PII Handling and Tokenisation Operations", "data_handling", "sop.data_handling",
        "Operate the EU tokenisation step safely.",
        "EU-origin Restricted-PII (T3) in the Phoenix lakehouse.",
        ["Raw PII exists only in the EU bronze and silver zones; never copy it to sandboxes or the IN workspace.",
         "The tokenisation job applies a keyed HMAC-SHA256 and reads its salt from the EU-region managed key vault at run time; never export, copy or log the salt.",
         "Re-identification uses the EU-only token mapping table, which never leaves the EU and is readable only by the PII-cleared group.",
         "Every transfer batch is logged against an approved POL-EXP-09 reference.",
         "Report any suspected untokenised data outside the EU immediately as an incident (SOP-INC-01)."],
        "Raw PII stays in the EU; tokenisation runs in the EU with protected key material, re-identification never leaves the EU, transfers are logged against an approval, and suspected leaks are raised as incidents.",
        owner=P, owner_role="ROLE-DE", classification="RESTRICTED", sensitivity="PII_RELATED",
        restricted=TOKEN_RESTRICTED, related=("POL-EXP-09", "WIKI-PHX-05", "INC-PHX-2026-005"), version="1.4", updated="2026-12-05")
    sop("SOP-EXP-01", "Requesting a Cross-Border Data Exchange Approval", "export", "export.policy",
        "Explain how to request approval for a cross-border transfer.",
        "Any transfer whose export rule returns APPROVAL_REQUIRED.",
        ["Run the export check for the data tier, source region and target region.",
         "If the result is APPROVAL_REQUIRED, raise a request with the purpose, fields, volume and controls (e.g. tokenisation).",
         "Attach the data contract that lists the PII fields.",
         "The named approver decides within the SLA (EU PII: Ananya Rao, 48 hours).",
         "Do not transfer anything until the approval reference is issued; a check result is not an approval."],
        "Run the export check; if approval is required, submit the purpose, fields and controls with the data contract, and wait for the named approver's reference before any transfer.",
        owner=AN, owner_role="ROLE-CO", approver=AN, sla=48, sensitivity="EXPORT_CONTROLLED",
        related=("POL-EXP-09", "DC-PHX-04"), version="1.0", created="2026-06-08")
    sop("SOP-ONB-01", "New Joiner Onboarding", "onboarding", "sop.general",
        "Get new team members productive and safe in their first two weeks.",
        "All new Phoenix team members.",
        ["Day 1: complete the role checklist, read SOP-GEN-01 and request dev access (SOP-ENV-01).",
         "Days 2-5: attend the KT sessions listed in your checklist and review the architecture wiki.",
         "Week 2: pick up a starter work item with a buddy and complete the readiness quiz.",
         "Raise questions the KB cannot answer as knowledge-gap pings to the Tech Lead.",
         "Your People Manager reviews onboarding progress at the end of week 2."],
        "Two-week onboarding: role checklist and access on day 1, KT sessions and wiki in week 1, then a starter work item, readiness quiz and knowledge-gap pings, with a People Manager review.",
        owner=DA, owner_role="ROLE-PM", related=("SOP-GEN-01", "SOP-ENV-01"), version="1.2")
    sop("SOP-INC-01", "Incident Management and Post-Incident Review", "operations", "sop.engineering",
        "Restore service quickly and learn from incidents.",
        "Production incidents across Phoenix components.",
        ["The on-call engineer declares severity (SEV1-SEV3) and opens an incident record.",
         "SEV1/SEV2: notify the Tech Lead and Delivery Lead within 15 minutes.",
         "Compliance-relevant incidents (possible PII exposure) must also notify the Compliance Officer immediately.",
         "Hold a blameless post-incident review within 5 working days; lessons become KB entries."],
        "On-call declares severity and opens an incident; leads are notified quickly for SEV1/2, compliance is notified for possible PII exposure, and a blameless review captures lessons as KB entries.",
        related=("SOP-REL-04",), version="1.6")


# --------------------------------------------------------------------------- #
def _policies(b: ProjectBuilder) -> None:
    def pol(rid, title, resource, statement, reqs, summary, tiers, *, authority=None, approver=None, sla=None,
            owner=AN, owner_role="ROLE-CO", sensitivity="EXPORT_CONTROLLED", related=(), version="1.0",
            created="2026-05-11", updated=None):
        b.add("policies", rid, title=title, system=SHAREPOINT, resource=resource, owner_role=owner_role, owner=owner,
              sensitivity=sensitivity, version=version, created=created, updated=updated, related=related,
              sanitised=summary, statement=statement, requirements=reqs, applies_to_tiers=list(tiers),
              approval_authority_id=authority, approver_id=approver, sla_hours=sla, disclaimer=DOC_DISCLAIMER)

    pol("POL-EXP-03", "Data Classification and General Exchange", "export.policy",
        "Phoenix data is classified T0-T3. Public and internal data may move between supported regions; confidential data moving to or from IN or US needs approval.",
        ["Every dataset must carry a data tier in its data contract.",
         "T0/T1 transfers between supported regions are allowed without approval.",
         "T2 transfers between EU and UK are pre-authorised; T2 transfers involving IN or US need Compliance approval (24-hour SLA).",
         "IN-origin T3 data leaving IN needs Compliance approval with pseudonymisation."],
        "Defines tiers T0-T3: public and internal data move freely, EU-UK confidential exchange is pre-authorised, and other confidential or IN-origin personal-data transfers need Compliance approval.",
        ("T0", "T1", "T2", "T3"), authority="AUTH-PHX-CONF", approver=AN, sla=24, version="2.0")
    pol("POL-EXP-05", "UK Personal Data Transfers", "export.policy",
        "UK-origin Restricted-PII may leave the UK only with Compliance approval and pseudonymisation.",
        ["Direct identifiers are pseudonymised before transfer.",
         "Approval by the Compliance Officer within 48 hours.",
         "Transfers to the US region are not permitted (see POL-EXP-11)."],
        "UK-origin personal data needs Compliance approval and pseudonymisation to leave the UK; US transfers are not permitted.",
        ("T3",), authority="AUTH-PHX-UK-PII", approver=AN, sla=48, related=("POL-EXP-11",))
    pol("POL-EXP-09", "Cross-Border Transfer of EU Personal Data", "export.policy",
        "EU-origin Restricted-PII (T3) may leave the EU only after approval by the Compliance Officer, and only in tokenised form.",
        ["Direct identifiers (name, email, phone, postcode) are tokenised in the EU before transfer, using deterministic keyed tokenisation.",
         "Re-identification capability remains in the EU.",
         "Each transfer is logged against the approval reference.",
         "The Compliance Officer (Ananya Rao) decides within 48 hours.",
         "Transfers to the US region are blocked (POL-EXP-11)."],
        "EU personal data may leave the EU only in tokenised form, after Compliance Officer approval within 48 hours; re-identification stays in the EU and US transfers are blocked.",
        ("T3",), authority="AUTH-PHX-EU-PII", approver=AN, sla=48, related=("POL-EXP-11", "SOP-EXP-01", "SOP-PII-01"),
        version="3.0", updated="2026-09-14")
    pol("POL-EXP-11", "Restricted-PII and the US Region", "export.policy",
        "Phoenix is not authorised to process US-origin Restricted-PII or to transfer any Restricted-PII to the US region.",
        ["Any T3 transfer with US as source or target is BLOCKED.",
         "No approval route exists; changes require a policy revision."],
        "Restricted personal data may not be sent to the US region, and US-origin personal data may not be processed; there is no approval route.",
        ("T3",))
    pol("POL-SEC-01", "Secrets and Access Management", "policy.general",
        "Secrets are stored only in the managed key vault and never in code, notebooks, tickets or chat.",
        ["Use managed identities for service-to-service access.",
         "Rotate secrets at least quarterly.",
         "Access is granted to groups following least privilege."],
        "Secrets live only in the key vault, are rotated quarterly, and access is group-based least privilege.",
        ("T0", "T1", "T2", "T3"), owner=V, owner_role="ROLE-TL", sensitivity="STANDARD")
    pol("POL-ML-04", "Model Governance", "policy.general",
        "Production churn models must be explainable, documented and approved before promotion.",
        ["A model card documents purpose, training data, metrics, fairness checks and limitations.",
         "Tech Lead approves promotion to Production within 24 hours of request.",
         "Models must not use protected characteristics as features."],
        "Production models need a model card, fairness checks and Tech Lead approval, and must not use protected characteristics.",
        (), authority="AUTH-PHX-MODEL", approver=V, sla=24, owner=V, owner_role="ROLE-TL", sensitivity="STANDARD",
        related=("SOP-ML-01",))
    pol("POL-RET-02", "Data Retention", "policy.general",
        "Raw personal data in bronze is retained for at most 13 months; tokenised features for at most 25 months.",
        ["A scheduled purge job removes expired bronze PII partitions monthly.",
         "Purge runs are logged and reviewed by the Compliance Officer quarterly."],
        "Raw personal data is kept for at most 13 months and tokenised features for 25 months, enforced by a logged monthly purge.",
        ("T2", "T3"), sensitivity="PII_RELATED")


# --------------------------------------------------------------------------- #
def _export_rules(b: ProjectBuilder) -> None:
    regions = ["EU", "UK", "IN", "US"]
    for tier in ("T0", "T1", "T2", "T3"):
        for src in regions:
            for dst in regions:
                decision, policy, controls, auth, approver, sla, why = _phx_rule(tier, src, dst)
                b.add("export_rules", f"EXR-PHX-{tier}-{src}-{dst}",
                      title=f"Export rule {tier} {src} to {dst}", system=MANIFEST, resource="export.rules",
                      owner_role="ROLE-CO", owner=AN, sensitivity="EXPORT_CONTROLLED", created="2026-06-08",
                      updated="2026-09-14", version="3.0",
                      data_tier=tier, source_region=src, target_region=dst, decision=decision, policy_id=policy,
                      required_controls=controls, approval_authority_id=auth, approver_id=approver,
                      sla_hours=sla, rationale=why)


def _phx_rule(tier, src, dst):
    none = (None, None, None)
    if tier == "T0":
        return ("ALLOWED", "POL-EXP-03", [], *none, "Public data may move between any supported region.")
    if tier == "T1":
        return ("ALLOWED", "POL-EXP-03", ["Store only in Phoenix project workspaces"], *none,
                "Internal operational data may move between supported regions within project workspaces.")
    if tier == "T2":
        if src == dst:
            return ("ALLOWED", "POL-EXP-03", ["Encrypt at rest"], *none,
                    "Confidential data staying within its region needs no approval.")
        if {src, dst} <= {"EU", "UK"}:
            return ("ALLOWED", "POL-EXP-03", ["Encrypt in transit and at rest"], *none,
                    "EU-UK confidential exchange is pre-authorised under POL-EXP-03.")
        return ("APPROVAL_REQUIRED", "POL-EXP-03",
                ["Remove commercial identifiers not needed for the purpose", "Encrypt in transit and at rest"],
                "AUTH-PHX-CONF", AN, 24,
                f"Confidential data moving between {src} and {dst} needs Compliance approval under POL-EXP-03.")
    # T3 Restricted-PII
    if src == "US":
        return ("BLOCKED", "POL-EXP-11", [], *none,
                "Phoenix is not authorised to process US-origin Restricted-PII.")
    if dst == "US":
        return ("BLOCKED", "POL-EXP-11", [], *none,
                "Restricted-PII may not be transferred to the US region.")
    if src == dst:
        return ("ALLOWED", "POL-EXP-03", ["Access limited to PII-cleared engineers", "No copies to sandbox environments"],
                *none, "Restricted-PII processed within its origin region needs no transfer approval.")
    if src == "EU":
        return ("APPROVAL_REQUIRED", "POL-EXP-09",
                ["Deterministic keyed tokenisation of direct identifiers in the EU before transfer",
                 "Re-identification capability stays in the EU",
                 "Log the transfer against the approval reference"],
                "AUTH-PHX-EU-PII", AN, 48,
                f"EU-origin personal data leaving the EU for {dst} needs Compliance Officer approval and tokenisation (POL-EXP-09).")
    if src == "UK":
        return ("APPROVAL_REQUIRED", "POL-EXP-05",
                ["Pseudonymise direct identifiers before transfer", "Log the transfer against the approval reference"],
                "AUTH-PHX-UK-PII", AN, 48,
                f"UK-origin personal data leaving the UK for {dst} needs Compliance Officer approval (POL-EXP-05).")
    return ("APPROVAL_REQUIRED", "POL-EXP-03",
            ["Pseudonymise direct identifiers before transfer"],
            "AUTH-PHX-CONF", AN, 24,
            f"IN-origin personal data leaving IN for {dst} needs Compliance approval under POL-EXP-03.")


# --------------------------------------------------------------------------- #
def _raci(b: ProjectBuilder) -> None:
    rows = [
        ("Sprint planning and goal setting", "Plan", AR, [AR, SO], [V, ME], [HE]),
        ("Backlog prioritisation", "Plan", SO, [SO], [AR, V], [ME]),
        ("Solution architecture design", "Design", ME, [ME], [V, P, R], [AR]),
        ("Architecture decision records", "Design", ME, [ME, V], [P, R], [AR, SO]),
        ("Data contract definition", "Design", V, [P], [AN, R], [SO]),
        ("Ingestion pipeline build and operation", "Build", V, [P, NI], [ME, RA], [AR]),
        ("Data quality rule changes", "Build", V, [RA], [P], [SO]),
        ("PII tokenisation implementation", "Build", V, [P], [AN, ME], [AR]),
        ("Cross-border data transfer approval", "Govern", AN, [AN], [V, P], [AR, SO]),
        ("Feature engineering", "Build", V, [CH], [R, P], [ME]),
        ("Model training and evaluation", "Build", R, [R, CH], [FA, V], [SO]),
        ("Model promotion to production", "Release", V, [FA], [R], [AR, SO]),
        ("Code review and merge", "Build", V, [TO, P], [ME], [AR]),
        ("Dashboard UX design", "Design", SO, [LE], [GR], [AR]),
        ("Churn API and dashboard development", "Build", V, [TO, GR], [LE, ME], [SO]),
        ("Production deployment approval", "Release", V, [V], [AR], [SO, AN]),
        ("Release communication", "Release", AR, [SO], [V], [HE]),
        ("Incident response", "Operate", V, [RA], [FA, P], [AR, HE]),
        ("Model monitoring and drift response", "Operate", V, [FA], [R], [SO]),
        ("Environment access provisioning", "Operate", V, [RA], [AN], [DA]),
        ("New joiner onboarding", "People", DA, [V, P], [AR], [HE]),
        ("Knowledge-base approval", "Knowledge", V, [V], [ME], [AR]),
        ("Risk and issue management", "Govern", AR, [AR], [V, AN], [HE, SO]),
        ("Portfolio status reporting", "Govern", AR, [AR], [SO], [HE]),
    ]
    related = {
        "Production deployment approval": ("SOP-REL-04",),
        "Cross-border data transfer approval": ("POL-EXP-09", "SOP-EXP-01"),
        "PII tokenisation implementation": ("SOP-PII-01", "ADR-PHX-004"),
        "Data quality rule changes": ("SOP-DQ-01",),
        "Model promotion to production": ("SOP-ML-01", "POL-ML-04"),
        "New joiner onboarding": ("SOP-ONB-01",),
        "Incident response": ("SOP-INC-01",),
        "Environment access provisioning": ("SOP-ENV-01", "SOP-ENV-02"),
    }
    for i, (activity, phase, a, rs, cs, is_) in enumerate(rows, start=1):
        assignments = [{"letter": "A", "role_id": f"ROLE-{ROLE_OF[a]}", "employee_id": a}]
        for letter, people in (("R", rs), ("C", cs), ("I", is_)):
            assignments += [{"letter": letter, "role_id": f"ROLE-{ROLE_OF[e]}", "employee_id": e} for e in people]
        b.add("raci", f"RACI-PHX-{i:02d}", title=activity, system=MANIFEST, resource="raci",
              owner_role="ROLE-DL", owner=AR, created="2026-05-11", updated="2026-11-02", version="2.0",
              related=related.get(activity, ()), activity=activity, phase=phase, assignments=assignments)


# --------------------------------------------------------------------------- #
def _sprints_and_work_items(b: ProjectBuilder) -> None:
    sprints = [
        (12, "2026-11-02", "2026-11-13", "PAST", "Stabilise ingestion and deliver the baseline churn model."),
        (13, "2026-11-16", "2026-11-27", "PAST", "Customer 360 gold layer, feature store v1 and churn API skeleton."),
        (14, "2026-11-30", "2026-12-11", "CURRENT",
         "Tokenised EU behavioural features available in the IN workspace; churn model v2 retrained; API v1.2 to production."),
    ]
    for n, start, end, state, goal in sprints:
        b.add("sprints", f"SPR-PHX-{n}", title=f"Phoenix Sprint {n}", system=ADO, resource="sprint.calendar",
              owner_role="ROLE-DL", owner=AR, created=start, updated=end if state == "PAST" else start,
              name=f"Sprint {n}", number=n, iteration_path=f"Phoenix\\Sprint {n}", start_date=start,
              end_date=end, state=state, goal=goal)

    def wi(ado, typ, title, state, who, sprint, pts, desc, *, prio=2, area="Phoenix\\Data Platform", tags=(),
           parent=None, blocked_by=(), reason=None, ac=(), related=(), sensitivity="STANDARD", created=None, updated=None):
        sprint_start = {12: "2026-11-02", 13: "2026-11-16", 14: "2026-11-30"}[sprint]
        b.add("work_items", f"WI-{ado}", title=title, system=ADO, resource="sprint.items",
              owner_role=f"ROLE-{ROLE_OF[who]}", owner=who, sensitivity=sensitivity,
              created=created or sprint_start, updated=updated or ("2026-12-04" if sprint == 14 else sprint_start),
              related=related, ado_id=ado, type=typ, description=desc, state=state, assignee_id=who,
              sprint_id=f"SPR-PHX-{sprint}", story_points=pts, priority=prio, area_path=area, tags=list(tags),
              parent_id=f"WI-{parent}" if parent else None, blocked_by=[f"WI-{x}" for x in blocked_by],
              blocked_reason=reason, acceptance_criteria=list(ac))

    US, T, BUG = "User Story", "Task", "Bug"
    # Sprint 12
    wi(4001, US, "Ingest CRM customer events from EU event stream into bronze", "Done", P, 12, 5,
       "Stream CRM customer lifecycle events into the EU bronze zone with checkpointing.",
       tags=("ingestion", "crm"), related=("DC-PHX-01", "WIKI-PHX-02"),
       ac=("Events land in bronze within 15 minutes", "Checkpointing survives restarts"))
    wi(4002, T, "Configure nightly billing extract pipeline", "Done", NI, 12, 3,
       "Orchestrate the nightly billing SFTP drop into bronze with a watermark parameter.",
       tags=("ingestion", "billing"), related=("DC-PHX-02",))
    wi(4003, US, "Data-quality rules for customer master", "Done", RA, 12, 5,
       "Completeness, uniqueness and freshness rules for the silver customer table.",
       tags=("dq",), related=("SOP-DQ-01",))
    wi(4004, BUG, "Duplicate customer IDs after silver merge", "Done", NI, 12, 2,
       "Merge keyed on customer_id only; events with same ID and timestamp duplicated.", prio=1, tags=("silver",))
    wi(4005, US, "Baseline churn model v1", "Done", R, 12, 8,
       "Gradient-boosted baseline on tenure, ARPU and usage features.", area="Phoenix\\Data Science",
       tags=("model",), related=("WIKI-PHX-07",))
    wi(4006, T, "Feature definitions for tenure and usage decline", "Done", CH, 12, 3,
       "Define tenure_months and usage_decline_30d with point-in-time semantics.", area="Phoenix\\Data Science",
       tags=("features",))
    wi(4007, US, "Retention dashboard wireframes", "Done", LE, 12, 3,
       "Wireframes for the retention team's churn-risk dashboard.", area="Phoenix\\Experience", tags=("ux",))
    wi(4008, T, "Set up experiment tracking server", "Done", FA, 12, 2,
       "Experiment tracking and model registry for the churn project.", area="Phoenix\\Data Science", tags=("mlops",))
    wi(4009, BUG, "Late-arriving billing records dropped", "Done", RA, 12, 3,
       "Files arriving after the nightly run were skipped until the next day.", prio=1, tags=("billing",),
       related=("INC-PHX-2026-006",))
    wi(4010, T, "Publish data contract for CRM events", "Done", P, 12, 2,
       "Publish DC-PHX-01 with PII field inventory and freshness SLA.", tags=("contract",), related=("DC-PHX-01",))
    # Sprint 13
    wi(4011, US, "Customer 360 gold model", "Done", P, 13, 5,
       "Build the gold customer360 table joining CRM, billing and usage.", tags=("gold",), related=("WIKI-PHX-03",))
    wi(4013, T, "Data-quality checks on gold tables", "Done", RA, 13, 3,
       "BLOCK rules on gold row counts and key uniqueness.", tags=("dq",), related=("SOP-DQ-01",))
    wi(4014, US, "Feature store v1 for churn features", "Done", CH, 13, 5,
       "Register churn features in the IN feature workspace using synthetic tokens for development.",
       area="Phoenix\\Data Science", tags=("features",), related=("WIKI-PHX-06", "ADR-PHX-002"))
    wi(4016, BUG, "Timezone skew in daily usage aggregation", "Done", NI, 13, 2,
       "Usage aggregated on IST day boundary while freshness checks use UTC.", tags=("usage",), related=("KB-PHX-012",))
    wi(4017, US, "Churn API skeleton", "Done", TO, 13, 5,
       "Read-only API returning the latest churn score per tokenised customer key.", area="Phoenix\\Experience",
       tags=("api",), related=("WIKI-PHX-08",))
    wi(4019, T, "Model card for churn model v1", "Done", FA, 13, 2,
       "Document purpose, metrics, fairness checks and limitations.", area="Phoenix\\Data Science",
       tags=("governance",), related=("POL-ML-04",))
    wi(4020, US, "Retention dashboard v1", "Done", GR, 13, 5,
       "Dashboard with churn-risk deciles and retention KPIs.", area="Phoenix\\Experience", tags=("dashboard",))
    wi(4022, BUG, "Feature drift alert misfiring", "Done", FA, 13, 2,
       "PSI alerts fired on late data rather than real drift.", area="Phoenix\\Data Science", tags=("monitoring",),
       related=("INC-PHX-2026-003",))
    # Sprint 14 (current)
    wi(4012, US, "Incremental load for billing gold tables", "In Progress", P, 14, 5,
       "Replace the full nightly rebuild of billing_monthly with an incremental merge.",
       tags=("gold", "billing"), related=("SOP-ING-01", "ISS-PHX-01"),
       ac=("Nightly runtime under 20 minutes", "Row counts reconcile with source"))
    wi(4015, US, "Tokenise EU PII before transfer to IN feature workspace", "Blocked", P, 14, 8,
       "Apply EU-side deterministic tokenisation to CRM direct identifiers so EU behavioural features can be transferred to the IN feature workspace.",
       prio=1, tags=("pii", "tokenisation", "export"),
       reason="Awaiting compliance sign-off for EU PII tokenisation under POL-EXP-09 (approver: Ananya Rao, 48-hour SLA).",
       related=("POL-EXP-09", "EXR-PHX-T3-EU-IN", "DC-PHX-04", "WIKI-PHX-05", "TR-PHX-KT-03", "ADR-PHX-004"),
       sensitivity="PII_RELATED", ac=("No raw direct identifiers leave the EU", "Transfer logged against approval reference"))
    wi(4018, US, "Retrain churn model v2 with EU behavioural features", "Blocked", R, 14, 8,
       "Retrain using the new EU behavioural features once tokenised data is available in the IN workspace.",
       area="Phoenix\\Data Science", prio=1, tags=("model",), blocked_by=(4015,),
       reason="Blocked by #4015: tokenised EU features not yet available.", related=("SOP-ML-01", "RSK-PHX-01"))
    wi(4021, US, "Evaluate churn model v1 calibration", "Done", R, 14, 3,
       "Compare predicted vs observed churn by decile on the October holdout.", area="Phoenix\\Data Science",
       tags=("model",), related=("SOP-ML-02",))
    wi(4023, T, "Configure tokenisation job for CRM identifiers", "New", P, 14, 3,
       "Configure the EU tokenisation job for name, email, phone and postcode fields.", parent=4015,
       tags=("tokenisation",), related=("SOP-PII-01",), sensitivity="PII_RELATED")
    wi(4024, T, "Submit POL-EXP-09 approval request", "Done", P, 14, 1,
       "Approval request submitted to the Compliance Officer with DC-PHX-04 attached.", parent=4015,
       tags=("export",), related=("SOP-EXP-01", "POL-EXP-09"))
    wi(4025, US, "Onboarding: KT sessions and sandbox access for Karthik", "In Progress", K, 14, 3,
       "Complete Data Engineer onboarding checklist and KT sessions.", tags=("onboarding",),
       related=("CHK-PHX-DE", "SOP-ONB-01"))
    wi(4026, T, "Fix WARN-level DQ threshold noise on usage_daily", "In Progress", K, 14, 2,
       "Starter task: tune the WARN threshold that fires on weekend volumes.", tags=("dq", "starter"),
       related=("SOP-DQ-01",))
    wi(4027, US, "Deploy churn API v1.2 to production", "In Progress", TO, 14, 5,
       "Release v1.2 with batch lookup endpoint; requires SOP-REL-04 approval.", area="Phoenix\\Experience",
       tags=("release", "api"), related=("SOP-REL-04", "REL-PHX-2026.12.1"))
    wi(4028, BUG, "Dashboard filters reset on refresh", "In Progress", GR, 14, 2,
       "Selected region and decile filters are lost on page refresh.", area="Phoenix\\Experience", tags=("dashboard",))
    wi(4029, US, "Accessibility review of retention dashboard", "New", LE, 14, 3,
       "Keyboard navigation, contrast and screen-reader labels.", area="Phoenix\\Experience", tags=("ux", "a11y"))
    wi(4030, T, "PSI drift monitoring dashboard", "In Progress", FA, 14, 3,
       "Expose weekly PSI per top feature with freshness context.", area="Phoenix\\Data Science",
       tags=("monitoring",), related=("SOP-ML-02",))
    wi(4031, BUG, "Billing gold row count mismatch", "In Progress", RA, 14, 2,
       "billing_monthly is 0.4% short of source after the incremental prototype run.", prio=1,
       tags=("billing", "dq"), related=("ISS-PHX-01",))
    wi(4032, US, "Retention offer scoring feed to CRM", "New", TO, 14, 5,
       "Daily feed of top-risk tokenised keys and recommended offers back to CRM.", area="Phoenix\\Experience",
       tags=("integration",), related=("DC-PHX-05", "WI-4018"))
    wi(4033, T, "Update ingestion restart runbook", "Done", NI, 14, 1,
       "Document checkpoint replay behaviour in the ingestion runbook.", tags=("runbook",), related=("SOP-ING-01",))
    wi(4034, US, "Retention purge job for bronze PII partitions", "In Progress", OL, 14, 5,
       "Schedule monthly purge of bronze PII partitions older than 13 months.", tags=("retention", "pii"),
       related=("POL-RET-02", "ISS-PHX-04"), sensitivity="PII_RELATED")
    wi(4035, T, "Architecture review: tokenisation placement", "Done", ME, 14, 2,
       "Confirm tokenisation stays EU-side before the cross-border hop.", area="Phoenix\\Architecture",
       tags=("architecture",), related=("ADR-PHX-004",))


# --------------------------------------------------------------------------- #
def _seg(seq, ts, who, kind, text, refs=()):
    return {"seq": seq, "timestamp": ts, "speaker_id": who, "kind": kind, "text": text, "refs": list(refs)}


def _transcripts(b: ProjectBuilder) -> None:
    def tr(rid, title, date, mins, people, topic, segs, summary, *, classification="CONFIDENTIAL",
           sensitivity="STANDARD", restricted=(), related=(), owner=P, resource="handover.transcripts"):
        b.add("transcripts", rid, title=title, system=TEAMS, resource=resource,
              owner_role=f"ROLE-{ROLE_OF[owner]}", owner=owner, classification=classification,
              sensitivity=sensitivity, restricted=restricted, created=date, related=related, sanitised=summary,
              meeting_date=date, duration_minutes=mins, participant_ids=list(people), topic=topic,
              segments=[_seg(*s) for s in segs])

    E, Q, A, G, ACT = "EXPLANATION", "QUESTION", "ANSWER", "GOTCHA", "ACTION"

    tr("TR-PHX-KT-01", "KT 1: Phoenix platform architecture overview", "2026-11-30", 55, [V, ME, P, K],
       "End-to-end architecture walkthrough",
       [(1, "00:00:40", V, E, "Welcome, Karthik. This is the big-picture session. Phoenix predicts 90-day churn for subscription customers, and the retention team acts on the scores."),
        (2, "00:03:10", ME, E, "Data lands in the EU lakehouse: CRM events stream in, billing arrives nightly, and usage telemetry hourly. We follow bronze, silver and gold layers.", ["WIKI-PHX-01", "ADR-PHX-001"]),
        (3, "00:09:25", ME, E, "The key boundary is regional. Raw personal data never leaves the EU. Features for modelling are built in the IN workspace, so anything crossing over must be tokenised first.", ["ADR-PHX-004", "POL-EXP-09"]),
        (4, "00:14:02", K, Q, "So the data scientists never see real customer emails?"),
        (5, "00:14:20", P, A, "Correct. They see stable tokens. The same customer always gets the same token, so joins still work, but they can't reverse it."),
        (6, "00:21:45", V, E, "On the serving side we do daily batch scoring into gold, a read-only churn API for CRM, and the retention dashboard.", ["WIKI-PHX-08", "ADR-PHX-005"]),
        (7, "00:30:10", V, G, "Production deployments always go through SOP-REL-04 and need my approval. The SLA is 24 hours, so don't leave it until Thursday afternoon.", ["SOP-REL-04"]),
        (8, "00:41:30", ME, E, "Monitoring covers freshness, DQ and PSI drift on the top features.", ["WIKI-PHX-09"]),
        (9, "00:52:00", V, ACT, "Karthik, read the architecture wiki this week and join KT 2 and 3 with Priya.", ["CHK-PHX-DE"])],
       "Big-picture tour: EU lakehouse with medallion layers, a regional boundary enforced by tokenisation before data moves to the IN feature workspace, batch scoring plus API and dashboard serving, monitoring, and Tech Lead-approved releases.",
       related=("WIKI-PHX-01",), owner=V)

    tr("TR-PHX-KT-02", "KT 2: Ingestion pipelines and their gotchas", "2026-12-01", 48, [P, NI, K],
       "Bronze ingestion operations",
       [(1, "00:01:05", P, E, "Three feeds: CRM events stream, the nightly billing extract, and hourly usage telemetry. The orchestrator runs billing at 01:30 IST.", ["WIKI-PHX-02"]),
        (2, "00:06:40", P, G, "Biggest gotcha: if you re-run the billing pipeline without the reprocess_from parameter, it ignores the watermark and you get duplicate rows in bronze.", ["SOP-ING-01", "KB-PHX-002"]),
        (3, "00:11:15", NI, G, "Second one: if the event-stream checkpoint resets, it replays up to seven days. Silver dedups on customer_id plus event timestamp, but bronze storage jumps.", ["INC-PHX-2026-001", "KB-PHX-006"]),
        (4, "00:17:30", K, Q, "What happens if billing files arrive late?"),
        (5, "00:17:52", NI, A, "There's a 06:00 catch-up run. Before bug 4009 we were dropping them; now they get picked up. Don't trigger manual loads.", ["WI-4009", "KB-PHX-013"]),
        (6, "00:25:00", P, G, "Usage is aggregated per IST day, but DQ freshness checks run in UTC. That mismatch caused bug 4016, so always convert before setting thresholds.", ["WI-4016", "SOP-DQ-01"]),
        (7, "00:38:20", P, E, "Every manual intervention goes into the ingestion run log; the on-call engineer reviews it in the morning.", ["SOP-ING-01"]),
        (8, "00:45:10", P, ACT, "Karthik, shadow Nikhil on the morning run-history check for the rest of the week.")],
       "Covers the three ingestion feeds and their operating gotchas: re-running billing safely, event-stream replays, late files picked up by the catch-up run, and IST/UTC timezone alignment for data-quality checks.",
       related=("SOP-ING-01",))

    tr("TR-PHX-KT-03", "KT 3: EU PII tokenisation pipeline", "2026-12-02", 62, [P, AN, V, K],
       "Tokenisation before cross-border transfer",
       [(1, "00:00:50", P, E, "This is the sensitive one. Before EU behavioural data can be used in the IN feature workspace, direct identifiers are tokenised in the EU.", ["WIKI-PHX-05", "ADR-PHX-004"]),
        (2, "00:05:30", P, E, "The tokenisation job applies a keyed HMAC-SHA256 over name, email, phone and postcode. The key material is a salt held in the EU-region managed key vault; it is never exported, copied or logged.", ["SOP-PII-01"]),
        (3, "00:12:10", AN, E, "From a compliance view, this is POL-EXP-09. Any EU personal data going to IN needs my approval first, and the SLA is 48 hours. A green check is not an approval.", ["POL-EXP-09", "SOP-EXP-01", "EXR-PHX-T3-EU-IN"]),
        (4, "00:18:45", K, Q, "Where does re-identification happen if the retention team needs the real customer?"),
        (5, "00:19:05", P, A, "Only in the EU, through the EU-only token mapping table. It's readable by the PII-cleared group only, and it never leaves the EU.", ["SOP-PII-01"]),
        (6, "00:26:30", P, G, "Gotcha: never copy bronze files to the IN sandbox to 'test quickly'. We had a near-miss in October. Use the synthetic sample set.", ["INC-PHX-2026-005"]),
        (7, "00:33:00", V, G, "Tokens are deterministic per salt version, so joins work across days. Changing the salt changes every token.", ["ADR-PHX-004"]),
        (8, "00:39:15", K, Q, "How often is the salt rotated, and what happens to historical tokens in the feature store when it is?"),
        (9, "00:39:40", P, A, "Rotation is quarterly under POL-SEC-01. The historical side I've honestly never done; Vikram ran the last one. Let's take that offline.", ["POL-SEC-01", "RSK-PHX-03"]),
        (10, "00:48:20", P, E, "Story 4015 is blocked right now because we're waiting for Ananya's sign-off on the request we submitted in task 4024.", ["WI-4015", "WI-4024"]),
        (11, "00:58:00", V, ACT, "Karthik, raise the rotation question as a knowledge-gap ping so the answer gets into the KB.")],
       "Explains why EU direct identifiers are tokenised in the EU before transfer to the IN workspace, the compliance approval needed under POL-EXP-09 (48-hour SLA), where re-identification is allowed, a sandbox near-miss lesson, and an open question about salt rotation.",
       classification="RESTRICTED", sensitivity="PII_RELATED", restricted=TOKEN_RESTRICTED,
       related=("WIKI-PHX-05", "WI-4015", "POL-EXP-09"), resource="handover.transcripts.compliance")

    tr("TR-PHX-KT-04", "KT 4: Data-quality framework and thresholds", "2026-12-02", 40, [RA, K],
       "DQ rules, severities and triage",
       [(1, "00:00:30", RA, E, "Rules live as YAML in dq_rules, one file per table. BLOCK rules stop the gold refresh; WARN rules only alert.", ["SOP-DQ-01", "WIKI-PHX-04"]),
        (2, "00:07:15", RA, G, "Most noise comes from WARN thresholds on weekend volumes. That's your starter task, 4026.", ["WI-4026"]),
        (3, "00:12:40", K, Q, "Can I just relax a threshold that's firing?"),
        (4, "00:12:55", RA, A, "Log a bug with the rule ID first, then raise a PR that I review. Relaxing silently is how we got the September false-positive incident.", ["INC-PHX-2026-002"]),
        (5, "00:24:10", RA, E, "You can run the suite locally against the synthetic sample with the dq-run make target.", ["KB-PHX-011"]),
        (6, "00:35:00", RA, ACT, "Pair with me on 4026 tomorrow morning.")],
       "Data-quality rules are YAML with BLOCK/WARN severities; threshold changes need a logged bug and a reviewed PR; the suite can be run locally on synthetic samples.",
       related=("SOP-DQ-01",), owner=RA)

    tr("TR-PHX-KT-05", "KT 5: Feature engineering and the feature store", "2026-12-03", 45, [CH, R, K],
       "Churn features and point-in-time correctness",
       [(1, "00:01:00", CH, E, "Core features: tenure_months, arpu_3m, usage_decline_30d, support_tickets_90d, payment_failures_6m and plan_downgrade_flag.", ["WIKI-PHX-06"]),
        (2, "00:08:20", CH, G, "Always join on event time, not ingest time. Joining on ingest time leaks future information into training.", ["KB-PHX-007"]),
        (3, "00:15:05", R, E, "The feature store sits in the IN workspace by design, next to the data science compute.", ["ADR-PHX-002"]),
        (4, "00:22:30", K, Q, "Why are the new EU behavioural features not in the store yet?"),
        (5, "00:22:50", R, A, "Because story 4015 is blocked on compliance sign-off, my retraining story 4018 is blocked too.", ["WI-4015", "WI-4018"]),
        (6, "00:40:00", CH, ACT, "Read KB-PHX-007 before adding any feature.", ["KB-PHX-007"])],
       "Describes the core churn features, point-in-time joins on event time to avoid leakage, why the feature store lives in the IN workspace, and how the compliance blocker on 4015 cascades to model retraining 4018.",
       related=("WIKI-PHX-06",), owner=CH)

    tr("TR-PHX-KT-06", "KT 6: Model training, registry and governance", "2026-11-26", 50, [R, FA, V],
       "Training workflow and promotion",
       [(1, "00:00:45", R, E, "We train gradient-boosted trees from a tagged feature snapshot and log everything to the tracking server.", ["SOP-ML-01", "WIKI-PHX-07"]),
        (2, "00:09:30", FA, G, "Never promote a model from the registry UI. The promotion pipeline checks the model card and asks Vikram for approval.", ["POL-ML-04", "KB-PHX-008"]),
        (3, "00:18:00", V, E, "Champion/challenger: a challenger must beat the champion on AUC and calibration on the holdout month.", ["ADR-PHX-003"]),
        (4, "00:31:20", R, E, "Calibration for v1 was reviewed in story 4021; the top deciles were slightly over-confident.", ["WI-4021"]),
        (5, "00:45:00", FA, ACT, "Recording kept for Karthik's pre-KT pack.")],
       "Covers the training workflow from tagged snapshots, promotion only through the pipeline with a model card and Tech Lead approval, champion/challenger rules, and v1 calibration findings.",
       related=("SOP-ML-01",), owner=R)

    tr("TR-PHX-KT-07", "KT 7: Deployment and the release process", "2026-12-03", 35, [V, TO, K],
       "SOP-REL-04 in practice",
       [(1, "00:00:30", V, E, "Every production change follows SOP-REL-04: release record, green CI, my approval, release window, then post-deployment checks.", ["SOP-REL-04"]),
        (2, "00:06:10", TO, G, "Production API configuration lives in environment-specific app settings. INC-004 happened because a test value was promoted with the image.", ["INC-PHX-2026-004"]),
        (3, "00:12:45", K, Q, "What's the SLA if I need a deployment approved?"),
        (4, "00:12:58", V, A, "24 hours from the request. Tuesday and Thursday windows; exceptions only with my explicit OK.", ["SOP-REL-04", "KB-PHX-005"]),
        (5, "00:20:30", TO, E, "API v1.2 is waiting for approval now, as story 4027 and release REL-PHX-2026.12.1.", ["WI-4027", "REL-PHX-2026.12.1"]),
        (6, "00:31:00", V, ACT, "Karthik, read the last two release records to see what a good rollback plan looks like.")],
       "Walks through SOP-REL-04 (release record, green CI, Tech Lead approval within 24 hours, release windows, post-deploy checks), a configuration-drift lesson, and the pending API v1.2 release.",
       related=("SOP-REL-04",), owner=V)

    tr("TR-PHX-KT-08", "KT 8: Monitoring, drift and on-call", "2026-12-03", 38, [FA, RA, K],
       "Operating the model in production",
       [(1, "00:00:40", FA, E, "Weekly PSI on the top ten features; WARN at 0.2, retrain trigger at 0.3 on any top-five feature.", ["SOP-ML-02", "ADR-PHX-006"]),
        (2, "00:07:30", FA, G, "Late upstream data looks exactly like drift. Check freshness first; that was the alert storm in November.", ["INC-PHX-2026-003", "KB-PHX-009"]),
        (3, "00:15:00", RA, E, "On-call rotates weekly between platform data engineers; SEV1 and SEV2 notify Vikram and Arjun within 15 minutes.", ["SOP-INC-01"]),
        (4, "00:22:10", K, Q, "When do I join the on-call rota?"),
        (5, "00:22:25", RA, A, "After onboarding sign-off and two shadow weeks, usually month two."),
        (6, "00:34:00", FA, ACT, "Karthik, look at the PSI dashboard story 4030 when it lands.", ["WI-4030"])],
       "Explains PSI drift thresholds and the freshness-first triage habit, the on-call rota and notification rules, and when new joiners join on-call.",
       related=("SOP-ML-02",), owner=FA)

    tr("TR-PHX-KT-09", "KT 9: Export rules and compliance walkthrough", "2026-12-03", 30, [AN, AR, K],
       "How export decisions work",
       [(1, "00:00:30", AN, E, "Every transfer is evaluated on data tier, source region and target region against explicit rules. There are three outcomes: allowed, approval required, or blocked.", ["POL-EXP-03"]),
        (2, "00:05:20", AN, E, "EU personal data to IN is approval-required under POL-EXP-09. Anything personal going to the US is blocked under POL-EXP-11. There is no approval route for that.", ["POL-EXP-09", "POL-EXP-11", "EXR-PHX-T3-EU-US"]),
        (3, "00:11:40", K, Q, "If the check says approval required, can I start transferring while I wait?"),
        (4, "00:11:55", AN, A, "No. The check is not an approval. You wait for my approval reference, then log every transfer against it.", ["SOP-EXP-01"]),
        (5, "00:18:30", AR, E, "From a delivery view, a 48-hour SLA means compliance requests go in at the start of the sprint. That's why 4015 is on the risk register.", ["RSK-PHX-01", "WI-4015"]),
        (6, "00:27:00", AN, ACT, "Unknown combinations are treated as blocked. If you need something not covered, ask me before you design it.")],
       "Explains the three export outcomes based on tier and regions, why EU-to-IN personal data needs approval and US transfers are blocked, that a check is never an approval, and why compliance requests go in early in the sprint.",
       sensitivity="EXPORT_CONTROLLED", related=("POL-EXP-09",), owner=AN,
       resource="handover.transcripts.compliance")


# --------------------------------------------------------------------------- #
def _architecture(b: ProjectBuilder) -> None:
    def doc(rid, title, sections, summary, *, resource="architecture", owner=ME, classification="INTERNAL",
            sensitivity="STANDARD", restricted=(), related=(), version="1.0", created="2026-05-25", updated=None):
        b.add("architecture_docs", rid, title=title, system=ADO, resource=resource,
              owner_role=f"ROLE-{ROLE_OF[owner]}", owner=owner, classification=classification,
              sensitivity=sensitivity, restricted=restricted, related=related, version=version, created=created,
              updated=updated, sanitised=summary, doc_type="wiki",
              sections=[{"heading": h, "body": t} for h, t in sections])

    doc("WIKI-PHX-01", "Phoenix Solution Architecture Overview",
        [("Context", "Phoenix scores subscription customers for 90-day churn risk. Consumers are the retention team (dashboard), CRM (offer feed and API) and analysts."),
         ("Logical flow", "Sources -> EU bronze -> EU silver -> EU gold -> EU tokenisation -> IN feature workspace -> training and registry -> batch scoring -> gold churn_scores -> API, dashboard and CRM feed."),
         ("Regions", "EU hosts raw and personal data. IN hosts features, data science compute and the model registry. No personal data crosses the regional boundary untokenised."),
         ("Key decisions", "Medallion lakehouse (ADR-PHX-001), feature store in IN (ADR-PHX-002), tokenise before transfer (ADR-PHX-004), batch-first scoring (ADR-PHX-005).")],
        "End-to-end view: EU ingestion and medallion layers, tokenisation at the regional boundary, IN feature workspace and model registry, and serving via batch scores, API and dashboard.",
        related=("ADR-PHX-001", "ADR-PHX-002", "ADR-PHX-004", "ADR-PHX-005"), version="2.3", updated="2026-11-16")
    doc("WIKI-PHX-02", "Ingestion Layer (Bronze)",
        [("Feeds", "CRM lifecycle events (streaming, EU), billing extracts (nightly SFTP drop at 01:30 IST), product usage telemetry (hourly batches)."),
         ("Mechanics", "The orchestrator lands raw files and events into bronze Delta tables partitioned by ingest date. Billing uses a high-watermark; reprocessing uses reprocess_from."),
         ("Operational notes", "Checkpoint resets replay up to 7 days of events. A 06:00 catch-up run collects late billing files.")],
        "Describes the three ingestion feeds into bronze, the watermark-based billing load and the catch-up run for late files.",
        owner=P, related=("SOP-ING-01", "DC-PHX-01", "DC-PHX-02", "DC-PHX-03"))
    doc("WIKI-PHX-03", "Transformation and Medallion Model",
        [("Silver", "Cleansed, typed and deduplicated tables. Customer dimension is SCD2. Deduplication key: customer_id + event_ts."),
         ("Gold", "customer360, billing_monthly, usage_daily and churn_scores. Gold refresh is gated on BLOCK-level DQ rules."),
         ("Incremental loads", "billing_monthly is moving from full rebuild to incremental merge (story 4012).")],
        "Explains silver cleansing and deduplication, the gold tables gated by data-quality rules, and the move to incremental billing loads.",
        owner=P, related=("WI-4012", "WI-4011"))
    doc("WIKI-PHX-04", "Data Quality Framework",
        [("Rules", "YAML-defined rules per table: completeness, uniqueness, freshness, range and referential checks."),
         ("Severities", "BLOCK stops downstream refresh; WARN raises an alert to the team channel."),
         ("Time zones", "Freshness rules evaluate in UTC. Source schedules are in IST, so convert before setting thresholds.")],
        "Describes rule types, BLOCK vs WARN severities and the UTC convention for freshness rules.",
        owner=RA, related=("SOP-DQ-01",))
    doc("WIKI-PHX-05", "EU PII Tokenisation Pipeline",
        [("Purpose", "Allow EU behavioural features to be used in the IN workspace without moving direct identifiers out of the EU."),
         ("Mechanism", "A keyed HMAC-SHA256 is applied in the EU to customer name, email, phone and postcode. Key material: a versioned salt held in the EU-region managed key vault (location managed by the platform team, not documented here). The output token is deterministic for a given salt version."),
         ("Re-identification", "The token mapping table remains in the EU, readable only by the PII-cleared group."),
         ("Governance", "Every transfer requires POL-EXP-09 approval from the Compliance Officer and is logged against the approval reference."),
         ("Status", "Production enablement for EU behavioural features is tracked in story 4015 (blocked on compliance sign-off).")],
        "Explains how EU direct identifiers are converted to stable tokens inside the EU before features move to the IN workspace, that re-identification stays in the EU, and that each transfer needs POL-EXP-09 approval.",
        resource="architecture.restricted", owner=P, classification="RESTRICTED", sensitivity="PII_RELATED",
        restricted=TOKEN_RESTRICTED, related=("ADR-PHX-004", "POL-EXP-09", "SOP-PII-01", "WI-4015", "DC-PHX-04"),
        version="1.5", updated="2026-12-05")
    doc("WIKI-PHX-06", "Feature Store and Feature Engineering",
        [("Location", "IN analytics workspace, alongside data science compute (ADR-PHX-002)."),
         ("Features", "tenure_months, arpu_3m, usage_decline_30d, support_tickets_90d, payment_failures_6m, plan_downgrade_flag."),
         ("Correctness", "Point-in-time joins on event time; ingest time must never be used for training joins.")],
        "Lists the churn features in the IN feature store and the point-in-time join rule.",
        owner=CH, related=("ADR-PHX-002", "WI-4014", "KB-PHX-007"))
    doc("WIKI-PHX-07", "Model Training and Registry",
        [("Training", "Gradient-boosted trees trained on tagged feature snapshots; runs logged with parameters, metrics and snapshot ID."),
         ("Registry", "Stages: Candidate -> Staging -> Production. Promotion only via pipeline with model card and Tech Lead approval."),
         ("Evaluation", "AUC and decile calibration on a holdout month; champion/challenger comparison.")],
        "Describes reproducible training, the registry stages and pipeline-only promotion with Tech Lead approval.",
        owner=R, related=("SOP-ML-01", "ADR-PHX-003", "POL-ML-04"))
    doc("WIKI-PHX-08", "Serving, Deployment and Environments",
        [("Serving", "Daily batch scoring writes churn_scores to gold. The read-only churn API serves the latest score per tokenised key. The dashboard reads gold aggregates."),
         ("Environments", "Dev (synthetic samples), test (tokenised data), prod. Promotion follows SOP-REL-04."),
         ("Configuration", "Environment-specific settings live outside the container image.")],
        "Covers batch scoring, the churn API and dashboard, the dev/test/prod environments and externalised configuration.",
        owner=TO, related=("SOP-REL-04", "ADR-PHX-005", "INC-PHX-2026-004"))
    doc("WIKI-PHX-09", "Monitoring and Observability",
        [("Signals", "Pipeline run status, DQ results, data freshness, PSI drift, API latency and error rate."),
         ("Thresholds", "PSI WARN 0.2; retrain trigger 0.3 on any top-five feature; API error rate alert at 1% over 5 minutes."),
         ("Triage", "Check freshness before treating drift as real.")],
        "Lists monitored signals and thresholds, and the freshness-first triage rule.",
        owner=FA, related=("SOP-ML-02", "ADR-PHX-006"))


def _adrs(b: ProjectBuilder) -> None:
    def adr(n, title, date, deciders, context, decision, consequences, summary, *, related=(), owner=ME,
            classification="INTERNAL", sensitivity="STANDARD"):
        rid = f"ADR-PHX-{n:03d}"
        b.add("decision_records", rid, title=title, system=ADO, resource="architecture",
              owner_role=f"ROLE-{ROLE_OF[owner]}", owner=owner, classification=classification,
              sensitivity=sensitivity, created=date, related=related, sanitised=summary,
              number=n, status="Accepted", decided_on=date, decider_ids=list(deciders), context=context,
              decision=decision, consequences=list(consequences))

    adr(1, "Adopt a medallion lakehouse in the EU region", "2026-05-20", [ME, V],
        "Three heterogeneous sources with different latencies; need replayable raw history and curated layers.",
        "Use bronze/silver/gold Delta tables in the EU lakehouse.",
        ["Raw history is replayable", "Clear quality gates between layers", "Storage cost of keeping bronze"],
        "Chose a bronze/silver/gold lakehouse in the EU for replayable raw data and curated layers.", related=("WIKI-PHX-01",))
    adr(2, "Place the feature store in the IN workspace", "2026-06-03", [ME, V, R],
        "Data science compute and team are in IN; EU compute quota is limited.",
        "Host the feature store and training in the IN workspace, fed only with tokenised data.",
        ["Requires tokenisation before transfer", "Lower latency for data science", "Cross-border approvals become a dependency"],
        "Put features and training in the IN workspace, fed only with tokenised data, which makes cross-border approvals a dependency.",
        related=("WIKI-PHX-06", "ADR-PHX-004"))
    adr(3, "Use the registry as the single source of truth for models", "2026-06-17", [R, V, FA],
        "Ad hoc model files caused confusion about which model was live.",
        "All models are registered; only the promotion pipeline changes stages.",
        ["Auditable promotions", "UI promotion disabled"],
        "Made the model registry the single source of truth, with stage changes only through the promotion pipeline.",
        related=("SOP-ML-01",), owner=R)
    adr(4, "Tokenise EU direct identifiers in the EU before any cross-border transfer", "2026-09-10", [ME, V, AN],
        "ADR-PHX-002 requires EU behavioural data in IN; POL-EXP-09 requires tokenisation and EU-resident re-identification.",
        "Apply deterministic keyed tokenisation in the EU and transfer only tokens; keep re-identification in the EU.",
        ["Joins remain possible via stable tokens", "Salt rotation changes all tokens and must be planned", "Each transfer needs Compliance approval"],
        "Decided that EU identifiers are tokenised inside the EU and only tokens are transferred; this keeps joins possible but makes key rotation a planned activity.",
        related=("WIKI-PHX-05", "POL-EXP-09", "WI-4035"), sensitivity="PII_RELATED")
    adr(5, "Batch-first scoring for churn v1", "2026-07-01", [ME, TO, R],
        "Retention campaigns run daily; real-time scoring adds cost without business benefit yet.",
        "Score daily in batch; the API serves the latest batch score.",
        ["Simple operations", "Scores up to 24 hours old"],
        "Chose daily batch scoring with an API serving the latest score; real-time was deferred.",
        related=("WIKI-PHX-08",))
    adr(6, "PSI-based drift monitoring", "2026-08-12", [FA, R],
        "Need a simple, explainable drift signal for top features.",
        "Weekly PSI against the training baseline with WARN 0.2 and retrain trigger 0.3.",
        ["Explainable thresholds", "Sensitive to late data, so freshness must be checked first"],
        "Adopted weekly PSI drift monitoring with explicit thresholds, noting its sensitivity to late data.",
        related=("SOP-ML-02",), owner=FA)


# --------------------------------------------------------------------------- #
def _risks(b: ProjectBuilder) -> None:
    def ri(rid, kind, title, desc, impact, status, mitigation, raised, *, likelihood=None, owner=AR, related=()):
        b.add("risks_issues", rid, title=title, system=SHAREPOINT, resource="risks",
              owner_role=f"ROLE-{ROLE_OF[owner]}", owner=owner, classification="CONFIDENTIAL",
              created=raised, updated="2026-12-04", related=related, kind=kind, description=desc,
              likelihood=likelihood, impact=impact, status=status, mitigation=mitigation, raised_on=raised)

    ri("RSK-PHX-01", "RISK", "Compliance sign-off delay jeopardises Sprint 14 goal",
       "Story 4015 waits on POL-EXP-09 approval (48-hour SLA); 4018 is blocked behind it.", "HIGH", "Open",
       "Request submitted on day 1 of the sprint (task 4024); Delivery Lead tracks daily with the Compliance Officer.",
       "2026-11-30", likelihood="MEDIUM", related=("WI-4015", "WI-4018", "POL-EXP-09"))
    ri("RSK-PHX-02", "RISK", "Single point of knowledge on tokenisation pipeline",
       "Priya Nair rotates to another programme in January; tokenisation knowledge is concentrated in her.", "HIGH",
       "Mitigating", "KT sessions recorded; Karthik onboarding; KB entries captured.", "2026-11-09",
       likelihood="HIGH", related=("TR-PHX-KT-03", "CHK-PHX-DE"))
    ri("RSK-PHX-03", "RISK", "Salt rotation procedure for historical tokens is undocumented",
       "Quarterly salt rotation changes all tokens; there is no documented procedure for keeping feature history usable.",
       "MEDIUM", "Open", "Raise a knowledge-gap request to the Tech Lead and capture the answer as an approved KB entry.",
       "2026-12-02", likelihood="MEDIUM", owner=V, related=("ADR-PHX-004", "TR-PHX-KT-03"))
    ri("RSK-PHX-04", "RISK", "Pricing change in Q1 may cause model drift",
       "Planned price changes alter ARPU distributions.", "MEDIUM", "Open",
       "Pre-emptive PSI baseline review; challenger trained on post-change data.", "2026-11-16", likelihood="HIGH",
       owner=R, related=("SOP-ML-02",))
    ri("RSK-PHX-05", "RISK", "Billing source schema change without notice",
       "Billing platform upgrade may rename columns.", "MEDIUM", "Open",
       "Data contract DC-PHX-02 shared with billing team; schema-drift DQ rule added.", "2026-10-19",
       likelihood="LOW", owner=P, related=("DC-PHX-02",))
    ri("RSK-PHX-06", "RISK", "Release window conflicts with 24-hour approval SLA",
       "Requests raised late in the week miss the Thursday window.", "LOW", "Open",
       "Raise approval requests by Wednesday noon.", "2026-11-02", likelihood="MEDIUM", owner=V,
       related=("SOP-REL-04",))
    ri("ISS-PHX-01", "ISSUE", "Billing gold row count mismatch after incremental prototype",
       "billing_monthly 0.4% short of source after the incremental merge prototype.", "MEDIUM", "In Progress",
       "Bug 4031 investigating merge keys.", "2026-12-02", owner=RA, related=("WI-4031", "WI-4012"))
    ri("ISS-PHX-02", "ISSUE", "Dashboard slow for full-portfolio view", "Full-portfolio view takes over 12 seconds.",
       "LOW", "Open", "Pre-aggregate decile tables in gold.", "2026-11-23", owner=GR)
    ri("ISS-PHX-03", "ISSUE", "Sandbox access provisioning takes 4+ days for new joiners",
       "Group-based access requests wait on two approvals.", "LOW", "Open",
       "Pre-raise access requests before start date.", "2026-12-01", owner=DA, related=("SOP-ENV-01",))
    ri("ISS-PHX-04", "ISSUE", "Bronze PII retention purge not yet scheduled",
       "POL-RET-02 purge job not running; oldest partitions are approaching 13 months.", "HIGH", "In Progress",
       "Story 4034 schedules the purge.", "2026-11-25", owner=AN, related=("POL-RET-02", "WI-4034"))


def _incidents(b: ProjectBuilder) -> None:
    def inc(n, title, sev, occurred, resolved, summary_text, root, resolution, lessons, summary, *,
            classification="CONFIDENTIAL", sensitivity="STANDARD", restricted=(), related=(), owner=RA):
        rid = f"INC-PHX-2026-{n:03d}"
        b.add("incidents", rid, title=title, system=SHAREPOINT, resource="incidents",
              owner_role=f"ROLE-{ROLE_OF[owner]}", owner=owner, classification=classification,
              sensitivity=sensitivity, restricted=restricted, created=occurred[:10], updated=resolved[:10],
              related=related, sanitised=summary, severity=sev, occurred_at=occurred, resolved_at=resolved,
              root_cause=root, resolution=resolution, lessons=list(lessons), summary=summary_text)

    inc(1, "Bronze ingestion stalled after event checkpoint reset", "SEV2", "2026-08-14T03:10:00Z", "2026-08-14T09:40:00Z",
        "CRM event ingestion stalled for six hours after a checkpoint reset; the replay then caused a bronze storage spike.",
        "Checkpoint storage was recreated during a platform change, so consumers restarted from the earliest offset.",
        "Restarted consumers; silver deduplication absorbed the replay; storage alerts tuned.",
        ["Document replay behaviour in the runbook", "Alert on consumer lag, not only failures"],
        "A six-hour CRM ingestion stall caused by an event-stream checkpoint reset; resolved by restarting consumers, with deduplication absorbing the replay.",
        related=("SOP-ING-01", "KB-PHX-006"))
    inc(2, "False-positive DQ rule blocked gold refresh", "SEV3", "2026-09-22T05:00:00Z", "2026-09-22T11:30:00Z",
        "A completeness rule blocked the gold refresh on a valid low-volume holiday.",
        "A threshold had been silently relaxed and then reverted without a bug record, leaving an incorrect BLOCK severity.",
        "Rule set back to WARN after review; holiday calendar added to thresholds.",
        ["Never change thresholds without a bug and PR", "Holiday-aware thresholds"],
        "A data-quality rule wrongly blocked the gold refresh on a holiday; fixed by correcting severity and adding holiday-aware thresholds.",
        related=("SOP-DQ-01",))
    inc(3, "Drift alert storm from late usage data", "SEV3", "2026-11-04T07:00:00Z", "2026-11-04T12:00:00Z",
        "Dozens of PSI alerts fired after usage telemetry arrived six hours late.",
        "Drift job ran before late data landed, so feature distributions looked shifted.",
        "Drift job now waits on the freshness check.",
        ["Check freshness before drift"],
        "Many drift alerts fired because usage data was late; the drift job now waits for freshness.",
        owner=FA, related=("SOP-ML-02", "WI-4022"))
    inc(4, "Churn API 5xx errors after configuration drift", "SEV2", "2026-11-12T10:20:00Z", "2026-11-12T11:05:00Z",
        "The churn API returned errors for 45 minutes after a deployment.",
        "A test-environment setting was baked into the container image and promoted to production.",
        "Rolled back under SOP-REL-04; settings moved to environment-specific configuration.",
        ["Keep configuration out of images", "Post-deployment checks within 30 minutes"],
        "The churn API failed for 45 minutes after a deployment carried test configuration; it was rolled back and configuration was externalised.",
        owner=TO, related=("SOP-REL-04", "WIKI-PHX-08", "REL-PHX-2026.11.2"))
    inc(5, "Near-miss: untokenised billing extract in IN sandbox", "SEV2", "2026-10-07T08:30:00Z", "2026-10-07T10:00:00Z",
        "An engineer copied an untokenised billing extract to a temporary file in the IN sandbox landing area for quick testing; it was detected and deleted within 90 minutes.",
        "Convenience copy outside the approved path; sandbox lacked a file-type guard.",
        "File deleted, access logs reviewed by the Compliance Officer, and a sandbox upload guard added.",
        ["Use the synthetic sample set for sandbox testing", "Report suspected leaks immediately"],
        "A near-miss where untokenised data briefly reached a sandbox outside the EU; it was removed quickly, reviewed by Compliance, and guard rails were added.",
        sensitivity="PII_RELATED", owner=AN,
        related=("SOP-PII-01", "POL-EXP-09"))
    inc(6, "Late billing files dropped from nightly load", "SEV3", "2026-11-05T02:30:00Z", "2026-11-06T09:00:00Z",
        "Billing files arriving after the nightly run were skipped for a day.",
        "No catch-up schedule existed.",
        "Added 06:00 catch-up run (bug 4009).",
        ["Design for late arrivals explicitly"],
        "Late billing files were skipped until a 06:00 catch-up run was added.",
        related=("WI-4009", "KB-PHX-013"))


def _contracts(b: ProjectBuilder) -> None:
    def dc(rid, name, dataset, producer, consumer, tier, region, fields, sla, checks, summary, *,
           sensitivity="STANDARD", related=(), owner=P):
        b.add("data_contracts", rid, title=name, system=ADO, resource="data_contracts",
              owner_role=f"ROLE-{ROLE_OF[owner]}", owner=owner, classification="CONFIDENTIAL",
              sensitivity=sensitivity, created="2026-06-01", updated="2026-11-10", related=related, sanitised=summary,
              name=name, dataset=dataset, producer=producer, consumer=consumer, data_tier=tier, region=region,
              fields=[{"name": n, "type": t, "pii": p, "handling": h} for n, t, p, h in fields],
              freshness_sla=sla, quality_checks=checks)

    dc("DC-PHX-01", "CRM customer events", "bronze.crm_events", "CRM platform (simulated)", "Phoenix ingestion",
       "T3", "EU",
       [("customer_id", "string", False, "Business key"), ("full_name", "string", True, "Tokenise before transfer"),
        ("email", "string", True, "Tokenise before transfer"), ("phone", "string", True, "Tokenise before transfer"),
        ("postcode", "string", True, "Tokenise before transfer"), ("event_type", "string", False, "None"),
        ("event_ts", "timestamp", False, "UTC")],
       "15 minutes", ["customer_id not null", "event_ts within last 7 days", "event_type in allowed set"],
       "CRM lifecycle events in the EU with four direct-identifier fields that must be tokenised before any transfer.",
       sensitivity="PII_RELATED", related=("WIKI-PHX-02", "WI-4010"))
    dc("DC-PHX-02", "Billing invoices", "bronze.billing_invoices", "Billing platform (simulated)", "Phoenix ingestion",
       "T2", "EU",
       [("customer_id", "string", False, "Business key"), ("invoice_id", "string", False, "None"),
        ("amount", "decimal", False, "Confidential"), ("plan_code", "string", False, "None"),
        ("invoice_date", "date", False, "None")],
       "Daily by 06:30 IST", ["invoice_id unique", "amount >= 0", "schema drift check"],
       "Nightly confidential billing data in the EU with schema-drift and uniqueness checks.",
       related=("RSK-PHX-05", "WI-4002"))
    dc("DC-PHX-03", "Product usage telemetry", "bronze.usage_events", "Product telemetry (simulated)", "Phoenix ingestion",
       "T1", "EU",
       [("customer_id", "string", False, "Business key"), ("feature_used", "string", False, "None"),
        ("session_minutes", "int", False, "None"), ("usage_ts", "timestamp", False, "UTC")],
       "Hourly", ["usage_ts not in future", "session_minutes between 0 and 1440"],
       "Hourly internal usage telemetry in the EU with range checks.", owner=NI, related=("WI-4016",))
    dc("DC-PHX-04", "Tokenised churn features for IN workspace", "features.churn_eu_behaviour",
       "EU tokenisation job", "IN feature workspace", "T3", "EU",
       [("customer_token", "string", False, "Deterministic token; no direct identifiers"),
        ("tenure_months", "int", False, "None"), ("usage_decline_30d", "float", False, "None"),
        ("payment_failures_6m", "int", False, "None"), ("region_code", "string", False, "Coarse region only")],
       "Daily by 07:00 IST", ["no raw identifier columns present", "customer_token format check", "row count within 2% of source"],
       "Defines the tokenised EU feature set that may move to the IN workspace only with POL-EXP-09 approval; it contains no direct identifiers.",
       sensitivity="PII_RELATED", related=("WI-4015", "POL-EXP-09", "WIKI-PHX-05", "EXR-PHX-T3-EU-IN"))
    dc("DC-PHX-05", "Churn scores to CRM", "gold.churn_scores_feed", "Phoenix scoring", "CRM platform (simulated)",
       "T2", "EU",
       [("customer_token", "string", False, "Resolved to customer in EU only"), ("churn_score", "float", False, "None"),
        ("risk_decile", "int", False, "None"), ("recommended_offer", "string", False, "None")],
       "Daily by 08:00 IST", ["churn_score between 0 and 1", "risk_decile between 1 and 10"],
       "Daily churn scores and offers fed back to CRM, resolved to customers only inside the EU.",
       owner=TO, related=("WI-4032",))


def _releases(b: ProjectBuilder) -> None:
    def rel(label, env, status, released, summary, items, approver, rollback, *, owner=TO, created=None, related=()):
        rid = f"REL-PHX-{label}"
        b.add("releases", rid, title=f"Phoenix release {label}", system=ADO, resource="releases",
              owner_role=f"ROLE-{ROLE_OF[owner]}", owner=owner, created=created or (released or "2026-12-03"),
              related=related, version_label=label, environment=env, status=status, released_on=released,
              change_summary=summary, work_item_ids=[f"WI-{i}" for i in items], approval_reference_id="SOP-REL-04",
              approved_by_id=approver, rollback_plan=rollback)

    rel("2026.11.1", "production", "DEPLOYED", "2026-11-05", "Bronze ingestion for CRM and billing, silver dedup fix.",
        [4001, 4002, 4004], V, "Disable new pipelines; previous version remains scheduled.", owner=P)
    rel("2026.11.2", "production", "ROLLED_BACK", "2026-11-12", "Churn API v1.0 initial release (rolled back after INC-PHX-2026-004).",
        [4017], V, "Redeploy previous image and configuration.", related=("INC-PHX-2026-004",))
    rel("2026.11.3", "production", "DEPLOYED", "2026-11-17", "Churn API v1.1 with externalised configuration; baseline model v1 batch scoring.",
        [4017, 4005], V, "Revert to v1.0 configuration; disable scoring job.")
    rel("2026.11.4", "production", "DEPLOYED", "2026-11-26", "Customer 360 gold, gold DQ checks, retention dashboard v1.",
        [4011, 4013, 4020], V, "Restore previous gold snapshot; hide dashboard.", owner=GR)
    rel("2026.11.5", "production", "DEPLOYED", "2026-11-27", "Feature store v1 and drift alert fix.",
        [4014, 4022], V, "Revert feature views to previous version.", owner=CH)
    rel("2026.12.1", "production", "PENDING_APPROVAL", None, "Churn API v1.2 with batch lookup endpoint; awaiting Tech Lead approval under SOP-REL-04 (24-hour SLA).",
        [4027], None, "Redeploy v1.1 image and configuration.", created="2026-12-03", related=("WI-4027",))


def _onboarding(b: ProjectBuilder) -> None:
    def chk(role, title, items, *, owner=DA):
        rid = f"CHK-PHX-{role}"
        b.add("onboarding_checklists", rid, title=title, system=SHAREPOINT, resource="onboarding.checklists",
              owner_role="ROLE-PM", owner=owner, created="2026-06-01", updated="2026-11-23",
              target_role_id=f"ROLE-{role}",
              items=[{"id": f"{rid}-{i:02d}", "day": d, "text": t, "refs": list(r)} for i, (d, t, r) in enumerate(items, 1)])

    chk("DE", "Day-1 and Week-1 checklist: Data Engineer", [
        (1, "Read the delivery lifecycle and onboarding SOPs.", ("SOP-GEN-01", "SOP-ONB-01")),
        (1, "Request dev and test access (reading the SOP does not grant access).", ("SOP-ENV-01",)),
        (1, "Read the architecture overview.", ("WIKI-PHX-01",)),
        (2, "Attend KT 1 (architecture) and KT 2 (ingestion).", ("TR-PHX-KT-01", "TR-PHX-KT-02")),
        (3, "Attend KT 3 (EU PII tokenisation) and read the PII handling SOP.", ("TR-PHX-KT-03", "SOP-PII-01")),
        (3, "Read POL-EXP-09 and the approval-request SOP; understand that a check is not an approval.", ("POL-EXP-09", "SOP-EXP-01")),
        (4, "Attend KT 4 (data quality) and run the DQ suite locally.", ("TR-PHX-KT-04", "KB-PHX-011")),
        (5, "Pick up starter task 4026 with Ravi.", ("WI-4026",)),
        (5, "Complete the readiness quiz and raise any knowledge gaps.", ("SOP-ONB-01",)),
    ])
    chk("DS", "Day-1 and Week-1 checklist: Data Scientist", [
        (1, "Read the lifecycle SOP and architecture overview.", ("SOP-GEN-01", "WIKI-PHX-01")),
        (1, "Request dev access.", ("SOP-ENV-01",)),
        (2, "Attend KT 5 (features) and KT 6 (training).", ("TR-PHX-KT-05", "TR-PHX-KT-06")),
        (3, "Read the model governance policy and training SOP.", ("POL-ML-04", "SOP-ML-01")),
        (4, "Review drift monitoring.", ("SOP-ML-02", "TR-PHX-KT-08")),
    ])
    chk("FSD", "Day-1 and Week-1 checklist: Full Stack Developer", [
        (1, "Read the lifecycle and branching SOPs.", ("SOP-GEN-01", "SOP-GEN-02")),
        (1, "Request dev access.", ("SOP-ENV-01",)),
        (2, "Read the serving and environments wiki.", ("WIKI-PHX-08",)),
        (3, "Attend KT 7 (release process).", ("TR-PHX-KT-07", "SOP-REL-04")),
        (4, "Read the API configuration incident review.", ("INC-PHX-2026-004",)),
    ], owner=DA)
    chk("UX", "Day-1 and Week-1 checklist: UI/UX Developer", [
        (1, "Read the lifecycle SOP.", ("SOP-GEN-01",)),
        (1, "Request dev access.", ("SOP-ENV-01",)),
        (2, "Review the dashboard stories and accessibility backlog.", ("WI-4020", "WI-4029")),
        (3, "Read the glossary terms for churn and retention.", ("GLS-PHX-01", "GLS-PHX-06")),
    ])
    chk("PO", "Day-1 checklist: Product Owner and delivery roles", [
        (1, "Read the lifecycle SOP and escalation procedure.", ("SOP-GEN-01", "SOP-GEN-03")),
        (1, "Review the RACI matrix.", ("RACI-PHX-01", "RACI-PHX-02")),
        (2, "Review the current sprint and risk register.", ("SPR-PHX-14", "RSK-PHX-01")),
        (3, "Understand export outcomes and that a check is not an approval.", ("TR-PHX-KT-09",)),
    ])
    chk("CO", "Day-1 checklist: Compliance Officer", [
        (1, "Review export policies POL-EXP-03, -05, -09 and -11.", ("POL-EXP-03", "POL-EXP-05", "POL-EXP-09", "POL-EXP-11")),
        (1, "Review the tokenisation architecture.", ("WIKI-PHX-05", "ADR-PHX-004")),
        (2, "Review the October near-miss incident.", ("INC-PHX-2026-005",)),
    ], owner=AN)

    b.add("onboarding_progress", "OBP-PHX-KARTHIK-S", title="Onboarding progress: Karthik S.", system=SHAREPOINT,
          resource="onboarding.progress", owner_role="ROLE-PM", owner=DA, classification="CONFIDENTIAL",
          sensitivity="PERSONAL", created="2026-11-30", updated="2026-12-04", related=("CHK-PHX-DE",),
          employee_id=K, checklist_id="CHK-PHX-DE",
          completed_item_ids=["CHK-PHX-DE-01", "CHK-PHX-DE-02", "CHK-PHX-DE-03", "CHK-PHX-DE-04", "CHK-PHX-DE-05", "CHK-PHX-DE-06"],
          as_of="2026-12-04")
    b.add("onboarding_progress", "OBP-PHX-OLIVER-GRANT", title="Onboarding progress: Oliver Grant", system=SHAREPOINT,
          resource="onboarding.progress", owner_role="ROLE-PM", owner=DA, classification="CONFIDENTIAL",
          sensitivity="PERSONAL", created="2026-07-06", updated="2026-07-17", related=("CHK-PHX-DE",),
          employee_id=OL, checklist_id="CHK-PHX-DE",
          completed_item_ids=[f"CHK-PHX-DE-{i:02d}" for i in range(1, 10)], as_of="2026-07-17")


def _glossary(b: ProjectBuilder) -> None:
    terms = [
        ("Churn", "A customer ending their subscription within the prediction horizon (90 days for Phoenix).", ["Attrition"]),
        ("Churn propensity", "Model-estimated probability that a customer churns within 90 days.", ["Churn score"]),
        ("Tenure", "Months since the customer's first active subscription.", []),
        ("ARPU", "Average revenue per user over a period; Phoenix uses a 3-month window.", []),
        ("Customer lifetime value", "Expected net revenue from a customer over the relationship.", ["CLV"]),
        ("Retention offer", "An incentive offered to an at-risk customer to prevent churn.", []),
        ("Bronze layer", "Raw, append-only landing tables preserving source fidelity.", []),
        ("Silver layer", "Cleansed, typed and deduplicated tables.", []),
        ("Gold layer", "Business-ready, aggregated tables consumed by models and dashboards.", []),
        ("Medallion architecture", "Layering data as bronze, silver and gold with quality gates between layers.", []),
        ("Data contract", "An agreed schema, quality and freshness specification between a producer and consumer.", []),
        ("Data tier", "Phoenix classification T0 Public, T1 Internal, T2 Confidential, T3 Restricted-PII.", ["Data_Tier"]),
        ("Tokenisation", "Replacing a direct identifier with a stable surrogate token that cannot be reversed outside the controlled environment.", []),
        ("Pseudonymisation", "Processing personal data so it cannot be attributed to a person without separately held information.", []),
        ("Anonymisation", "Irreversibly removing the ability to identify a person; anonymised data is no longer personal data.", []),
        ("Deterministic tokenisation", "Tokenisation where the same input and key always produce the same token, preserving joins.", []),
        ("PII", "Personally identifiable information, such as name, email, phone number or postcode.", ["Personal data"]),
        ("Source region / target region", "Where data originates and where it is being sent, used in export checks.", ["Source_Region", "Target_Region"]),
        ("APPROVAL_REQUIRED", "Export outcome meaning a named approver must approve before any transfer. It is not an approval.", []),
        ("Data-quality rule", "A YAML-defined check on a table with BLOCK or WARN severity.", ["DQ rule"]),
        ("Freshness SLA", "Maximum acceptable delay between source event and availability.", []),
        ("Feature store", "Managed repository of reusable, point-in-time-correct model features.", []),
        ("Point-in-time join", "Joining features as they were known at the prediction time, preventing leakage.", []),
        ("PSI", "Population Stability Index; measures distribution shift between baseline and current data.", []),
        ("Model drift", "Degradation in model performance due to changes in data or behaviour.", []),
        ("Model card", "Document describing a model's purpose, data, metrics, fairness and limitations.", []),
        ("Champion/challenger", "Comparing a candidate model against the production model before promotion.", []),
        ("Calibration", "Agreement between predicted probabilities and observed outcomes.", []),
        ("Iteration path", "Azure DevOps path identifying a sprint, e.g. Phoenix\\Sprint 14.", []),
        ("RACI", "Responsible, Accountable, Consulted, Informed responsibility matrix.", []),
        ("Release window", "Agreed time slots for production deployment (Tuesday and Thursday).", []),
        ("KT session", "Knowledge-transfer session, recorded as a transcript.", ["Knowledge transfer"]),
        ("Break-glass", "Time-boxed emergency elevated access with mandatory review.", []),
        ("Fail closed", "Defaulting to deny or BLOCKED when a rule or permission is unknown.", []),
    ]
    for i, (term, definition, aliases) in enumerate(terms, 1):
        b.add("glossary", f"GLS-PHX-{i:02d}", title=term, system=SHAREPOINT, resource="glossary",
              owner_role="ROLE-PA", owner=ME, created="2026-06-01", term=term, definition=definition, aliases=aliases)


def _kb(b: ProjectBuilder) -> None:
    def kb(n, question, answer, origin, approved_on, tags, summary, *, related=(), owner=V):
        rid = f"KB-PHX-{n:03d}"
        b.add("kb_entries", rid, title=question, system=KB, resource="kb.entries", owner_role="ROLE-TL", owner=owner,
              created=approved_on, related=related, sanitised=summary, question=question, answer=answer,
              origin=origin, approved_by_id=V, approved_on=approved_on, tags=list(tags))

    kb(1, "How do I get access to the dev sandbox?",
       "Raise a request in the service portal referencing your onboarding work item; your People Manager and the Tech Lead approve. The sandbox has synthetic samples only. Raise it before your start date if you can, because provisioning can take several days.",
       "TEAM_QA", "2026-07-08", ("access", "onboarding"),
       "Request sandbox access via the service portal with manager and Tech Lead approval; raise it early.",
       related=("SOP-ENV-01", "ISS-PHX-03"))
    kb(2, "Why did re-running the billing pipeline create duplicate rows?",
       "A plain re-run ignores the high-watermark. Always use reprocess_from=<date>, which deletes and reloads the affected partitions.",
       "KT_SESSION", "2026-09-02", ("ingestion", "billing"),
       "Use the reprocess_from parameter when re-running billing to avoid duplicates.",
       related=("SOP-ING-01", "TR-PHX-KT-02"))
    kb(3, "Where are data-quality thresholds configured?",
       "In the dq_rules folder, one YAML file per table. Changes need a bug with the rule ID and a PR reviewed by the platform data engineer.",
       "TEAM_QA", "2026-08-20", ("dq",), "Thresholds are YAML files in dq_rules, changed via a bug and reviewed PR.",
       related=("SOP-DQ-01",))
    kb(4, "How do I request approval to move EU personal data to the IN workspace?",
       "Run the export check (T3, EU to IN returns APPROVAL_REQUIRED under POL-EXP-09), then submit a request per SOP-EXP-01 with the data contract attached. Ananya Rao decides within 48 hours. Do not transfer before you have the approval reference.",
       "TEAM_QA", "2026-09-16", ("export", "compliance"),
       "EU personal data to IN needs a POL-EXP-09 request via SOP-EXP-01; wait for the Compliance Officer's reference (48-hour SLA).",
       related=("POL-EXP-09", "SOP-EXP-01", "EXR-PHX-T3-EU-IN"))
    kb(5, "Who approves production deployments and how long does it take?",
       "Vikram Menon (Tech Lead) under SOP-REL-04, within 24 hours. Deploy in the Tuesday/Thursday windows and raise requests by Wednesday noon for Thursday.",
       "TEAM_QA", "2026-10-06", ("release",), "The Tech Lead approves production deployments within 24 hours under SOP-REL-04.",
       related=("SOP-REL-04", "RSK-PHX-06"))
    kb(6, "How do I recover ingestion after an event-stream checkpoint reset?",
       "Restart the consumers; expect up to 7 days of replay. Silver deduplication handles duplicates; watch bronze storage and consumer lag alerts.",
       "INCIDENT_REVIEW", "2026-08-20", ("ingestion", "incident"),
       "Restart consumers after a checkpoint reset; deduplication handles the replay.",
       related=("INC-PHX-2026-001", "SOP-ING-01"))
    kb(7, "How do I add a new feature to the feature store?",
       "Define it with point-in-time semantics on event time, add a unit test with a leakage check, register it via the feature definition PR, and document it in the feature wiki.",
       "KT_SESSION", "2026-10-14", ("features",), "New features need point-in-time definitions, a leakage test and a reviewed registration PR.",
       related=("WIKI-PHX-06", "TR-PHX-KT-05"), owner=V)
    kb(8, "How is a model promoted to production?",
       "Only through the promotion pipeline: it checks the model card and champion/challenger results, then requests Tech Lead approval under POL-ML-04. UI promotion is disabled.",
       "KT_SESSION", "2026-10-14", ("model", "governance"),
       "Promotion goes through the pipeline with model card checks and Tech Lead approval.",
       related=("SOP-ML-01", "POL-ML-04"))
    kb(9, "A drift alert fired. What do I check first?",
       "Check data freshness for the affected features. Late upstream data commonly looks like drift. Only open a retraining ticket if PSI exceeds 0.3 on a top-five feature after freshness is confirmed.",
       "INCIDENT_REVIEW", "2026-11-10", ("monitoring",), "Check freshness before treating a drift alert as real.",
       related=("INC-PHX-2026-003", "SOP-ML-02"))
    kb(10, "What is the difference between tokenisation, pseudonymisation and anonymisation in Phoenix?",
       "Tokenised and pseudonymised data is still personal data, because re-identification is possible in the EU, so transfer rules still apply. Anonymised data cannot be re-identified. Phoenix does not anonymise churn features, because joins are needed.",
       "TEAM_QA", "2026-09-30", ("pii", "compliance"),
       "Tokenised data is still personal data under Phoenix policies; only anonymised data is not.",
       related=("POL-EXP-09", "GLS-PHX-13", "GLS-PHX-15"))
    kb(11, "How do I run the data-quality suite locally?",
       "Use the dq-run make target against the synthetic sample dataset; never point it at test or production data from a laptop.",
       "KT_SESSION", "2026-12-03", ("dq", "onboarding"), "Run the DQ suite locally with the dq-run target on synthetic samples.",
       related=("TR-PHX-KT-04",))
    kb(12, "Why do usage freshness checks fail around midnight?",
       "Usage is aggregated on IST day boundaries while freshness rules evaluate in UTC. Convert schedules to UTC before setting thresholds (see bug 4016).",
       "TEAM_QA", "2026-11-25", ("dq", "timezone"), "IST aggregation vs UTC freshness checks cause midnight failures; convert to UTC.",
       related=("WI-4016", "SOP-DQ-01"))
    kb(13, "What happens to billing files that arrive late?",
       "The 06:00 IST catch-up run loads them automatically. Do not trigger manual loads.",
       "INCIDENT_REVIEW", "2026-11-10", ("billing",), "Late billing files are loaded by the 06:00 catch-up run.",
       related=("INC-PHX-2026-006", "WI-4009"))
