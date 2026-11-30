import hashlib
import re
from collections.abc import Callable, Iterable, Sequence
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

# A date as precise as the source allows: "2020" or "2020-04".
PartialDate = Annotated[str, StringConstraints(pattern=r"^\d{4}(-(0[1-9]|1[0-2]))?$")]


class OwnershipLevel(StrEnum):
    LED = "led"
    OWNED = "owned"
    BUILT = "built"
    CONTRIBUTED = "contributed"
    SUPPORTED = "supported"


class RoleLens(StrEnum):
    """Which kind of work a claim describes, independent of job title."""

    ENGINEERING = "engineering"  # owns the technical build
    PRODUCT_OWNERSHIP = "product_ownership"  # delivery, priority, breakdown, rollout ROI
    PRODUCT_MANAGEMENT = "product_management"  # business-facing, project-level ROI


class ClaimDepth(StrEnum):
    OVERVIEW = "overview"  # resume-level statement; reuse as written, never strengthen
    ELABORATED = "elaborated"  # problem, role, contribution, impact and evidence recorded


class MetricKind(StrEnum):
    BASELINE = "baseline"  # describes the problem before the work
    OUTCOME = "outcome"  # describes a result of the work


class ImpactStatus(StrEnum):
    ESTIMATED = "estimated"
    MEASURED = "measured"
    REALIZED = "realized"
    UNVERIFIED = "unverified"
    UNKNOWN = "unknown"


class VerificationStatus(StrEnum):
    UNVERIFIED = "unverified"
    SELF_REPORTED = "self_reported"
    EVIDENCE_REVIEWED = "evidence_reviewed"


class EvidenceType(StrEnum):
    DASHBOARD = "dashboard"
    MODEL_EVALUATION = "model_evaluation"
    DEPLOYMENT_RECORD = "deployment_record"
    STAKEHOLDER_SIGN_OFF = "stakeholder_sign_off"
    OTHER = "other"


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class EvidenceRecord(Record):
    evidence_id: str = Field(min_length=1)
    evidence_type: EvidenceType
    description: str = Field(min_length=1)
    source_reference: str | None = None
    verification_status: VerificationStatus = VerificationStatus.UNVERIFIED


class Metric(Record):
    metric_id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    value: float | None = None
    unit: str = Field(min_length=1)
    time_period: str | None = None
    calculation_basis: str = Field(min_length=1)
    kind: MetricKind = MetricKind.OUTCOME
    impact_status: ImpactStatus = ImpactStatus.UNKNOWN
    evidence_ids: list[str] = Field(default_factory=list)
    notes: str | None = None

    @model_validator(mode="after")
    def baseline_is_not_realized_impact(self) -> "Metric":
        if self.kind is MetricKind.BASELINE and self.impact_status is ImpactStatus.REALIZED:
            raise ValueError(
                f"Metric {self.metric_id!r} is a baseline and cannot be realized impact"
            )
        return self


class CareerClaim(Record):
    claim_id: str = Field(min_length=1)
    project_id: str | None = Field(default=None, min_length=1)
    position_id: str | None = Field(default=None, min_length=1)
    text: str = Field(min_length=1)
    ownership_level: OwnershipLevel
    role_lens: RoleLens | None = None
    depth: ClaimDepth = ClaimDepth.OVERVIEW
    evidence_ids: list[str] = Field(default_factory=list)
    verification_status: VerificationStatus = VerificationStatus.SELF_REPORTED
    approved_for_use: bool = False
    approved_hash: str | None = None
    approved_at: datetime | None = None

    @model_validator(mode="after")
    def belongs_to_project_or_position(self) -> "CareerClaim":
        if self.project_id is None and self.position_id is None:
            raise ValueError(
                f"Claim {self.claim_id!r} must reference a project or a position"
            )
        return self

    @model_validator(mode="after")
    def approval_matches_content(self) -> "CareerClaim":
        """An approval covers the exact content approved; any edit removes it."""
        if not self.approved_for_use or self.approved_hash != self.content_hash():
            self.approved_for_use = False
            self.approved_hash = None
            self.approved_at = None
        return self

    def content_hash(self) -> str:
        """A fingerprint of what the claim says and who it credits."""
        content = "\x1f".join(
            [
                self.text,
                self.ownership_level.value,
                self.role_lens.value if self.role_lens else "",
                self.project_id or "",
                self.position_id or "",
                *sorted(self.evidence_ids),
            ]
        )
        return hashlib.sha256(content.encode("utf-8")).hexdigest()

    def approve(self, now: datetime | None = None) -> None:
        self.approved_for_use = True
        self.approved_hash = self.content_hash()
        self.approved_at = now or datetime.now(UTC)


