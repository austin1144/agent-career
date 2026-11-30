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

    args = parser.parse_args()
    load_dotenv()
    args.run(args)
