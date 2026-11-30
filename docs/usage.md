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

## Use the browser interface

The quickest way to use the project is the Streamlit page.

1. Start it from the project folder:

   ```shell
   uv run streamlit run app.py
   ```

2. Open the address it prints, normally `http://localhost:8501`. In a GitHub
   Codespace, VS Code shows a pop-up with **Open in Browser**; if you miss it,
   open the **Ports** tab and click the globe icon next to port 8501.
3. Stop it with `Ctrl+C` in the terminal.

The sidebar has three pages:

| Page | What you do there |
|---|---|
| Applications | Start an application by pasting a posting, run the agents, read the requirements, the evidence match, each draft version, and the review, then approve the draft |
| Career profile | See your claims and tracks, filter them, edit a claim, and approve claims |
| Run log | See every agent run with its model, prompt version, and token counts |

A typical session:

1. Open **Career profile** and approve the claims you stand behind.
2. Open **Applications**, expand **Start a new application**, fill in the name,
   the job title, the track, and paste the posting. Click **Create**.
3. Click **Run next steps**. The agents analyse, match, draft, and review, and
   stop when they need you. This takes a few minutes.
4. Read the **Evidence match**, **Draft**, and **Review** tabs. In **Draft**,
   the **Sources** tab shows the claims behind every line.
5. If the review asks you questions, add the facts to your profile, approve
   them, and click **Start again from the match**.
6. When you are satisfied, click **Approve this draft**.
7. Click **Export PDF and DOCX**, then use the download buttons for the
   designed PDFs, the plain DOCX files, and the traceability matrix.

The **Traceability** tab shows, at any time after the match, each requirement
with the claims that support it, their evidence, and the lines of the draft
that use them.

**Run next steps** is disabled until a Claude API key is in `.env`. Everything
else on the page works without one.

The page and the commands below work on the same saved records, so you can
switch between them freely.

## Where your files go

Everything personal lives under `data/private/`, which is excluded from Git.

| File | What it is | Who writes it |
|---|---|---|
| `data/private/profile.json` | Your career profile | You, in the browser page or by editing the file |
| `data/private/profile_history/` | Earlier versions of the profile | Kept automatically on every change |
| `data/private/applications/<name>.json` | The saved record of one application: posting, requirements, match, every draft version, reviews, approval | `new`, `run`, and the browser interface |
| `data/private/applications/<name>/` | The latest draft as Markdown, for reading | `run` |
| `data/private/applications/<name>/export/` | `resume.pdf`, `cover_letter.pdf`, `resume.docx`, `cover_letter.docx`, `traceability.csv` | `export` and the browser interface |
| `data/private/run_log.jsonl` | One line per agent run and step | `run` and the browser interface |
| `data/private/jobs/<name>.txt` | A job posting, pasted as plain text | You |
| `data/private/jobs/<name>.requirements.json` | The analysed requirements | `analyze-jd` |
| `data/private/jobs/<name>.match.json` | The match report | `match` |
| `data/private/jobs/<name>/` | `draft.json`, `resume.md`, `cover_letter.md` | `draft` |
| `data/private/jobs/<name>/` | One draft, resume, cover letter, and review per version, plus `review_result.json` | `review` |

`<name>` is a short label you choose for the application, such as `acme-po`.
The examples below use it.

There is no backup of `data/private/`. Keep a copy somewhere outside this
workspace.

## Run one application as a tracked record

This is the recommended way from the command line. One record holds the whole
application, and one command carries it forward.

```shell
uv run agent-career new acme-po data/private/jobs/acme-po.txt \
  --title "AI Product Owner" --track product_owner
uv run agent-career run acme-po
```

`run` works through analysis, matching, drafting, and review, and stops when
it needs you. It prints where the application stands and what to do next.
Run it again after you have acted; it continues from where it stopped.

| Command | When to use it |
|---|---|
| `agent-career status` | See every application and what each is waiting for |
| `agent-career approve-draft acme-po` | Approve the latest reviewed draft, exactly as it is |
| `agent-career export acme-po` | Write the approved resume and cover letter as designed PDF and plain DOCX, plus the traceability matrix |
| `agent-career restart acme-po` | Match and draft again after you changed your profile |
| `agent-career reject acme-po` | Close an application you will not pursue |