class Project(Record):
    project_id: str = Field(min_length=1)
    project_name: str = Field(min_length=1)
    employer: str = Field(min_length=1)
    timeframe: str
    business_problem: str = Field(min_length=1)
    project_objective: str = Field(min_length=1)
    actual_role: str = Field(min_length=1)
    technologies: list[str] = Field(default_factory=list)
    personal_contributions: list[str] = Field(default_factory=list)
    team_contributions: list[str] = Field(default_factory=list)
    stakeholders: list[str] = Field(default_factory=list)
    decisions_made: list[str] = Field(default_factory=list)
    deliverables: list[str] = Field(default_factory=list)
    claim_ids: list[str] = Field(default_factory=list)
    metric_ids: list[str] = Field(default_factory=list)
    evidence_ids: list[str] = Field(default_factory=list)
    verification_status: VerificationStatus = VerificationStatus.SELF_REPORTED


class ContactInfo(Record):
    """Personal details. Insert at export time; do not send to a model."""

    full_name: str = Field(min_length=1)
    phone: str | None = None
    email: str | None = None
    location: str | None = None
    linkedin: str | None = None
    github: str | None = None


class Position(Record):
    position_id: str = Field(min_length=1)
    title: str = Field(min_length=1)
    start: PartialDate
    end: PartialDate | None = None  # None means current
    # Work done beyond the official title, e.g. "AI product owner responsibilities".
    # Shown next to the title; the title itself is never changed.
    role_note: str | None = None
    summary: str | None = None


class Employment(Record):
    employment_id: str = Field(min_length=1)
    employer: str = Field(min_length=1)
    country: str | None = None
    start: PartialDate
    end: PartialDate | None = None  # None means current
    positions: list[Position] = Field(min_length=1)


class Education(Record):
    degree: str = Field(min_length=1)
    institution: str = Field(min_length=1)
    country: str | None = None
    year: PartialDate


class Training(Record):
    name: str = Field(min_length=1)
    year: PartialDate


class Language(Record):
    name: str = Field(min_length=1)
    proficiency: str = Field(min_length=1)


class Skill(Record):
    name: str = Field(min_length=1)
    category: str = Field(min_length=1)
    self_rating: int | None = Field(default=None, ge=1, le=5)


class Track(Record):
    """A job function to tailor for. It changes emphasis, never facts."""

    track_id: str = Field(min_length=1)
    headline: str = Field(min_length=1)
    preferred_lens: RoleLens
    key_skills: list[str] = Field(default_factory=list)
    show_role_notes: bool = True


class CareerProfile(Record):
    profile_id: str = Field(min_length=1)
    version: int = Field(default=1, ge=1)
    contact: ContactInfo | None = None
    headline: str = ""
    professional_summary: str = ""
    employment: list[Employment] = Field(default_factory=list)
    education: list[Education] = Field(default_factory=list)
    training: list[Training] = Field(default_factory=list)
    languages: list[Language] = Field(default_factory=list)
    skills: list[Skill] = Field(default_factory=list)
    tracks: list[Track] = Field(default_factory=list)
    projects: list[Project] = Field(default_factory=list)
    claims: list[CareerClaim] = Field(default_factory=list)
    metrics: list[Metric] = Field(default_factory=list)
    evidence: list[EvidenceRecord] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_references(self) -> "CareerProfile":
        project_ids = _unique_ids(
            self.projects, lambda record: record.project_id, "projects"
        )
        claim_ids = _unique_ids(self.claims, lambda record: record.claim_id, "claims")
        metric_ids = _unique_ids(self.metrics, lambda record: record.metric_id, "metrics")
        evidence_ids = _unique_ids(
            self.evidence, lambda record: record.evidence_id, "evidence"
        )

        _unique_ids(
            self.employment, lambda record: record.employment_id, "employment"
        )
        position_ids = _unique_ids(
            [position for job in self.employment for position in job.positions],
            lambda record: record.position_id,
            "positions",
        )

        _unique_ids(self.tracks, lambda record: record.track_id, "tracks")
        skill_names = {skill.name for skill in self.skills}
        for track in self.tracks:
            _require_known_ids(
                track.key_skills, skill_names, f"track {track.track_id} key_skills"
            )

        for claim in self.claims:
            if claim.project_id is not None and claim.project_id not in project_ids:
                raise ValueError(
                    f"Claim {claim.claim_id!r} references unknown project "
                    f"{claim.project_id!r}"
                )
            if claim.position_id is not None and claim.position_id not in position_ids:
                raise ValueError(
                    f"Claim {claim.claim_id!r} references unknown position "
                    f"{claim.position_id!r}"
                )
            _require_known_ids(
                claim.evidence_ids, evidence_ids, f"claim {claim.claim_id}"
            )

        for metric in self.metrics:
            _require_known_ids(
                metric.evidence_ids, evidence_ids, f"metric {metric.metric_id}"
            )

        for project in self.projects:
            _require_known_ids(project.claim_ids, claim_ids, f"project {project.project_id}")
            _require_known_ids(
                project.metric_ids, metric_ids, f"project {project.project_id}"
            )
            _require_known_ids(
                project.evidence_ids, evidence_ids, f"project {project.project_id}"
            )

        return self


