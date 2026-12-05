"""Project Atlas: Supply Chain Forecasting (SYNTHETIC).

Smaller project: supplier ASN and ERP inventory ingestion, a supplier
data-quality scorecard, weekly hierarchical demand forecasting and planner
reporting. Regions UK/EU/APAC; tiers T0-T2. Full Stack and UI/UX roles are
deliberately NOT provisioned (an isolation demo).
"""

from __future__ import annotations

from .common import ADO, DOC_DISCLAIMER, KB, MANIFEST, SHAREPOINT, TEAMS, ProjectBuilder

PID = "PRJ-ATL"

SK = "EMP-SIOBHAN-KELLY"
RG = "EMP-ROHAN-GUPTA"
MR = "EMP-MATEO-ROSSI"
AB = "EMP-AISHA-BELLO"
JH = "EMP-JAMES-HOLLOWAY"
IN_ = "EMP-INGRID-NILSEN"
SA = "EMP-SAMUEL-ADEYEMI"
HB = "EMP-HELEN-BROOKS"
KW = "EMP-KENJI-WATANABE"
CD = "EMP-CLARA-DUBOIS"

ROLE_OF = {SK: "DE", RG: "DE", MR: "DS", AB: "PA", JH: "DL", IN_: "PO", SA: "PM", HB: "FL", KW: "TL", CD: "CO"}

SUPPLIER_KEY_NAME = "atl-supplier-sftp-key-02"


def build() -> ProjectBuilder:
    b = ProjectBuilder(PID, "atlas")
    _manifest(b)
    _governance_docs(b)
    _export_rules(b)
    _raci(b)
    _delivery(b)
    _knowledge(b)
    return b


def _manifest(b: ProjectBuilder) -> None:
    b.add(
        "manifest", PID, title="Project Atlas: Supply Chain Forecasting", system=MANIFEST,
        resource="project.overview", owner_role="ROLE-DL", owner=JH, created="2026-03-02", updated="2026-11-30",
        version="2.0", name="Project Atlas: Supply Chain Forecasting", code="ATL", command="/pulse_project_2",
        slug="atlas",
        description=(
            "Produces weekly SKU-by-location demand forecasts and a supplier data-quality scorecard so "
            "supply planners can set safety stock and challenge late or inaccurate supplier data."
        ),
        business_domain="Supply chain planning",
        current_sprint_id="SPR-ATL-8",
        provisioned_role_ids=[f"ROLE-{c}" for c in ("DE", "DS", "PA", "DL", "PO", "PM", "FL", "TL", "CO")],
        memberships=[{"employee_id": e, "role_id": f"ROLE-{r}", "joined_on": "2026-03-02", "is_new_joiner": False}
                     for e, r in ROLE_OF.items()],
        governance=[
            {"id": "AUTH-ATL-PROD-DEPLOY", "approval_type": "PRODUCTION_DEPLOYMENT", "approver_id": KW,
             "approver_role_id": "ROLE-TL", "sla_hours": 12, "reference_id": "SOP-ATL-REL-01",
             "scope": "Production releases of Atlas pipelines and forecast models."},
            {"id": "AUTH-ATL-SUPPLIER", "approval_type": "CROSS_REGION_SUPPLIER_COMMERCIAL", "approver_id": CD,
             "approver_role_id": "ROLE-CO", "sla_hours": 72, "reference_id": "POL-ATL-EXP-02",
             "scope": "Cross-region movement of supplier-commercial (T2) data involving APAC."},
        ],
        integrations=[
            {"source_system": "SHAREPOINT", "mode": "simulated", "simulated_container": "sim://sharepoint/atlas/site",
             "description": "Simulated SharePoint site for Atlas SOPs and policies."},
            {"source_system": "AZURE_DEVOPS", "mode": "mock", "simulated_container": "sim://ado/atlas/project",
             "description": "Mock ADO project 'Atlas'."},
            {"source_system": "TEAMS", "mode": "simulated", "simulated_container": "sim://teams/atlas/kt-channel",
             "description": "Simulated Teams KT channel."},
            {"source_system": "PROJECT_MANIFEST", "mode": "local", "simulated_container": "sim://manifest/atlas/manifest",
             "description": "Atlas manifest and export rules."},
            {"source_system": "PROJECT_KB", "mode": "local", "simulated_container": "sim://kb/atlas/kb",
             "description": "Atlas approved KB."},
        ],
        data_tiers=[
            {"id": "T0", "name": "Public", "description": "Published product catalogue data."},
            {"id": "T1", "name": "Internal", "description": "Inventory levels, forecasts and internal planning data."},
            {"id": "T2", "name": "Supplier-Commercial", "description": "Supplier prices, contract terms and lead-time commitments."},
        ],
        regions=["UK", "EU", "APAC"],
        disclaimer="Synthetic demo project. Fictional data, people and policies.",
    )


