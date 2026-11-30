import json

import pytest
from pydantic import ValidationError
from pydantic_ai.messages import (
    ModelMessage,
    ModelResponse,
    TextPart,
    ToolCallPart,
    ToolReturnPart,
)
from pydantic_ai.models.function import AgentInfo, FunctionModel

from agent_career.agents import profile_tools
from agent_career.agents.evidence_matcher import match_evidence
from agent_career.schemas.job import JobRequirements
from agent_career.schemas.knowledge_base import (
    CareerClaim,
    CareerProfile,
    ContactInfo,
    Employment,
    OwnershipLevel,
    Position,
    approve_claims,
)
from agent_career.schemas.match import (
    EvidenceMatrix,
    MatchType,
    RequirementMatch,
    Strength,
    matrix_problems,
)


def make_profile() -> CareerProfile:
    profile = CareerProfile(
        profile_id="sample-candidate",
        contact=ContactInfo(full_name="Sam Sample", email="sam@example.com"),
        employment=[
            Employment(
                employment_id="example-motors",
                employer="Example Motors",
                start="2020-04",
                positions=[
                    Position(
                        position_id="example-po", title="Product Owner", start="2023"
                    ),
                    Position(
                        position_id="example-ds",
                        title="Data Scientist",
                        start="2020-04",
                        end="2022",
                    ),
                ],
            )
        ],
        claims=[
            CareerClaim(
                claim_id="po-roadmap",
                position_id="example-po",
                text="Own and prioritize the roadmap for pricing products.",
                ownership_level=OwnershipLevel.OWNED,
            ),
            CareerClaim(
                claim_id="ds-pricing",
                position_id="example-ds",
                text="Developed LightGBM models for vehicle pricing in Python.",
                ownership_level=OwnershipLevel.BUILT,
            ),
        ],
    )
    approve_claims(profile, ["po-roadmap"])
    return profile


def make_requirements() -> JobRequirements:
    return JobRequirements.model_validate(
        {
            "job_title": "AI Product Owner",
            "summary": "Owns the pricing roadmap.",
            "requirements": [
                {
                    "requirement_id": "req-1",
                    "text": "Own the product roadmap.",
                    "category": "responsibility",
                    "priority": "mandatory",
                    "basis": "inferred",
                },
                {
                    "requirement_id": "req-2",
                    "text": "Experience in a regulated pharmaceutical environment.",
                    "category": "qualification",
                    "priority": "preferred",
                    "basis": "inferred",
                },
            ],
        }
    )


def matrix_payload(roadmap_claim_id: str = "po-roadmap") -> dict:
    return {
        "matches": [
            {
                "requirement_id": "req-1",
                "claim_ids": [roadmap_claim_id],
                "match_type": "direct",
                "strength": "strong",
                "explanation": "Owns a product roadmap today.",
            },
            {
                "requirement_id": "req-2",
                "claim_ids": [],
                "explanation": "No regulated-industry work is recorded.",
                "gap": "No pharmaceutical or regulated-environment experience.",
                "follow_up_question": "Have you worked under audit or compliance rules?",
            },
        ]
    }


def scripted_model(*steps: ModelResponse) -> tuple[FunctionModel, list[list[ModelMessage]]]:
    """A fake model that plays the given responses in order and records each call."""
    calls: list[list[ModelMessage]] = []

    def respond(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        step = steps[len(calls)]
        calls.append(messages)
        return step

    return FunctionModel(respond), calls


def tool_call(name: str, **args: str) -> ModelResponse:
    return ModelResponse(parts=[ToolCallPart(tool_name=name, args=args)])


def final(payload: dict) -> ModelResponse:
    return ModelResponse(parts=[TextPart(json.dumps(payload))])


def tool_returns(messages: list[ModelMessage]) -> list[ToolReturnPart]:
    return [
        part
        for message in messages
        for part in message.parts
        if isinstance(part, ToolReturnPart)
    ]


def test_matcher_calls_tools_then_returns_a_report() -> None:
    model, calls = scripted_model(
        tool_call("search_claims", query="roadmap"),
        final(matrix_payload()),
    )

    report = match_evidence(make_requirements(), make_profile(), model=model)

    # The second model call saw the result of the tool the first call asked for.
    returned = tool_returns(calls[1])
    assert [part.tool_name for part in returned] == ["search_claims"]
    assert "po-roadmap" in str(returned[0].content)

    matched, gap = report.rows
    assert matched.strength is Strength.STRONG
    assert matched.match_type is MatchType.DIRECT
    assert gap.claims == []
    assert gap.follow_up_question


def test_report_takes_claim_facts_from_the_profile() -> None:
    payload = matrix_payload()
    payload["matches"][0]["claim_ids"] = ["po-roadmap", "ds-pricing"]
    model, _ = scripted_model(final(payload))

    report = match_evidence(make_requirements(), make_profile(), model=model)

    approved, unapproved = report.rows[0].claims
    assert approved.approved_for_use is True
    assert unapproved.approved_for_use is False
    assert unapproved.text.startswith("Developed LightGBM")


def test_matcher_retries_when_it_cites_a_claim_that_does_not_exist() -> None:
    model, calls = scripted_model(
        final(matrix_payload(roadmap_claim_id="po-invented")),
        final(matrix_payload()),
    )

    report = match_evidence(make_requirements(), make_profile(), model=model)

    assert len(calls) == 2
    assert "po-invented" in str(calls[1][-1])
    assert report.rows[0].claims[0].claim_id == "po-roadmap"


def test_matrix_problems_reports_missing_unknown_and_duplicate_requirements() -> None:
    matrix = EvidenceMatrix.model_validate(matrix_payload())
    matrix.matches[1].requirement_id = "req-9"
    matrix.matches.append(matrix.matches[0])

    problems = matrix_problems(matrix, make_requirements(), make_profile())

    assert "requirement req-2 is missing from the matrix" in problems
    assert "req-9 is not a requirement of this job" in problems
    assert "requirement req-1 appears more than once" in problems


def test_gap_needs_a_follow_up_question() -> None:
    with pytest.raises(ValidationError, match="follow_up_question"):
        RequirementMatch(requirement_id="req-2", explanation="Nothing found.", gap="None.")


def test_match_needs_type_and_strength() -> None:
    with pytest.raises(ValidationError, match="match_type and strength"):
        RequirementMatch(
            requirement_id="req-1", claim_ids=["po-roadmap"], explanation="Fits."
        )


def test_search_ranks_by_matching_words() -> None:
    results = profile_tools.search_claims(make_profile(), "Python pricing models")

    assert [result["claim_id"] for result in results] == ["ds-pricing", "po-roadmap"]
    assert results[0]["position"] == "Data Scientist, Example Motors (2020-04 to 2022)"


def test_tools_never_return_contact_details() -> None:
    profile = make_profile()
    everything = json.dumps(
        [
            profile_tools.career_outline(profile),
            profile_tools.search_claims(profile, "pricing roadmap"),
            profile_tools.claims_for(profile, "example-po"),
        ]
    )

    assert "sam@example.com" not in everything
    assert "Sam Sample" not in everything
