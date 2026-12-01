"""The saved record of one job application, and the states it can be in."""

import hashlib
import re
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path

from pydantic import Field

from agent_career.schemas.draft import ApplicationDraft, DraftProblem
from agent_career.schemas.job import JobRequirements
from agent_career.schemas.knowledge_base import Record
from agent_career.schemas.match import EvidenceMatchReport
from agent_career.schemas.review import Outcome, Review


class State(StrEnum):
    NEW = "new"
    JD_ANALYZED = "jd_analyzed"
    EVIDENCE_MATCHED = "evidence_matched"
    DRAFTED = "drafted"
    REVIEWED = "reviewed"
    NEEDS_CLARIFICATION = "needs_clarification"
    APPROVED = "approved"
    EXPORTED = "exported"
    REJECTED = "rejected"


# Every move the workflow may make. Anything not listed is refused.
ALLOWED_MOVES: dict[State, frozenset[State]] = {
    State.NEW: frozenset({State.JD_ANALYZED, State.REJECTED}),
    State.JD_ANALYZED: frozenset({State.EVIDENCE_MATCHED, State.REJECTED}),
    State.EVIDENCE_MATCHED: frozenset({State.DRAFTED, State.REJECTED}),
    State.DRAFTED: frozenset(
        {
            State.REVIEWED,
            State.NEEDS_CLARIFICATION,
            State.EVIDENCE_MATCHED,
            State.REJECTED,
        }
    ),
    State.REVIEWED: frozenset({State.APPROVED, State.JD_ANALYZED, State.REJECTED}),
    State.NEEDS_CLARIFICATION: frozenset({State.JD_ANALYZED, State.REJECTED}),
    State.APPROVED: frozenset({State.EXPORTED, State.JD_ANALYZED, State.REJECTED}),
    State.EXPORTED: frozenset({State.JD_ANALYZED, State.REJECTED}),
    State.REJECTED: frozenset(),
}


class InvalidMoveError(Exception):
    """Raised when something asks for a state change the workflow does not allow."""


class Move(Record):
    from_state: State
    to_state: State
    at: datetime
    note: str = ""


class DraftVersion(Record):
    version: int
    draft: ApplicationDraft
    review: Review | None = None


class Approval(Record):
    version: int
    content_hash: str
    approved_at: datetime
    profile_version: int


class Export(Record):
    version: int
    content_hash: str
    exported_at: datetime
    files: list[str]


def draft_hash(draft: ApplicationDraft) -> str:
    """A fingerprint of the exact draft text and the claims behind it."""
    return hashlib.sha256(draft.model_dump_json().encode("utf-8")).hexdigest()


class Application(Record):
    application_id: str = Field(pattern=r"^[a-z0-9][a-z0-9-]*$")
    target_title: str = Field(min_length=1)
    company_context: str | None = None
    track_id: str | None = None
    jd_text: str = Field(min_length=1)

    state: State = State.NEW
    created_at: datetime
    updated_at: datetime
    history: list[Move] = Field(default_factory=list)
    last_error: str | None = None

    profile_version: int | None = None
    requirements: JobRequirements | None = None
    match_report: EvidenceMatchReport | None = None
    versions: list[DraftVersion] = Field(default_factory=list)
    review_outcome: Outcome | None = None
    questions: list[str] = Field(default_factory=list)
    code_problems: list[DraftProblem] = Field(default_factory=list)
    approval: Approval | None = None
    exports: list[Export] = Field(default_factory=list)

    def move_to(self, state: State, note: str = "", now: datetime | None = None) -> None:
        if state not in ALLOWED_MOVES[self.state]:
            raise InvalidMoveError(
                f"Application {self.application_id!r} cannot go from "
                f"{self.state.value} to {state.value}."
            )
        at = now or datetime.now(UTC)
        self.history.append(
            Move(from_state=self.state, to_state=state, at=at, note=note)
        )
        self.state = state
        self.updated_at = at

    @property
    def latest(self) -> DraftVersion | None:
        return self.versions[-1] if self.versions else None

    @property
    def approval_is_current(self) -> bool:
        """True only if the approval covers the latest draft exactly as it is now."""
        latest = self.latest
        return (
            self.approval is not None
            and latest is not None
            and self.approval.version == latest.version
            and self.approval.content_hash == draft_hash(latest.draft)
        )


def new_application(
    name: str,
    jd_text: str,
    target_title: str,
    company_context: str | None = None,
    track_id: str | None = None,
    now: datetime | None = None,
) -> Application:
    at = now or datetime.now(UTC)
    return Application(
        application_id=slugify(name),
        target_title=target_title,
        company_context=company_context or None,
        track_id=track_id or None,
        jd_text=jd_text,
        created_at=at,
        updated_at=at,
    )


def slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.casefold()).strip("-")
    if not slug:
        raise ValueError("The application needs a name with letters or digits.")
    return slug


class ApplicationStore:
    """Saves each application as one JSON file in a folder."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder

    def path(self, application_id: str) -> Path:
        return self.folder / f"{application_id}.json"

    def exists(self, application_id: str) -> bool:
        return self.path(application_id).exists()

    def save(self, application: Application) -> None:
        self.folder.mkdir(parents=True, exist_ok=True)
        self.path(application.application_id).write_text(
            application.model_dump_json(indent=2) + "\n", encoding="utf-8"
        )

    def load(self, application_id: str) -> Application:
        path = self.path(application_id)
        if not path.exists():
            known = ", ".join(self.list_ids()) or "none yet"
            raise FileNotFoundError(
                f"No application named {application_id!r}. Existing: {known}"
            )
        return Application.model_validate_json(path.read_text(encoding="utf-8"))

    def list_ids(self) -> list[str]:
        if not self.folder.exists():
            return []
        return sorted(path.stem for path in self.folder.glob("*.json"))