What `run` waits for:

- **Approved claims.** It stops before drafting until you have approved some.
- **Your answers.** If the Reviewer needs a fact that is not on record, the
  application moves to "needs clarification" and shows the questions.
- **Your approval.** A reviewed draft waits for `approve-draft`. Approval is
  refused if the draft no longer passes the code checks, and it stops applying
  if the draft changes afterwards.

**Export** writes five files to `data/private/applications/<name>/export/`:

- `resume.pdf` and `cover_letter.pdf`: the designed versions, for sending to
  people.
- `resume.docx` and `cover_letter.docx`: plain single-column versions, for
  upload portals, which often misread designed layouts.
- All four carry exactly the approved text.
- `traceability.csv`: one row per requirement and supporting claim, with the
  claim's evidence and the lines of the document that use it. A requirement
  with no claim is a row marked `gap`.

Export is refused unless the latest draft has your approval, has not changed
since, and still passes the code checks.

If a step fails, for example because the API key is missing, the record keeps
everything done so far and `run` retries that step next time.

## Run one application step by step

The individual commands below do the same work one step at a time and pass
files between steps. They are useful for learning what each agent does.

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

## Change the PDF design

The designed PDF is produced with Typst from three template files in
`src/agent_career/templates/`:

| File | What it controls |
|---|---|
| `theme.typ` | Colours, font, the header band, section headings, date labels |
| `resume.typ` | The resume layout: sidebar and work experience |
| `cover_letter.typ` | The cover letter layout |

To change the look, edit these files; the colours are named at the top of
`theme.typ`. The template receives the approved text as data and only decides
how it looks, so a design change cannot alter what the resume says. The font,
Fira Sans, is bundled in `templates/fonts/` under the SIL Open Font License.

Keep letter-spacing on headings small. Wide spacing makes the PDF's text read
as separate letters to resume-parsing software.

## Edit and approve claims

**In the browser.** On the **Career profile** page, under **Edit a claim**:

1. Choose the claim.
2. Change the wording, the ownership level, or the role lens.
3. Tick **Approve this claim as written above** if you stand behind it.
4. Click **Save claim**.

Saving an edit without ticking the box leaves the claim unapproved, even if it
was approved before: an approval covers the exact wording it was given for.

**Never set the approval fields by hand.** In `profile.json`, leave
`approved_for_use`, `approved_hash`, and `approved_at` alone. Approval is valid
only when all three agree, and the fingerprint is calculated from the claim's
content, so a hand-written value is ignored. Use the page or
`agent-career approve`.

**Earlier versions.** The profile has a version number that goes up with every
approval and every edit made through the page or the commands. The version
being replaced is copied to `data/private/profile_history/`, for example
`profile.v4.json`, so you can look back or restore one by copying it over
`profile.json`. A change you type directly into `profile.json` does not raise
the version and is not kept in the history.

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
| `agent-career new NAME FILE --title TITLE [--track ID]` | Start a tracked application | No |
| `agent-career run NAME` | Carry it forward until it needs you | Yes |
| `agent-career status [NAME]` | Show where applications stand | No |
| `agent-career approve-draft NAME` | Approve the latest reviewed draft | No |
| `agent-career export NAME` | Export PDF and DOCX documents and the traceability matrix | No |
| `agent-career restart NAME` | Match and draft again | No |
| `agent-career reject NAME` | Close an application | No |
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
| `cannot go from ... to ...` | The application is not in a state that allows that action | Run `status` to see what it is waiting for |
| `Unknown track ...` | The track is not defined in the profile | Use one of the listed tracks, or add it under `tracks` |
| `Unknown claim IDs: [...]` | A typing mistake in an ID | Copy the ID from `claims` |
| A long list of validation errors when running `match` or `draft` | The input file was not produced by this project's commands | Re-create it with `analyze-jd` or `match` |
| `No draft was written` | The Writer broke a hard rule three times | Read the listed problems; often a claim is too thin for the job. Elaborate it or approve more claims |
| A validation error when loading the profile | A mistake in `profile.json` | The message names the claim or field; fix it and rerun |
