import argparse
import sys
from pathlib import Path

from dotenv import load_dotenv

DEFAULT_PROFILE = Path("data/private/profile.json")


def _write(output: str, out: Path | None, message: str) -> None:
    if out:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(output, encoding="utf-8")
        print(f"{message} Saved to {out}")
    else:
        sys.stdout.write(output)


def _analyze_jd(args: argparse.Namespace) -> None:
    # Agent modules are imported inside commands so `--help` stays fast.
    from agent_career.agents.jd_analyst import JDInput, analyze_jd

    requirements = analyze_jd(
        JDInput(
            jd_text=args.jd_file.read_text(encoding="utf-8"),
            target_title=args.title,
            company_context=args.company_context,
        )
    )
    _write(
        requirements.model_dump_json(indent=2) + "\n",
        args.out,
        f"Extracted {len(requirements.requirements)} requirements.",
    )


def _match(args: argparse.Namespace) -> None:
    from agent_career.agents.evidence_matcher import match_evidence
    from agent_career.schemas.job import JobRequirements
    from agent_career.schemas.knowledge_base import load_profile

    requirements = JobRequirements.model_validate_json(
        args.requirements_file.read_text(encoding="utf-8")
    )
    report = match_evidence(requirements, load_profile(args.profile))

    for row in report.rows:
        if row.claims:
            unapproved = sum(1 for claim in row.claims if not claim.approved_for_use)
            status = f"{row.strength.value} {row.match_type.value}, {len(row.claims)} claim(s)"
            if unapproved:
                status += f", {unapproved} not approved"
        else:
            status = "GAP"
        print(
            f"{row.requirement_id:8} {row.priority.value:9} {status}", file=sys.stderr
        )
    gaps = sum(1 for row in report.rows if not row.claims)
    _write(
        report.model_dump_json(indent=2) + "\n",
        args.out,
        f"Matched {len(report.rows) - gaps} of {len(report.rows)} requirements; {gaps} gap(s).",
    )


def _claims(args: argparse.Namespace) -> None:
    from agent_career.schemas.knowledge_base import load_profile

    profile = load_profile(args.profile)
    approved = sum(1 for claim in profile.claims if claim.approved_for_use)
    print(f"{approved} of {len(profile.claims)} claims approved (profile v{profile.version})\n")
    for claim in profile.claims:
        mark = "approved" if claim.approved_for_use else "-"
        print(
            f"{claim.claim_id:28} {mark:9} {claim.depth.value:10} "
            f"{claim.ownership_level.value:12} {claim.text}"
        )


def _approve(args: argparse.Namespace) -> None:
    from agent_career.schemas.knowledge_base import (
        approve_claims,
        load_profile,
        save_profile,
    )

    profile = load_profile(args.profile)
    claim_ids = [c.claim_id for c in profile.claims] if args.all else args.claim_ids
    if not claim_ids:
        sys.exit("Name one or more claim IDs, or pass --all.")
    try:
        newly_approved = approve_claims(profile, claim_ids)
    except ValueError as error:
        sys.exit(str(error))
    if newly_approved:
        save_profile(profile, args.profile)
    print(
        f"Approved {len(newly_approved)} claim(s); profile is now v{profile.version}."
    )


def _draft(args: argparse.Namespace) -> None:
    from pydantic_ai.exceptions import UnexpectedModelBehavior

    from agent_career.agents.writer import NoApprovedClaimsError, write_application
    from agent_career.schemas.draft import render_cover_letter, render_resume
    from agent_career.schemas.job import JobRequirements
    from agent_career.schemas.knowledge_base import get_track, load_profile
    from agent_career.schemas.match import EvidenceMatchReport

    requirements = JobRequirements.model_validate_json(
        args.requirements_file.read_text(encoding="utf-8")
    )
    report = EvidenceMatchReport.model_validate_json(
        args.match_file.read_text(encoding="utf-8")
    )
    profile = load_profile(args.profile)
    try:
        track = get_track(profile, args.track) if args.track else None
    except ValueError as error:
        sys.exit(str(error))
    try:
        draft = write_application(requirements, report, profile, track=track)
    except NoApprovedClaimsError as error:
        sys.exit(str(error))
    except UnexpectedModelBehavior as error:
        sys.exit(
            "No draft was written: the Writer could not produce one that passes "
            f"the code checks within its retry limit.\n{error}"
        )

    args.out_dir.mkdir(parents=True, exist_ok=True)
    files = {
        "draft.json": draft.model_dump_json(indent=2) + "\n",
        "resume.md": render_resume(draft.resume, profile, track),
        "cover_letter.md": render_cover_letter(draft.cover_letter, profile),
    }
    for name, content in files.items():
        (args.out_dir / name).write_text(content, encoding="utf-8")
    print(f"Draft passed the code checks. Wrote {', '.join(files)} to {args.out_dir}")


