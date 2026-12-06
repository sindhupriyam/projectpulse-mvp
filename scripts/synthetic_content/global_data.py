"""Global synthetic entities: roles, employees, demo personas, permission matrix.

All names are fictional. The permission matrix is RBAC v0.2. It applies the
approved decisions but awaits final sign-off before Phase 2 enforcement.
"""

from __future__ import annotations

from typing import Any

# --------------------------------------------------------------------------- #
# Roles (11)
# --------------------------------------------------------------------------- #

ROLES: list[tuple[str, str, str, list[str]]] = [
    ("DE", "Data Engineer", "Builds and operates ingestion, transformation and data-quality pipelines.",
     ["Pipeline development", "Data quality rules", "Operational runbooks"]),
    ("DS", "Data Scientist", "Builds features and models, and evaluates and monitors model performance.",
     ["Feature engineering", "Model training and evaluation", "Model monitoring"]),
    ("FSD", "Full Stack Developer", "Builds APIs, services and web front ends.",
     ["API development", "Front-end development", "Automated testing"]),
    ("UX", "UI/UX Developer", "Designs and builds user experiences and accessible interfaces.",
     ["User research", "Interaction design", "Accessibility"]),
    ("PA", "Project Architect", "Owns solution architecture, design decisions and non-functional requirements.",
     ["Solution architecture", "Architecture decision records", "Design reviews"]),
    ("DL", "Delivery Lead", "Plans and tracks delivery, risks, dependencies and stakeholder communication.",
     ["Sprint planning", "Risk and issue management", "Status reporting"]),
    ("PO", "Product Owner", "Owns the product backlog, priorities and business outcomes.",
     ["Backlog prioritisation", "Acceptance of work", "Stakeholder alignment"]),
    ("PM", "People Manager", "Supports direct reports' onboarding, growth and wellbeing.",
     ["Onboarding support", "Readiness follow-up", "Career development"]),
    ("FL", "Factory Lead", "Oversees delivery health across the projects they are authorised for.",
     ["Portfolio health", "Capacity and escalation oversight"]),
    ("TL", "Tech Lead", "Technical authority for the team: production deployment approvals and technical knowledge validation.",
     ["Production deployment approval", "Technical knowledge validation", "Code and design quality"]),
    ("CO", "Compliance Officer", "Approval authority for cross-border data exchange and data-handling compliance.",
     ["Cross-border transfer approval", "Data-handling compliance", "Policy interpretation"]),
]


def roles() -> list[dict[str, Any]]:
    return [
        {"id": f"ROLE-{code}", "code": code, "name": name, "description": desc,
         "responsibilities": resp, "synthetic": True}
        for code, name, desc, resp in ROLES
    ]


# --------------------------------------------------------------------------- #
# Employees (global directory, fictional)
# --------------------------------------------------------------------------- #

