import json

import pytest
from pydantic import ValidationError
from pydantic_ai.messages import ModelMessage, ModelResponse, TextPart
from pydantic_ai.models.function import AgentInfo, FunctionModel

from agent_career.agents.jd_analyst import JDInput, analyze_jd, build_prompt
from agent_career.schemas.job import (
    Basis,
    JobRequirements,
    Requirement,
    requirements_with_unsupported_quotes,
)

JD_TEXT = """\
AI Product Owner

You will own the roadmap for our pricing models.
Must have 5+ years of experience with Python.
Experience with Snowflake is a plus.
"""

JD = JDInput(jd_text=JD_TEXT, target_title="AI Product Owner")


def requirements_payload(python_quote: str) -> dict:
    return {
        "job_title": "AI Product Owner",
        "summary": "Owns the pricing model roadmap.",
        "requirements": [
            {
                "requirement_id": "req-1",
                "text": "Own the roadmap for pricing models.",
                "category": "responsibility",
                "priority": "mandatory",
                "basis": "explicit",
                "source_quote": "You will own the roadmap for our pricing models.",
            },
            {
                "requirement_id": "req-2",
                "text": "At least five years of Python experience.",
                "category": "technical_skill",
                "priority": "mandatory",
                "basis": "explicit",
                "source_quote": python_quote,
            },
            {
                "requirement_id": "req-3",
                "text": "Comfortable presenting to senior stakeholders.",
                "category": "stakeholder",
                "priority": "preferred",
                "basis": "inferred",
            },
        ],
    }


def scripted_model(*payloads: dict) -> tuple[FunctionModel, list[list[ModelMessage]]]:
    """A fake model that returns the given payloads in order and records each call."""
    calls: list[list[ModelMessage]] = []

    def respond(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        payload = payloads[len(calls)]
        calls.append(messages)
        return ModelResponse(parts=[TextPart(json.dumps(payload))])

    return FunctionModel(respond), calls


def test_analyze_jd_returns_validated_requirements() -> None:
    model, calls = scripted_model(
        requirements_payload("Must have 5+ years of experience with Python.")
    )

    result = analyze_jd(JD, model=model)

    assert isinstance(result, JobRequirements)
    assert [r.requirement_id for r in result.requirements] == ["req-1", "req-2", "req-3"]
    assert result.requirements[2].basis is Basis.INFERRED
    assert len(calls) == 1


def test_analyze_jd_retries_when_a_quote_is_not_in_the_jd() -> None:
    model, calls = scripted_model(
        requirements_payload("Must have 10+ years of experience with Python."),
        requirements_payload("Must have 5+ years of experience with Python."),
    )

    result = analyze_jd(JD, model=model)

    assert len(calls) == 2
    assert "req-2" in str(calls[1][-1])
    assert requirements_with_unsupported_quotes(JD_TEXT, result) == []


def test_quote_check_ignores_whitespace_and_case() -> None:
    requirements = JobRequirements.model_validate(
        requirements_payload("must have 5+ years\n  of experience with python.")
    )

    assert requirements_with_unsupported_quotes(JD_TEXT, requirements) == []


def test_explicit_requirement_needs_a_quote() -> None:
    with pytest.raises(ValidationError, match="needs a source_quote"):
        Requirement(
            requirement_id="req-1",
            text="Own the roadmap.",
            category="responsibility",
            priority="mandatory",
            basis="explicit",
        )


def test_duplicate_requirement_ids_are_rejected() -> None:
    payload = requirements_payload("Must have 5+ years of experience with Python.")
    payload["requirements"][1]["requirement_id"] = "req-1"

    with pytest.raises(ValidationError, match="duplicate IDs"):
        JobRequirements.model_validate(payload)


def test_prompt_wraps_the_jd_as_data() -> None:
    prompt = build_prompt(JD)

    assert "Target job title: AI Product Owner" in prompt
    assert prompt.endswith(f"<job_description>\n{JD_TEXT}\n</job_description>")
