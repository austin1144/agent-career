"""Critical Reviewer: challenges a draft the way a sceptical hiring manager would.

The Reviewer sees the draft, the requirements and the claims each line cites.
It never sees the Writer's instructions or reasoning, so it judges the text a
recruiter would read, not the intent behind it.
"""

import json
import os
from dataclasses import dataclass

from pydantic_ai import Agent, ModelRetry, NativeOutput, RunContext
from pydantic_ai.models import Model

from agent_career.agents.jd_analyst import DEFAULT_MODEL
from agent_career.agents.runs import record_run
from agent_career.agents.writer import claim_facts
from agent_career.schemas.draft import ApplicationDraft, draft_items
from agent_career.schemas.job import JobRequirements
from agent_career.schemas.knowledge_base import CareerProfile, Track
from agent_career.schemas.review import Review, review_problems

PROMPT_VERSION = "reviewer-v1"

INSTRUCTIONS = """\
You are an experienced hiring manager screening an application. You are
sceptical by habit: you have read hundreds of resumes that sound impressive and
say little, and you will interview this candidate on every line.

You receive the job's requirements, and the draft resume and cover letter split
into places. Each place has a location name, its text, and the recorded claims
it relies on. The claims are the only facts on record about the candidate.

A separate automated check has already confirmed that numbers and ownership
verbs match the record. Do not repeat that work. Judge what it cannot:
- weak_relevance: the line does little for this job's mandatory requirements.
- vague_ownership: a reader cannot tell what the candidate personally did.
- generic: it could sit on anyone's resume; there is no concrete example.
- missing_impact: a reader expects an outcome and none is given.
- not_credible: you would doubt it on reading.
- seniority_mismatch: it reads above or below the level of the role.
- hard_to_defend: one follow-up question would expose it.

For each problem, return a finding with the exact location name you were given
and choose one action:
- rewrite: the cited claims already hold what is needed to fix the line, for
  example a clearer verb, a detail left out, or a better order.
- needs_user_evidence: the line can only improve with a fact that is not in the
  cited claims, such as an outcome, a scale, or what the candidate decided.
  Write one specific clarification_question the candidate can answer with a
  concrete example. Never ask the writer to supply such a fact.
- reject: the line should be removed.

An "overview" claim is a resume-level statement with nothing behind it yet. A
line built on one will often need user evidence to become convincing; say so
rather than asking for a rewrite that would have to invent detail.

Also list in uncovered_requirement_ids every mandatory requirement the draft
does not address at all.

Report only problems that would change your decision or your interview
questions. If a place is fine, do not mention it. If the whole draft is fine,
return no findings. Do not soften findings and do not praise.
"""


@dataclass
class ReviewerDeps:
    draft: ApplicationDraft
    requirements: JobRequirements


reviewer = Agent(
    output_type=NativeOutput(Review),
    deps_type=ReviewerDeps,
    instructions=INSTRUCTIONS,
    retries=2,
    name="critical_reviewer",
)


@reviewer.output_validator
def review_refers_to_real_places(ctx: RunContext[ReviewerDeps], output: Review) -> Review:
    """Reject a review that points at places or requirements that do not exist."""
    problems = review_problems(output, ctx.deps.draft, ctx.deps.requirements)
    if problems:
        raise ModelRetry("Fix these problems and return the full review:\n- " + "\n- ".join(problems))
    return output


def reviewer_facts(
    draft: ApplicationDraft,
    requirements: JobRequirements,
    profile: CareerProfile,
    track: Track | None = None,
) -> dict[str, object]:
    """What the Reviewer sees: requirements, and each place with its cited claims."""
    claims = {claim.claim_id: claim for claim in profile.claims}
    return {
        "job_title": requirements.job_title,
        "applying_as": track.headline if track else None,
        "requirements": [
            {
                "requirement_id": requirement.requirement_id,
                "priority": requirement.priority.value,
                "text": requirement.text,
            }
            for requirement in requirements.requirements
        ],
        "draft": [
            {
                "location": location,
                "text": text,
                "cited_claims": [
                    claim_facts(profile, claims[claim_id])
                    for claim_id in claim_ids
                    if claim_id in claims
                ],
            }
            for location, text, claim_ids in draft_items(draft)
        ],
        "skills_listed": draft.resume.skills,
    }


def review_draft(
    draft: ApplicationDraft,
    requirements: JobRequirements,
    profile: CareerProfile,
    model: Model | str | None = None,
    track: Track | None = None,
) -> Review:
    chosen_model = (
        model
        or os.environ.get("AGENT_CAREER_REVIEWER_MODEL")
        or os.environ.get("AGENT_CAREER_MODEL", DEFAULT_MODEL)
    )
    facts = reviewer_facts(draft, requirements, profile, track)
    result = reviewer.run_sync(
        f"<application>\n{json.dumps(facts, indent=2, default=str)}\n</application>",
        deps=ReviewerDeps(draft=draft, requirements=requirements),
        model=chosen_model,
    )
    record_run("critical_reviewer", PROMPT_VERSION, result)
    return result.output
