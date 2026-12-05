"""Project Orion: Field Service Portal (SYNTHETIC).

Smaller project: web portal for dispatchers and field technicians, with a
backend job-workflow API, OIDC authentication against a simulated identity
provider, automated end-to-end tests and blue/green deployment. Regions UK/NA;
tiers T0-T2. Data Engineer and Data Scientist roles are deliberately NOT
provisioned (an isolation demo).
"""

from __future__ import annotations

from .common import ADO, DOC_DISCLAIMER, KB, MANIFEST, SHAREPOINT, TEAMS, ProjectBuilder

PID = "PRJ-ORN"

EP = "EMP-ELENA-PETROVA"
DF = "EMP-DIEGO-FERNANDEZ"
HC = "EMP-HANNAH-COLE"
YD = "EMP-YUSUF-DEMIR"
LB = "EMP-LAURA-BIANCHI"
PS = "EMP-PEDRO-SANTOS"
AM = "EMP-AMARA-NWOSU"
ML = "EMP-MARCUS-LINDQVIST"
LO = "EMP-LIAM-OCONNOR"
ZA = "EMP-ZARA-AHMED"

ROLE_OF = {EP: "FSD", DF: "FSD", HC: "UX", YD: "PA", LB: "DL", PS: "PO", AM: "PM", ML: "FL", LO: "TL", ZA: "CO"}

CLIENT_REG_NAME = "orion-portal-oidc-client-prod"


def build() -> ProjectBuilder:
    b = ProjectBuilder(PID, "orion")
    _manifest(b)
    _governance_docs(b)
    _export_rules(b)
    _raci(b)
    _delivery(b)
    _knowledge(b)
    return b


def _manifest(b: ProjectBuilder) -> None:
    b.add(
        "manifest", PID, title="Project Orion: Field Service Portal", system=MANIFEST, resource="project.overview",
        owner_role="ROLE-DL", owner=LB, created="2026-02-02", updated="2026-11-30", version="1.6",
        name="Project Orion: Field Service Portal", code="ORN", command="/pulse_project_3", slug="orion",
        description=(
            "A web portal where dispatchers schedule field-service jobs and technicians update job status, "
            "request parts and capture customer sign-off on site."
        ),
        business_domain="Field service operations",
        current_sprint_id="SPR-ORN-22",
        provisioned_role_ids=[f"ROLE-{c}" for c in ("FSD", "UX", "PA", "DL", "PO", "PM", "FL", "TL", "CO")],
        memberships=[{"employee_id": e, "role_id": f"ROLE-{r}", "joined_on": "2026-02-02", "is_new_joiner": False}
                     for e, r in ROLE_OF.items()],
        governance=[
            {"id": "AUTH-ORN-PROD-DEPLOY", "approval_type": "PRODUCTION_DEPLOYMENT", "approver_id": LO,
             "approver_role_id": "ROLE-TL", "sla_hours": 24, "reference_id": "SOP-ORN-REL-01",
             "scope": "Blue/green production releases of the portal and API."},
            {"id": "AUTH-ORN-CUST-DATA", "approval_type": "CROSS_BORDER_CUSTOMER_CONTACT", "approver_id": ZA,
             "approver_role_id": "ROLE-CO", "sla_hours": 48, "reference_id": "POL-ORN-DATA-02",
             "scope": "UK customer contact data (T2) used by NA support."},
        ],
        integrations=[
            {"source_system": "SHAREPOINT", "mode": "simulated", "simulated_container": "sim://sharepoint/orion/site",
             "description": "Simulated SharePoint site for Orion SOPs and policies."},
            {"source_system": "AZURE_DEVOPS", "mode": "mock", "simulated_container": "sim://ado/orion/project",
             "description": "Mock ADO project 'Orion'."},
            {"source_system": "TEAMS", "mode": "simulated", "simulated_container": "sim://teams/orion/kt-channel",
             "description": "Simulated Teams KT channel."},
            {"source_system": "PROJECT_MANIFEST", "mode": "local", "simulated_container": "sim://manifest/orion/manifest",
             "description": "Orion manifest and export rules."},
            {"source_system": "PROJECT_KB", "mode": "local", "simulated_container": "sim://kb/orion/kb",
             "description": "Orion approved KB."},
        ],
        data_tiers=[
            {"id": "T0", "name": "Public", "description": "Public service catalogue."},
            {"id": "T1", "name": "Internal", "description": "Job metadata, technician schedules, parts catalogue."},
            {"id": "T2", "name": "Customer-Contact", "description": "Customer names, addresses and phone numbers on jobs."},
        ],
        regions=["UK", "NA"],
        disclaimer="Synthetic demo project. Fictional data, people and policies.",
    )


