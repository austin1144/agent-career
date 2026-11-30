"""Structured job requirements extracted from a job description."""

import re
from enum import StrEnum

from pydantic import Field, model_validator

from agent_career.schemas.knowledge_base import Record


class RequirementCategory(StrEnum):
    RESPONSIBILITY = "responsibility"
    TECHNICAL_SKILL = "technical_skill"
    LEADERSHIP = "leadership"
    STAKEHOLDER = "stakeholder"
    BUSINESS_OUTCOME = "business_outcome"
    QUALIFICATION = "qualification"


class Priority(StrEnum):
    MANDATORY = "mandatory"
    PREFERRED = "preferred"


class Basis(StrEnum):
    EXPLICIT = "explicit"  # stated in the job description
    INFERRED = "inferred"  # implied by seniority, title or context


class Requirement(Record):
    requirement_id: str = Field(min_length=1, description="Short ID such as 'req-1'.")
    text: str = Field(min_length=1, description="The requirement in one plain sentence.")
    category: RequirementCategory
    priority: Priority
    basis: Basis
    source_quote: str | None = Field(
        default=None,
        description="Exact wording copied from the job description. Required when "
        "basis is 'explicit'; leave empty when 'inferred'.",
    )

    @model_validator(mode="after")
    def explicit_requirement_has_quote(self) -> "Requirement":
        if self.basis is Basis.EXPLICIT and not self.source_quote:
            raise ValueError(
                f"Requirement {self.requirement_id!r} is explicit and needs a source_quote"
            )
        return self


class JobRequirements(Record):
    job_title: str = Field(min_length=1)
    company: str | None = None
    seniority: str | None = None
    summary: str = Field(min_length=1, description="Two or three sentences on the role.")
    requirements: list[Requirement] = Field(min_length=1)

    @model_validator(mode="after")
    def requirement_ids_are_unique(self) -> "JobRequirements":
        ids = [requirement.requirement_id for requirement in self.requirements]
        if len(ids) != len(set(ids)):
            raise ValueError("requirements contains duplicate IDs")
        return self


def _normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().casefold()


def requirements_with_unsupported_quotes(
    jd_text: str, requirements: JobRequirements
) -> list[str]:
    """Return IDs of requirements whose quote does not appear in the job description.

    This check is deterministic: it does not depend on a model's opinion.
    """
    haystack = _normalize(jd_text)
    return [
        requirement.requirement_id
        for requirement in requirements.requirements
        if requirement.source_quote
        and _normalize(requirement.source_quote) not in haystack
    ]