# id suffix, display name, job title, role code, location, region, manager suffix
EMPLOYEES: list[tuple[str, str, str, str, str, str, str | None]] = [
    # Phoenix
    ("KARTHIK-S", "Karthik S.", "Data Engineer (new joiner)", "DE", "Bengaluru", "IN", "DANIEL-OKAFOR"),
    ("PRIYA-NAIR", "Priya Nair", "Senior Data Engineer", "DE", "Bengaluru", "IN", "DANIEL-OKAFOR"),
    ("RAHUL-SHARMA", "Rahul Sharma", "Lead Data Scientist", "DS", "Pune", "IN", "DANIEL-OKAFOR"),
    ("VIKRAM-MENON", "Vikram Menon", "Tech Lead, Data and ML", "TL", "Bengaluru", "IN", None),
    ("ANANYA-RAO", "Ananya Rao", "Compliance Officer, Data Exchange", "CO", "London", "UK", None),
    ("MEERA-IYER", "Meera Iyer", "Project Architect", "PA", "Bengaluru", "IN", None),
    ("ARJUN-DESAI", "Arjun Desai", "Delivery Lead", "DL", "Pune", "IN", None),
    ("SOFIA-ALMEIDA", "Sofia Almeida", "Product Owner, Retention Analytics", "PO", "Lisbon", "EU", None),
    ("DANIEL-OKAFOR", "Daniel Okafor", "Engineering People Manager", "PM", "London", "UK", None),
    ("HELEN-BROOKS", "Helen Brooks", "Factory Lead, Analytics Delivery", "FL", "Manchester", "UK", None),
    ("TOM-WHITAKER", "Tom Whitaker", "Full Stack Developer", "FSD", "London", "UK", None),
    ("LENA-FISCHER", "Lena Fischer", "UI/UX Developer", "UX", "Berlin", "EU", None),
    ("NIKHIL-JOSHI", "Nikhil Joshi", "Data Engineer", "DE", "Pune", "IN", "DANIEL-OKAFOR"),
    ("FATIMA-ZAHRA", "Fatima Zahra", "Data Scientist (MLOps)", "DS", "Amsterdam", "EU", "DANIEL-OKAFOR"),
    ("OLIVER-GRANT", "Oliver Grant", "Data Engineer", "DE", "Dublin", "EU", "DANIEL-OKAFOR"),
    ("CHEN-WEI", "Chen Wei", "Data Scientist", "DS", "Bengaluru", "IN", "DANIEL-OKAFOR"),
    ("GRACE-MENSAH", "Grace Mensah", "Full Stack Developer", "FSD", "London", "UK", None),
    ("RAVI-KULKARNI", "Ravi Kulkarni", "Platform Data Engineer", "DE", "Bengaluru", "IN", "DANIEL-OKAFOR"),
    # Atlas (Helen Brooks is also authorised here)
    ("SIOBHAN-KELLY", "Siobhan Kelly", "Data Engineer", "DE", "Dublin", "EU", "SAMUEL-ADEYEMI"),
    ("ROHAN-GUPTA", "Rohan Gupta", "Data Engineer", "DE", "Pune", "IN", "SAMUEL-ADEYEMI"),
    ("MATEO-ROSSI", "Mateo Rossi", "Data Scientist, Forecasting", "DS", "Milan", "EU", "SAMUEL-ADEYEMI"),
    ("AISHA-BELLO", "Aisha Bello", "Project Architect", "PA", "London", "UK", None),
    ("JAMES-HOLLOWAY", "James Holloway", "Delivery Lead", "DL", "Bristol", "UK", None),
    ("INGRID-NILSEN", "Ingrid Nilsen", "Product Owner, Supply Planning", "PO", "Copenhagen", "EU", None),
    ("SAMUEL-ADEYEMI", "Samuel Adeyemi", "Engineering People Manager", "PM", "London", "UK", None),
    ("KENJI-WATANABE", "Kenji Watanabe", "Tech Lead, Forecasting Platform", "TL", "Singapore", "APAC", None),
    ("CLARA-DUBOIS", "Clara Dubois", "Compliance Officer, Supplier Data", "CO", "Lyon", "EU", None),
    # Orion
    ("MARCUS-LINDQVIST", "Marcus Lindqvist", "Factory Lead, Digital Services", "FL", "Stockholm", "EU", None),
    ("ELENA-PETROVA", "Elena Petrova", "Senior Full Stack Developer", "FSD", "Leeds", "UK", "AMARA-NWOSU"),
    ("DIEGO-FERNANDEZ", "Diego Fernandez", "Full Stack Developer", "FSD", "Toronto", "NA", "AMARA-NWOSU"),
    ("HANNAH-COLE", "Hannah Cole", "UI/UX Developer", "UX", "Leeds", "UK", "AMARA-NWOSU"),
    ("YUSUF-DEMIR", "Yusuf Demir", "Project Architect", "PA", "London", "UK", None),
    ("LAURA-BIANCHI", "Laura Bianchi", "Delivery Lead", "DL", "Leeds", "UK", None),
    ("PEDRO-SANTOS", "Pedro Santos", "Product Owner, Field Service", "PO", "Toronto", "NA", None),
    ("AMARA-NWOSU", "Amara Nwosu", "Engineering People Manager", "PM", "Leeds", "UK", None),
    ("LIAM-OCONNOR", "Liam O'Connor", "Tech Lead, Field Service Portal", "TL", "Leeds", "UK", None),
    ("ZARA-AHMED", "Zara Ahmed", "Compliance Officer, Customer Data", "CO", "London", "UK", None),
]