def _review(args: argparse.Namespace) -> None:
    from pydantic_ai.exceptions import UnexpectedModelBehavior

    from agent_career.agents.reviewer import review_draft
    from agent_career.agents.writer import write_application
    from agent_career.schemas.draft import (
        ApplicationDraft,
        render_cover_letter,
        render_resume,
    )
    from agent_career.schemas.job import JobRequirements
    from agent_career.schemas.knowledge_base import get_track, load_profile
    from agent_career.schemas.match import EvidenceMatchReport
    from agent_career.schemas.review import Outcome, review_and_revise

    requirements = JobRequirements.model_validate_json(
        args.requirements_file.read_text(encoding="utf-8")
    )
    report = EvidenceMatchReport.model_validate_json(
        args.match_file.read_text(encoding="utf-8")
    )
    draft_file = args.dir / "draft.json"
    if not draft_file.exists():
        sys.exit(f"No draft.json in {args.dir}. Run `agent-career draft` first.")
    draft = ApplicationDraft.model_validate_json(draft_file.read_text(encoding="utf-8"))
    profile = load_profile(args.profile)
    try:
        track = get_track(profile, args.track) if args.track else None
    except ValueError as error:
        sys.exit(str(error))

    try:
        result = review_and_revise(
            draft,
            requirements,
            profile,
            review=lambda current: review_draft(
                current, requirements, profile, track=track
            ),
            revise=lambda current, findings: write_application(
                requirements,
                report,
                profile,
                track=track,
                previous=current,
                findings=[finding.model_dump(mode="json") for finding in findings],
            ),
        )
    except UnexpectedModelBehavior as error:
        sys.exit(f"The review stopped: an agent could not pass its checks.\n{error}")

    for round_ in result.rounds:
        version = f"v{round_.version}"
        files = {
            f"draft.{version}.json": round_.draft.model_dump_json(indent=2) + "\n",
            f"resume.{version}.md": render_resume(round_.draft.resume, profile, track),
            f"cover_letter.{version}.md": render_cover_letter(
                round_.draft.cover_letter, profile
            ),
        }
        if round_.review:
            files[f"review.{version}.json"] = round_.review.model_dump_json(indent=2) + "\n"
        for name, content in files.items():
            (args.dir / name).write_text(content, encoding="utf-8")
    (args.dir / "review_result.json").write_text(
        result.model_dump_json(indent=2) + "\n", encoding="utf-8"
    )

    last = result.rounds[-1]
    print(f"Outcome: {result.outcome.value} after {len(result.rounds)} version(s).")
    if last.review:
        print(f"Reviewer: {last.review.summary}")
        for finding in last.review.findings:
            print(
                f"  [{finding.severity.value}] {finding.location}: {finding.finding} "
                f"({finding.action.value})"
            )
        if last.review.uncovered_requirement_ids:
            print(
                "  Mandatory requirements not covered: "
                + ", ".join(last.review.uncovered_requirement_ids)
            )
    if result.outcome is Outcome.NEEDS_USER_EVIDENCE:
        print("\nQuestions only you can answer:")
        for question in result.questions:
            print(f"  - {question}")
        print(
            "Add the answers to your profile as claims or metrics, approve them, "
            "then draft and review again."
        )
    if result.outcome is Outcome.FAILED_CODE_CHECKS:
        print("\nThe draft breaks these hard rules and was not reviewed further:")
        for problem in result.code_problems:
            print(f"  - {problem.location}: {problem.message}")
    print(f"\nVersions and reviews are in {args.dir}")


def _store():
    from agent_career.schemas.application import ApplicationStore
    from agent_career.workflow.paths import applications_dir

    return ApplicationStore(applications_dir())


def _load_application(name: str):
    from agent_career.schemas.application import slugify

    try:
        return _store().load(slugify(name))
    except (FileNotFoundError, ValueError) as error:
        sys.exit(str(error))


def _print_status(app, profile) -> None:
    from agent_career.workflow.pipeline import waiting_on

    print(f"{app.application_id}: {app.state.value} ({app.target_title})")
    if app.latest:
        outcome = app.review_outcome.value if app.review_outcome else "not reviewed"
        print(f"  Draft version {app.latest.version}; review: {outcome}")
    if app.approval:
        current = "current" if app.approval_is_current else "OUT OF DATE"
        print(f"  Approved version {app.approval.version} ({current})")
    for question in app.questions:
        print(f"  Question: {question}")
    if app.last_error:
        print(f"  Last error: {app.last_error}")
    waiting = waiting_on(app, profile)
    if waiting:
        print(f"  Next: {waiting}")


