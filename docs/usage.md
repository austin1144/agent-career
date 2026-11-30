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
`analyze-jd`, `match`, `draft`, and `review` call Claude and need one.

## Where your files go

Everything personal lives under `data/private/`, which is excluded from Git.

| File | What it is | Who writes it |
|---|---|---|
| `data/private/profile.json` | Your career profile | You, by editing the file |
| `data/private/jobs/<name>.txt` | A job posting, pasted as plain text | You |
| `data/private/jobs/<name>.requirements.json` | The analysed requirements | `analyze-jd` |
| `data/private/jobs/<name>.match.json` | The match report | `match` |
| `data/private/jobs/<name>/` | `draft.json`, `resume.md`, `cover_letter.md` | `draft` |
| `data/private/jobs/<name>/` | One draft, resume, cover letter, and review per version, plus `review_result.json` | `review` |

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

To tailor the draft to a job function, add `--track`:

```shell
uv run agent-career draft \
  data/private/jobs/acme-po.requirements.json \
  data/private/jobs/acme-po.match.json \
  --out-dir data/private/jobs/acme-po \
  --track product_owner
```

See [Apply for more than one job function](#apply-for-more-than-one-job-function).

This writes three files to the folder:

- `resume.md`: the resume, with your name, contact details, titles, employers,
  dates, education, and languages added from the profile.
- `cover_letter.md`: the cover letter.
- `draft.json`: the same content with the claim IDs behind every bullet and
  paragraph. Use it to trace any sentence back to its claim.

A draft is only written if it passes the code checks. If the Writer cannot
produce a passing draft in three attempts, the command says so and lists what
failed.

The checks catch unsupported numbers and inflated ownership. They do not judge
whether the document is persuasive or complete; the next step does.

### 6. Review and revise

```shell
uv run agent-career review \
  data/private/jobs/acme-po.requirements.json \
  data/private/jobs/acme-po.match.json \
  --dir data/private/jobs/acme-po
```

Pass the same `--track` you used for the draft, if any.

The Critical Reviewer reads the draft as a sceptical hiring manager and the
Writer revises, at most twice. The command ends with one of four outcomes:

| Outcome | Meaning | What you do |
|---|---|---|
| `passed` | The Reviewer has nothing left to change | Read the latest version |
| `needs_user_evidence` | A line can only improve with a fact that is not on record | Answer the questions shown: add the facts to your profile, approve them, then draft and review again |
| `revision_limit_reached` | Findings remain after two revisions | Read the remaining findings; usually the claims behind those lines are too thin |
| `failed_code_checks` | The draft breaks a hard rule, for example after a manual edit | Fix the listed problems or draft again |

Every version is kept in the folder so you can compare them:

- `resume.v1.md`, `cover_letter.v1.md`, `draft.v1.json`: the draft you started
  from; `v2` and `v3` are the revisions.
- `review.v1.json`: the Reviewer's findings on that version.
- `review_result.json`: the whole run, including any questions for you.

A review that passes is not an approval. Read the final version yourself
before you use it.

## Apply for more than one job function

Keep one profile. A **track** tailors the draft to a job function without
changing any fact.

| A track changes | A track never changes |
|---|---|
| The headline under your name | Job titles |
| Which claims lead (by role lens) | Employers and dates |
| Which key skills are listed first | Education and languages |
| Whether role notes are shown | What any claim says |

Tracks live under `tracks` in the profile. Each has:

- `track_id`: the name you pass to `--track`;
- `headline`: the line under your name, such as "Senior AI / ML Engineer";
- `preferred_lens`: `engineering`, `product_ownership`, or
  `product_management`. Claims with this role lens lead; the others stay
  available as supporting points;
- `key_skills`: recorded skills to list first;
- `show_role_notes`: whether to print role notes next to titles.

**When the work went beyond the title.** A position can carry a `role_note`,
for example "AI product owner responsibilities". It is printed after the
official title:

```text
Senior Data Scientist (AI product owner responsibilities), Example Motors (2023 to 2025)
```

The official title stays as it was, so it matches references and public
profiles, and the note says what you did.

**The same work, seen two ways.** One piece of work can have an engineering
claim (what you built) and a product claim (what you decided and coordinated).
Record them as separate claims with different role lenses, each with its own
ownership level, and approve each one only if you could defend it in an
interview.

**Years of experience** are calculated from your employment dates, and a draft
may state only those numbers. Time between jobs is not counted.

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
| `agent-career draft REQUIREMENTS MATCH --out-dir DIR [--track ID]` | Draft resume and cover letter | Yes |
| `agent-career review REQUIREMENTS MATCH --dir DIR [--track ID]` | Review the draft and revise it, at most twice | Yes |

`match`, `claims`, `approve`, and `draft` read `data/private/profile.json`
unless you pass `--profile`.

Set `AGENT_CAREER_MODEL` to use a different model, for example
`anthropic:claude-sonnet-5-5`. The default is `anthropic:claude-opus-5-5`. Set
`AGENT_CAREER_REVIEWER_MODEL` to give the Reviewer a different model from the
Writer.

## When something goes wrong

| What you see | Cause | What to do |
|---|---|---|
| An error mentioning the API key or authentication | No key in `.env`, or the key is invalid | Add `ANTHROPIC_API_KEY` to `.env` in the project folder |
| `No claim is approved for use` | The Writer only uses approved claims | Run `claims`, then `approve` |
| `Unknown track ...` | The track is not defined in the profile | Use one of the listed tracks, or add it under `tracks` |
| `Unknown claim IDs: [...]` | A typing mistake in an ID | Copy the ID from `claims` |
| A long list of validation errors when running `match` or `draft` | The input file was not produced by this project's commands | Re-create it with `analyze-jd` or `match` |
| `No draft was written` | The Writer broke a hard rule three times | Read the listed problems; often a claim is too thin for the job. Elaborate it or approve more claims |
| A validation error when loading the profile | A mistake in `profile.json` | The message names the claim or field; fix it and rerun |