def employees() -> list[dict[str, Any]]:
    return [
        {"id": f"EMP-{sid}", "display_name": name, "job_title": title,
         "primary_role_id": f"ROLE-{role}", "location": loc, "region": region,
         "manager_id": f"EMP-{mgr}" if mgr else None, "synthetic": True}
        for sid, name, title, role, loc, region, mgr in EMPLOYEES
    ]


# --------------------------------------------------------------------------- #
# Demo personas: one per provisioned role per project (simulated logins)
# --------------------------------------------------------------------------- #

PERSONAS: dict[str, tuple[str, dict[str, str]]] = {
    "PRJ-PHX": ("PHX", {
        "DE": "KARTHIK-S", "DS": "RAHUL-SHARMA", "FSD": "TOM-WHITAKER", "UX": "LENA-FISCHER",
        "PA": "MEERA-IYER", "DL": "ARJUN-DESAI", "PO": "SOFIA-ALMEIDA", "PM": "DANIEL-OKAFOR",
        "FL": "HELEN-BROOKS", "TL": "VIKRAM-MENON", "CO": "ANANYA-RAO",
    }),
    "PRJ-ATL": ("ATL", {
        "DE": "SIOBHAN-KELLY", "DS": "MATEO-ROSSI", "PA": "AISHA-BELLO", "DL": "JAMES-HOLLOWAY",
        "PO": "INGRID-NILSEN", "PM": "SAMUEL-ADEYEMI", "FL": "HELEN-BROOKS",
        "TL": "KENJI-WATANABE", "CO": "CLARA-DUBOIS",
    }),
    "PRJ-ORN": ("ORN", {
        "FSD": "ELENA-PETROVA", "UX": "HANNAH-COLE", "PA": "YUSUF-DEMIR", "DL": "LAURA-BIANCHI",
        "PO": "PEDRO-SANTOS", "PM": "AMARA-NWOSU", "FL": "MARCUS-LINDQVIST",
        "TL": "LIAM-OCONNOR", "CO": "ZARA-AHMED",
    }),
}

_ROLE_NAME = {code: name for code, name, _d, _r in ROLES}
_EMP_NAME = {sid: name for sid, name, *_rest in EMPLOYEES}


def personas() -> list[dict[str, Any]]:
    out = []
    for project_id, (short, mapping) in PERSONAS.items():
        for role, emp in mapping.items():
            out.append({
                "id": f"PER-{short}-{role}",
                "employee_id": f"EMP-{emp}",
                "project_id": project_id,
                "role_id": f"ROLE-{role}",
                "label": f"{_EMP_NAME[emp]}, {_ROLE_NAME[role]} ({short})",
                "is_default": project_id == "PRJ-PHX" and role == "DE",
                "synthetic": True,
            })
    return out


# --------------------------------------------------------------------------- #
# Permission matrix (RBAC v0.2)
# --------------------------------------------------------------------------- #

_A = {
    "RF": "read_full", "RS": "read_summary", "RO": "read_own", "RD": "read_direct_reports",
    "RA": "read_aggregate", "EX": "execute_check", "RQ": "request_approval", "AP": "approve",
    "KG": "submit_knowledge_gap", "AK": "approve_kb_update", "TQ": "take_quiz",
    "UO": "update_own_onboarding_progress",
}


def _g(**grants: str) -> dict[str, list[str]]:
    return {f"ROLE-{role}": [_A[c] for c in codes.split()] for role, codes in grants.items()}


ALL_RF = {r: "RF" for r, *_ in ROLES}