def _export_markdown(app, profile) -> Path | None:
    """Write the latest draft as Markdown next to the record, for reading."""
    from agent_career.schemas.draft import render_cover_letter, render_resume
    from agent_career.schemas.knowledge_base import get_track

    if app.latest is None:
        return None
    track = get_track(profile, app.track_id) if app.track_id else None
    folder = _store().folder / app.application_id
    folder.mkdir(parents=True, exist_ok=True)
    version = f"v{app.latest.version}"
    (folder / f"resume.{version}.md").write_text(
        render_resume(app.latest.draft.resume, profile, track), encoding="utf-8"
    )
    (folder / f"cover_letter.{version}.md").write_text(
        render_cover_letter(app.latest.draft.cover_letter, profile), encoding="utf-8"
    )
    return folder


def _new(args: argparse.Namespace) -> None:
    from agent_career.schemas.application import new_application
    from agent_career.schemas.knowledge_base import get_track, load_profile

    profile = load_profile(args.profile)
    try:
        if args.track:
            get_track(profile, args.track)
        app = new_application(
            args.name,
            args.jd_file.read_text(encoding="utf-8"),
            args.title,
            company_context=args.company_context,
            track_id=args.track,
        )
    except ValueError as error:
        sys.exit(str(error))
    store = _store()
    if store.exists(app.application_id):
        sys.exit(f"An application named {app.application_id!r} already exists.")
    store.save(app)
    print(f"Created {app.application_id}. Continue with: agent-career run {app.application_id}")


def _run(args: argparse.Namespace) -> None:
    from agent_career.schemas.knowledge_base import load_profile
    from agent_career.workflow.paths import run_log_path
    from agent_career.workflow.pipeline import RunLog, advance, real_agents

    app = _load_application(args.name)
    profile = load_profile(args.profile)
    store = _store()
    advance(app, profile, real_agents(), log=RunLog(run_log_path()), save=store.save)
    store.save(app)
    folder = _export_markdown(app, profile)
    _print_status(app, profile)
    if folder:
        print(f"  Latest draft to read: {folder}")


def _status(args: argparse.Namespace) -> None:
    from agent_career.schemas.knowledge_base import load_profile

    profile = load_profile(args.profile)
    store = _store()
    names = [args.name] if args.name else store.list_ids()
    if not names:
        print("No applications yet. Start one with: agent-career new NAME JD_FILE --title TITLE")
    for name in names:
        _print_status(_load_application(name), profile)


def _approve_draft(args: argparse.Namespace) -> None:
    from agent_career.schemas.application import InvalidMoveError
    from agent_career.schemas.knowledge_base import load_profile
    from agent_career.workflow.pipeline import approve_draft

    app = _load_application(args.name)
    profile = load_profile(args.profile)
    try:
        approval = approve_draft(app, profile)
    except InvalidMoveError as error:
        sys.exit(str(error))
    _store().save(app)
    print(f"Approved version {approval.version} of {app.application_id}.")


def _export(args: argparse.Namespace) -> None:
    from agent_career.schemas.application import InvalidMoveError
    from agent_career.schemas.knowledge_base import load_profile
    from agent_career.workflow.export import export_application

    app = _load_application(args.name)
    profile = load_profile(args.profile)
    store = _store()
    folder = store.folder / app.application_id / "export"
    try:
        files = export_application(app, profile, folder)
    except InvalidMoveError as error:
        sys.exit(str(error))
    store.save(app)
    print(f"Exported version {app.latest.version} of {app.application_id}:")
    for path in files:
        print(f"  {path}")


def _restart(args: argparse.Namespace) -> None:
    from agent_career.schemas.application import InvalidMoveError
    from agent_career.workflow.pipeline import restart_from_match

    app = _load_application(args.name)
    try:
        restart_from_match(app)
    except InvalidMoveError as error:
        sys.exit(str(error))
    _store().save(app)
    print(f"{app.application_id} will match and draft again on the next run.")


def _reject(args: argparse.Namespace) -> None:
    from agent_career.schemas.application import InvalidMoveError
    from agent_career.workflow.pipeline import reject

    app = _load_application(args.name)
    try:
        reject(app, args.note or "")
    except InvalidMoveError as error:
        sys.exit(str(error))
    _store().save(app)
    print(f"{app.application_id} is closed as rejected.")


