import json

import pytest
from pydantic import ValidationError

from agent_career.schemas.knowledge_base import (
    CareerClaim,
    CareerProfile,
    ClaimDepth,
    Employment,
    EvidenceRecord,
    EvidenceType,
    ImpactStatus,
    Metric,
    MetricKind,
    OwnershipLevel,
    Position,
    Project,
    RoleLens,
    VerificationStatus,
    approve_claims,
    load_profile,
    save_profile,
)


def make_profile() -> CareerProfile:
    evidence = EvidenceRecord(
        evidence_id="dashboard-1",
        evidence_type=EvidenceType.DASHBOARD,
        description="Dashboard with historical business metrics",
    )
    metric = Metric(
        metric_id="losses-1",
        name="Historical red-zone losses",
        value=120_000,
        unit="EUR/year",
        time_period="Annual historical data",
        calculation_basis="Reported annual losses before the project",
        kind=MetricKind.BASELINE,
        impact_status=ImpactStatus.MEASURED,
        evidence_ids=[evidence.evidence_id],
    )
    claim = CareerClaim(
        claim_id="model-1",
        project_id="bid-warning-1",
        text="Developed model components with another data scientist.",
        ownership_level=OwnershipLevel.BUILT,
        role_lens=RoleLens.ENGINEERING,
        depth=ClaimDepth.ELABORATED,
        evidence_ids=[evidence.evidence_id],
    )
    resume_claim = CareerClaim(
        claim_id="ds-pricing-1",
        position_id="example-ds",
        text="Developed LightGBM models for vehicle pricing.",
        ownership_level=OwnershipLevel.BUILT,
    )
    employment = Employment(
        employment_id="example-motors",
        employer="Example Motors",
        start="2020-04",
        positions=[
            Position(
                position_id="example-ds",
                title="Data Scientist",
                start="2020-04",
                end="2022",
            )
        ],
    )
    project = Project(
        project_id="bid-warning-1",
        project_name="Bid Warning",
        employer="Example Motors",
        timeframe="Production rollout: September 2025",
        business_problem="Some vehicle purchases resulted in losses.",
        project_objective="Warn buyers when a bid enters a loss-making price range.",
        actual_role="Senior Data Scientist and Product Owner",
        claim_ids=[claim.claim_id],
        metric_ids=[metric.metric_id],
        evidence_ids=[evidence.evidence_id],
    )
    return CareerProfile(
        profile_id="sample-candidate",
        employment=[employment],
        projects=[project],
        claims=[claim, resume_claim],
        metrics=[metric],
        evidence=[evidence],
    )


def test_profile_json_round_trip(tmp_path) -> None:
    path = tmp_path / "career" / "profile.json"
    profile = make_profile()

    save_profile(profile, path)

    assert load_profile(path) == profile


def test_profile_rejects_claim_with_unknown_project() -> None:
    profile_data = make_profile().model_dump()
    profile_data["claims"][0]["project_id"] = "missing-project"

    with pytest.raises(ValidationError, match="unknown project"):
        CareerProfile.model_validate(profile_data)


def test_profile_rejects_unknown_evidence_reference() -> None:
    profile_data = make_profile().model_dump()
    profile_data["metrics"][0]["evidence_ids"] = ["missing-evidence"]

    with pytest.raises(ValidationError, match="unknown IDs"):
        CareerProfile.model_validate(profile_data)


def test_estimated_savings_are_not_marked_as_realized() -> None:
    metric = Metric(
        metric_id="estimated-savings",
        name="Potential avoided losses",
        value=60_000,
        unit="EUR/year",
        calculation_basis="Estimated as half of historical annual losses",
        impact_status=ImpactStatus.ESTIMATED,
    )

    assert metric.impact_status is ImpactStatus.ESTIMATED
    assert json.loads(metric.model_dump_json())["impact_status"] == "estimated"


def test_claims_require_human_approval_before_reuse() -> None:
    claim = make_profile().claims[0]

    assert claim.verification_status is VerificationStatus.SELF_REPORTED
    assert claim.approved_for_use is False