def _governance_docs(b: ProjectBuilder) -> None:
    def sop(rid, title, category, resource, purpose, scope, steps, summary, *, owner=KW, approver=None, sla=None,
            classification="INTERNAL", restricted=(), related=()):
        b.add("sops", rid, title=title, system=SHAREPOINT, resource=resource,
              owner_role=f"ROLE-{ROLE_OF[owner]}", owner=owner, classification=classification,
              restricted=restricted, created="2026-03-09", related=related,
              sanitised=summary if resource != "escalation" else None,
              category=category, purpose=purpose, scope=scope, steps=steps, approver_id=approver, sla_hours=sla,
              disclaimer=DOC_DISCLAIMER)

    sop("SOP-ATL-GEN-01", "Atlas Delivery Lifecycle", "lifecycle", "sop.general",
        "Stages for Atlas changes.", "All Atlas components.",
        ["Discovery with planners", "Design review by the Project Architect", "Build and test on sample supplier data",
         "Release under SOP-ATL-REL-01", "Forecast accuracy review after each release"],
        "Atlas changes go through discovery, architecture review, build and test on sample data, Tech Lead-approved release, and a post-release accuracy review.",
        owner=JH)
    sop("SOP-ATL-REL-01", "Atlas Production Release", "release", "sop.release",
        "Release Atlas pipelines and models safely.", "Production forecasts and scorecard.",
        ["Raise a release record with backtest results", "Tech Lead (Kenji Watanabe) approves within 12 hours",
         "Release only after the Monday forecast run has completed", "Compare first forecast against the previous model; roll back if WAPE worsens by more than 3 points"],
        "Releases need a release record with backtests and Tech Lead approval within 12 hours, happen after the Monday run, and roll back if accuracy worsens materially.",
        approver=KW, sla=12, related=("POL-ATL-FC-01",))
    sop("SOP-ATL-ENV-01", "Atlas Non-Production Access", "environment_access", "env.nonprod",
        "Request Atlas dev/test access.", "Dev and test workspaces.",
        ["Request via the service portal", "Tech Lead approves", "Dev uses anonymised sample suppliers only",
         "Reading this SOP does not grant access"],
        "Dev/test access is requested via the portal with Tech Lead approval; dev uses anonymised sample suppliers.")
    sop("SOP-ATL-DQ-01", "Supplier Data-Quality Scorecard Operations", "data_engineering", "sop.engineering",
        "Run and act on the weekly supplier DQ scorecard.", "Supplier ASN and catalogue feeds.",
        ["Scorecard runs Sunday 22:00 UTC", "Suppliers below 85% completeness are flagged to the Product Owner",
         f"Supplier SFTP credentials are rotated via the key named {SUPPLIER_KEY_NAME}; never share it in tickets",
         "Persistent offenders are raised at the monthly supplier review"],
        "The weekly scorecard flags suppliers below 85% completeness to the Product Owner and feeds the monthly supplier review; credentials are handled only through the vault.",
        owner=SK, classification="CONFIDENTIAL", restricted=(SUPPLIER_KEY_NAME,), related=("WIKI-ATL-03",))
    sop("SOP-ATL-ESC-01", "Atlas Escalation Procedure", "escalation", "escalation",
        "Route Atlas blockers.", "All Atlas escalations.",
        ["Technical: Tech Lead Kenji Watanabe", "Supplier data sharing: Compliance Officer Clara Dubois (72-hour SLA)",
         "Delivery: Delivery Lead James Holloway", "Portfolio: Factory Lead Helen Brooks"],
        "Technical issues go to the Tech Lead, supplier data sharing to the Compliance Officer, delivery to the Delivery Lead, and portfolio issues to the Factory Lead.",
        owner=JH)

    def pol(rid, title, resource, statement, reqs, summary, tiers, *, authority=None, approver=None, sla=None, owner=CD):
        b.add("policies", rid, title=title, system=SHAREPOINT, resource=resource,
              owner_role=f"ROLE-{ROLE_OF[owner]}", owner=owner,
              sensitivity="EXPORT_CONTROLLED" if resource == "export.policy" else "STANDARD", created="2026-03-09",
              sanitised=summary, statement=statement, requirements=reqs, applies_to_tiers=list(tiers),
              approval_authority_id=authority, approver_id=approver, sla_hours=sla, disclaimer=DOC_DISCLAIMER)

    pol("POL-ATL-EXP-01", "Atlas Data Classification", "export.policy",
        "Atlas data is T0 Public, T1 Internal or T2 Supplier-Commercial.",
        ["T0 and T1 may move between UK, EU and APAC.", "T2 within one region needs no approval."],
        "Public and internal Atlas data move freely between regions; supplier-commercial data within one region needs no approval.",
        ("T0", "T1", "T2"))
    pol("POL-ATL-EXP-02", "Supplier-Commercial Data and APAC", "export.policy",
        "Supplier-commercial data entering or leaving APAC requires Compliance approval, except EU-origin terms to APAC, which POL-ATL-EXP-03 blocks.",
        ["Aggregate prices to category level where possible.", "Compliance Officer decides within 72 hours."],
        "Supplier-commercial data entering or leaving APAC needs Compliance Officer approval within 72 hours (EU terms to APAC are blocked).",
        ("T2",), authority="AUTH-ATL-SUPPLIER", approver=CD, sla=72)
    pol("POL-ATL-EXP-03", "EU Supplier Contract Restrictions", "export.policy",
        "Contracts with EU suppliers forbid onward transfer of their commercial terms to APAC.",
        ["EU-origin T2 data to APAC is blocked.", "EU to UK supplier-commercial exchange is permitted with encryption."],
        "EU supplier commercial terms may not go to APAC; EU-UK exchange is permitted.",
        ("T2",))
    pol("POL-ATL-FC-01", "Forecast Override Governance", "policy.general",
        "Manual forecast overrides must be logged with a reason and reviewed weekly.",
        ["Overrides above 20% need Product Owner sign-off.", "Override accuracy is reported monthly."],
        "Manual forecast overrides are logged, reviewed weekly and need Product Owner sign-off above 20%.",
        (), owner=IN_)


