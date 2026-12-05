"""Simulated identity resolution.

!!! DEMO ONLY: this is NOT authentication. !!!

A *persona* is a seeded demo login (``data/global/personas.json``) that binds
one fictional employee to one role. The "role switcher" in the future UI
selects a different seeded persona; it never edits the role string of an
existing identity. In production this module would be replaced by a real
identity provider (for example Entra ID claims mapped to project memberships),
and the access-control service would consume that identity instead.

Identity and memberships are derived only from trusted synthetic fixtures.
Nothing supplied in a user's request (text, claimed roles) is consulted.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from projectpulse.data.repository import KnowledgeRepository


class IdentityErrorCode(str, Enum):
    MISSING_PERSONA = "MISSING_PERSONA"
    UNKNOWN_PERSONA = "UNKNOWN_PERSONA"
    UNKNOWN_EMPLOYEE = "UNKNOWN_EMPLOYEE"
    PERSONA_NOT_BACKED_BY_MEMBERSHIP = "PERSONA_NOT_BACKED_BY_MEMBERSHIP"
    UNKNOWN_ROLE = "UNKNOWN_ROLE"


class IdentityError(Exception):
    def __init__(self, code: IdentityErrorCode):
        super().__init__(code.value)
        self.code = code


@dataclass(frozen=True)
class ProjectMembershipView:
    project_id: str
    role_id: str


@dataclass(frozen=True)
class Identity:
    """Resolved, trusted (simulated) identity for one request."""

    persona_id: str
    employee_id: str
    display_name: str
    role_id: str
    home_project_id: str
    #: Memberships on projects that provision this persona's role, with the
    #: same role. These are the only projects the persona may select.
    authorised_memberships: tuple[ProjectMembershipView, ...]

    @property
    def authorised_project_ids(self) -> tuple[str, ...]:
        return tuple(m.project_id for m in self.authorised_memberships)


@dataclass(frozen=True)
class PersonaOption:
    """What a demo persona selector may display."""

    persona_id: str
    label: str
    role_id: str
    project_id: str
    is_default: bool


class IdentityResolver:
    def __init__(self, repo: KnowledgeRepository):
        self._repo = repo
        self._personas = {p.id: p for p in repo.personas}

    def resolve(self, persona_id: str | None) -> Identity:
        """Resolve a persona to a trusted identity, failing closed."""
        if not persona_id or not isinstance(persona_id, str):
            raise IdentityError(IdentityErrorCode.MISSING_PERSONA)
        persona = self._personas.get(persona_id)
        if persona is None or not persona.synthetic:
            raise IdentityError(IdentityErrorCode.UNKNOWN_PERSONA)
        employee = self._repo.employees.get(persona.employee_id)
        if employee is None:
            raise IdentityError(IdentityErrorCode.UNKNOWN_EMPLOYEE)
        if persona.role_id not in self._repo.roles:
            raise IdentityError(IdentityErrorCode.UNKNOWN_ROLE)

        memberships = []
        for pid in self._repo.project_ids():
            manifest = self._repo.manifest(pid)
            if persona.role_id not in manifest.provisioned_role_ids:
                continue
            for m in manifest.memberships:
                if m.employee_id == employee.id and m.role_id == persona.role_id:
                    memberships.append(ProjectMembershipView(pid, m.role_id))
        if persona.project_id not in {m.project_id for m in memberships}:
            raise IdentityError(IdentityErrorCode.PERSONA_NOT_BACKED_BY_MEMBERSHIP)

        return Identity(
            persona_id=persona.id,
            employee_id=employee.id,
            display_name=employee.display_name,
            role_id=persona.role_id,
            home_project_id=persona.project_id,
            authorised_memberships=tuple(memberships),
        )

    def default_persona_id(self) -> str:
        (default,) = [p for p in self._personas.values() if p.is_default]
        return default.id

    def persona_for_role(self, role_id: str, project_id: str) -> str | None:
        """The demo role switcher: pick the seeded persona for (role, project)."""
        for p in sorted(self._personas.values(), key=lambda x: x.id):
            if p.role_id == role_id and p.project_id == project_id:
                return p.id
        return None

    def persona_options(self) -> tuple[PersonaOption, ...]:
        return tuple(
            PersonaOption(p.id, p.label, p.role_id, p.project_id, p.is_default)
            for p in sorted(self._personas.values(), key=lambda x: x.id)
        )
