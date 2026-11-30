# Usage guide

How to set up the project and run one job application through it. For why the
steps are shaped this way, see [how the workflow works](workflow.md).

Run every command from the project folder (the one containing
`pyproject.toml`).

## Set up

1. Install the dependencies:

   ```shell
   uv sync
   ```

2. Check the installation. This needs no API key:

   ```shell
   uv run pytest
   ```

3. To run the agents, create a file named `.env` in the project folder with a
   Claude API key from console.anthropic.com:

   ```shell
   ANTHROPIC_API_KEY=your-key-here
   ```

   A Claude Max or Pro subscription does not include API use; the key is billed
   separately. `.env` is excluded from Git.

Listing claims, approving claims, and running the tests work without a key.
`analyze-jd`, `match`, and `draft` call Claude and need one.

## Where your files go

Everything personal lives under `data/private/`, which is excluded from Git.

| File | What it is | Who writes it |
|---|---|---|
| `data/private/profile.json` | Your career profile | You, by editing the file |
| `data/private/jobs/<name>.txt` | A job posting, pasted as plain text | You |
| `data/private/jobs/<name>.requirements.json` | The analysed requirements | `analyze-jd` |
| `data/private/jobs/<name>.match.json` | The match report | `match` |
| `data/private/jobs/<name>/` | `draft.json`, `resume.md`, `cover_letter.md` | `draft` |

`<name>` is a short label you choose for the application, such as `acme-po`.
The examples below use it.

There is no backup of `data/private/`. Keep a copy somewhere outside this
workspace.

## Run one application

### 1. Save the job posting

Create `data/private/jobs/acme-po.txt` and paste the full posting into it.

### 2. Analyse it

```shell
uv run agent-career analyze-jd data/private/jobs/acme-po.txt \
  --title "AI Product Owner" \
  --out data/private/jobs/acme-po.requirements.json
```

Open the output and check it. Each requirement has an ID, a category, a
mandatory or preferred flag, and a quote from the posting when it was stated
there.

### 3. Match it to your profile

```shell
uv run agent-career match data/private/jobs/acme-po.requirements.json \
  --out data/private/jobs/acme-po.match.json
```

The terminal shows one line per requirement:

```text
req-1    mandatory strong direct, 2 claim(s), 2 not approved
req-2    mandatory moderate transferable, 1 claim(s), 1 not approved
req-3    preferred GAP
```

Open the report for the detail. For each gap it gives a follow-up question:
answering it with a real example is how a gap becomes a claim.

### 4. Review and approve claims

List your claims and their status:

```shell
uv run agent-career claims
```

Read each claim the match report relies on. If the wording, the ownership
level, or anything else is off, correct it in `data/private/profile.json`
first. Then approve the ones you stand behind:

```shell
uv run agent-career approve po-portfolio sds-mlops ds-pricing-models
```

Approval applies to the claim as written at that moment. If you edit a claim
later, it becomes unapproved again and you approve the new wording.

`--all` approves every claim. Use it only after reading them all.

### 5. Draft the resume and cover letter

```shell
uv run agent-career draft \
  data/private/jobs/acme-po.requirements.json \
  data/private/jobs/acme-po.match.json \
  --out-dir data/private/jobs/acme-po
```

This writes three files to the folder:

- `resume.md`: the resume, with your name, contact details, titles, employers,
  dates, education, and languages added from the profile.
- `cover_letter.md`: the cover letter.
- `draft.json`: the same content with the claim IDs behind every bullet and
  paragraph. Use it to trace any sentence back to its claim.

A draft is only written if it passes the code checks. If the Writer cannot
produce a passing draft in three attempts, the command says so and lists what
failed.

Read the draft critically before using it. The checks catch unsupported
numbers and inflated ownership; they do not judge whether the document is
persuasive or complete. The review step that does is not built yet.

## Edit your profile

The profile is a JSON file you edit by hand for now.

- **Add a claim:** add an entry under `claims` with a new `claim_id`, the
  `text`, an `ownership_level` (`led`, `owned`, `built`, `contributed`,
  `supported`), and either a `position_id` or a `project_id`.
- **Add a number:** add an entry under `metrics` with its `value`, `unit`,
  `calculation_basis`, a `kind` (`baseline` or `outcome`), and an
  `impact_status` (`estimated`, `measured`, `realized`, `unverified`,
  `unknown`). List its `metric_id` under the project. Only `estimated`,
  `measured`, and `realized` numbers can appear in a draft.
- **Check your edit:** run `uv run agent-career claims`. A mistake in the file,
  such as a claim pointing at a position that does not exist, is reported with
  the reason.

## Command reference

| Command | What it does | Needs a key |
|---|---|---|
| `agent-career analyze-jd FILE --title TITLE [--out FILE]` | Job posting to requirements | Yes |
| `agent-career match REQUIREMENTS [--out FILE]` | Requirements to match report | Yes |
| `agent-career claims` | List claims and approval status | No |
| `agent-career approve ID [ID ...]` or `--all` | Approve claims as written | No |
| `agent-career draft REQUIREMENTS MATCH --out-dir DIR` | Draft resume and cover letter | Yes |

`match`, `claims`, `approve`, and `draft` read `data/private/profile.json`
unless you pass `--profile`.

Set `AGENT_CAREER_MODEL` to use a different model, for example
`anthropic:claude-sonnet-5-5`. The default is `anthropic:claude-opus-5-5`.

## When something goes wrong

| What you see | Cause | What to do |
|---|---|---|
| An error mentioning the API key or authentication | No key in `.env`, or the key is invalid | Add `ANTHROPIC_API_KEY` to `.env` in the project folder |
| `No claim is approved for use` | The Writer only uses approved claims | Run `claims`, then `approve` |
| `Unknown claim IDs: [...]` | A typing mistake in an ID | Copy the ID from `claims` |
| A long list of validation errors when running `match` or `draft` | The input file was not produced by this project's commands | Re-create it with `analyze-jd` or `match` |
| `No draft was written` | The Writer broke a hard rule three times | Read the listed problems; often a claim is too thin for the job. Elaborate it or approve more claims |
| A validation error when loading the profile | A mistake in `profile.json` | The message names the claim or field; fix it and rerun |