def main() -> None:
    parser = argparse.ArgumentParser(prog="agent-career")
    commands = parser.add_subparsers(dest="command", required=True)

    analyze = commands.add_parser(
        "analyze-jd", help="Extract structured requirements from a job description"
    )
    analyze.add_argument("jd_file", type=Path, help="Text file with the job description")
    analyze.add_argument("--title", required=True, help="Target job title")
    analyze.add_argument("--company-context", help="Optional notes about the company")
    analyze.add_argument("--out", type=Path, help="Write the JSON here instead of stdout")
    analyze.set_defaults(run=_analyze_jd)

    match = commands.add_parser(
        "match", help="Match analysed requirements to claims in the career profile"
    )
    match.add_argument(
        "requirements_file", type=Path, help="JSON written by analyze-jd"
    )
    match.add_argument("--profile", type=Path, default=DEFAULT_PROFILE)
    match.add_argument("--out", type=Path, help="Write the JSON here instead of stdout")
    match.set_defaults(run=_match)

    claims = commands.add_parser("claims", help="List claims and their approval status")
    claims.add_argument("--profile", type=Path, default=DEFAULT_PROFILE)
    claims.set_defaults(run=_claims)

    approve = commands.add_parser(
        "approve", help="Approve claims, as currently written, for use in applications"
    )
    approve.add_argument("claim_ids", nargs="*", help="Claim IDs to approve")
    approve.add_argument("--all", action="store_true", help="Approve every claim")
    approve.add_argument("--profile", type=Path, default=DEFAULT_PROFILE)
    approve.set_defaults(run=_approve)

    draft = commands.add_parser(
        "draft", help="Draft a resume and cover letter from approved claims"
    )
    draft.add_argument("requirements_file", type=Path, help="JSON written by analyze-jd")
    draft.add_argument("match_file", type=Path, help="JSON written by match")
    draft.add_argument("--out-dir", type=Path, required=True, help="Folder for the draft")
    draft.add_argument(
        "--track", help="Job function to tailor for, e.g. engineering or product_owner"
    )
    draft.add_argument("--profile", type=Path, default=DEFAULT_PROFILE)
    draft.set_defaults(run=_draft)

    review = commands.add_parser(
        "review", help="Review a draft critically and revise it, at most twice"
    )
    review.add_argument("requirements_file", type=Path, help="JSON written by analyze-jd")
    review.add_argument("match_file", type=Path, help="JSON written by match")
    review.add_argument(
        "--dir", type=Path, required=True, help="Folder containing draft.json"
    )
    review.add_argument("--track", help="The track the draft was written for")
    review.add_argument("--profile", type=Path, default=DEFAULT_PROFILE)
    review.set_defaults(run=_review)

    new = commands.add_parser("new", help="Start a tracked application from a job posting")
    new.add_argument("name", help="Short name for the application, e.g. acme-po")
    new.add_argument("jd_file", type=Path, help="Text file with the job description")
    new.add_argument("--title", required=True, help="Target job title")
    new.add_argument("--company-context", help="Optional notes about the company")
    new.add_argument("--track", help="Job function to tailor for")
    new.add_argument("--profile", type=Path, default=DEFAULT_PROFILE)
    new.set_defaults(run=_new)

    run = commands.add_parser(
        "run", help="Carry an application forward until it needs you"
    )
    run.add_argument("name")
    run.add_argument("--profile", type=Path, default=DEFAULT_PROFILE)
    run.set_defaults(run=_run)

    status = commands.add_parser("status", help="Show where applications stand")
    status.add_argument("name", nargs="?")
    status.add_argument("--profile", type=Path, default=DEFAULT_PROFILE)
    status.set_defaults(run=_status)

    approve_draft = commands.add_parser(
        "approve-draft", help="Approve the latest reviewed draft, exactly as it is"
    )
    approve_draft.add_argument("name")
    approve_draft.add_argument("--profile", type=Path, default=DEFAULT_PROFILE)
    approve_draft.set_defaults(run=_approve_draft)

    export = commands.add_parser(
        "export", help="Write the approved resume and cover letter as DOCX, plus the matrix"
    )
    export.add_argument("name")
    export.add_argument("--profile", type=Path, default=DEFAULT_PROFILE)
    export.set_defaults(run=_export)

    restart = commands.add_parser(
        "restart", help="Match and draft again after you changed your profile"
    )
    restart.add_argument("name")
    restart.set_defaults(run=_restart)

    reject_cmd = commands.add_parser("reject", help="Close an application you will not pursue")
    reject_cmd.add_argument("name")
    reject_cmd.add_argument("--note")
    reject_cmd.set_defaults(run=_reject)

    args = parser.parse_args()
    load_dotenv()
    args.run(args)
