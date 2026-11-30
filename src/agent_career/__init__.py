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
    from agent_career.jd_analyst import JDInput, analyze_jd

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
    from agent_career.evidence_matcher import match_evidence
    from agent_career.job import JobRequirements
    from agent_career.knowledge_base import load_profile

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
    from agent_career.knowledge_base import load_profile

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
    from agent_career.knowledge_base import approve_claims, load_profile, save_profile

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

    from agent_career.draft import render_cover_letter, render_resume
    from agent_career.job import JobRequirements
    from agent_career.knowledge_base import get_track, load_profile
    from agent_career.match import EvidenceMatchReport
    from agent_career.writer import NoApprovedClaimsError, write_application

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

    args = parser.parse_args()
    load_dotenv()
    args.run(args)
