import json

import pytest
from pydantic import ValidationError
from test_writer import (
    draft_payload,
    make_profile,
    make_report,
    make_requirements,
    scripted_model,
    with_bullet,
)

from agent_career.agents.reviewer import review_draft, reviewer_facts
from agent_career.agents.writer import write_application
from agent_career.schemas.draft import ApplicationDraft
from agent_career.schemas.review import (
    Finding,
    Outcome,
    Review,
    review_and_revise,
    review_problems,
)

BULLET_1 = "resume section example-po, bullet 1"


def finding(action: str = "rewrite", location: str = BULLET_1, **extra: str) -> dict:
    return {
        "finding_id": "f-1",
        "location": location,
        "severity": "medium",
        "issue": "generic",
        "finding": "Reads like a job description.",
        "recommended_action": "Say what was prioritised.",
        "action": action,
        **extra,
    }


def review_payload(*findings: dict) -> dict:
    return {"findings": list(findings), "summary": "Relevant but thin."}


def make_draft(payload: dict | None = None) -> ApplicationDraft:
    return ApplicationDraft.model_validate(payload or draft_payload())


class Scripted:
    """Stand-ins for the two agents that replay fixed answers and count calls."""

    def __init__(self, reviews: list[dict], revisions: list[dict] | None = None) -> None:
        self.reviews = [Review.model_validate(r) for r in reviews]
        self.revisions = [make_draft(r) for r in revisions or []]
        self.review_calls = 0
        self.revise_calls: list[list[Finding]] = []

    def review(self, draft: ApplicationDraft) -> Review:
        self.review_calls += 1
        return self.reviews[self.review_calls - 1]

    def revise(self, draft: ApplicationDraft, findings: list[Finding]) -> ApplicationDraft:
        self.revise_calls.append(findings)
        return self.revisions[len(self.revise_calls) - 1]


def run_loop(agents: Scripted, draft: ApplicationDraft | None = None):
    return review_and_revise(
        draft or make_draft(),
        make_requirements(),
        make_profile(),
        review=agents.review,
        revise=agents.revise,
    )


def test_a_clean_review_passes_without_revision() -> None:
    agents = Scripted(reviews=[review_payload()])

    result = run_loop(agents)

    assert result.outcome is Outcome.PASSED
    assert len(result.rounds) == 1
    assert agents.revise_calls == []


def test_rewrite_findings_lead_to_a_revision_and_a_second_review() -> None:
    agents = Scripted(
        reviews=[review_payload(finding()), review_payload()],
        revisions=[draft_payload()],
    )

    result = run_loop(agents)

    assert result.outcome is Outcome.PASSED
    assert [r.version for r in result.rounds] == [1, 2]
    assert agents.revise_calls[0][0].finding_id == "f-1"


def test_loop_stops_after_two_revisions() -> None:
    agents = Scripted(
        reviews=[review_payload(finding())] * 3,
        revisions=[draft_payload()] * 2,
    )

    result = run_loop(agents)

    assert result.outcome is Outcome.REVISION_LIMIT_REACHED
    assert agents.review_calls == 3
    assert len(agents.revise_calls) == 2
    assert result.rounds[-1].review.findings


def test_missing_evidence_stops_the_loop_and_asks_the_candidate() -> None:
    question = "What did prioritising the roadmap change for the business?"
    agents = Scripted(
        reviews=[
            review_payload(
                finding(),
                {
                    **finding("needs_user_evidence", clarification_question=question),
                    "finding_id": "f-2",
                },
            )
        ]
    )

    result = run_loop(agents)

    assert result.outcome is Outcome.NEEDS_USER_EVIDENCE
    assert result.questions == [question]
    assert agents.revise_calls == []


def test_a_draft_that_fails_the_code_checks_is_never_reviewed() -> None:
    agents = Scripted(reviews=[review_payload()])
    hand_edited = make_draft(with_bullet("Led requirement workshops.", ["po-workshops"]))

    result = run_loop(agents, hand_edited)

    assert result.outcome is Outcome.FAILED_CODE_CHECKS
    assert [p.rule for p in result.code_problems] == ["ownership_overstated"]
    assert agents.review_calls == 0


def test_a_revision_that_breaks_a_hard_rule_ends_the_loop() -> None:
    agents = Scripted(
        reviews=[review_payload(finding()), review_payload()],
        revisions=[with_bullet("Cut losses by 35%.", ["po-roadmap"])],
    )

    result = run_loop(agents)

    assert result.outcome is Outcome.FAILED_CODE_CHECKS
    assert agents.review_calls == 1


def test_review_must_point_at_real_places_and_requirements() -> None:
    review = Review.model_validate(
        {
            **review_payload(finding(location="resume section example-po, bullet 9")),
            "uncovered_requirement_ids": ["req-1", "req-9"],
        }
    )

    problems = review_problems(review, make_draft(), make_requirements())

    assert len(problems) == 2
    assert "bullet 9" in problems[0]
    assert "req-9" in problems[1]


def test_evidence_request_needs_a_question() -> None:
    with pytest.raises(ValidationError, match="clarification_question"):
        Finding.model_validate(finding("needs_user_evidence"))


def test_reviewer_agent_retries_when_a_finding_points_nowhere() -> None:
    model, calls = scripted_model(
        review_payload(finding(location="resume bullet 1")),
        review_payload(finding()),
    )

    review = review_draft(make_draft(), make_requirements(), make_profile(), model=model)

    assert len(calls) == 2
    assert "not in the draft" in str(calls[1][-1])
    assert review.findings[0].location == BULLET_1


def test_reviewer_sees_cited_claims_but_no_contact_details() -> None:
    facts = json.dumps(reviewer_facts(make_draft(), make_requirements(), make_profile()))

    assert BULLET_1 in facts
    assert "Own and prioritize the roadmap for pricing products." in facts
    assert "sam@example.com" not in facts
    assert "Sam Sample" not in facts


def test_writer_receives_the_previous_draft_and_findings_when_revising() -> None:
    profile = make_profile()
    model, calls = scripted_model(draft_payload())
    findings = [Finding.model_validate(finding()).model_dump(mode="json")]

    write_application(
        make_requirements(),
        make_report(profile),
        profile,
        model=model,
        previous=make_draft(),
        findings=findings,
    )

    prompt = str(calls[0][-1])
    assert "previous_draft" in prompt
    assert "Say what was prioritised." in prompt
