# Agent Career

A local tool that turns one person's real work history into job-specific
resumes and cover letters, where every statement traces back to a recorded
career claim.

The rule it enforces: **no evidence, no claim.** Models propose requirements,
matches, and wording; code checks each proposal against an approved career
profile and rejects what the profile does not support.

It is also a learning project for building agentic AI: structured output,
tool-using agents, deterministic guardrails, human approval, and evaluation.

## What works today

| Step | Status |
|---|---|
| Career profile with claims, metrics, and evidence | Built |
| JD Analyst: job posting to structured requirements | Built |
| Evidence Matcher: requirements to claims, using lookup tools | Built |
| Claim approval, tied to the claim's exact content | Built |
| Writer: resume and cover letter from approved claims, checked by code | Built |
| Critical Reviewer and the review-and-revise loop, run by code | Built |
| Job-function tracks: one profile, several tailored resumes | Built |
| Tracked application record, code-run workflow, final approval, run log | Built |
| Browser interface (Streamlit) | Built, first version |
| Export as designed PDF and plain DOCX, and the traceability matrix, gated on approval | Built |
| Evidence search, interview preparation, manager agent | Planned |

The agents are built with Pydantic AI and call Claude. Their tests use a
scripted stand-in model, so the test suite needs no API key. The agents have
not yet been run against Claude.

## Quick start

```shell
uv sync
uv run pytest
uv run agent-career claims
uv run streamlit run app.py
```

The last command opens the browser interface.

To run the agents, add a Claude API key to `.env` and follow the
[usage guide](docs/usage.md).

## Documents

- [Usage guide](docs/usage.md): setup, running one application step by step,
  editing the profile, and troubleshooting.
- [How the workflow works](docs/workflow.md): the steps, what each agent may
  see, and what code checks.
- [Scope and backlog](docs/scope.md): user stories, acceptance criteria, and
  the Definition of Done.
- [RAID log](docs/raid.md): risks, assumptions, issues, and dependencies.

## Code map

| File | Purpose |
|---|---|
| `src/agent_career/schemas/knowledge_base.py` | Career profile models, approval, JSON load and save |
| `src/agent_career/schemas/job.py` | Requirement models and the quote check |
| `src/agent_career/agents/jd_analyst.py` | JD Analyst agent |
| `src/agent_career/agents/profile_tools.py` | Read-only profile lookups used as agent tools |
| `src/agent_career/schemas/match.py` | Match matrix, its checks, and the match report |
| `src/agent_career/agents/evidence_matcher.py` | Evidence Matcher agent |
| `src/agent_career/schemas/draft.py` | Draft models, the draft checks, and rendering |
| `src/agent_career/agents/writer.py` | Writer agent |
| `src/agent_career/schemas/review.py` | Review findings, their checks, and the review-and-revise loop |
| `src/agent_career/agents/reviewer.py` | Critical Reviewer agent |
| `src/agent_career/agents/runs.py` | Collects a record of each agent run for the run log |
| `src/agent_career/schemas/application.py` | The saved application record, its states, and allowed moves |
| `src/agent_career/workflow/pipeline.py` | The orchestrator: runs the steps, final approval, run log |
| `src/agent_career/workflow/export.py` | Export, DOCX building, and the traceability matrix |
| `src/agent_career/workflow/pdf.py` | Fills the Typst templates to build the designed PDF |
| `src/agent_career/templates/` | The PDF design (Typst) and its bundled font |
| `src/agent_career/cli.py` | Command-line interface |
| `app.py` | Browser interface (Streamlit) |

## Development

Dependencies are managed with uv only.

```shell
uv run pytest
uv run ruff check .
```

Personal data lives in `data/private/`, which is excluded from Git. Tests use
made-up data.
