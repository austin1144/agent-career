"""Runs an application through the agents, one state at a time.

This is the orchestrator. It is plain code: it decides which agent runs next,
stops wherever the candidate has to act, and refuses moves the record does not
allow. The agents themselves never decide what happens next.
"""

import json
import uuid
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path

from agent_career.agents.runs import collect_runs
from agent_career.schemas.application import (
    Application,
    Approval,
    DraftVersion,
    InvalidMoveError,
    State,
    draft_hash,
)
from agent_career.schemas.draft import ApplicationDraft, draft_problems
from agent_career.schemas.job import JobRequirements
from agent_career.schemas.knowledge_base import CareerProfile, Track, get_track
from agent_career.schemas.match import EvidenceMatchReport
from agent_career.schemas.review import Finding, Outcome, Review, review_and_revise


@dataclass
class Agents:
    """The four agents as plain functions, so tests can swap in stand-ins."""

    analyze: Callable[[Application], JobRequirements]
    match: Callable[[JobRequirements, CareerProfile], EvidenceMatchReport]
    write: Callable[
        [Application, CareerProfile, Track | None, ApplicationDraft | None, list[Finding]],
        ApplicationDraft,
    ]
    review: Callable[[Application, CareerProfile, Track | None, ApplicationDraft], Review]


def real_agents() -> Agents:
    """The agents that call Claude. Imported here so tests never load them by accident."""
    from agent_career.agents.evidence_matcher import match_evidence
    from agent_career.agents.jd_analyst import JDInput, analyze_jd
    from agent_career.agents.reviewer import review_draft
    from agent_career.agents.writer import write_application

    return Agents(
        analyze=lambda app: analyze_jd(
            JDInput(
                jd_text=app.jd_text,
                target_title=app.target_title,
                company_context=app.company_context,
            )
        ),
        match=match_evidence,
        write=lambda app, profile, track, previous, findings: write_application(
            app.requirements,
            app.match_report,
            profile,
            track=track,
            previous=previous,
            findings=[finding.model_dump(mode="json") for finding in findings] or None,
        ),
        review=lambda app, profile, track, draft: review_draft(
            draft, app.requirements, profile, track=track
        ),
    )


class RunLog:
    """Appends one line per agent run or step to a JSON Lines file.

    Lines hold IDs, versions and counts only: no claim text, no posting text,
    no contact details.
    """

    def __init__(self, path: Path | None) -> None:
        self.path = path

    def write(self, **entry: object) -> None:
        if self.path is None:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        line = {
            "run_id": uuid.uuid4().hex,
            "at": datetime.now(UTC).isoformat(timespec="seconds"),
            **entry,
        }
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(line) + "\n")


def _track(application: Application, profile: CareerProfile) -> Track | None:
    return get_track(profile, application.track_id) if application.track_id else None


def _step_analyze(app: Application, profile: CareerProfile, agents: Agents) -> None:
    app.requirements = agents.analyze(app)
    app.move_to(State.JD_ANALYZED, f"{len(app.requirements.requirements)} requirements")


def _step_match(app: Application, profile: CareerProfile, agents: Agents) -> None:
    app.match_report = agents.match(app.requirements, profile)
    app.profile_version = profile.version
    gaps = sum(1 for row in app.match_report.rows if not row.claims)
    app.move_to(State.EVIDENCE_MATCHED, f"{gaps} gap(s)")


def _step_draft(app: Application, profile: CareerProfile, agents: Agents) -> None:
    draft = agents.write(app, profile, _track(app, profile), None, [])
    app.versions = [DraftVersion(version=1, draft=draft)]
    app.approval = None
    app.review_outcome = None
    app.questions = []
    app.code_problems = []
    app.profile_version = profile.version
    app.move_to(State.DRAFTED, "version 1")


