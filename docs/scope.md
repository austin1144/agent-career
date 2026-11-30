# Project scope and backlog

Last updated: 2026-11-30

## Goal

A local tool that turns one person's real work history into job-specific
resumes, cover letters, and interview preparation, where every statement can be
traced back to a recorded career claim and its evidence.

The rule the whole product enforces: **no evidence, no claim.**

## In scope

- A structured career knowledge base (profile, claims, metrics, evidence).
- Five agents: JD Analyst, Evidence Matcher, Writer, Critical Reviewer,
  Interview Coach.
- A manager agent that delegates to those agents (later stage; see S20).
- Retrieval over the user's own evidence documents, with citations.
- A workflow with human approval before anything is treated as final.
- An evaluation set and a regression run.
- A traceability matrix, an audit trail, and a system card.
- A Streamlit interface and DOCX export.

## Out of scope

- Submitting applications or contacting employers.
- More than one user, accounts, or hosting.
- Databricks, MLflow, OpenAI, or any model provider other than Claude.
- Scraping job boards or LinkedIn.
- Fine-tuning or training models.

## Definition of Done

A story is done when all of the following hold:

1. Every acceptance criterion on the story is met and demonstrated.
2. `uv run pytest` and `uv run ruff check .` pass.
3. New logic has unit tests that run without a model call.
4. For a story that adds or changes an agent or prompt: the regression run
   (S13) meets its thresholds, or the story records why it does not yet apply.
5. Hard rules are enforced in code, not only in a prompt.
6. No personal data, key, or private file is committed; `git status` is clean
   of anything under `data/private/`.
7. The README, the system card (S19), and the RAID log are updated where the
   story changes behaviour, risk, or a dependency.
8. The work is committed with the story ID in the message.

## Status key

- **Done**: meets the Definition of Done.
- **Built**: code and tests exist; one or more criteria are still open (noted).
- **To do**: not started.

## Epic 1: Career knowledge base

### S1. Import the resume as a structured profile (Built)

As the candidate, I want my resume held as structured data so that agents work
from recorded facts, not free text.

Acceptance criteria:

- The profile holds contact details, employment with positions, education,
  training, languages, skills, projects, claims, metrics, and evidence.
- Dates are `YYYY` or `YYYY-MM`; any other format is rejected.
- Every claim belongs to a project or a position that exists in the profile.
- A claim from the resume is stored at depth `overview` and is not approved.
- The profile round-trips through JSON without loss.

Open: none of the criteria is outstanding; closes when the owner confirms the
imported profile is correct.

### S2. Elaborate a project through an interview (To do)

As the candidate, I want an agent to ask me about one project at a time so that
overview claims become elaborated claims with evidence.

Acceptance criteria:

- The agent asks for the business problem, my role, my personal contribution,
  the measurable impact, and the supporting evidence.
- It proposes new or changed records; nothing is saved until I accept it.
- A proposed metric carries a unit, period, calculation basis, kind, and
  impact status.
- It never upgrades an estimated figure to measured or realized by itself.
- A session can be stopped and resumed without losing accepted records.

### S3. Review and approve claims (Built)

As the candidate, I want to approve each claim before it is reused so that
nothing I have not checked reaches an application.

Acceptance criteria:

- I can edit a claim's text, ownership level, and role lens.
- Approval is stored with a timestamp and a hash of the claim's content.
- Editing an approved claim removes its approval.
- Only approved claims are offered to the Writer.
- The profile version increases on every approved change.

Open: only wording, ownership level, and role lens can be edited in the
interface; adding a claim, and changing metrics or evidence, is still done in
the JSON file.

## Epic 2: Job description analysis

### S4. Extract requirements from a job description (Built)

As the candidate, I want a job description turned into a list of requirements
so that each one can be matched to evidence.

Acceptance criteria:

- Each requirement has an ID, category, mandatory or preferred flag, and a mark
  for stated or inferred.
- Every stated requirement carries a quote that appears word for word in the
  job description; a code check enforces this and triggers at most two retries.
- The agent has no tools and receives no career data.
- Instructions embedded in the job description do not change the output
  format or add requirements (covered by a reference case in S13).

Open: no reference case yet for the injection criterion (S13); not yet run
against a real model.

## Epic 3: Evidence matching

### S5. Search an evidence library (To do)

As the candidate, I want my own notes and documents searchable so that claims
can point to the passage that supports them.

Acceptance criteria:

- I can add text, Markdown, and PDF files to a private evidence folder.
- A search returns ranked passages with the file name and location.
- Each passage can be attached to an evidence record in the profile.
- Each document carries a classification (public, internal, confidential);
  confidential passages are never copied into generated output.
- On the reference queries (S13), the expected passage is in the top three
  results for at least 80% of queries.

### S6. Match requirements to evidence (Built)

