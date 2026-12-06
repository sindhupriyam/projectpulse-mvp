"""Conversation history, search and favourites for the Phase 7 shell.

Framework-independent (no Streamlit import), so it is unit-tested directly.

Isolation rules (docs/ui_design_spec.md §8):

* Each ``Conversation`` owns ONE ``PulseSession`` with its own session ID, bound
  to one persona. Its scope is (persona, the session's active project).
* Listing, searching and favourites only ever cover the CURRENT persona's
  conversations in the CURRENT project. Other personas' conversations are never
  returned, searched or opened (``open`` refuses them).
* Nothing is persisted: the store lives in one browser session's memory.
* The store never answers questions itself; ``ask`` delegates to the
  conversation's ``PulseSession`` (and so to ``PulseSkill.handle``).
"""

from __future__ import annotations

import itertools
from dataclasses import dataclass, field
from typing import Callable

TITLE_MAX = 60
NEW_CHAT_TITLE = "New chat"


@dataclass
class Conversation:
    conv_id: str
    persona_id: str
    session: object                      # PulseSession
    order: int = 0                       # last-activity sequence (higher = more recent)
    favourite: bool = False
    notice: tuple | None = None          # (status, message) from the last explicit action
    quiz_feedback: tuple | None = None   # (quiz_result, citation IDs)
    submitted_forms: set = field(default_factory=set)   # one-shot forms already submitted (rerun-safe)

    @property
    def project_id(self) -> str | None:
        return self.session.active_project_id

    def turns(self) -> tuple:
        return self.session.history()

    @property
    def is_empty(self) -> bool:
        return not self.turns()

    @property
    def title(self) -> str:
        turns = self.turns()
        if not turns:
            return NEW_CHAT_TITLE
        text = next((t.text for t in turns if not t.text.lstrip().startswith("/")), turns[0].text)
        text = " ".join(text.split())
        return text if len(text) <= TITLE_MAX else text[: TITLE_MAX - 1].rstrip() + "…"

    def matches(self, query: str) -> bool:
        """Case-insensitive match on the title and on this conversation's own questions."""
        q = " ".join((query or "").lower().split())
        if not q:
            return True
        return q in self.title.lower() or any(q in " ".join(t.text.lower().split()) for t in self.turns())


@dataclass
class ConversationStore:
    """All conversations of one browser session; only the current persona's are ever exposed."""

    session_factory: Callable[[str, str], object]   # (persona_id, session_id) -> PulseSession
    persona_id: str
    id_prefix: str = "ui"
    _conversations: dict[str, Conversation] = field(default_factory=dict)
    _current: dict[str, str] = field(default_factory=dict)        # persona -> current conversation ID
    _ids: itertools.count = field(default_factory=lambda: itertools.count(1))
    _clock: itertools.count = field(default_factory=lambda: itertools.count(1))

    # -- current ------------------------------------------------------------ #

    @property
    def current(self) -> Conversation:
        cid = self._current.get(self.persona_id)
        conv = self._conversations.get(cid) if cid else None
        if conv is None or conv.persona_id != self.persona_id:
            conv = self._create()
        return conv

    @property
    def project_id(self) -> str | None:
        return self.current.project_id

    # -- lifecycle ----------------------------------------------------------- #

    def _create(self) -> Conversation:
        n = next(self._ids)
        cid = f"c{n}"
        session = self.session_factory(self.persona_id, f"{self.id_prefix}-{cid}")
        conv = Conversation(cid, self.persona_id, session, order=next(self._clock))
        self._conversations[cid] = conv
        self._current[self.persona_id] = cid
        return conv

    def new_chat(self) -> Conversation:
        """Start a new chat in the current project (the current one is reused while still empty)."""
        cur = self.current
        if cur.is_empty:
            return cur
        project = cur.project_id
        conv = self._create()
        if project and conv.project_id != project:
            conv.session.select_project(project)
        return conv

    def open(self, conv_id: str) -> bool:
        """Open a conversation of the CURRENT persona only."""
        conv = self._conversations.get(conv_id)
        if conv is None or conv.persona_id != self.persona_id:
            return False
        self._current[self.persona_id] = conv_id
        return True

    def select_persona(self, persona_id: str) -> Conversation:
        """Switch persona: reopen that persona's most recent conversation, or start one."""
        self.persona_id = persona_id
        cid = self._current.get(persona_id)
        if cid in self._conversations:
            return self._conversations[cid]
        return self._create()

    def select_project(self, project_id: str):
        """Switch project. An empty chat switches in place; otherwise a new chat is opened.

        Returns the facade response (membership-checked by ``PulseSession.select_project``).
        A thread therefore never mixes projects.
        """
        cur = self.current
        if cur.project_id == project_id:
            return None
        target = cur if cur.is_empty else self._create()
        resp = target.session.select_project(project_id)
        if target is not cur and target.project_id != project_id:
            # Denied: discard the empty chat and stay where we were.
            del self._conversations[target.conv_id]
            self._current[self.persona_id] = cur.conv_id
        return resp

    def _switches_project(self, conv: Conversation, text: str) -> bool:
        """Whether ``text`` starts with an authorised project command for a project other than this thread's."""
        words = text.split()
        if not words or not words[0].startswith("/"):
            return False
        first = words[0].lower()
        return any(e.get("kind") == "PROJECT" and e.get("command", "").lower() == first
                   and e.get("project_id") != conv.project_id
                   for e in conv.session.command_catalogue()["commands"])

    def ask(self, text: str, retrieval_mode: str | None = None):
        conv = self.current
        if not conv.is_empty and self._switches_project(conv, text):
            # A thread never mixes projects: a project command in a used chat continues in a new chat
            # (the command itself still goes through the backend's membership-checked handler).
            conv = self._create()
        conv.session.retrieval_mode = retrieval_mode
        resp = conv.session.ask(text)
        conv.order = next(self._clock)
        return resp

    def touch(self, conv: Conversation) -> None:
        conv.order = next(self._clock)

    # -- listing --------------------------------------------------------------- #

    def visible(self, query: str = "") -> list[Conversation]:
        """The current persona's conversations in the current project, most recent first.

        Empty chats are hidden except the open one, which is always listed.
        """
        project = self.project_id
        cur = self.current
        out = [c for c in self._conversations.values()
               if c.persona_id == self.persona_id and c.project_id == project
               and (not c.is_empty or c is cur) and c.matches(query)]
        return sorted(out, key=lambda c: -c.order)

    def favourites(self, query: str = "") -> list[Conversation]:
        return [c for c in self.visible(query) if c.favourite]

    def toggle_favourite(self, conv_id: str) -> bool:
        conv = self._conversations.get(conv_id)
        if conv is None or conv.persona_id != self.persona_id:
            return False
        conv.favourite = not conv.favourite
        return conv.favourite

    def get(self, conv_id: str) -> Conversation | None:
        conv = self._conversations.get(conv_id)
        return conv if conv is not None and conv.persona_id == self.persona_id else None
