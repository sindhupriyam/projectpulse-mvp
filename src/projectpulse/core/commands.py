"""``/pulse`` command parsing.

Commands come from the project manifests (``/pulse_project_1`` and so on)
plus the discovery command ``/pulse``. Matching ignores case and surrounding
whitespace, and treats ``-`` as ``_`` (``/PULSE-PROJECT-1`` works). Any text
after a project command is returned as a follow-on question, to run in the
newly selected project.

Parsing only says which project was NAMED. It never grants access: the
facade checks membership before the project becomes active, and on denial it
reveals nothing about the named project, not even whether it exists.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum

from projectpulse.data.repository import KnowledgeRepository

_CMD_RE = re.compile(r"^\s*/([A-Za-z0-9_\-]*)(?:\s+(.*))?$", re.S)


class CommandKind(str, Enum):
    NONE = "NONE"              # not a command; ordinary question
    DISCOVERY = "DISCOVERY"    # /pulse
    SELECT_PROJECT = "SELECT_PROJECT"
    UNKNOWN = "UNKNOWN"        # looks like a command, but isn't one we support


@dataclass(frozen=True)
class ParsedCommand:
    kind: CommandKind
    project_id: str | None = None
    remainder: str = ""


class CommandRouter:
    def __init__(self, repo: KnowledgeRepository):
        self._by_command = {}
        for pid in repo.project_ids():
            cmd = repo.manifest(pid).command.lstrip("/").lower()
            self._by_command[cmd] = pid

    @property
    def project_commands(self) -> dict[str, str]:
        """``/command`` -> project ID, for every configured project (unfiltered)."""
        return {f"/{c}": p for c, p in sorted(self._by_command.items())}

    def parse(self, text: str) -> ParsedCommand:
        m = _CMD_RE.match(text or "")
        if not m:
            return ParsedCommand(CommandKind.NONE, remainder=(text or "").strip())
        name = m.group(1).lower().replace("-", "_")
        remainder = (m.group(2) or "").strip()
        if name == "pulse":
            return ParsedCommand(CommandKind.DISCOVERY, remainder=remainder)
        if name in self._by_command:
            return ParsedCommand(CommandKind.SELECT_PROJECT, self._by_command[name], remainder)
        return ParsedCommand(CommandKind.UNKNOWN, remainder=remainder)