def _step_review(app: Application, profile: CareerProfile, agents: Agents) -> None:
    track = _track(app, profile)
    result = review_and_revise(
        app.latest.draft,
        app.requirements,
        profile,
        review=lambda draft: agents.review(app, profile, track, draft),
        revise=lambda draft, findings: agents.write(app, profile, track, draft, findings),
    )
    app.versions = [
        DraftVersion(version=r.version, draft=r.draft, review=r.review)
        for r in result.rounds
    ]
    app.review_outcome = result.outcome
    app.questions = result.questions
    app.code_problems = result.code_problems

    if result.outcome is Outcome.FAILED_CODE_CHECKS:
        # The record no longer supports this draft, usually because a claim it
        # relies on was edited. Go back so the next run drafts again.
        app.move_to(State.EVIDENCE_MATCHED, "draft failed the code checks")
    elif result.outcome is Outcome.NEEDS_USER_EVIDENCE:
        app.move_to(State.NEEDS_CLARIFICATION, f"{len(result.questions)} question(s)")
    else:
        app.move_to(State.REVIEWED, result.outcome.value)


_STEPS: dict[State, tuple[str, Callable[[Application, CareerProfile, Agents], None]]] = {
    State.NEW: ("analyze", _step_analyze),
    State.JD_ANALYZED: ("match", _step_match),
    State.EVIDENCE_MATCHED: ("draft", _step_draft),
    State.DRAFTED: ("review", _step_review),
}


def waiting_on(app: Application, profile: CareerProfile) -> str | None:
    """What the candidate must do before the workflow can continue, if anything."""
    if app.state is State.EVIDENCE_MATCHED and not any(
        claim.approved_for_use for claim in profile.claims
    ):
        return "Approve the claims you stand behind; the Writer uses approved claims only."
    if app.state is State.NEEDS_CLARIFICATION:
        return (
            "Answer the Reviewer's questions by adding the facts to your profile and "
            "approving them, then start again from the match."
        )
    if app.state is State.REVIEWED:
        return "Read the latest draft and its findings, then approve it or start again."
    if app.state is State.APPROVED:
        if not app.approval_is_current:
            return "The approval is out of date."
        return "Export the approved documents."
    return None


def advance(
    app: Application,
    profile: CareerProfile,
    agents: Agents,
    log: RunLog | None = None,
    save: Callable[[Application], None] | None = None,
) -> Application:
    """Run agent steps until the application needs the candidate, or a step fails.

    The record is saved after every step, so a failure never loses earlier work.
    """
    log = log or RunLog(None)
    app.last_error = None
    while app.state in _STEPS and waiting_on(app, profile) is None:
        name, step = _STEPS[app.state]
        started_in = app.state
        with collect_runs() as runs:
            try:
                step(app, profile, agents)
                error = None
            except Exception as failure:  # noqa: BLE001 - any failure stops the run cleanly
                error = f"{type(failure).__name__}: {failure}"
        for run in runs:
            log.write(
                application_id=app.application_id,
                step=name,
                profile_version=profile.version,
                **asdict(run),
            )
        log.write(
            application_id=app.application_id,
            step=name,
            from_state=started_in.value,
            to_state=app.state.value,
            ok=error is None,
            error_type=error.split(":")[0] if error else None,
            draft_version=app.latest.version if app.latest else None,
            review_outcome=app.review_outcome.value if app.review_outcome else None,
            profile_version=profile.version,
        )
        if error:
            app.last_error = f"The {name} step failed. {error}"
        if save:
            save(app)
        if error:
            break
    return app


def approve_draft(
    app: Application, profile: CareerProfile, now: datetime | None = None
) -> Approval:
    """Record the candidate's approval of the latest draft, exactly as it is.

    Refused unless the draft has been reviewed and still passes the code checks
    against the profile as it is today.
    """
    if app.state is not State.REVIEWED or app.latest is None:
        raise InvalidMoveError(
            f"Only a reviewed draft can be approved; this application is "
            f"{app.state.value}."
        )
    problems = draft_problems(app.latest.draft, profile)
    if problems:
        listed = "; ".join(f"{p.location}: {p.message}" for p in problems)
        raise InvalidMoveError(
            f"The draft no longer passes the code checks, so it cannot be approved. {listed}"
        )
    at = now or datetime.now(UTC)
    app.approval = Approval(
        version=app.latest.version,
        content_hash=draft_hash(app.latest.draft),
        approved_at=at,
        profile_version=profile.version,
    )
    app.move_to(State.APPROVED, f"version {app.latest.version}", now=at)
    return app.approval


def restart_from_match(app: Application) -> None:
    """Go back so the next run matches and drafts again, after the profile changed."""
    app.move_to(State.JD_ANALYZED, "start again from the match")
    app.approval = None


def reject(app: Application, note: str = "") -> None:
    app.move_to(State.REJECTED, note)