def _governance_docs(b: ProjectBuilder) -> None:
    def sop(rid, title, category, resource, purpose, scope, steps, summary, *, owner=LO, approver=None, sla=None,
            classification="INTERNAL", restricted=(), related=()):
        b.add("sops", rid, title=title, system=SHAREPOINT, resource=resource,
              owner_role=f"ROLE-{ROLE_OF[owner]}", owner=owner, classification=classification,
              restricted=restricted, created="2026-02-09", related=related,
              sanitised=summary if resource != "escalation" else None,
              category=category, purpose=purpose, scope=scope, steps=steps, approver_id=approver, sla_hours=sla,
              disclaimer=DOC_DISCLAIMER)

    sop("SOP-ORN-GEN-01", "Orion Delivery Lifecycle", "lifecycle", "sop.general",
        "Stages for Orion changes.", "Portal, API and integrations.",
        ["Discovery with dispatch and field teams", "UX prototype and usability test", "Build with unit and contract tests",
         "End-to-end tests in staging (SOP-ORN-TEST-01)", "Blue/green release (SOP-ORN-REL-01)"],
        "Orion changes go through discovery, UX prototyping, build with tests, end-to-end testing in staging, and a blue/green release.",
        owner=LB)
    sop("SOP-ORN-REL-01", "Orion Blue/Green Release", "release", "sop.release",
        "Release the portal and API with zero downtime.", "Production portal and API.",
        ["Deploy to the idle colour", "Run smoke and end-to-end suites against the idle colour",
         "Tech Lead (Liam O'Connor) approves the traffic switch within 24 hours",
         "Switch traffic; keep the previous colour warm for 2 hours for rollback"],
        "Deploy to the idle environment, test it, get Tech Lead approval within 24 hours, switch traffic, and keep the old environment warm for rollback.",
        approver=LO, sla=24, related=("SOP-ORN-TEST-01",))
    sop("SOP-ORN-ENV-01", "Orion Non-Production Access", "environment_access", "env.nonprod",
        "Request dev/staging access.", "Dev and staging.",
        ["Request via the service portal", "Tech Lead approves",
         f"Staging uses the OIDC client registration {CLIENT_REG_NAME.replace('-prod', '-staging')} with test identities only",
         "Reading this SOP does not grant access"],
        "Dev and staging access is requested via the portal with Tech Lead approval; staging uses test identities only.")
    sop("SOP-ORN-TEST-01", "Orion Test Strategy", "engineering_practice", "sop.engineering",
        "Define test layers and gates.", "Portal and API.",
        ["Unit tests and API contract tests on every PR", "End-to-end browser tests on staging nightly and before release",
         "Accessibility checks (WCAG AA) on every UI change", "Flaky tests are quarantined within one day with a bug"],
        "Unit and contract tests on every PR, nightly and pre-release end-to-end tests, accessibility checks, and quick quarantine of flaky tests.",
        owner=EP)
    sop("SOP-ORN-ESC-01", "Orion Escalation Procedure", "escalation", "escalation",
        "Route Orion blockers.", "All Orion escalations.",
        ["Technical: Tech Lead Liam O'Connor", "Customer data use: Compliance Officer Zara Ahmed (48-hour SLA)",
         "Delivery: Delivery Lead Laura Bianchi", "Portfolio: Factory Lead Marcus Lindqvist"],
        "Technical issues go to the Tech Lead, customer data questions to the Compliance Officer, delivery to the Delivery Lead, and portfolio issues to the Factory Lead.",
        owner=LB)

    def pol(rid, title, resource, statement, reqs, summary, tiers, *, authority=None, approver=None, sla=None, owner=ZA):
        b.add("policies", rid, title=title, system=SHAREPOINT, resource=resource,
              owner_role=f"ROLE-{ROLE_OF[owner]}", owner=owner,
              sensitivity="EXPORT_CONTROLLED" if resource == "export.policy" else "STANDARD", created="2026-02-09",
              sanitised=summary, statement=statement, requirements=reqs, applies_to_tiers=list(tiers),
              approval_authority_id=authority, approver_id=approver, sla_hours=sla, disclaimer=DOC_DISCLAIMER)

    pol("POL-ORN-DATA-01", "Orion Data Classification", "export.policy",
        "Orion data is T0 Public, T1 Internal or T2 Customer-Contact.",
        ["T0 and T1 may move between UK and NA.", "T2 within its region needs no approval."],
        "Public and internal Orion data move between UK and NA freely; customer contact data within its region needs no approval.",
        ("T0", "T1", "T2"))
    pol("POL-ORN-DATA-02", "UK Customer Contact Data for NA Support", "export.policy",
        "UK customer contact data may be used by NA support only with Compliance approval and masking.",
        ["Mask phone numbers to the last four digits.", "Compliance Officer decides within 48 hours."],
        "UK customer contact data can reach NA support only with masking and Compliance Officer approval within 48 hours.",
        ("T2",), authority="AUTH-ORN-CUST-DATA", approver=ZA, sla=48)
    pol("POL-ORN-DATA-03", "NA Customer Data Residency", "export.policy",
        "NA customer contact data must remain in NA under customer contract commitments.",
        ["NA-origin T2 data may not leave NA.", "No approval route exists."],
        "NA customer contact data must stay in NA; there is no approval route.", ("T2",))
    pol("POL-ORN-SEC-01", "Authentication and Session Security", "policy.general",
        "All portal access uses OIDC with role claims; sessions expire after 8 hours on shared devices.",
        ["Least-privilege role claims for dispatcher and technician", "No tokens in local storage",
         "Re-authentication for customer sign-off capture"],
        "Portal access uses OIDC with least-privilege role claims, short sessions on shared devices and no tokens in local storage.",
        (), owner=LO)


