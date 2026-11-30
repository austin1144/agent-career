"""Review findings, the checks on a review, and the review-and-revise loop.

The loop is plain code. It decides when to revise, when to stop and ask the
candidate, and when to give up; no model makes those decisions.
"""

from collections.abc import Callable
from enum import StrEnum

from pydantic import Field, model_validator

from agent_career.schemas.draft import (
    ApplicationDraft,
    DraftProblem,
    draft_items,
    draft_problems,
)
from agent_career.schemas.job import JobRequirements
from agent_career.schemas.knowledge_base import CareerProfile, Record

MAX_REVISIONS = 2


class Severity(StrEnum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class Issue(StrEnum):
    WEAK_RELEVANCE = "weak_relevance"  # does little for this job
    VAGUE_OWNERSHIP = "vague_ownership"  # unclear what the candidate personally did
    GENERIC = "generic"  # could be on anyone's resume; no example
    MISSING_IMPACT = "missing_impact"  # no outcome where a reader expects one
    NOT_CREDIBLE = "not_credible"  # a hiring manager would doubt it
    SENIORITY_MISMATCH = "seniority_mismatch"  # reads above or below the role
    HARD_TO_DEFEND = "hard_to_defend"  # likely to fall apart under questioning


class Action(StrEnum):
    REWRITE = "rewrite"  # fixable with the facts already on record
    NEEDS_USER_EVIDENCE = "needs_user_evidence"  # only the candidate can supply the fact
    REJECT = "reject"  # remove the statement


class Finding(Record):
    finding_id: str = Field(min_length=1, description="Short ID such as 'f-1'.")
    location: str = Field(
        min_length=1, description="The exact location name of the place in the draft."
    )
    severity: Severity
    issue: Issue
    finding: str = Field(min_length=1, description="What is wrong, in one or two sentences.")
    recommended_action: str = Field(min_length=1)
    action: Action
    clarification_question: str | None = Field(
        default=None,
        description="A specific question for the candidate. Required when action is "
        "needs_user_evidence.",
    )

    @model_validator(mode="after")
    def evidence_request_has_a_question(self) -> "Finding":
        if self.action is Action.NEEDS_USER_EVIDENCE and not self.clarification_question:
            raise ValueError(
                f"Finding {self.finding_id!r} needs a clarification_question"
            )
        return self


class Review(Record):
    """What the Critical Reviewer returns."""

    findings: list[Finding] = Field(default_factory=list)
    uncovered_requirement_ids: list[str] = Field(
        default_factory=list,
        description="Mandatory requirements the draft does not address at all.",
    )
    summary: str = Field(min_length=1, description="Two sentences on the draft overall.")


def review_problems(
    review: Review, draft: ApplicationDraft, requirements: JobRequirements
) -> list[str]:
    """Return every way a review fails to refer to real things. Empty means it passes."""
    problems: list[str] = []
    locations = {location for location, _, _ in draft_items(draft)}
    requirement_ids = {r.requirement_id for r in requirements.requirements}

    finding_ids = [finding.finding_id for finding in review.findings]
    if len(finding_ids) != len(set(finding_ids)):
        problems.append("finding IDs must be unique")
    for finding in review.findings:
        if finding.location not in locations:
            problems.append(
                f"finding {finding.finding_id} names location {finding.location!r}, "
                "which is not in the draft"
            )
    for requirement_id in review.uncovered_requirement_ids:
        if requirement_id not in requirement_ids:
            problems.append(f"{requirement_id} is not a requirement of this job")
    return problems


class Outcome(StrEnum):
    PASSED = "passed"  # the reviewer has nothing left to change
    NEEDS_USER_EVIDENCE = "needs_user_evidence"  # stopped to ask the candidate
    REVISION_LIMIT_REACHED = "revision_limit_reached"  # findings remain after the limit
    FAILED_CODE_CHECKS = "failed_code_checks"  # the draft breaks a hard rule


class ReviewRound(Record):
    version: int
    draft: ApplicationDraft
    review: Review | None = None


class ReviewResult(Record):
    outcome: Outcome
    rounds: list[ReviewRound]
    questions: list[str] = Field(default_factory=list)
    code_problems: list[DraftProblem] = Field(default_factory=list)

    @property
    def final_draft(self) -> ApplicationDraft:
        return self.rounds[-1].draft


def review_and_revise(
    draft: ApplicationDraft,
    requirements: JobRequirements,
    profile: CareerProfile,
    review: Callable[[ApplicationDraft], Review],
    revise: Callable[[ApplicationDraft, list[Finding]], ApplicationDraft],
    max_revisions: int = MAX_REVISIONS,
) -> ReviewResult:
    """Alternate review and revision until the draft passes or the loop must stop.

    `review` and `revise` are the two agents, passed in as functions. The rules:

    - A draft that fails the code checks is never sent for review, and no
      reviewer opinion can pass it.
    - If any finding needs evidence only the candidate has, stop and ask.
      Rewriting cannot supply a missing fact.
    - Otherwise revise, at most `max_revisions` times.
    """
    rounds: list[ReviewRound] = []
    version = 1
    while True:
        code_problems = draft_problems(draft, profile)
        if code_problems:
            rounds.append(ReviewRound(version=version, draft=draft))
            return ReviewResult(
                outcome=Outcome.FAILED_CODE_CHECKS,
                rounds=rounds,
                code_problems=code_problems,
            )

        current = review(draft)
        rounds.append(ReviewRound(version=version, draft=draft, review=current))

        questions = [
            finding.clarification_question
            for finding in current.findings
            if finding.action is Action.NEEDS_USER_EVIDENCE
            and finding.clarification_question
        ]
        if questions:
            return ReviewResult(
                outcome=Outcome.NEEDS_USER_EVIDENCE, rounds=rounds, questions=questions
            )
        if not current.findings:
            return ReviewResult(outcome=Outcome.PASSED, rounds=rounds)
        if version > max_revisions:
            return ReviewResult(outcome=Outcome.REVISION_LIMIT_REACHED, rounds=rounds)

        draft = revise(draft, current.findings)
        version += 1
