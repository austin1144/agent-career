# Agent Career POC

## Local career knowledge base

The first POC slice defines Pydantic models for the career profile (contact,
employment, education, skills, projects, claims, metrics, and evidence), with
local JSON persistence. The profile is stored at `data/private/profile.json`; it
is excluded from Git because it contains personal career information.

Claims have two depths. `overview` claims come straight from the resume and may
be reused as written but never strengthened. `elaborated` claims (currently one
project) also record the problem, role, contribution, impact, and evidence.
No claim is approved for use until it is reviewed.

Run the validation tests and linter with uv:

```shell
uv run pytest
uv run ruff check .
```

## JD Analyst

The first agent turns a job description into structured requirements. It is
built with Pydantic AI and calls Claude. Put a Claude API key in `.env`:

```shell
ANTHROPIC_API_KEY=...
```

Then run it on a text file containing the job description:

```shell
uv run agent-career analyze-jd jd.txt --title "AI Product Owner" --out data/private/jd.json
```

The job description is treated as untrusted input: the agent has no tools and
never sees the career profile. Every explicit requirement must carry a quote
that appears word for word in the job description; a deterministic check
rejects output that does not, and the agent retries up to two times.

Set `AGENT_CAREER_MODEL` to use a different model (default
`anthropic:claude-opus-5-5`). The tests use a fake model and need no key.

## Project documents

- [Scope and backlog](docs/scope.md): user stories, acceptance criteria, and the Definition of Done.
- [RAID log](docs/raid.md): risks, assumptions, issues, and dependencies.