def _export_rules(b: ProjectBuilder) -> None:
    regions = ["UK", "NA"]
    for tier in ("T0", "T1", "T2"):
        for s in regions:
            for d in regions:
                if tier != "T2" or s == d:
                    out = ("ALLOWED", "POL-ORN-DATA-01", [] if tier != "T2" else ["Role-based access in portal"],
                           None, None, None, "Allowed under the Orion classification policy.")
                elif s == "UK":
                    out = ("APPROVAL_REQUIRED", "POL-ORN-DATA-02", ["Mask phone numbers to last four digits"],
                           "AUTH-ORN-CUST-DATA", ZA, 48, "UK customer contact data for NA support needs Compliance approval.")
                else:
                    out = ("BLOCKED", "POL-ORN-DATA-03", [], None, None, None,
                           "NA customer contact data must remain in NA.")
                decision, policy, controls, auth, approver, sla, why = out
                b.add("export_rules", f"EXR-ORN-{tier}-{s}-{d}", title=f"Export rule {tier} {s} to {d}",
                      system=MANIFEST, resource="export.rules", owner_role="ROLE-CO", owner=ZA,
                      sensitivity="EXPORT_CONTROLLED", created="2026-02-09", data_tier=tier, source_region=s,
                      target_region=d, decision=decision, policy_id=policy, required_controls=controls,
                      approval_authority_id=auth, approver_id=approver, sla_hours=sla, rationale=why)


def _raci(b: ProjectBuilder) -> None:
    rows = [
        ("Sprint planning", "Plan", LB, [LB, PS], [LO], [ML]),
        ("UX research and prototyping", "Design", PS, [HC], [EP], [LB]),
        ("API and workflow design", "Design", YD, [YD, EP], [LO], [PS]),
        ("Authentication integration", "Build", LO, [EP], [YD, ZA], [LB]),
        ("End-to-end test maintenance", "Build", LO, [DF], [HC], [LB]),
        ("Production release approval", "Release", LO, [LO], [LB], [PS]),
        ("Customer data use approval", "Govern", ZA, [ZA], [LO], [LB, PS]),
        ("New joiner onboarding", "People", AM, [LO], [LB], [ML]),
    ]
    for i, (act, phase, a, rs, cs, is_) in enumerate(rows, 1):
        asg = [{"letter": "A", "role_id": f"ROLE-{ROLE_OF[a]}", "employee_id": a}]
        for letter, ppl in (("R", rs), ("C", cs), ("I", is_)):
            asg += [{"letter": letter, "role_id": f"ROLE-{ROLE_OF[e]}", "employee_id": e} for e in ppl]
        b.add("raci", f"RACI-ORN-{i:02d}", title=act, system=MANIFEST, resource="raci", owner_role="ROLE-DL",
              owner=LB, created="2026-02-09", activity=act, phase=phase, assignments=asg)