def test_resume_claims_default_to_overview_depth() -> None:
    resume_claim = make_profile().claims[1]

    assert resume_claim.depth is ClaimDepth.OVERVIEW
    assert resume_claim.approved_for_use is False


def test_claim_requires_project_or_position() -> None:
    with pytest.raises(ValidationError, match="project or a position"):
        CareerClaim(
            claim_id="orphan",
            text="Did something somewhere.",
            ownership_level=OwnershipLevel.CONTRIBUTED,
        )


def test_profile_rejects_claim_with_unknown_position() -> None:
    profile_data = make_profile().model_dump()
    profile_data["claims"][1]["position_id"] = "missing-position"

    with pytest.raises(ValidationError, match="unknown position"):
        CareerProfile.model_validate(profile_data)


def test_baseline_metric_cannot_be_realized_impact() -> None:
    with pytest.raises(ValidationError, match="baseline"):
        Metric(
            metric_id="baseline-1",
            name="Historical losses",
            value=120_000,
            unit="EUR/year",
            calculation_basis="Losses before the project",
            kind=MetricKind.BASELINE,
            impact_status=ImpactStatus.REALIZED,
        )


@pytest.mark.parametrize("value", ["April 2020", "2020-13", "20-04"])
def test_position_rejects_unstructured_dates(value: str) -> None:
    with pytest.raises(ValidationError):
        Position(position_id="p", title="Data Scientist", start=value)


def test_approval_survives_a_save_and_bumps_the_version(tmp_path) -> None:
    profile = make_profile()

    assert approve_claims(profile, ["model-1"]) == ["model-1"]
    assert approve_claims(profile, ["model-1"]) == []
    save_profile(profile, tmp_path / "profile.json")
    reloaded = load_profile(tmp_path / "profile.json")

    assert reloaded.version == 2
    assert reloaded.claims[0].approved_for_use is True
    assert reloaded.claims[0].approved_at is not None


def test_editing_an_approved_claim_removes_its_approval() -> None:
    profile = make_profile()
    approve_claims(profile, ["model-1"])
    profile_data = profile.model_dump()
    profile_data["claims"][0]["text"] = "Led all model development."

    edited = CareerProfile.model_validate(profile_data)

    assert edited.claims[0].approved_for_use is False
    assert edited.claims[0].approved_hash is None


def test_approval_flag_without_a_matching_hash_is_ignored() -> None:
    profile_data = make_profile().model_dump()
    profile_data["claims"][0]["approved_for_use"] = True

    assert CareerProfile.model_validate(profile_data).claims[0].approved_for_use is False


def test_approving_an_unknown_claim_fails() -> None:
    with pytest.raises(ValueError, match="Unknown claim IDs"):
        approve_claims(make_profile(), ["missing"])


def test_editing_a_claim_removes_approval_and_bumps_the_version() -> None:
    from agent_career.schemas.knowledge_base import edit_claim

    profile = make_profile()
    approve_claims(profile, ["model-1"])
    version = profile.version

    assert edit_claim(profile, "model-1", text="  Built the model components.  ") is True

    claim = profile.claims[0]
    assert claim.text == "Built the model components."
    assert claim.approved_for_use is False
    assert profile.version == version + 1
    assert edit_claim(profile, "model-1", text="Built the model components.") is False
    assert profile.version == version + 1


def test_editing_rejects_empty_text_and_unknown_claims() -> None:
    from agent_career.schemas.knowledge_base import edit_claim

    profile = make_profile()
    with pytest.raises(ValueError, match="cannot be empty"):
        edit_claim(profile, "model-1", text="   ")
    with pytest.raises(ValueError, match="Unknown claim ID"):
        edit_claim(profile, "missing", text="Something.")


def test_saving_a_new_version_keeps_the_one_it_replaced(tmp_path) -> None:
    path = tmp_path / "profile.json"
    profile = make_profile()
    save_profile(profile, path)
    assert not (tmp_path / "profile_history").exists()

    approve_claims(profile, ["model-1"])
    save_profile(profile, path)

    kept = tmp_path / "profile_history" / "profile.v1.json"
    assert load_profile(kept).claims[0].approved_for_use is False
    assert load_profile(path).version == 2
