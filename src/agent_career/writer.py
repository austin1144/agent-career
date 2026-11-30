"""Writer: drafts a resume and cover letter from approved claims only.

The Writer has no tools. Code decides what it may see: approved claims, the
numbers each claim may carry, and the matched requirements. Anything it writes
is then checked by `draft_problems` before it is accepted.
"""

import json
import os
from dataclasses import dataclass

from pydantic_ai import Agent, ModelRetry, NativeOutput, RunContext
from pydantic_ai.models import Model

from agent_career import profile_tools
from agent_career.draft import ApplicationDraft, draft_problems
from agent_career.jd_analyst import DEFAULT_MODEL
from agent_career.job import JobRequirements
from agent_career.knowledge_base import CareerProfile, ImpactStatus
from agent_career.match import EvidenceMatchReport

PROMPT_VERSION = "writer-v1"

INSTRUCTIONS = """\
You write a resume and a cover letter for one job, using only the facts you are
given. The reader is a hiring manager who will ask the candidate to defend
every line in an interview.

What you receive:
- the job's requirements and which approved claims support each one;
- the approved claims, each with its ownership level, depth, and the numbers it
  may carry;
- the candidate's positions and recorded skills.

Rules that are checked by code after you answer:
- Every resume bullet, the summary, and every cover-letter paragraph that says
  anything about the candidate's experience lists the claim_ids it relies on.
- Use only the claims you were given. A requirement with no supporting claim is
  a gap: leave it out; do not write around it.
- Put each bullet under the position its claim belongs to. Do not write job
  titles, employers or dates; they are added from the record.
- Use a number only if it is listed under a claim you cite. A number marked
  "estimate" must be called an estimate in the same sentence. A number marked
  "baseline" describes the problem before the work and is never a result.
- Keep the claim's own verb for who did what. Do not turn "contributed" into
  "led" or "built", or team work into personal work.
- A claim with depth "overview" is all that is known: you may rephrase it and
  tailor its emphasis to the job, but add no detail, scale or outcome.
- List only skills from the recorded skills.

Writing:
- Order bullets within a position by relevance to the mandatory requirements.
- Use the job's own terms where a claim honestly supports them.
- Plain, specific business English. No superlatives, no buzzwords, no praise of
  the candidate.
- The cover letter is three or four short paragraphs: why this role, the two or
  three strongest matches with their evidence, and a brief close. Do not
  apologise for gaps and do not claim to meet requirements that have no claim.
"""


@dataclass
class WriterDeps:
    profile: CareerProfile


writer = Agent(
    output_type=NativeOutput(ApplicationDraft),
    deps_type=WriterDeps,
    instructions=INSTRUCTIONS,
    retries=2,
    name="writer",
)


@writer.output_validator
def draft_follows_the_rules(
    ctx: RunContext[WriterDeps], output: ApplicationDraft
) -> ApplicationDraft:
    """Send the draft back if it breaks a hard rule."""
    problems = draft_problems(output, ctx.deps.profile)
    if problems:
        listed = "\n".join(f"- {p.location}: {p.message}" for p in problems)
        raise ModelRetry(f"Fix these problems and return the full draft:\n{listed}")
    return output


class NoApprovedClaimsError(Exception):
    """Raised before any model call when there is nothing the Writer may use."""


def writer_facts(
    requirements: JobRequirements, report: EvidenceMatchReport, profile: CareerProfile
) -> dict[str, object]:
    """Everything the Writer is allowed to see. Unapproved claims are left out."""
    approved = [claim for claim in profile.claims if claim.approved_for_use]
    approved_ids = {claim.claim_id for claim in approved}

    claims = []
    for claim in approved:
        entry = profile_tools.claim_summary(profile, claim)
        entry.pop("approved_for_use")
        entry["position_id"] = claim.position_id
        if claim.project_id:
            details = profile_tools.project_details(profile, claim.project_id) or {}
            entry["numbers"] = [
                {
                    "value": metric["value"],
                    "unit": metric["unit"],
                    "what": metric["name"],
                    "treat_as": ", ".join(
                        label
                        for label, applies in (
                            ("estimate", metric["impact_status"] == ImpactStatus.ESTIMATED),
                            ("baseline", metric["kind"] == "baseline"),
                        )
                        if applies
                    )
                    or "measured result",
                }
                for metric in details.get("metrics", [])
                if metric["value"] is not None
                and metric["impact_status"]
                in (ImpactStatus.MEASURED, ImpactStatus.REALIZED, ImpactStatus.ESTIMATED)
            ]
        claims.append(entry)

    outline = profile_tools.career_outline(profile)
    return {
        "job_title": requirements.job_title,
        "company": requirements.company,
        "job_summary": requirements.summary,
        "requirements": [
            {
                "requirement_id": row.requirement_id,
                "priority": row.priority.value,
                "text": row.requirement_text,
                "supporting_claim_ids": [
                    claim.claim_id for claim in row.claims if claim.claim_id in approved_ids
                ],
            }
            for row in report.rows
        ],
        "positions": outline["positions"],
        "approved_claims": claims,
        "recorded_skills": outline["skills"],
    }


def write_application(
    requirements: JobRequirements,
    report: EvidenceMatchReport,
    profile: CareerProfile,
    model: Model | str | None = None,
) -> ApplicationDraft:
    if not any(claim.approved_for_use for claim in profile.claims):
        raise NoApprovedClaimsError(
            "No claim is approved for use. Approve claims first: "
            "`agent-career claims` lists them, `agent-career approve <id>` approves."
        )
    facts = writer_facts(requirements, report, profile)
    chosen_model = model or os.environ.get("AGENT_CAREER_MODEL", DEFAULT_MODEL)
    result = writer.run_sync(
        f"<facts>\n{json.dumps(facts, indent=2, default=str)}\n</facts>",
        deps=WriterDeps(profile=profile),
        model=chosen_model,
    )
    return result.output