def _delivery(b: ProjectBuilder) -> None:
    for n, start, end, state, goal in [
        (21, "2026-11-16", "2026-11-27", "PAST", "Parts request flow and offline job updates."),
        (22, "2026-11-30", "2026-12-11", "CURRENT", "Customer sign-off capture and NA support view."),
    ]:
        b.add("sprints", f"SPR-ORN-{n}", title=f"Orion Sprint {n}", system=ADO, resource="sprint.calendar",
              owner_role="ROLE-DL", owner=LB, created=start, name=f"Sprint {n}", number=n,
              iteration_path=f"Orion\\Sprint {n}", start_date=start, end_date=end, state=state, goal=goal)

    def wi(ado, typ, title, state, who, sprint, pts, desc, *, blocked_by=(), reason=None, related=(), prio=2):
        b.add("work_items", f"WI-{ado}", title=title, system=ADO, resource="sprint.items",
              owner_role=f"ROLE-{ROLE_OF[who]}", owner=who, created="2026-11-16" if sprint == 21 else "2026-11-30",
              updated="2026-12-04", related=related, ado_id=ado, type=typ, description=desc, state=state,
              assignee_id=who, sprint_id=f"SPR-ORN-{sprint}", story_points=pts, priority=prio,
              area_path="Orion\\Portal", tags=[], parent_id=None, blocked_by=[f"WI-{x}" for x in blocked_by],
              blocked_reason=reason, acceptance_criteria=[])

    wi(8201, "User Story", "Technician parts request flow", "Done", EP, 21, 5, "Technicians request parts from a job.", related=("DC-ORN-01",))
    wi(8202, "User Story", "Offline job status updates", "Done", DF, 21, 8, "Queue updates while offline and sync later.")
    wi(8203, "Bug", "Duplicate status events after reconnect", "Done", DF, 21, 2, "Sync replays events twice.", related=("INC-ORN-2026-001",), prio=1)
    wi(8204, "User Story", "Dispatcher console filter redesign", "Done", HC, 21, 3, "Filter jobs by region and SLA.")
    wi(8205, "User Story", "Customer sign-off capture", "In Progress", EP, 22, 5, "Capture signature with re-authentication.", related=("POL-ORN-SEC-01",))
    wi(8206, "User Story", "NA support view of UK jobs", "Blocked", DF, 22, 5,
       "Let NA support see UK jobs with masked customer contact details.",
       reason="Awaiting Compliance approval under POL-ORN-DATA-02 (approver: Zara Ahmed, 48-hour SLA).",
       related=("POL-ORN-DATA-02", "EXR-ORN-T2-UK-NA"), prio=1)
    wi(8207, "Task", "Phone masking component", "Blocked", HC, 22, 2, "Masked phone display for NA support view.",
       blocked_by=(8206,), reason="Blocked by #8206.")
    wi(8208, "Task", "Accessibility audit of sign-off screen", "New", HC, 22, 2, "WCAG AA checks.")
    wi(8209, "Bug", "Session expires during long jobs", "In Progress", EP, 22, 3, "Technicians are logged out mid-job.", related=("POL-ORN-SEC-01", "KB-ORN-002"))
    wi(8210, "Task", "Quarantine flaky end-to-end test", "Done", DF, 22, 1, "Flaky dispatcher test quarantined.", related=("SOP-ORN-TEST-01",))
    wi(8211, "Task", "Release 2026.12.1 approval", "New", LO, 22, 1, "Blue/green release of sign-off capture.", related=("SOP-ORN-REL-01", "REL-ORN-2026.12.1"))
    wi(8212, "User Story", "Job SLA breach notifications", "New", EP, 22, 3, "Notify dispatchers of jobs at risk of SLA breach.")