def _export_rules(b: ProjectBuilder) -> None:
    regions = ["UK", "EU", "APAC"]
    for tier in ("T0", "T1", "T2"):
        for s in regions:
            for d in regions:
                if tier in ("T0", "T1"):
                    out = ("ALLOWED", "POL-ATL-EXP-01", [], None, None, None,
                           f"{'Public' if tier == 'T0' else 'Internal'} Atlas data may move between supported regions.")
                elif s == d:
                    out = ("ALLOWED", "POL-ATL-EXP-01", ["Encrypt at rest"], None, None, None,
                           "Supplier-commercial data staying in its region needs no approval.")
                elif {s, d} == {"UK", "EU"}:
                    out = ("ALLOWED", "POL-ATL-EXP-03", ["Encrypt in transit and at rest"], None, None, None,
                           "UK-EU supplier-commercial exchange is permitted by supplier contracts.")
                elif s == "EU" and d == "APAC":
                    out = ("BLOCKED", "POL-ATL-EXP-03", [], None, None, None,
                           "EU supplier contracts forbid onward transfer of commercial terms to APAC.")
                elif s == "APAC" and d == "EU":
                    out = ("APPROVAL_REQUIRED", "POL-ATL-EXP-02", ["Aggregate prices to category level"],
                           "AUTH-ATL-SUPPLIER", CD, 72,
                           "APAC supplier-commercial data entering the EU needs Compliance approval.")
                else:  # UK<->APAC
                    out = ("APPROVAL_REQUIRED", "POL-ATL-EXP-02", ["Aggregate prices to category level"],
                           "AUTH-ATL-SUPPLIER", CD, 72,
                           f"Supplier-commercial data between {s} and {d} needs Compliance approval (POL-ATL-EXP-02).")
                decision, policy, controls, auth, approver, sla, why = out
                b.add("export_rules", f"EXR-ATL-{tier}-{s}-{d}", title=f"Export rule {tier} {s} to {d}",
                      system=MANIFEST, resource="export.rules", owner_role="ROLE-CO", owner=CD,
                      sensitivity="EXPORT_CONTROLLED", created="2026-03-09",
                      data_tier=tier, source_region=s, target_region=d, decision=decision, policy_id=policy,
                      required_controls=controls, approval_authority_id=auth, approver_id=approver,
                      sla_hours=sla, rationale=why)