def _unique_ids[RecordT: Record](
    records: Sequence[RecordT], get_id: Callable[[RecordT], str], collection: str
) -> set[str]:
    ids = [get_id(record) for record in records]
    if len(ids) != len(set(ids)):
        raise ValueError(f"{collection} contains duplicate IDs")
    return set(ids)


def _require_known_ids(
    referenced_ids: list[str], known_ids: set[str], context: str
) -> None:
    unknown_ids = set(referenced_ids) - known_ids
    if unknown_ids:
        raise ValueError(f"{context} references unknown IDs: {sorted(unknown_ids)}")


def _month_index(date: str, *, end_of_period: bool) -> int:
    year, _, month = date.partition("-")
    if month:
        return int(year) * 12 + int(month) - 1
    return int(year) * 12 + (12 if end_of_period else 0)


def experience_years(profile: CareerProfile, today: datetime | None = None) -> dict[str, int]:
    """Whole years worked, calculated from employment dates.

    Returns the total under "total" and one entry per employer. Gaps between
    jobs are not counted, so this is time employed, not time since the first job.
    """
    now = today or datetime.now(UTC)
    current = now.year * 12 + now.month - 1
    months: dict[str, int] = {}
    for job in profile.employment:
        start = _month_index(job.start, end_of_period=False)
        end = _month_index(job.end, end_of_period=True) if job.end else current
        months[job.employer] = months.get(job.employer, 0) + max(end - start, 0)
    years = {employer: count // 12 for employer, count in months.items()}
    years["total"] = sum(months.values()) // 12
    return years


def get_track(profile: CareerProfile, track_id: str) -> Track:
    for track in profile.tracks:
        if track.track_id == track_id:
            return track
    available = ", ".join(track.track_id for track in profile.tracks) or "none defined"
    raise ValueError(f"Unknown track {track_id!r}. Available: {available}")


def approve_claims(
    profile: CareerProfile, claim_ids: Iterable[str], now: datetime | None = None
) -> list[str]:
    """Approve the named claims as they are now. Returns the IDs newly approved.

    The profile version goes up by one when anything changed.
    """
    wanted = list(claim_ids)
    known = {claim.claim_id: claim for claim in profile.claims}
    unknown = [claim_id for claim_id in wanted if claim_id not in known]
    if unknown:
        raise ValueError(f"Unknown claim IDs: {sorted(unknown)}")

    newly_approved = []
    for claim_id in wanted:
        claim = known[claim_id]
        if not claim.approved_for_use:
            claim.approve(now)
            newly_approved.append(claim_id)
    if newly_approved:
        profile.version += 1
    return newly_approved


def edit_claim(
    profile: CareerProfile,
    claim_id: str,
    *,
    text: str | None = None,
    ownership_level: OwnershipLevel | None = None,
    role_lens: RoleLens | None = None,
    clear_role_lens: bool = False,
) -> bool:
    """Change a claim's wording, ownership level or role lens.

    An edit removes the claim's approval, because the approval covered the old
    content. Returns True, and raises the profile version, if anything changed.
    """
    claim = next((c for c in profile.claims if c.claim_id == claim_id), None)
    if claim is None:
        raise ValueError(f"Unknown claim ID: {claim_id!r}")
    before = claim.content_hash()
    if text is not None:
        cleaned = text.strip()
        if not cleaned:
            raise ValueError("A claim cannot be empty.")
        claim.text = cleaned
    if ownership_level is not None:
        claim.ownership_level = ownership_level
    if clear_role_lens:
        claim.role_lens = None
    elif role_lens is not None:
        claim.role_lens = role_lens
    if claim.content_hash() == before:
        return False
    claim.approved_for_use = False
    claim.approved_hash = None
    claim.approved_at = None
    profile.version += 1
    return True


HISTORY_FOLDER = "profile_history"


def save_profile(profile: CareerProfile, path: Path) -> None:
    """Write the profile. The version it replaces is first copied to the history folder."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        previous = path.read_text(encoding="utf-8")
        match = re.search(r'^  "version": (\d+)', previous, re.MULTILINE)
        if match and int(match.group(1)) != profile.version:
            history = path.parent / HISTORY_FOLDER
            history.mkdir(exist_ok=True)
            snapshot = history / f"{path.stem}.v{match.group(1)}.json"
            if not snapshot.exists():
                snapshot.write_text(previous, encoding="utf-8")
    path.write_text(profile.model_dump_json(indent=2) + "\n", encoding="utf-8")


def load_profile(path: Path) -> CareerProfile:
    return CareerProfile.model_validate_json(path.read_text(encoding="utf-8"))