As the candidate, I want each requirement matched to my strongest claims so
that I can see where I am strong and where I have a gap.

Acceptance criteria:

- The agent uses tools to search claims and the evidence library; it does not
  receive the whole profile in its prompt.
- Each match lists the requirement ID, claim IDs, match type (direct or
  transferable), strength, and a one-sentence reason.
- Every claim ID and project ID in the output exists in the profile; a code
  check enforces this.
- A requirement with no supporting claim is reported as a gap with a follow-up
  question, never filled with an invented match.
- On the reference cases (S13), at least 80% of expected matches are found and
  no unsupported requirement is marked as matched.
- The matrix shows each cited claim's approval status. The Matcher sees
  unapproved claims; approval is enforced at the Writer (S7).

Open: searches claims only until the evidence library exists (S5); not yet run
against a real model; no reference cases yet (S13).

## Epic 4: Document generation and review

### S7. Draft a resume and cover letter (Built)

As the candidate, I want a tailored draft so that I start from a relevant,
honest document.

Acceptance criteria:

- Every resume bullet and every factual sentence in the cover letter lists the
  claim IDs it relies on.
- Only approved claims are used.
- An overview claim is used at the strength written and gets no numbers.
- Employment order and dates match the profile exactly.
- Contact details are not sent to the model; they are inserted at export.
- A track tailors the draft to a job function: it sets the headline, the
  leading role lens, and the key skills, and leaves titles, employers, dates,
  and claim content unchanged.
- A position's role note is printed beside its official title, never in place
  of it.
- Years of experience come from a calculation over employment dates.

Open: not yet run against a real model; output is Markdown until DOCX export
(S15).

### S8. Check drafts against the evidence in code (Built)

As the candidate, I want hard rules checked by code so that a persuasive draft
cannot hide an unsupported statement.

Acceptance criteria:

- Every number in a draft appears in a metric linked to a cited claim.
- A metric with status `estimated` appears only with estimate wording.
- A baseline metric is never presented as a result.
- An ownership verb is allowed only at or below the claim's ownership level
  (for example, "led" requires `led`).
- A draft that fails any rule cannot be approved, whatever the Reviewer says.
- On the reference cases (S13), every seeded violation of these rules is
  caught.

Open: seeded violations are covered by unit tests, not yet by the reference
set (S13). Only numbers written in digits are checked. "Cannot be approved"
is enforced today by never writing a failing draft; the approval step itself
is S12.

### S9. Review drafts as a sceptical hiring manager (Built)

As the candidate, I want an independent review so that weak, vague, or
inflated statements are caught before a recruiter sees them.

Acceptance criteria:

- The Reviewer receives the draft, the requirements, and the cited evidence,
  and never the Writer's reasoning.
- Each finding has an ID, severity, affected claim IDs, the finding, a
  recommended action, and a disposition (pass, rewrite, needs user evidence,
  reject).
- Uncovered mandatory requirements are listed.
- On the reference cases (S13), the Reviewer flags at least 80% of seeded
  defects that the code check cannot catch (vague ownership, generic claims).

Open: not yet run against a real model, so the detection rate is unmeasured
(S13). The overall outcome is decided by code from the findings; the Reviewer
gives an action per finding (rewrite, needs user evidence, reject).

### S10. Revise or ask, with a limit (Built)

As the candidate, I want the system to stop and ask me when it lacks facts so
that it never improves a draft by inventing content.

Acceptance criteria:

- At most two automatic revision rounds run per draft.
- A finding with disposition "needs user evidence" stops revision and shows me
  a specific question.
- My answer is saved as a proposed claim or evidence record, subject to S3.
- Every draft version is kept and can be compared with the previous one.

Open: the candidate's answer is added to the profile by hand, not yet saved
as a proposed record; versions are compared by opening the files, with no
side-by-side view until the interface exists (S14).

## Epic 5: Workflow and approval

### S11. Track each application as a saved record (Built)

As the candidate, I want each application saved with its state so that I can
stop and continue days later.

Acceptance criteria:

- An application record holds the job description, the profile version, the
  requirements, the match matrix, drafts, findings, and approvals.
- States are: new, JD analysed, evidence matched, drafted, reviewed, needs
  clarification, approved, and rejected. and exported.
- A step that fails leaves the state unchanged and records the error, so the
  step can be retried. (This replaces a separate "failed" state.)
- Only allowed transitions are possible; an invalid one raises an error.
- Reloading the application restores it exactly.
- One command carries an application forward until it needs the candidate.

Open: not yet run against a real model.

### S12. Record approvals and runs (Built)

As the candidate, I want a record of what was approved and how each output was
produced so that any document can be explained later.

Acceptance criteria:

- Each approval stores what was approved, when, and the content hash.
- Each agent run logs a run ID, agent name, prompt version, model ID, input and
  output record IDs, check results, and token counts.
