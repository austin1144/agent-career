import json
from datetime import UTC, datetime

import pytest
from test_review import finding, review_payload
from test_writer import draft_payload, make_profile, make_report, make_requirements

from agent_career.schemas.application import (
    ApplicationStore,
    InvalidMoveError,
    State,
    new_application,
)
from agent_career.schemas.draft import ApplicationDraft
from agent_career.schemas.review import Outcome, Review
from agent_career.workflow.pipeline import (
    Agents,
    RunLog,
    advance,
    approve_draft,
    reject,
    restart_from_match,
    waiting_on,
)

JD_TEXT = "Product Owner wanted. You will own the product roadmap."


def make_application(track_id: str | None = None):
    return new_application("Acme PO", JD_TEXT, "Product Owner", track_id=track_id)


class StandIns:
    """Scripted agents that count how often each one is called."""

    def __init__(self, reviews: list[dict] | None = None) -> None:
        self.reviews = [Review.model_validate(r) for r in reviews or [review_payload()]]
        self.calls: list[str] = []
        self.tracks_seen: list[str | None] = []

    def agents(self) -> Agents:
        def analyze(app):
            self.calls.append("analyze")
            return make_requirements()

        def match(requirements, profile):
            self.calls.append("match")
            return make_report(profile)

        def write(app, profile, track, previous, findings):
            self.calls.append("revise" if previous else "write")
            self.tracks_seen.append(track.track_id if track else None)
            return ApplicationDraft.model_validate(draft_payload())

        def review(app, profile, track, draft):
            self.calls.append("review")
            return self.reviews[self.calls.count("review") - 1]

        return Agents(analyze=analyze, match=match, write=write, review=review)


def test_run_goes_from_new_to_reviewed_and_then_waits_for_the_candidate() -> None:
    app, profile, stand_ins = make_application(), make_profile(), StandIns()

    advance(app, profile, stand_ins.agents())

    assert stand_ins.calls == ["analyze", "match", "write", "review"]
    assert app.state is State.REVIEWED
    assert app.review_outcome is Outcome.PASSED
    assert app.profile_version == profile.version
    assert "approve it" in waiting_on(app, profile)
    assert [move.to_state for move in app.history] == [
        State.JD_ANALYZED,
        State.EVIDENCE_MATCHED,
        State.DRAFTED,
        State.REVIEWED,
    ]


def test_run_stops_before_drafting_when_no_claim_is_approved() -> None:
    app, profile, stand_ins = make_application(), make_profile(), StandIns()
    for claim in profile.claims:
        claim.approved_for_use = False

    advance(app, profile, stand_ins.agents())

    assert stand_ins.calls == ["analyze", "match"]
    assert app.state is State.EVIDENCE_MATCHED
    assert "Approve the claims" in waiting_on(app, profile)


def test_missing_evidence_parks_the_application_with_questions() -> None:
    question = "What changed for the business?"
    stand_ins = StandIns(
        reviews=[
            review_payload(finding("needs_user_evidence", clarification_question=question))
        ]
    )
    app, profile = make_application(), make_profile()

    advance(app, profile, stand_ins.agents())

    assert app.state is State.NEEDS_CLARIFICATION
    assert app.questions == [question]
    with pytest.raises(InvalidMoveError, match="Only a reviewed draft"):
        approve_draft(app, profile)


def test_revisions_are_kept_as_versions() -> None:
    stand_ins = StandIns(reviews=[review_payload(finding()), review_payload()])
    app, profile = make_application(), make_profile()

    advance(app, profile, stand_ins.agents())

    assert stand_ins.calls == ["analyze", "match", "write", "review", "revise", "review"]
    assert [v.version for v in app.versions] == [1, 2]
    assert app.versions[0].review.findings
    assert app.versions[1].review.findings == []


def test_the_chosen_track_reaches_the_writer() -> None:
    app, profile, stand_ins = make_application("engineering"), make_profile(), StandIns()

    advance(app, profile, stand_ins.agents())

    assert stand_ins.tracks_seen == ["engineering"]


def test_approval_covers_the_exact_draft_and_is_lost_when_it_changes() -> None:
    app, profile = make_application(), make_profile()
    advance(app, profile, StandIns().agents())

    approval = approve_draft(app, profile, now=datetime(2026, 12, 1, tzinfo=UTC))

    assert app.state is State.APPROVED
    assert approval.version == 1
    assert app.approval_is_current
    app.latest.draft.resume.summary.text = "Edited after approval."
    assert not app.approval_is_current


def test_a_draft_cannot_be_approved_once_its_claim_is_no_longer_approved() -> None:
    app, profile = make_application(), make_profile()
    advance(app, profile, StandIns().agents())
    profile.claims[0].approved_for_use = False

    with pytest.raises(InvalidMoveError, match="no longer passes the code checks"):
        approve_draft(app, profile)

    assert app.state is State.REVIEWED


def test_only_allowed_moves_are_possible() -> None:
    app = make_application()

    with pytest.raises(InvalidMoveError, match="cannot go from new to approved"):
        app.move_to(State.APPROVED)

    reject(app, "role withdrawn")
    with pytest.raises(InvalidMoveError):
        app.move_to(State.JD_ANALYZED)


def test_starting_again_reruns_the_match_and_clears_the_approval() -> None:
    app, profile, stand_ins = make_application(), make_profile(), StandIns()
    advance(app, profile, stand_ins.agents())
    approve_draft(app, profile)

    restart_from_match(app)
    stand_ins.reviews.append(Review.model_validate(review_payload()))
    advance(app, profile, stand_ins.agents())

    assert stand_ins.calls.count("analyze") == 1
    assert stand_ins.calls.count("match") == 2
    assert app.state is State.REVIEWED
    assert app.approval is None


def test_a_failing_step_is_recorded_and_can_be_retried() -> None:
    app, profile, stand_ins = make_application(), make_profile(), StandIns()
    agents = stand_ins.agents()
    working_match = agents.match

    def broken_match(requirements, profile):
        raise RuntimeError("no API key")

    agents.match = broken_match
    advance(app, profile, agents)

    assert app.state is State.JD_ANALYZED
    assert app.last_error == "The match step failed. RuntimeError: no API key"

    agents.match = working_match
    advance(app, profile, agents)

    assert app.state is State.REVIEWED
    assert app.last_error is None
    assert stand_ins.calls.count("analyze") == 1


def test_record_survives_save_and_load(tmp_path) -> None:
    store = ApplicationStore(tmp_path / "applications")
    app, profile = make_application(), make_profile()
    advance(app, profile, StandIns().agents(), save=store.save)
    approve_draft(app, profile)
    store.save(app)

    reloaded = store.load("acme-po")

    assert reloaded == app
    assert reloaded.approval_is_current
    assert store.list_ids() == ["acme-po"]
    with pytest.raises(FileNotFoundError, match="Existing: acme-po"):
        store.load("missing")


def test_run_log_records_steps_without_personal_text(tmp_path) -> None:
    log_path = tmp_path / "run_log.jsonl"
    app, profile = make_application(), make_profile()

    advance(app, profile, StandIns().agents(), log=RunLog(log_path))

    text = log_path.read_text(encoding="utf-8")
    lines = [json.loads(line) for line in text.splitlines()]
    assert [line["step"] for line in lines] == ["analyze", "match", "draft", "review"]
    assert all(line["ok"] and line["application_id"] == "acme-po" for line in lines)
    assert lines[-1]["review_outcome"] == "passed"
    assert "roadmap" not in text
    assert "sam@example.com" not in text
