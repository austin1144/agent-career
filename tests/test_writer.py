import json

import pytest
from pydantic_ai.messages import ModelMessage, ModelResponse, TextPart
from pydantic_ai.models.function import AgentInfo, FunctionModel

from agent_career.agents.writer import (
    NoApprovedClaimsError,
    write_application,
    writer_facts,
)
from agent_career.schemas.draft import (
    ApplicationDraft,
    draft_problems,
    numbers_in,
    render_cover_letter,
    render_resume,
)
from agent_career.schemas.job import JobRequirements
from agent_career.schemas.knowledge_base import (
    CareerClaim,
    CareerProfile,
    ContactInfo,
    Education,
    Employment,
    ImpactStatus,
    Metric,
    MetricKind,
    OwnershipLevel,
    Position,
    Project,
    RoleLens,
    Skill,
    Track,
    approve_claims,
    experience_years,
    get_track,
)
from agent_career.schemas.match import EvidenceMatrix, build_report


def make_profile() -> CareerProfile:
    profile = CareerProfile(
        profile_id="sample-candidate",
        contact=ContactInfo(full_name="Sam Sample", email="sam@example.com"),
        headline="Data Product Owner",
        employment=[
            Employment(
                employment_id="example-motors",
                employer="Example Motors",
                start="2020-04",
                end="2026-04",
                positions=[
                    Position(
                        position_id="example-po",
                        title="Product Owner",
                        start="2023",
                        end="2026-04",
                        role_note="also led the data team",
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
        education=[Education(degree="MSc AI", institution="Example University", year="2018")],
        skills=[
            Skill(name="Python", category="Technical"),
            Skill(name="Roadmaps", category="Product"),
        ],
        tracks=[
            Track(
                track_id="product_owner",
                headline="Data Product Owner",
                preferred_lens=RoleLens.PRODUCT_OWNERSHIP,
                key_skills=["Roadmaps"],
            ),
            Track(
                track_id="engineering",
                headline="Senior ML Engineer",
                preferred_lens=RoleLens.ENGINEERING,
                key_skills=["Python"],
                show_role_notes=False,
            ),
        ],
        projects=[
            Project(
                project_id="bid-warning",
                project_name="Bid Warning",
                employer="Example Motors",
                timeframe="2025",
                business_problem="Some purchases lost money.",
                project_objective="Warn buyers about loss-making bids.",
                actual_role="Data Scientist",
                claim_ids=["warning-logic"],
                metric_ids=["loss-baseline", "savings-estimate", "warning-rate"],
            )
        ],
        claims=[
            CareerClaim(
                claim_id="po-roadmap",
                position_id="example-po",
                text="Own and prioritize the roadmap for pricing products.",
                ownership_level=OwnershipLevel.OWNED,
                role_lens=RoleLens.PRODUCT_OWNERSHIP,
            ),
            CareerClaim(
                claim_id="po-workshops",
                position_id="example-po",
                text="Contributed to requirement workshops with 3 business teams.",
                ownership_level=OwnershipLevel.CONTRIBUTED,
            ),
            CareerClaim(
                claim_id="warning-logic",
                project_id="bid-warning",
                text="Defined the warning threshold with the business.",
                ownership_level=OwnershipLevel.OWNED,
                role_lens=RoleLens.ENGINEERING,
            ),
            CareerClaim(
                claim_id="ds-unapproved",
                position_id="example-ds",
                text="Developed pricing models.",
                ownership_level=OwnershipLevel.BUILT,
            ),
        ],
        metrics=[
            Metric(
                metric_id="loss-baseline",
                name="Annual losses before the project",
                value=120_000,
                unit="EUR/year",
                calculation_basis="Reported losses",
                kind=MetricKind.BASELINE,
                impact_status=ImpactStatus.MEASURED,
            ),
            Metric(
                metric_id="savings-estimate",
                name="Potential annual saving",
                value=60_000,
                unit="EUR/year",
                calculation_basis="Half of the baseline",
                impact_status=ImpactStatus.ESTIMATED,
            ),
            Metric(
                metric_id="warning-rate",
                name="Warning rate",
                value=4,
                unit="percent",
                calculation_basis="Unclear",
                impact_status=ImpactStatus.UNVERIFIED,
            ),
        ],
    )
    approve_claims(profile, ["po-roadmap", "po-workshops", "warning-logic"])
    return profile


def draft_payload(**changes: object) -> dict:
    payload = {
        "resume": {
            "summary": {
                "text": "Product owner for pricing products.",
                "claim_ids": ["po-roadmap"],
            },
            "sections": [
                {
                    "position_id": "example-po",
                    "bullets": [
                        {
                            "text": "Own and prioritize the pricing product roadmap.",
                            "claim_ids": ["po-roadmap"],
                        },
                        {
                            "text": "Defined a warning threshold with an estimated "
                            "saving of EUR 60k per year.",
                            "claim_ids": ["warning-logic"],
                        },
                    ],
                }
            ],
            "skills": ["Python"],
        },
        "cover_letter": {
            "paragraphs": [
                {"text": "I am applying for the Product Owner role.", "claim_ids": []},
                {
                    "text": "I own the roadmap for pricing products.",
                    "claim_ids": ["po-roadmap"],
                },
            ]
        },
    }
    payload.update(changes)
    return payload


def with_bullet(text: str, claim_ids: list[str], position_id: str = "example-po") -> dict:
    payload = draft_payload()
    payload["resume"]["sections"] = [
        {"position_id": position_id, "bullets": [{"text": text, "claim_ids": claim_ids}]}
    ]
    return payload


def rules(payload: dict) -> list[str]:
    draft = ApplicationDraft.model_validate(payload)
    return [problem.rule for problem in draft_problems(draft, make_profile())]


def test_a_grounded_draft_passes() -> None:
    assert rules(draft_payload()) == []


@pytest.mark.parametrize(
    ("text", "claim_ids", "rule"),
    [
        ("Cut losses by 35% across the fleet.", ["po-roadmap"], "unsupported_number"),
        (
            "Defined a threshold that saves EUR 60,000 per year.",
            ["warning-logic"],
            "estimate_stated_as_fact",
        ),
        (
            "Defined a threshold that saved EUR 120,000 per year.",
            ["warning-logic"],
            "baseline_stated_as_result",
        ),
        (
            "Defined a threshold with a 4% warning rate.",
            ["warning-logic"],
            "unsupported_number",
        ),
        ("Led requirement workshops.", ["po-workshops"], "ownership_overstated"),
        ("Built the pricing roadmap.", ["po-roadmap"], "ownership_overstated"),
        ("Developed pricing models.", ["ds-unapproved"], "unapproved_claim"),
        ("Ran the pricing roadmap.", ["po-invented"], "unknown_claim"),
    ],
)
def test_seeded_violations_are_caught(text: str, claim_ids: list[str], rule: str) -> None:
    assert rule in rules(with_bullet(text, claim_ids))


def test_number_from_the_claim_text_is_allowed() -> None:
    payload = with_bullet(
        "Contributed to requirement workshops with 3 business teams.", ["po-workshops"]
    )

    assert rules(payload) == []


def test_baseline_may_describe_the_problem() -> None:
    payload = with_bullet(
        "Defined a warning threshold for purchases losing EUR 120,000 a year.",
        ["warning-logic"],
    )

    assert rules(payload) == []


def test_claim_under_the_wrong_position_is_caught() -> None:
    payload = with_bullet(
        "Own and prioritize the pricing roadmap.", ["po-roadmap"], position_id="example-ds"
    )

    assert rules(payload) == ["claim_under_wrong_position"]


def test_unknown_skill_and_ungrounded_paragraph_are_caught() -> None:
    payload = draft_payload()
    payload["resume"]["skills"] = ["Kubernetes"]
    payload["cover_letter"]["paragraphs"][0]["text"] = "I led 12 squads."

    found = rules(payload)

    assert "unknown_skill" in found
    assert "unsupported_number" in found
    assert "ownership_overstated" in found


def test_numbers_are_read_in_common_formats() -> None:
    assert numbers_in("EUR 300k, 300,000 and 0.3M; 4% of 1.4 times") == {300_000, 4, 1.4}
    assert numbers_in("LightGBM, T-SQL and CI/CD") == set()


def make_requirements() -> JobRequirements:
    return JobRequirements.model_validate(
        {
            "job_title": "Product Owner",
            "company": "Acme",
            "summary": "Owns the pricing roadmap.",
            "requirements": [
                {
                    "requirement_id": "req-1",
                    "text": "Own the product roadmap.",
                    "category": "responsibility",
                    "priority": "mandatory",
                    "basis": "inferred",
                }
            ],
        }
    )


def make_report(profile: CareerProfile):
    matrix = EvidenceMatrix.model_validate(
        {
            "matches": [
                {
                    "requirement_id": "req-1",
                    "claim_ids": ["po-roadmap", "ds-unapproved"],
                    "match_type": "direct",
                    "strength": "strong",
                    "explanation": "Owns a roadmap.",
                }
            ]
        }
    )
    return build_report(matrix, make_requirements(), profile)


def scripted_model(*payloads: dict) -> tuple[FunctionModel, list[list[ModelMessage]]]:
    calls: list[list[ModelMessage]] = []

    def respond(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        payload = payloads[len(calls)]
        calls.append(messages)
        return ModelResponse(parts=[TextPart(json.dumps(payload))])

    return FunctionModel(respond), calls


def test_writer_sees_only_approved_claims_and_no_contact_details() -> None:
    profile = make_profile()

    facts = json.dumps(writer_facts(make_requirements(), make_report(profile), profile))

    assert "po-roadmap" in facts
    assert "ds-unapproved" not in facts
    assert "sam@example.com" not in facts
    assert "Sam Sample" not in facts
    # The unverified metric is withheld; the estimate is labelled.
    assert "Warning rate" not in facts
    assert '"treat_as": "estimate"' in facts


def test_writer_retries_until_the_draft_passes_the_checks() -> None:
    profile = make_profile()
    model, calls = scripted_model(
        with_bullet("Led requirement workshops.", ["po-workshops"]),
        draft_payload(),
    )

    draft = write_application(make_requirements(), make_report(profile), profile, model=model)

    assert len(calls) == 2
    assert "stronger than the cited claims" in str(calls[1][-1])
    assert draft_problems(draft, profile) == []


def test_writer_refuses_to_run_without_approved_claims() -> None:
    profile = make_profile()
    for claim in profile.claims:
        claim.approved_for_use = False
    model, calls = scripted_model(draft_payload())

    with pytest.raises(NoApprovedClaimsError):
        write_application(make_requirements(), make_report(profile), profile, model=model)

    assert calls == []


def test_rendering_adds_record_facts_the_model_did_not_write() -> None:
    profile = make_profile()
    draft = ApplicationDraft.model_validate(draft_payload())

    resume = render_resume(draft.resume, profile)
    letter = render_cover_letter(draft.cover_letter, profile)

    assert resume.startswith("# Sam Sample\nsam@example.com")
    assert "**Data Product Owner**" in resume
    assert (
        "### Product Owner (also led the data team), Example Motors (2023 to 2026-04)"
        in resume
    )
    assert "### Data Scientist, Example Motors (2020-04 to 2022)" in resume
    assert "- MSc AI, Example University (2018)" in resume
    assert letter.endswith("Sam Sample\n")


def test_track_changes_headline_and_emphasis_but_not_titles() -> None:
    profile = make_profile()
    track = get_track(profile, "engineering")
    draft = ApplicationDraft.model_validate(draft_payload())

    resume = render_resume(draft.resume, profile, track)
    facts = writer_facts(make_requirements(), make_report(profile), profile, track)
    emphasis = {c["claim_id"]: c["emphasis"] for c in facts["approved_claims"]}

    assert "**Senior ML Engineer**" in resume
    assert "### Product Owner, Example Motors (2023 to 2026-04)" in resume
    assert emphasis["warning-logic"] == "primary"
    assert emphasis["po-roadmap"] == "secondary"
    assert facts["track"]["key_skills"] == ["Python"]


def test_unknown_track_lists_the_available_ones() -> None:
    with pytest.raises(ValueError, match="Available: product_owner, engineering"):
        get_track(make_profile(), "sales")


def test_track_key_skills_must_be_recorded_skills() -> None:
    profile_data = make_profile().model_dump()
    profile_data["tracks"][0]["key_skills"] = ["Kubernetes"]

    with pytest.raises(ValueError, match="key_skills"):
        CareerProfile.model_validate(profile_data)


def test_years_worked_are_calculated_and_gaps_are_not_counted() -> None:
    profile = make_profile()
    profile.employment.append(
        Employment(
            employment_id="earlier",
            employer="Earlier Co",
            start="2015-09",
            end="2017-08",
            positions=[
                Position(position_id="earlier-1", title="Engineer", start="2015-09")
            ],
        )
    )

    # 2020-04 to 2026-04 is 72 months; 2015-09 to 2017-08 is 23 months.
    assert experience_years(profile) == {"Example Motors": 6, "Earlier Co": 1, "total": 7}


def test_years_worked_may_be_stated_only_as_years() -> None:
    about_years = with_bullet(
        "Own the pricing roadmap, drawing on 6 years at the company.", ["po-roadmap"]
    )
    not_about_years = with_bullet("Own the roadmap across 6 squads.", ["po-roadmap"])

    assert rules(about_years) == []
    assert rules(not_about_years) == ["unsupported_number"]