def _knowledge(b: ProjectBuilder) -> None:
    def seg(seq, ts, who, kind, text, refs=()):
        return {"seq": seq, "timestamp": ts, "speaker_id": who, "kind": kind, "text": text, "refs": list(refs)}

    b.add("transcripts", "TR-ORN-KT-01", title="KT: Orion authentication and roles", system=TEAMS,
          resource="handover.transcripts", owner_role="ROLE-TL", owner=LO, classification="RESTRICTED",
          restricted=(CLIENT_REG_NAME,), created="2026-11-20", related=("WIKI-ORN-02",),
          sanitised="Explains OIDC sign-in against the simulated identity provider, dispatcher and technician role claims, session lifetime on shared devices, and re-authentication for customer sign-off.",
          meeting_date="2026-11-20", duration_minutes=35, participant_ids=[LO, EP, DF], topic="Authentication",
          segments=[
              seg(1, "00:00:30", LO, "EXPLANATION", f"The portal uses OIDC; production uses the client registration {CLIENT_REG_NAME}.", ["WIKI-ORN-02"]),
              seg(2, "00:06:40", LO, "EXPLANATION", "Role claims are dispatcher and technician; the API checks them on every call.", ["POL-ORN-SEC-01"]),
              seg(3, "00:12:15", EP, "GOTCHA", "Sessions expire after 8 hours on shared devices; long jobs need silent refresh, which is bug 8209.", ["WI-8209"]),
              seg(4, "00:20:00", DF, "QUESTION", "Why re-authenticate for sign-off?"),
              seg(5, "00:20:20", LO, "ANSWER", "So the signature is tied to the technician present, not a shared session.", ["WI-8205"]),
          ])
    b.add("transcripts", "TR-ORN-KT-02", title="KT: Job workflow and end-to-end tests", system=TEAMS,
          resource="handover.transcripts", owner_role="ROLE-FSD", owner=DF, classification="CONFIDENTIAL",
          created="2026-11-26", related=("WIKI-ORN-01",),
          sanitised="Walks through the job state machine, idempotent offline sync, and how end-to-end tests run against staging.",
          meeting_date="2026-11-26", duration_minutes=40, participant_ids=[DF, EP, HC], topic="Job workflow",
          segments=[
              seg(1, "00:00:30", DF, "EXPLANATION", "Jobs move Requested, Scheduled, Dispatched, OnSite, Completed, or Cancelled.", ["WIKI-ORN-01"]),
              seg(2, "00:08:00", DF, "GOTCHA", "Offline sync must be idempotent; we replayed events twice before the fix in 8203.", ["WI-8203", "INC-ORN-2026-001"]),
              seg(3, "00:16:30", HC, "QUESTION", "Do end-to-end tests cover accessibility?"),
              seg(4, "00:16:45", EP, "ANSWER", "Automated WCAG checks run on every UI change; manual audits for new screens.", ["SOP-ORN-TEST-01"]),
          ])

    def doc(rid, title, sections, summary, owner, related=(), classification="INTERNAL"):
        b.add("architecture_docs", rid, title=title, system=ADO, resource="architecture",
              owner_role=f"ROLE-{ROLE_OF[owner]}", owner=owner, classification=classification, created="2026-02-16",
              related=related, sanitised=summary, doc_type="wiki",
              sections=[{"heading": h, "body": t} for h, t in sections])

    doc("WIKI-ORN-01", "Orion Architecture and Job Workflow",
        [("Components", "Single-page web app for dispatchers and technicians; backend REST API; job workflow state machine; parts service integration (mock)."),
         ("Workflow", "Requested -> Scheduled -> Dispatched -> OnSite -> Completed, with Cancelled from any pre-OnSite state.")],
        "Web app plus REST API with a job state machine and a mock parts integration.", YD, related=("ADR-ORN-001",))
    doc("WIKI-ORN-02", "Authentication and Authorisation",
        [("Sign-in", "OIDC against a simulated identity provider; role claims for dispatcher and technician."),
         ("Sessions", "8-hour sessions on shared devices; silent refresh for long jobs.")],
        "OIDC sign-in with role claims and limited sessions on shared devices.", LO, related=("POL-ORN-SEC-01",))
    doc("WIKI-ORN-03", "Deployment Topology",
        [("Blue/green", "Two identical production environments; traffic switches after Tech Lead approval."),
         ("Staging", "Mirrors production with test identities and synthetic jobs.")],
        "Blue/green production with a staging mirror using test identities.", LO, related=("SOP-ORN-REL-01", "ADR-ORN-002"))

    for n, title, date, ctx, dec, cons, summ in [
        (1, "Explicit job state machine in the API", "2026-02-23", "Ad hoc status flags caused inconsistent jobs.",
         "Model job lifecycle as an explicit state machine enforced by the API.", ["Invalid transitions rejected", "Migration of legacy statuses"],
         "Job lifecycle is an explicit, API-enforced state machine."),
        (2, "Blue/green deployments", "2026-03-09", "Field technicians work 24/7; downtime is costly.",
         "Use blue/green with a Tech Lead-approved traffic switch.", ["Zero-downtime releases", "Double infrastructure during release"],
         "Chose blue/green releases for zero downtime."),
    ]:
        b.add("decision_records", f"ADR-ORN-{n:03d}", title=title, system=ADO, resource="architecture",
              owner_role="ROLE-PA", owner=YD, created=date, sanitised=summ, number=n, status="Accepted",
              decided_on=date, decider_ids=[YD, LO], context=ctx, decision=dec, consequences=cons)

    for rid, kind, title, desc, impact, status, mit, lik in [
        ("RSK-ORN-01", "RISK", "NA support view delayed by compliance approval", "Story 8206 awaits POL-ORN-DATA-02 approval.", "MEDIUM", "Open", "Request raised day 1.", "MEDIUM"),
        ("RSK-ORN-02", "RISK", "Session expiry disrupts long jobs", "Bug 8209.", "MEDIUM", "Mitigating", "Silent refresh.", "HIGH"),
        ("ISS-ORN-01", "ISSUE", "Flaky end-to-end tests slow releases", "Nightly suite intermittently fails.", "LOW", "In Progress", "Quarantine policy.", None),
    ]:
        b.add("risks_issues", rid, title=title, system=SHAREPOINT, resource="risks", owner_role="ROLE-DL", owner=LB,
              classification="CONFIDENTIAL", created="2026-11-30", kind=kind, description=desc, likelihood=lik,
              impact=impact, status=status, mitigation=mit, raised_on="2026-11-30")

    for n, title, sev, occ, res, summ_text, root, fix, lessons, summ in [
        (1, "Duplicate job status events after reconnect", "SEV3", "2026-11-18T08:00:00Z", "2026-11-18T13:00:00Z",
         "Technicians reconnecting after offline work produced duplicate status events.",
         "Sync endpoint not idempotent.", "Idempotency keys on status updates (bug 8203).",
         ["Design offline sync to be idempotent"], "Offline sync duplicated job events until idempotency keys were added."),
        (2, "Login loop after identity provider certificate rollover", "SEV2", "2026-10-21T06:30:00Z", "2026-10-21T07:45:00Z",
         "Users were stuck in a login loop for 75 minutes.",
         "Cached signing keys were not refreshed.", "Key refresh on validation failure.",
         ["Refresh signing keys automatically"], "A login loop followed a signing-key rollover until automatic key refresh was added."),
    ]:
        b.add("incidents", f"INC-ORN-2026-{n:03d}", title=title, system=SHAREPOINT, resource="incidents",
              owner_role="ROLE-FSD", owner=DF, classification="CONFIDENTIAL", created=occ[:10], updated=res[:10],
              sanitised=summ, severity=sev, occurred_at=occ, resolved_at=res, summary=summ_text, root_cause=root,
              resolution=fix, lessons=lessons)

    b.add("data_contracts", "DC-ORN-01", title="Job and customer contact API contract", system=ADO,
          resource="data_contracts", owner_role="ROLE-PA", owner=YD, classification="CONFIDENTIAL",
          sensitivity="PII_RELATED", created="2026-02-16",
          sanitised="Job payload served to the portal, including customer contact fields that are masked for cross-region support.",
          name="Job and customer contact API contract", dataset="api.jobs", producer="Orion API", consumer="Orion portal",
          data_tier="T2", region="UK",
          fields=[{"name": n, "type": t, "pii": p, "handling": h} for n, t, p, h in [
              ("job_id", "string", False, "Key"), ("status", "string", False, "None"),
              ("customer_name", "string", True, "Role-restricted"), ("customer_phone", "string", True, "Mask for NA support"),
              ("site_postcode", "string", True, "Role-restricted"), ("scheduled_for", "timestamp", False, "UTC")]],
          freshness_sla="Real time", quality_checks=["status in workflow states", "scheduled_for not null when Scheduled"])

    b.add("releases", "REL-ORN-2026.11.1", title="Orion release 2026.11.1", system=ADO, resource="releases",
          owner_role="ROLE-TL", owner=LO, created="2026-11-25", version_label="2026.11.1", environment="production",
          status="DEPLOYED", released_on="2026-11-25", change_summary="Parts request flow and offline updates.",
          work_item_ids=["WI-8201", "WI-8202", "WI-8203"], approval_reference_id="SOP-ORN-REL-01", approved_by_id=LO,
          rollback_plan="Switch traffic back to previous colour.")
    b.add("releases", "REL-ORN-2026.12.1", title="Orion release 2026.12.1", system=ADO, resource="releases",
          owner_role="ROLE-TL", owner=LO, created="2026-12-03", version_label="2026.12.1", environment="production",
          status="PENDING_APPROVAL", released_on=None, change_summary="Customer sign-off capture.",
          work_item_ids=["WI-8205", "WI-8211"], approval_reference_id="SOP-ORN-REL-01", approved_by_id=None,
          rollback_plan="Keep previous colour warm for 2 hours.")

    for role, title, items in [
        ("FSD", "Day-1 checklist: Orion Full Stack Developer", [
            (1, "Read the Orion lifecycle SOP.", ("SOP-ORN-GEN-01",)), (1, "Request dev access.", ("SOP-ORN-ENV-01",)),
            (2, "Attend the authentication KT.", ("TR-ORN-KT-01",)), (3, "Read the test strategy.", ("SOP-ORN-TEST-01",))]),
        ("UX", "Day-1 checklist: Orion UI/UX Developer", [
            (1, "Read the architecture overview.", ("WIKI-ORN-01",)), (2, "Attend the job workflow KT.", ("TR-ORN-KT-02",)),
            (3, "Review accessibility backlog.", ("WI-8208",))]),
    ]:
        rid = f"CHK-ORN-{role}"
        b.add("onboarding_checklists", rid, title=title, system=SHAREPOINT, resource="onboarding.checklists",
              owner_role="ROLE-PM", owner=AM, created="2026-02-16", target_role_id=f"ROLE-{role}",
              items=[{"id": f"{rid}-{i:02d}", "day": d, "text": t, "refs": list(r)} for i, (d, t, r) in enumerate(items, 1)])

    for i, (term, definition) in enumerate([
        ("Dispatcher", "Person who schedules and assigns field-service jobs."),
        ("Technician", "Field engineer who performs jobs on site."),
        ("Job", "A unit of field-service work with a lifecycle state."),
        ("First-time fix rate", "Share of jobs completed on the first visit."),
        ("Customer sign-off", "Customer confirmation captured at job completion."),
        ("Blue/green deployment", "Releasing to an idle environment, then switching traffic."),
        ("OIDC", "OpenID Connect, the sign-in protocol used by the portal."),
        ("Idempotency key", "Identifier that makes repeated requests safe to apply once."),
    ], 1):
        b.add("glossary", f"GLS-ORN-{i:02d}", title=term, system=SHAREPOINT, resource="glossary",
              owner_role="ROLE-PA", owner=YD, created="2026-02-16", term=term, definition=definition, aliases=[])

    for n, q, a, origin, tags, summ in [
        (1, "How do Orion releases work?", "Blue/green: deploy to the idle colour, test it, get Tech Lead approval (24 hours), switch traffic and keep the old colour warm for 2 hours.",
         "TEAM_QA", ["release"], "Blue/green release with Tech Lead approval and a warm rollback window."),
        (2, "Why do technicians get logged out mid-job?", "Shared-device sessions expire after 8 hours; silent refresh is being added in bug 8209.",
         "KT_SESSION", ["auth"], "8-hour shared-device sessions; silent refresh is in progress."),
        (3, "Can NA support see UK customer phone numbers?", "Only masked, and only after Compliance approval under POL-ORN-DATA-02. NA customer data must never leave NA.",
         "TEAM_QA", ["export"], "UK contact data reaches NA only masked and approved; NA data stays in NA."),
        (4, "How do I avoid duplicate job events from offline sync?", "Send an idempotency key with every status update.",
         "INCIDENT_REVIEW", ["sync"], "Use idempotency keys on status updates."),
    ]:
        b.add("kb_entries", f"KB-ORN-{n:03d}", title=q, system=KB, resource="kb.entries", owner_role="ROLE-TL",
              owner=LO, created="2026-11-27", sanitised=summ, question=q, answer=a, origin=origin,
              approved_by_id=LO, approved_on="2026-11-27", tags=tags)