def _raci(b: ProjectBuilder) -> None:
    rows = [
        ("Sprint planning", "Plan", JH, [JH, IN_], [KW], [HB]),
        ("Forecast model design", "Design", AB, [MR], [KW, IN_], [JH]),
        ("Supplier feed ingestion", "Build", KW, [SK, RG], [AB], [JH]),
        ("Supplier DQ scorecard", "Operate", KW, [SK], [IN_], [JH]),
        ("Forecast release approval", "Release", KW, [KW], [JH], [IN_]),
        ("Supplier data sharing approval", "Govern", CD, [CD], [KW], [JH, IN_]),
        ("Forecast override review", "Operate", IN_, [IN_], [MR], [JH]),
        ("New joiner onboarding", "People", SA, [KW], [JH], [HB]),
    ]
    for i, (act, phase, a, rs, cs, is_) in enumerate(rows, 1):
        asg = [{"letter": "A", "role_id": f"ROLE-{ROLE_OF[a]}", "employee_id": a}]
        for letter, ppl in (("R", rs), ("C", cs), ("I", is_)):
            asg += [{"letter": letter, "role_id": f"ROLE-{ROLE_OF[e]}", "employee_id": e} for e in ppl]
        b.add("raci", f"RACI-ATL-{i:02d}", title=act, system=MANIFEST, resource="raci", owner_role="ROLE-DL",
              owner=JH, created="2026-03-09", activity=act, phase=phase, assignments=asg)


def _delivery(b: ProjectBuilder) -> None:
    for n, start, end, state, goal in [
        (7, "2026-11-09", "2026-11-27", "PAST", "Supplier DQ scorecard v1 and weekly forecast backtests."),
        (8, "2026-11-30", "2026-12-18", "CURRENT", "Hierarchical reconciliation in production and APAC supplier onboarding."),
    ]:
        b.add("sprints", f"SPR-ATL-{n}", title=f"Atlas Sprint {n}", system=ADO, resource="sprint.calendar",
              owner_role="ROLE-DL", owner=JH, created=start, name=f"Sprint {n}", number=n,
              iteration_path=f"Atlas\\Sprint {n}", start_date=start, end_date=end, state=state, goal=goal)

    def wi(ado, typ, title, state, who, sprint, pts, desc, *, blocked_by=(), reason=None, related=(), prio=2):
        b.add("work_items", f"WI-{ado}", title=title, system=ADO, resource="sprint.items",
              owner_role=f"ROLE-{ROLE_OF[who]}", owner=who, created="2026-11-09" if sprint == 7 else "2026-11-30",
              updated="2026-12-04", related=related, ado_id=ado, type=typ, description=desc, state=state,
              assignee_id=who, sprint_id=f"SPR-ATL-{sprint}", story_points=pts, priority=prio,
              area_path="Atlas\\Forecasting", tags=[], parent_id=None, blocked_by=[f"WI-{x}" for x in blocked_by],
              blocked_reason=reason, acceptance_criteria=[])

    wi(7101, "User Story", "Ingest supplier ASN feed", "Done", SK, 7, 5, "Land advance shipping notices into bronze.", related=("DC-ATL-01",))
    wi(7102, "User Story", "Supplier DQ scorecard v1", "Done", SK, 7, 5, "Weekly completeness and timeliness score per supplier.", related=("SOP-ATL-DQ-01",))
    wi(7103, "Task", "ERP inventory snapshot ingestion", "Done", RG, 7, 3, "Daily stock-on-hand snapshot.", related=("DC-ATL-02",))
    wi(7104, "User Story", "Weekly forecast backtest harness", "Done", MR, 7, 5, "Rolling-origin backtests with WAPE.")
    wi(7105, "Bug", "Duplicate ASN lines on resend", "Done", RG, 7, 2, "Supplier resends create duplicate lines.", related=("INC-ATL-2026-001",), prio=1)
    wi(7106, "User Story", "Hierarchical forecast reconciliation", "In Progress", MR, 8, 8, "Reconcile SKU, category and region forecasts.", related=("ADR-ATL-001",))
    wi(7107, "User Story", "Onboard APAC supplier feeds", "Blocked", SK, 8, 5,
       "Bring APAC supplier lead-time data into the UK planning workspace.",
       reason="Awaiting Compliance approval under POL-ATL-EXP-02 (approver: Clara Dubois, 72-hour SLA).",
       related=("POL-ATL-EXP-02", "EXR-ATL-T2-APAC-UK"), prio=1)
    wi(7108, "User Story", "APAC lead-time features in forecast", "Blocked", MR, 8, 5,
       "Use APAC supplier lead times as forecast features.", blocked_by=(7107,),
       reason="Blocked by #7107.")
    wi(7109, "Task", "Planner report: supplier scorecard tab", "In Progress", RG, 8, 3, "Add scorecard tab to planner report.")
    wi(7110, "Task", "Release reconciliation to production", "New", KW, 8, 2,
       "Release record and approval under SOP-ATL-REL-01.", related=("SOP-ATL-REL-01", "REL-ATL-2026.12.1"))
    wi(7111, "Bug", "Forecast override log missing reason codes", "In Progress", RG, 8, 2,
       "Overrides saved without reason codes violate POL-ATL-FC-01.", related=("POL-ATL-FC-01",))
    wi(7112, "Task", "Document scorecard thresholds", "Done", SK, 8, 1, "Update KB with 85% threshold rationale.", related=("KB-ATL-002",))