PRINCIPLES = [
    "Deny by default: a role not listed for a resource has no access.",
    "Project-scoped: a grant applies only on projects where the persona holds a membership with that role on a provisioned role. Role membership alone never grants project access.",
    "Reading guidance is not access: reading an environment-access SOP does not grant environment access.",
    "Checking is not approving: execute_check on export never grants, implies or records transfer approval.",
    "Summary-level access is served only from separately authorised, pre-sanitised Summary records or allow-listed structured fields. Restricted raw documents are never retrieved and summarised by an LLM for a user without read_full.",
    "Aggregate access exposes counts and statuses only. Never document text, transcripts, individual quiz results or detailed work items.",
    "Individual results (quiz, onboarding progress) are visible to the individual and their authorised People Manager. Leads see aggregates only.",
    "Action permissions are independent of read permissions: requesting approval never grants approval, and no read permission grants deployment or data-transfer authority.",
    "Taking the quiz (take_quiz) is separate from reading individual or aggregate quiz results.",
    "Updating onboarding progress (update_own_onboarding_progress) applies only to the caller's own checklist and is never implied by a read permission.",
    "Record-level restrictions (access.allowed_role_ids, classification) can only narrow a resource grant, never widen it. Approved runtime knowledge entries inherit the readers of their restricted source records.",
]

