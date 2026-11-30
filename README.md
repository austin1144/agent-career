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
| Final approval, DOCX export, interview preparation, manager agent | Planned |

The agents are built with Pydantic AI and call Claude. Their tests use a
scripted stand-in model, so the test suite needs no API key. The agents have
not yet been run against Claude.

## Quick start

```shell
uv sync
uv run pytest
uv run agent-career claims
```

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
| `src/agent_career/knowledge_base.py` | Career profile models, approval, JSON load and save |
| `src/agent_career/job.py` | Requirement models and the quote check |
| `src/agent_career/jd_analyst.py` | JD Analyst agent |
| `src/agent_career/profile_tools.py` | Read-only profile lookups used as agent tools |
| `src/agent_career/match.py` | Match matrix, its checks, and the match report |
| `src/agent_career/evidence_matcher.py` | Evidence Matcher agent |
| `src/agent_career/draft.py` | Draft models, the draft checks, and rendering |
| `src/agent_career/writer.py` | Writer agent |
| `src/agent_career/review.py` | Review findings, their checks, and the review-and-revise loop |
| `src/agent_career/reviewer.py` | Critical Reviewer agent |
| `src/agent_career/__init__.py` | Command-line interface |

## Development

Dependencies are managed with uv only.

```shell
uv run pytest
uv run ruff check .
```

Personal data lives in `data/private/`, which is excluded from Git. Tests use
made-up data.
