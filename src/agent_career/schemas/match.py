"""The requirement-to-evidence matrix and the code checks on it."""

from enum import StrEnum

from pydantic import Field, model_validator

from agent_career.schemas.job import JobRequirements, Priority
from agent_career.schemas.knowledge_base import (
    CareerProfile,
    ClaimDepth,
    Record,
    VerificationStatus,
)


class MatchType(StrEnum):
    DIRECT = "direct"  # the claim shows the same work the requirement asks for
    TRANSFERABLE = "transferable"  # related work in another setting, tool or domain


class Strength(StrEnum):
    STRONG = "strong"
    MODERATE = "moderate"
    WEAK = "weak"


class RequirementMatch(Record):
    requirement_id: str = Field(min_length=1)
    claim_ids: list[str] = Field(
        default_factory=list,
        description="IDs of the claims that support this requirement, strongest first. "
        "Empty when nothing in the profile supports it.",
    )
    match_type: MatchType | None = None
    strength: Strength | None = None
    explanation: str = Field(
        min_length=1, description="One sentence on why the claims do or do not fit."
    )
    gap: str | None = Field(
        default=None, description="What is missing. Required when claim_ids is empty."
    )
    follow_up_question: str | None = Field(
        default=None,
        description="A specific question to ask the candidate that could close the gap.",
    )

    @model_validator(mode="after")
    def matched_or_gap(self) -> "RequirementMatch":
        if self.claim_ids:
            if self.match_type is None or self.strength is None:
                raise ValueError(
                    f"{self.requirement_id}: a match needs match_type and strength"
                )
        else:
            if self.match_type is not None or self.strength is not None:
                raise ValueError(
                    f"{self.requirement_id}: no claims, so no match_type or strength"
                )
            if not self.gap or not self.follow_up_question:
                raise ValueError(
                    f"{self.requirement_id}: a gap needs gap and follow_up_question"
                )
        return self


class EvidenceMatrix(Record):
    """What the Evidence Matcher returns: one entry per requirement."""

    matches: list[RequirementMatch] = Field(min_length=1)


def matrix_problems(
    matrix: EvidenceMatrix, requirements: JobRequirements, profile: CareerProfile
) -> list[str]:
    """Return every way the matrix breaks the hard rules. Empty means it passes.

    Deterministic: every requirement is covered exactly once, and every cited
    claim exists in the profile.
    """
    problems: list[str] = []
    expected = [r.requirement_id for r in requirements.requirements]
    seen = [m.requirement_id for m in matrix.matches]

    for requirement_id in expected:
        if requirement_id not in seen:
            problems.append(f"requirement {requirement_id} is missing from the matrix")
    for requirement_id in sorted(set(seen)):
        if requirement_id not in expected:
            problems.append(f"{requirement_id} is not a requirement of this job")
        elif seen.count(requirement_id) > 1:
            problems.append(f"requirement {requirement_id} appears more than once")

    known_claims = {claim.claim_id for claim in profile.claims}
    for match in matrix.matches:
        for claim_id in match.claim_ids:
            if claim_id not in known_claims:
                problems.append(
                    f"{match.requirement_id} cites claim {claim_id}, "
                    "which is not in the profile"
                )
    return problems


class ClaimRef(Record):
    claim_id: str
    text: str
    approved_for_use: bool
    depth: ClaimDepth
    verification_status: VerificationStatus


class MatrixRow(Record):
    requirement_id: str
    requirement_text: str
    priority: Priority
    match_type: MatchType | None
    strength: Strength | None
    explanation: str
    gap: str | None
    follow_up_question: str | None
    claims: list[ClaimRef]


class EvidenceMatchReport(Record):
    """The matrix joined with facts from the profile, for a person to read."""

    job_title: str
    profile_version: int
    rows: list[MatrixRow]


def build_report(
    matrix: EvidenceMatrix, requirements: JobRequirements, profile: CareerProfile
) -> EvidenceMatchReport:
    """Join the model's matrix with claim text and approval status from the profile.

    The claim facts come from the profile, never from the model's output.
    """
    claims = {claim.claim_id: claim for claim in profile.claims}
    matches = {match.requirement_id: match for match in matrix.matches}
    rows = []
    for requirement in requirements.requirements:
        match = matches[requirement.requirement_id]
        rows.append(
            MatrixRow(
                requirement_id=requirement.requirement_id,
                requirement_text=requirement.text,
                priority=requirement.priority,
                match_type=match.match_type,
                strength=match.strength,
                explanation=match.explanation,
                gap=match.gap,
                follow_up_question=match.follow_up_question,
                claims=[
                    ClaimRef(
                        claim_id=claim_id,
                        text=claims[claim_id].text,
                        approved_for_use=claims[claim_id].approved_for_use,
                        depth=claims[claim_id].depth,
                        verification_status=claims[claim_id].verification_status,
                    )
                    for claim_id in match.claim_ids
                ],
            )
        )
    return EvidenceMatchReport(
        job_title=requirements.job_title, profile_version=profile.version, rows=rows
    )
