"""Helper command menu model and example questions (Phase 7).

Framework-independent. The command list comes ONLY from
``PulseSession.command_catalogue()`` (the backend's membership- and
role-filtered ``/pulse`` discovery), so the menu never shows a project the
persona cannot open, and never invents commands: ``/pulse`` plus the
configured ``/pulse_project_n`` commands are the whole registry.

The four capabilities are features of the skill, not separate commands. Their
example questions are shown under a project command, and only for the
capabilities the backend says this role is granted there.
"""

from __future__ import annotations

from dataclasses import dataclass

EXPORT_EXAMPLES = (
    "Can I transfer Tier 3 data from EU to India?",
    "Can I send T0 data from EU to IN?",
    "Is moving Tier 3 data from EU to US allowed?",
    "Can I send PII from EU to IN?",
)
NAVIGATOR_EXAMPLES = (
    "What is the process for deploying to production?",
    "Who approves production deployments?",
    "Who is accountable for data quality?",
    "Who should I consult about feature engineering?",
    "What are my responsibilities?",
    "How do I request access to the test environment?",
    "What happens when a deployment fails?",
    "What does SOP-REL-04 say?",
    "What is the escalation process?",
    "Where does the feature store live?",
)
OTHER_EXAMPLES = ("/pulse", "What is blocking Sprint 14?")
SPRINT_EXAMPLES = (
    "How is the current sprint progressing?",
    "Why is Rahul's work blocked?",
    "What is blocking ADO #4018?",
    "What is Priya currently working on?",
    "What should the Data Engineering team resolve first?",
    "What are my current tasks?",
    "What dependencies exist between Data Engineering and Data Science?",
    "Compare Sprint 13 and Sprint 14",
    "Which projects have blocked work?",
)
HANDOVER_EXAMPLES = (
    "I am new to this project. Where should I start?",
    "Prepare me for my first KT session",
    "Generate my Day-1 checklist",
    "Explain the data pipeline architecture",
    "What technical gotchas should I know?",
    "Summarise the relevant KT sessions",
    "Give me a readiness quiz",
    "Show my onboarding progress",
    "Show my direct reports' onboarding progress",
    "What knowledge gaps remain unresolved?",
    "After the quarterly tokenisation salt rotation, how do we keep historical customer tokens in the IN feature "
    "store joinable without re-identifying anyone outside the EU?",
)
#: Stable global order (unchanged since Phase 6): widget keys ``ex-<index>`` keep their meaning.
EXAMPLES = (OTHER_EXAMPLES[:1] + EXPORT_EXAMPLES + NAVIGATOR_EXAMPLES + OTHER_EXAMPLES[1:] + SPRINT_EXAMPLES
            + HANDOVER_EXAMPLES)

CAPABILITY_EXAMPLES = {
    "navigator": ("Navigator examples", NAVIGATOR_EXAMPLES),
    "export": ("Export Gatekeeper examples", EXPORT_EXAMPLES),
    "sprint": ("Sprint Pulse examples (mock ADO)", SPRINT_EXAMPLES + OTHER_EXAMPLES[1:]),
    "handover": ("Handover & onboarding examples", HANDOVER_EXAMPLES),
}
#: Short, role-neutral starter questions for the empty conversation, one per capability.
SUGGESTIONS = {
    "navigator": "Who approves production deployments?",
    "sprint": "How is the current sprint progressing?",
    "export": "Can I transfer Tier 3 data from EU to India?",
    "handover": "I am new to this project. Where should I start?",
}
SUGGESTION_ORDER = ("handover", "navigator", "sprint", "export")

PULSE_DESCRIPTION = ("Access project-specific knowledge, governance, sprint intelligence and personalised "
                     "onboarding.")


@dataclass(frozen=True)
class HelperCommand:
    command: str
    kind: str                     # DISCOVERY | PROJECT
    title: str
    short: str
    icon: str
    description: str
    how_to_use: tuple[str, ...]
    what_it_does: tuple[str, ...]
    capabilities: tuple[dict, ...]
    project_id: str | None = None

    @property
    def search_text(self) -> str:
        return " ".join((self.command, self.title, self.short, self.description)).lower()


def build_commands(catalogue: dict) -> list[HelperCommand]:
    """Helper entries for exactly the commands the backend returned (already authorised)."""
    out: list[HelperCommand] = []
    entries = catalogue.get("commands") or []
    projects = sorted((e for e in entries if e["kind"] == "PROJECT"), key=lambda e: e["command"])
    for e in entries:
        if e["kind"] != "DISCOVERY":
            continue
        names = ", ".join(p["command"] for p in projects) or "none"
        out.append(HelperCommand(
            command="/pulse", kind="DISCOVERY", title="ProjectPulse", short="Projects, governance, sprints, onboarding",
            icon=":material/bolt:", description=PULSE_DESCRIPTION,
            how_to_use=("Run /pulse to list the projects your current persona may open.",
                        "Then choose a project command, optionally followed by a question.",
                        f"Your project commands: {names}."),
            what_it_does=("Shows each authorised project with your role there and the capabilities that role can use.",
                          "Lists only projects you are a member of; nothing else is revealed."),
            capabilities=()))
    for e in projects:
        caps = tuple(e.get("capabilities") or ())
        short_name = e["name"].split(":")[0]
        out.append(HelperCommand(
            command=e["command"], kind="PROJECT", title=short_name, short=e["name"], icon=":material/folder_open:",
            description=f"{e['name']}. You work on this project as {e['role']}.",
            how_to_use=(f"Activate {e['command']} to make {short_name} the active project.",
                        f"Or type {e['command']} followed by a question to ask it in that project.",
                        "Click an example below to send it in this project."),
            what_it_does=tuple(f"{c['title']}: {c['description']}" for c in caps)
            or ("No capabilities are available to your role on this project.",),
            capabilities=caps, project_id=e["project_id"]))
    return out


def filter_commands(commands: list[HelperCommand], query: str) -> list[HelperCommand]:
    """'Type / to filter': matches the command, project name or description (a leading '/' is optional)."""
    q = " ".join((query or "").strip().lower().split())
    if not q or q == "/":
        return list(commands)
    bare = q.lstrip("/")
    return [c for c in commands if q in c.search_text or bare in c.search_text.replace("/", " ")
            or c.command.lstrip("/").startswith(bare)]


def examples_for(command: HelperCommand) -> list[tuple[str, tuple[str, ...]]]:
    """(group title, questions) for the capabilities this role has on the command's project."""
    if command.kind == "DISCOVERY":
        return []
    keys = [c["key"] for c in command.capabilities]
    return [CAPABILITY_EXAMPLES[k] for k in ("navigator", "export", "sprint", "handover") if k in keys]


def suggestions(catalogue: dict, project_id: str | None, limit: int = 4) -> list[str]:
    """Role-appropriate starter questions for the active project (capability-filtered by the backend)."""
    entry = next((e for e in catalogue.get("commands") or [] if e.get("project_id") == project_id), None)
    if not entry:
        return []
    keys = {c["key"] for c in entry.get("capabilities") or ()}
    return [SUGGESTIONS[k] for k in SUGGESTION_ORDER if k in keys][:limit]


def question_for(command: HelperCommand, question: str, active_project_id: str | None) -> str:
    """Send an example in the command's project: plain if already active, else prefixed with the command."""
    if command.project_id and command.project_id != active_project_id:
        return f"{command.command} {question}"
    return question