# (id, category, description, strategy, summary_fields, grants, notes)
RESOURCES: list[tuple[str, str, str, str, list[str], dict[str, list[str]], list[str]]] = [
    # --- A. Navigator ---
    ("project.overview", "navigator", "Project manifest: purpose, team, governance authorities, lifecycle.",
     "NONE", [], _g(**ALL_RF), []),
    ("sop.general", "navigator", "General SOPs: SDLC/lifecycle, branching and code review, onboarding.",
     "SUMMARY_RECORD", [],
     _g(DE="RF", DS="RF", FSD="RF", UX="RF", PA="RF", DL="RF", TL="RF", PO="RS", PM="RS", FL="RS", CO="RS"), []),
    ("sop.engineering", "navigator", "Engineering operations SOPs: ingestion, data quality, ML lifecycle, incidents.",
     "SUMMARY_RECORD", [],
     _g(DE="RF", DS="RF", FSD="RF", PA="RF", TL="RF", DL="RS"), []),
    ("sop.release", "navigator", "Release SOP (e.g. SOP-REL-04 production deployment approval).",
     "SUMMARY_RECORD", [],
     _g(DE="RF", DS="RF", FSD="RF", PA="RF", DL="RF", TL="RF", UX="RS", PO="RS", FL="RS", CO="RS"), []),
    ("env.nonprod", "navigator", "Guidance for requesting dev/test environment access.",
     "SUMMARY_RECORD", [],
     _g(DE="RF", DS="RF", FSD="RF", UX="RF", PA="RF", DL="RF", TL="RF", PO="RS"),
     ["Reading this guidance does not grant environment access; access is provisioned via the documented request process."]),
    ("env.prod", "navigator", "Guidance for production access and break-glass procedure.",
     "SUMMARY_RECORD", [],
     _g(DE="RF", FSD="RF", PA="RF", DL="RF", TL="RF", DS="RS"),
     ["Reading this guidance does not grant production access."]),
    ("sop.data_handling", "navigator", "Restricted data-handling SOPs (PII, tokenisation operations).",
     "SUMMARY_RECORD", [],
     _g(DE="RF", DS="RF", PA="RF", TL="RF", CO="RF", DL="RS"), []),
    ("raci", "navigator", "RACI matrix for project activities.", "NONE", [], _g(**ALL_RF), []),
    ("escalation", "navigator", "Escalation paths and approver contacts.", "NONE", [], _g(**ALL_RF), []),
    ("architecture", "navigator", "Architecture wiki pages and architecture decision records.",
     "SUMMARY_RECORD", [],
     _g(DE="RF", DS="RF", FSD="RF", PA="RF", DL="RF", TL="RF", UX="RS", PO="RS", CO="RS"), []),
    ("architecture.restricted", "navigator", "Restricted architecture pages (e.g. PII tokenisation internals).",
     "SUMMARY_RECORD", [],
     _g(DE="RF", PA="RF", TL="RF", CO="RF", DS="RS", DL="RS"), []),
    ("glossary", "navigator", "Business and technical glossary.", "NONE", [], _g(**ALL_RF), []),
    ("data_contracts", "navigator", "Data contracts including PII field inventories.",
     "SUMMARY_RECORD", [],
     _g(DE="RF", DS="RF", PA="RF", TL="RF", CO="RF", FSD="RS", DL="RS"), []),
    ("incidents", "navigator", "Post-incident reviews.",
     "SUMMARY_RECORD", [],
     _g(DE="RF", DS="RF", FSD="RF", PA="RF", DL="RF", TL="RF", PO="RS", CO="RS", FL="RA"), []),
    ("risks", "navigator", "Risk and issue register.",
     "FIELD_ALLOWLIST", ["id", "kind", "title", "status", "impact"],
     _g(PA="RF", DL="RF", TL="RF", PO="RF", CO="RF", DE="RS", DS="RS", FSD="RS", UX="RS", FL="RA"), []),
    ("releases", "navigator", "Release and deployment records.",
     "FIELD_ALLOWLIST", ["id", "version_label", "environment", "status", "released_on"],
     _g(DE="RF", DS="RF", FSD="RF", PA="RF", DL="RF", TL="RF", PO="RS", CO="RS", FL="RA"), []),
    ("deployment.approval", "governance", "Production deployment approval workflow (SOP-REL-04 style).",
     "NONE", [],
     _g(DE="RQ", DS="RQ", FSD="RQ", DL="RQ", TL="AP"),
     ["Only the Tech Lead named in the project's approval authority may approve a production deployment."]),
    ("policy.general", "governance", "Non-export governance policies (security, model governance, retention).",
     "SUMMARY_RECORD", [],
     _g(DE="RF", DS="RF", FSD="RF", UX="RF", PA="RF", DL="RF", TL="RF", CO="RF", PO="RS", PM="RS", FL="RS"), []),
    # --- B. Export gatekeeper ---
    ("export.check", "export", "Run a deterministic data-exchange check (tier, source region, target region).",
     "NONE", [],
     _g(DE="EX", DS="EX", FSD="EX", PA="EX", DL="EX", PO="EX", TL="EX", CO="EX"),
     ["Running a check never grants, implies or records approval of a transfer."]),
    ("export.policy", "export", "Export and data-exchange policy text and the approval-request SOP.",
     "SUMMARY_RECORD", [],
     _g(DE="RF", DS="RF", PA="RF", DL="RF", TL="RF", CO="RF", FSD="RS", PO="RS"), []),
    ("export.rules", "export", "The explicit tier x region export rule matrix.",
     "FIELD_ALLOWLIST", ["data_tier", "source_region", "target_region", "decision", "policy_id"],
     _g(PA="RF", TL="RF", CO="RF", DE="RS", DS="RS", DL="RS"), []),
    ("export.approval", "export", "Cross-border transfer approval workflow.",
     "NONE", [],
     _g(DE="RQ", DS="RQ", DL="RQ", TL="RQ", CO="AP"),
     ["Only the Compliance Officer named in the approval authority may approve. Product Owners may check but neither request nor approve."]),
    # --- C. Sprint Pulse ---
    ("sprint.calendar", "sprint", "Sprint/iteration definitions and goals.",
     "FIELD_ALLOWLIST", ["name", "number", "start_date", "end_date", "state"],
     _g(DE="RF", DS="RF", FSD="RF", UX="RF", PA="RF", DL="RF", PO="RF", TL="RF", PM="RS", CO="RS", FL="RA"), []),
    ("sprint.items", "sprint", "Sprint work items: titles, states, owners, descriptions.",
     "FIELD_ALLOWLIST", ["id", "ado_id", "type", "title", "state", "sprint_id"],
     _g(DE="RF", DS="RF", FSD="RF", UX="RF", PA="RF", DL="RF", PO="RF", TL="RF", PM="RS", CO="RS", FL="RA"), []),
    ("sprint.points", "sprint", "Story points, velocity and sprint progress.",
     "NONE", [],
     _g(DE="RF", DS="RF", FSD="RF", UX="RF", PA="RF", DL="RF", PO="RF", TL="RF", FL="RA"), []),
    ("sprint.blockers", "sprint", "Blockers and dependency chains.",
     "FIELD_ALLOWLIST", ["ado_id", "title", "state", "blocked_by"],
     _g(DE="RF", DS="RF", FSD="RF", UX="RF", PA="RF", DL="RF", PO="RF", TL="RF", PM="RS", CO="RS", FL="RA"),
     ["People Manager summary = team-level blockers without policy or technical detail."]),
    ("sprint.workload", "sprint", "Workload grouped by assignee.",
     "NONE", [],
     _g(DE="RO", DS="RO", FSD="RO", UX="RO", PA="RA", DL="RF", PO="RF", TL="RF", PM="RD", FL="RA"), []),
    # --- D. Handover ---
    ("handover.transcripts", "handover", "Raw synthetic Teams KT transcripts (general engineering topics).",
     "SUMMARY_RECORD", [],
     _g(DE="RF", DS="RF", PA="RF", DL="RF", TL="RF", FSD="RS"), []),
    ("handover.transcripts.compliance", "handover",
     "KT transcripts flagged as compliance-relevant (export, PII handling). Separately authorised so the Compliance Officer can read their summaries without access to every transcript.",
     "SUMMARY_RECORD", [],
     _g(DE="RF", DS="RF", PA="RF", DL="RF", TL="RF", FSD="RS", CO="RS"),
     ["Compliance Officer access is summary-only and limited to transcripts on this resource."]),
    ("handover.walkthrough", "handover", "Generated architecture walkthroughs and pipeline gotchas (Phase 6).",
     "SUMMARY_RECORD", [],
     _g(DE="RF", DS="RF", FSD="RF", PA="RF", DL="RF", TL="RF", UX="RS", PO="RS"), []),
    ("onboarding.checklists", "handover", "Day-1 onboarding checklist templates.",
     "NONE", [],
     _g(DE="RF", DS="RF", FSD="RF", UX="RF", PA="RF", DL="RF", PO="RF", TL="RF", CO="RF", PM="RF"), []),
    ("onboarding.progress", "handover", "Individual onboarding progress (PERSONAL).",
     "NONE", [],
     _g(DE="RO UO", DS="RO UO", FSD="RO UO", UX="RO UO", PA="RO UO", PO="RO UO", CO="RO UO", DL="RO UO RA",
        TL="RO UO RA", PM="RD"),
     ["update_own_onboarding_progress (v1.1, approved in Phase 6): an explicit, confirmed update of ONE item of the caller's OWN checklist. It never applies to another employee; People Managers can view direct reports' progress but not change it."]),
    ("handover.quiz", "handover", "Three-question readiness quiz.",
     "NONE", [], _g(DE="TQ", DS="TQ", FSD="TQ", UX="TQ"), []),
    ("handover.quiz_results", "handover", "Readiness quiz results (PERSONAL).",
     "NONE", [],
     _g(DE="RO", DS="RO", FSD="RO", UX="RO", PM="RD", TL="RA", DL="RA", PA="RA"),
     ["Leads see aggregate readiness only; individual results go to the employee and their authorised People Manager."]),
    ("knowledge_gap", "handover", "Knowledge-gap pings to the Tech Lead and their approved summaries.",
     "SUMMARY_RECORD", [],
     _g(DE="KG", DS="KG", FSD="KG", UX="KG", PA="KG RA", TL="RF", PM="RS", DL="RA"),
     ["Project Architect and Delivery Lead see aggregate knowledge-gap statistics only."]),
    ("kb.entries", "handover", "Approved knowledge-base entries.",
     "SUMMARY_RECORD", [],
     _g(DE="RF", DS="RF", FSD="RF", UX="RF", PA="RF", DL="RF", TL="RF AK", PO="RS", PM="RS", CO="RS"),
     ["Only the Tech Lead may approve a knowledge-base update."]),
    # --- X. Cross-cutting ---
    ("portfolio.aggregate", "portfolio", "Cross-project aggregate health (counts and statuses only).",
     "NONE", [], _g(FL="RA"),
     ["Only across projects where the Factory Lead holds an explicit membership. Never exposes documents, transcripts, individual results or detailed work items."]),
]


def permission_matrix() -> list[dict[str, Any]]:
    return [{
        "version": "1.1",
        "status": "APPROVED",
        "principles": PRINCIPLES,
        "resources": [
            {"id": rid, "category": cat, "description": desc, "summary_strategy": strat,
             "summary_fields": fields, "grants": grants, "notes": notes}
            for rid, cat, desc, strat, fields, grants, notes in RESOURCES
        ],
        "synthetic": True,
    }]