def _knowledge(b: ProjectBuilder) -> None:
    def seg(seq, ts, who, kind, text, refs=()):
        return {"seq": seq, "timestamp": ts, "speaker_id": who, "kind": kind, "text": text, "refs": list(refs)}

    b.add("transcripts", "TR-ATL-KT-01", title="KT: Atlas forecasting pipeline", system=TEAMS,
          resource="handover.transcripts", owner_role="ROLE-DS", owner=MR, classification="CONFIDENTIAL",
          created="2026-11-18", related=("WIKI-ATL-02",),
          sanitised="Explains weekly SKU-by-location forecasting, rolling-origin backtests with WAPE, hierarchical reconciliation, and the rule to release only after the Monday run.",
          meeting_date="2026-11-18", duration_minutes=40, participant_ids=[MR, KW, RG], topic="Forecasting pipeline",
          segments=[
              seg(1, "00:00:30", MR, "EXPLANATION", "We forecast weekly demand per SKU and location, using gradient-boosted models per category.", ["WIKI-ATL-02"]),
              seg(2, "00:08:10", MR, "EXPLANATION", "Backtests are rolling-origin over 26 weeks, scored on WAPE.", ["WI-7104"]),
              seg(3, "00:15:20", KW, "GOTCHA", "Never release on a Monday before the weekly run finishes, or planners get a mixed forecast.", ["SOP-ATL-REL-01"]),
              seg(4, "00:22:00", RG, "QUESTION", "Why reconcile instead of forecasting each level separately?"),
              seg(5, "00:22:20", MR, "ANSWER", "Planners need SKU forecasts that add up to category and region totals.", ["ADR-ATL-001"]),
          ])
    b.add("transcripts", "TR-ATL-KT-02", title="KT: Supplier data-quality scorecard", system=TEAMS,
          resource="handover.transcripts.compliance", owner_role="ROLE-DE", owner=SK, classification="CONFIDENTIAL",
          created="2026-11-25", related=("SOP-ATL-DQ-01",),
          sanitised="Covers how the weekly supplier scorecard is computed, the 85% completeness threshold, duplicate ASN resends, and the APAC supplier approval dependency.",
          meeting_date="2026-11-25", duration_minutes=30, participant_ids=[SK, RG, CD], topic="Supplier DQ",
          segments=[
              seg(1, "00:00:20", SK, "EXPLANATION", "The scorecard measures completeness and timeliness of each supplier's ASNs weekly.", ["WIKI-ATL-03"]),
              seg(2, "00:06:00", SK, "GOTCHA", "Suppliers resend ASNs with the same number; dedupe on ASN number plus line number.", ["INC-ATL-2026-001"]),
              seg(3, "00:12:30", CD, "EXPLANATION", "APAC supplier data coming into the UK needs my approval under POL-ATL-EXP-02; allow 72 hours.", ["POL-ATL-EXP-02", "WI-7107"]),
              seg(4, "00:20:00", RG, "QUESTION", "Why 85% as the threshold?"),
              seg(5, "00:20:15", SK, "ANSWER", "Below 85% the forecast error rises sharply in backtests; it's documented in the KB.", ["KB-ATL-002"]),
          ])

    def doc(rid, title, sections, summary, owner, related=()):
        b.add("architecture_docs", rid, title=title, system=ADO, resource="architecture",
              owner_role=f"ROLE-{ROLE_OF[owner]}", owner=owner, created="2026-03-16", related=related,
              sanitised=summary, doc_type="wiki", sections=[{"heading": h, "body": t} for h, t in sections])

    doc("WIKI-ATL-01", "Atlas Architecture Overview",
        [("Flow", "Supplier ASN feed and ERP inventory snapshots land in the UK planning workspace; features feed weekly forecasts; planner reports read gold tables."),
         ("Regions", "Planning workspace in the UK; EU and APAC suppliers send data subject to export rules.")],
        "Supplier and ERP data land in the UK planning workspace, feeding weekly forecasts and planner reports.", AB,
        related=("ADR-ATL-001", "ADR-ATL-002"))
    doc("WIKI-ATL-02", "Forecasting Model",
        [("Model", "Gradient-boosted models per category with calendar, promotion and lead-time features."),
         ("Evaluation", "Rolling-origin backtests over 26 weeks; WAPE is the primary metric.")],
        "Category-level gradient-boosted forecasts evaluated by rolling-origin WAPE backtests.", MR)
    doc("WIKI-ATL-03", "Supplier Data-Quality Scorecard",
        [("Metrics", "Completeness of mandatory ASN fields and timeliness against promised ship dates."),
         ("Threshold", "Suppliers under 85% completeness are flagged.")],
        "Weekly supplier completeness and timeliness metrics with an 85% flag threshold.", SK, related=("SOP-ATL-DQ-01",))

    for n, title, date, ctx, dec, cons, summ in [
        (1, "Hierarchical reconciliation of forecasts", "2026-04-06",
         "Planners need coherent forecasts across SKU, category and region.",
         "Use bottom-up reconciliation with MinT-style adjustment.",
         ["Coherent totals", "Slightly higher compute"], "Chose reconciled hierarchical forecasts so SKU forecasts add up to category and region totals."),
        (2, "Weekly forecast grain", "2026-03-23", "Daily forecasts were too noisy for replenishment.",
         "Forecast at weekly grain per SKU-location.", ["Stable signals", "No intra-week view"],
         "Chose a weekly forecast grain for stability."),
    ]:
        b.add("decision_records", f"ADR-ATL-{n:03d}", title=title, system=ADO, resource="architecture",
              owner_role="ROLE-PA", owner=AB, created=date, sanitised=summ, number=n, status="Accepted",
              decided_on=date, decider_ids=[AB, KW], context=ctx, decision=dec, consequences=cons)

    for rid, kind, title, desc, impact, status, mit, lik in [
        ("RSK-ATL-01", "RISK", "APAC supplier approval delays sprint goal", "Story 7107 awaits POL-ATL-EXP-02 approval (72h).", "MEDIUM", "Open", "Request raised on sprint day 1.", "MEDIUM"),
        ("RSK-ATL-02", "RISK", "Promotion calendar data arrives late", "Marketing calendar updates are manual.", "MEDIUM", "Open", "Freeze calendar Thursday before run.", "MEDIUM"),
        ("RSK-ATL-03", "RISK", "Over-reliance on manual overrides", "High override rates mask model issues.", "LOW", "Open", "Monthly override accuracy review.", "LOW"),
        ("ISS-ATL-01", "ISSUE", "Override reason codes missing", "Bug 7111.", "MEDIUM", "In Progress", "Fix in Sprint 8.", None),
    ]:
        b.add("risks_issues", rid, title=title, system=SHAREPOINT, resource="risks", owner_role="ROLE-DL", owner=JH,
              classification="CONFIDENTIAL", created="2026-11-30", kind=kind, description=desc, likelihood=lik,
              impact=impact, status=status, mitigation=mit, raised_on="2026-11-30")

    for n, title, sev, occ, res, summ_text, root, fix, lessons, summ in [
        (1, "Duplicate ASN lines inflated inbound supply", "SEV3", "2026-11-12T06:00:00Z", "2026-11-12T14:00:00Z",
         "A supplier resend duplicated ASN lines, overstating inbound supply for one week.",
         "Deduplication keyed on ASN number only.", "Dedupe on ASN number plus line number (bug 7105).",
         ["Test with supplier resend scenarios"], "Supplier resends duplicated inbound supply until deduplication included line numbers."),
        (2, "Forecast run overlapped with release", "SEV3", "2026-10-05T07:00:00Z", "2026-10-05T10:00:00Z",
         "A Monday release during the weekly run produced mixed forecasts.",
         "Release not sequenced after the run.", "Rule added to SOP-ATL-REL-01.",
         ["Release after the Monday run"], "A release during the weekly forecast run produced mixed output; releases now wait for the run."),
    ]:
        b.add("incidents", f"INC-ATL-2026-{n:03d}", title=title, system=SHAREPOINT, resource="incidents",
              owner_role="ROLE-DE", owner=SK, classification="CONFIDENTIAL", created=occ[:10], updated=res[:10],
              sanitised=summ, severity=sev, occurred_at=occ, resolved_at=res, summary=summ_text, root_cause=root,
              resolution=fix, lessons=lessons)

    b.add("data_contracts", "DC-ATL-01", title="Supplier ASN feed", system=ADO, resource="data_contracts",
          owner_role="ROLE-DE", owner=SK, classification="CONFIDENTIAL", created="2026-03-16",
          sanitised="Supplier advance shipping notices with ASN, line, SKU, quantity and promised date; deduplicated on ASN plus line.",
          name="Supplier ASN feed", dataset="bronze.supplier_asn", producer="Supplier portal (simulated)",
          consumer="Atlas ingestion", data_tier="T2", region="UK",
          fields=[{"name": n, "type": t, "pii": False, "handling": h} for n, t, h in [
              ("asn_number", "string", "Key"), ("line_number", "int", "Key"), ("sku", "string", "None"),
              ("quantity", "int", "None"), ("unit_price", "decimal", "Supplier-commercial"),
              ("promised_date", "date", "None")]],
          freshness_sla="Daily by 04:00 UTC", quality_checks=["asn_number + line_number unique", "quantity > 0"])
    b.add("data_contracts", "DC-ATL-02", title="ERP inventory snapshot", system=ADO, resource="data_contracts",
          owner_role="ROLE-DE", owner=RG, classification="INTERNAL", created="2026-03-16",
          sanitised="Daily stock-on-hand per SKU and location from the ERP.",
          name="ERP inventory snapshot", dataset="bronze.erp_inventory", producer="ERP (simulated)",
          consumer="Atlas ingestion", data_tier="T1", region="UK",
          fields=[{"name": n, "type": t, "pii": False, "handling": "None"} for n, t in [
              ("sku", "string"), ("location_id", "string"), ("stock_on_hand", "int"), ("snapshot_date", "date")]],
          freshness_sla="Daily by 05:00 UTC", quality_checks=["stock_on_hand >= 0"])

    b.add("releases", "REL-ATL-2026.11.1", title="Atlas release 2026.11.1", system=ADO, resource="releases",
          owner_role="ROLE-TL", owner=KW, created="2026-11-24", version_label="2026.11.1", environment="production",
          status="DEPLOYED", released_on="2026-11-24", change_summary="Supplier DQ scorecard v1 and ASN dedupe fix.",
          work_item_ids=["WI-7102", "WI-7105"], approval_reference_id="SOP-ATL-REL-01", approved_by_id=KW,
          rollback_plan="Disable scorecard job; revert dedupe logic.")
    b.add("releases", "REL-ATL-2026.12.1", title="Atlas release 2026.12.1", system=ADO, resource="releases",
          owner_role="ROLE-TL", owner=KW, created="2026-12-03", version_label="2026.12.1", environment="production",
          status="PENDING_APPROVAL", released_on=None, change_summary="Hierarchical reconciliation.",
          work_item_ids=["WI-7106", "WI-7110"], approval_reference_id="SOP-ATL-REL-01", approved_by_id=None,
          rollback_plan="Revert to unreconciled forecasts.")

    for role, title, items in [
        ("DE", "Day-1 checklist: Atlas Data Engineer", [
            (1, "Read the Atlas lifecycle SOP.", ("SOP-ATL-GEN-01",)), (1, "Request dev access.", ("SOP-ATL-ENV-01",)),
            (2, "Attend the supplier DQ KT.", ("TR-ATL-KT-02",)), (3, "Read the ASN data contract.", ("DC-ATL-01",))]),
        ("DS", "Day-1 checklist: Atlas Data Scientist", [
            (1, "Read the architecture overview.", ("WIKI-ATL-01",)), (2, "Attend the forecasting KT.", ("TR-ATL-KT-01",)),
            (3, "Read the forecast override policy.", ("POL-ATL-FC-01",))]),
    ]:
        rid = f"CHK-ATL-{role}"
        b.add("onboarding_checklists", rid, title=title, system=SHAREPOINT, resource="onboarding.checklists",
              owner_role="ROLE-PM", owner=SA, created="2026-03-16", target_role_id=f"ROLE-{role}",
              items=[{"id": f"{rid}-{i:02d}", "day": d, "text": t, "refs": list(r)} for i, (d, t, r) in enumerate(items, 1)])

    for i, (term, definition) in enumerate([
        ("ASN", "Advance shipping notice sent by a supplier before delivery."),
        ("SKU", "Stock-keeping unit; a distinct purchasable item."),
        ("WAPE", "Weighted absolute percentage error; Atlas's primary forecast accuracy metric."),
        ("Safety stock", "Buffer inventory held against demand and supply variability."),
        ("Lead time", "Time between order placement and receipt."),
        ("Forecast reconciliation", "Adjusting forecasts so lower levels sum to higher levels."),
        ("Supplier scorecard", "Weekly measure of supplier data completeness and timeliness."),
        ("Forecast override", "Manual planner adjustment to a model forecast."),
    ], 1):
        b.add("glossary", f"GLS-ATL-{i:02d}", title=term, system=SHAREPOINT, resource="glossary",
              owner_role="ROLE-PA", owner=AB, created="2026-03-16", term=term, definition=definition, aliases=[])

    for n, q, a, origin, tags, summ in [
        (1, "When can Atlas releases go out?", "After the Monday forecast run completes, with Tech Lead approval within 12 hours under SOP-ATL-REL-01.",
         "INCIDENT_REVIEW", ["release"], "Release after the Monday run with Tech Lead approval within 12 hours."),
        (2, "Why is the supplier scorecard threshold 85%?", "Backtests show forecast error rises sharply when ASN completeness drops below 85%.",
         "KT_SESSION", ["dq"], "Below 85% completeness, forecast error rises sharply."),
        (3, "Can APAC supplier lead times be used in the UK workspace?", "Only after Compliance approval under POL-ATL-EXP-02 (72 hours). EU supplier terms may never go to APAC.",
         "TEAM_QA", ["export"], "APAC supplier data needs POL-ATL-EXP-02 approval; EU terms never go to APAC."),
        (4, "How do I dedupe supplier ASN resends?", "Deduplicate on ASN number plus line number.",
         "INCIDENT_REVIEW", ["ingestion"], "Deduplicate ASNs on ASN number plus line number."),
    ]:
        b.add("kb_entries", f"KB-ATL-{n:03d}", title=q, system=KB, resource="kb.entries", owner_role="ROLE-TL",
              owner=KW, created="2026-11-26", sanitised=summ, question=q, answer=a, origin=origin,
              approved_by_id=KW, approved_on="2026-11-26", tags=tags)
