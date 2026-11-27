import argparse
import sys
from pathlib import Path

from dotenv import load_dotenv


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

    args = parser.parse_args()
    load_dotenv()

    # Imported here so `--help` works without the agent dependencies loading.
    from agent_career.jd_analyst import JDInput, analyze_jd

    requirements = analyze_jd(
        JDInput(
            jd_text=args.jd_file.read_text(encoding="utf-8"),
            target_title=args.title,
            company_context=args.company_context,
        )
    )
    output = requirements.model_dump_json(indent=2) + "\n"
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(output, encoding="utf-8")
        print(f"Wrote {len(requirements.requirements)} requirements to {args.out}")
    else:
        sys.stdout.write(output)