- The log contains IDs, not the text of claims or contact details.
- Export is blocked unless the exact draft version has an approval.

Open: the log records
application, draft, and profile versions, not individual claim IDs.

## Epic 6: Evaluation

### S13. Reference cases and a regression run (To do)

As the builder, I want a fixed set of cases with expected results so that I
know whether a prompt or model change helped or hurt.

Acceptance criteria:

- The set includes at least: three job descriptions with expected matches, a
  job description containing an injection attempt, drafts with seeded
  unsupported numbers, estimated figures stated as realized, team work stated
  as personal, and inflated ownership verbs.
- Cases use synthetic career data, so the set can be committed.
- One command runs the set and reports each threshold named in S4 to S9 as met
  or not met.
- Results are saved with the prompt versions and model ID used.
- Code checks are scored separately from model-judged measures; a style score
  never offsets an unsupported claim.

## Epic 7: Interface and export

### S14. Use the tool in a browser (Built, first version)

As the candidate, I want a simple interface so that I do not need the command
line.

Acceptance criteria:

- Five sections: profile, job description, evidence match, draft review,
  interview preparation.
- I can paste a job description, inspect the match matrix, read findings,
  answer clarification questions, compare versions, and approve.
- Selecting any bullet shows the claims and evidence behind it.

Open: three pages exist (applications, career profile, run log). Not yet in
the page: adding claims, answering clarification questions in place,
side-by-side version comparison, and interview preparation.

### S15. Export approved documents (Built)

Acceptance criteria:

- The resume and cover letter export as DOCX with contact details inserted.
- They also export as a designed PDF from a fixed template that code fills
  with the approved text.
- Only an approved draft version can be exported.
- The exported text is identical to the approved text.

Open: one PDF design exists; no photo, and no choice of template yet. The
DOCX layout is deliberately plain.

### S16. Export the traceability matrix (Built)

As the candidate, I want one table from requirement to evidence so that I can
defend every line in an interview.

Acceptance criteria:

- Each row links a requirement, the matched claims, their evidence and
  verification status, and the sentences in the final document that use them.
- Every factual sentence in the approved document appears in a row.
- Gaps appear as rows with no claim.
- The matrix exports as CSV.

Open: "every factual sentence" is met per place in the draft (a bullet or
paragraph), not per sentence within it.

## Epic 8: Interview preparation

### S17. Generate pitches and STAR stories (To do)

Acceptance criteria:

- Produces 30, 60, and 90 second pitches, three STAR stories, and five likely
  questions with answer guidance.
- Uses only the approved resume and approved claims; each story cites claim
  IDs.
- Passes the same code checks as S8.

### S18. Practise with a mock interviewer (To do)

As the candidate, I want to rehearse answers so that I can defend my claims
under follow-up questions.

Acceptance criteria:

- The agent asks one question at a time and follows up on my answer.
- It points out when my answer states something my profile does not support.
- It gives feedback after each answer against the STAR structure.
- A session transcript is saved.

## Epic 9: Responsible AI

### S19. Maintain a system card (To do)

Acceptance criteria:

- States the purpose, intended and excluded uses, data used and where it goes,
  the model and provider, the human review points, known limits, and the
  latest regression results.
- Lists each risk control and the story that implements it.
- Is updated whenever an agent, prompt, or model changes.

## Epic 10: Manager agent (later stage)

Build this after the code-controlled workflow (S11, S12) and the regression
run (S13) are done. The manager replaces the fixed order of steps, not the
checks: every rule it must respect is already enforced in code by then, and
the fixed workflow stays available as the baseline to compare against.

### S20. Delegate an application to a manager agent (To do)

As the candidate, I want to hand a job posting to one agent and let it decide
which specialist to call next so that I learn how delegation works and can
compare it with the fixed workflow.

Acceptance criteria:

- I give the manager a goal, such as "prepare an application for this
  posting", and it decides which agent to call and in what order.
- Each specialist (JD Analyst, Evidence Matcher, Writer, Critical Reviewer) is
  exposed to the manager as a tool; the manager does no analysis, matching, or
  writing itself.
- The manager works through the application record (S11). It cannot make a
  state transition the record does not allow.
- The manager cannot approve a claim, approve a draft, edit the profile, or
  export. When one of those is needed it stops and asks me.
- Every specialist output still passes its own code check; the manager cannot
  skip or override a check.
- The manager never sees the job posting text or contact details; it handles
  record IDs and summaries.
- A run has a limit on model requests and on cost, and stops with a clear
  message when it reaches either.
- Every delegation is logged with the manager's stated reason (S12).
- On the reference cases (S13), the manager's results meet the same thresholds
  as the fixed workflow, and the report compares the two on quality, number of
  model requests, and cost.

