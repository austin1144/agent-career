# How the workflow works

This page explains what happens between "here is a job posting" and "here is a
resume I can defend", and who does each step: a person, a model, or plain code.

For the commands themselves, see the [usage guide](usage.md).

## The rule behind the design

**No evidence, no claim.** A model is good at reading a job posting and at
writing, and unreliable about facts. So the workflow never lets a model be the
source of a fact about the candidate:

- Facts live in the career profile, written and approved by a person.
- Models propose: requirements, matches, wording.
- Code checks every proposal against the profile and rejects what does not
  hold. A rejected proposal goes back to the model with the reasons, at most
  twice.

## The steps

```mermaid
flowchart TD
    P[(Career profile<br/>claims, metrics, evidence)]
    JD[/Job description text/]

    JD --> A[1. JD Analyst<br/>model, no tools]
    A --> AC{Quotes appear<br/>in the posting?}
    AC -- no, retry --> A
    AC -- yes --> R[/Requirements/]

    R --> M[2. Evidence Matcher<br/>model with lookup tools]
    P -. read-only tools .-> M
    M --> MC{Every requirement covered?<br/>Every claim ID real?}
    MC -- no, retry --> M
    MC -- yes --> X[/Match report<br/>matches and gaps/]

    X --> H1[3. You review the report<br/>and approve claims]
    H1 --> P

    X --> W[4. Writer<br/>model, sees approved claims only]
    P -. approved claims .-> W
    W --> WC{Numbers, estimates,<br/>ownership verbs hold?}
    WC -- no, retry --> W
    WC -- yes --> D[/Draft resume<br/>and cover letter/]

    D --> V[5. Critical Reviewer<br/>model, sees draft and cited claims]
    V --> VC{Findings?}
    VC -- rewrite, at most twice --> W
    VC -- a fact is missing --> Q[You answer a question<br/>and add it to the profile]
    Q --> P
    VC -- none --> H2[6. You approve the final version]
    H2 --> E[7. Export PDF, DOCX and traceability matrix]
    E --> I[8. Interview preparation<br/>planned]
```

| Step | Who acts | What goes in | What comes out | Status |
|---|---|---|---|---|
| 0. Build the profile | You | Your resume and project details | `profile.json` | Built |
| 1. Analyse the posting | JD Analyst (model) | Job description text | Requirements | Built |
| 2. Match evidence | Evidence Matcher (model with tools) | Requirements, profile | Match report | Built |
| 3. Approve claims | You | Match report | Approved claims in the profile | Built |
| 4. Draft | Writer (model) | Requirements, match report, approved claims | Resume and cover letter | Built |
| 5. Review and revise | Critical Reviewer and Writer (models), loop run by code | Draft, requirements, cited claims | Findings, revised versions, questions for you | Built |
| 6. Approve the final version | You | Draft and findings | Approval tied to the exact draft | Built |
| 7. Export | Code | Approved version | Designed PDF and plain DOCX resume and cover letter, traceability matrix | Built |
| 8. Interview preparation | Interview Coach (model) | Approved version | Pitches, STAR stories, practice | Planned |

"Built" means the code and its tests exist. The agents have so far been tested
against a scripted stand-in model, not against Claude.

## The orchestrator

A small piece of plain code runs the steps in order. It is the only thing that
decides which agent runs next; no agent calls another or chooses the next step.

Each application is one saved record with a state. The orchestrator runs
agent steps until the application needs you, saves the record after every
step, and then stops.

```mermaid
stateDiagram-v2
    [*] --> new
    new --> jd_analyzed: JD Analyst
    jd_analyzed --> evidence_matched: Evidence Matcher
    evidence_matched --> drafted: Writer (needs approved claims)
    drafted --> reviewed: review loop finished
    drafted --> needs_clarification: a fact is missing
    drafted --> evidence_matched: draft failed the code checks
    reviewed --> approved: you approve
    approved --> exported: you export
    exported --> jd_analyzed: you start again
    reviewed --> jd_analyzed: you start again
    needs_clarification --> jd_analyzed: you start again
    approved --> jd_analyzed: you start again
```

Any state except "rejected" can also move to "rejected" when you close the
application.

Rules the record enforces:

- Only the moves in the diagram are possible. Anything else is refused with a
  message.
- Drafting waits until at least one claim is approved.
- Only a reviewed draft can be approved, and only if it still passes the code
  checks against the profile as it is today.
- An approval stores a fingerprint of the draft. If the draft changes, the
  approval no longer counts.
- Export needs a current approval and a draft that still passes the code
  checks. The PDF and DOCX files are filled by code with the text you
  approved, so the wording is identical.
- A step that fails leaves the state where it was and records the error, so
  the same step is retried on the next run.

Every agent run and every step is written to a run log with the agent, prompt
version, model, token counts, and the application and profile versions. The
log holds no claim text, posting text, or contact details.

## What each agent may see and do

| Agent | Sees | Tools | Cannot do |
|---|---|---|---|
| JD Analyst | The job posting only | None | Read the profile; act on instructions hidden in the posting |
| Evidence Matcher | The requirements; whatever it looks up | Career outline, claim search, claims for a position or project, project detail | Change the profile; see contact details |
| Writer | Requirements, match report, approved claims and their usable numbers | None | See unapproved claims, unverified numbers, or contact details |
| Critical Reviewer | Requirements, the draft, and the claims each line cites | None | See the Writer's instructions or reasoning; pass a draft that fails the code checks |

The job posting is treated as untrusted text. It reaches only the JD Analyst,
which has nothing to act with. Later agents receive the Analyst's structured
output, not the posting.

## What code checks

These checks run on every model output. They do not depend on a model's
opinion, and a draft that fails them is never written to disk.

**After the JD Analyst**

- Every requirement marked "explicit" carries a quote found word for word in
  the posting.

**After the Evidence Matcher**

- Every requirement appears exactly once.
- Every cited claim exists in the profile.
- A requirement with no claim is a gap, with a follow-up question.

**After the Writer**

- Every cited claim exists and is approved.
- Every number is in a cited claim's text or in a usable metric of that
  claim's project. Metrics marked unverified or unknown are never usable.
- A number recorded as an estimate is called an estimate in the same sentence.
- A baseline number (the situation before the work) is not worded as a result.
- Ownership wording is no stronger than the claim. "Led" needs a claim at the
  `led` level or one that says so in its own text; a `contributed` claim cannot
  become "built".
- Each bullet sits under the position its claim belongs to.
- Listed skills are recorded skills.

**After the Critical Reviewer**

- Every finding names a place that exists in the draft.
- Every requirement it lists as uncovered is a requirement of the job.

## The review loop

The Reviewer judges what code cannot: weak relevance, vague ownership, generic
lines, missing impact, credibility, seniority, and whether a line would
survive an interview question. Code runs the loop and makes every decision
about what happens next:

1. A draft that fails the code checks is not reviewed at all. No review can
   pass it.
2. If any finding needs a fact that is not on record, the loop stops and shows
   you the question. Rewriting cannot supply a missing fact, so the Writer is
   not asked to try.
3. Otherwise the Writer revises the places the findings name, and the result
   is reviewed again.
4. After two revisions the loop stops, whatever findings remain.

Every version and its review are kept.

## What code writes instead of a model

Some content is never produced by a model at all. Code inserts it from the
profile when the resume is rendered:

- name and contact details;
- the layout and design of the PDF, which is a fixed template;
- the headline, taken from the chosen track;
- job titles, employers, and dates;
- education and languages.

Years of experience are calculated by code from the employment dates. The
Writer may state those numbers and no other length of experience.

This is why a draft cannot get your dates wrong, and why contact details are
never sent to the model provider.

## Traceability

The traceability matrix joins the whole chain in one table: requirement,
supporting claim, the claim's evidence and verification status, and the lines
of the document that use the claim. It is built by code from the saved
records, so it cannot disagree with them.

- A requirement with no claim is a row marked `gap`.
- A line of the document that relies on a claim not matched to any requirement
  is still listed, marked "not tied to a requirement", so every factual line
  appears in the matrix.

## Claims: depth and approval

Each claim has two properties that control how it may be used.

**Depth**

- `overview`: a statement taken from the resume, with no detail behind it yet.
  The Writer may rephrase it but adds no numbers, scale, or outcome.
- `elaborated`: the problem, your role, your contribution, the impact, and the
  evidence are recorded. Numbers from the project's metrics may be used.

**Approval**

- A claim starts unapproved. The Matcher can see it; the Writer cannot.
- Approving a claim records a fingerprint of its content and the time.
- Editing an approved claim removes the approval, so you approve what the
  claim now says, not what it used to say.

## Tracks: one profile, several job functions

A track tailors a draft to a job function, such as engineering or product
ownership. It changes emphasis and never facts:

- claims whose role lens matches the track lead; the rest are supporting;
- the track's headline and key skills are used;
- titles, employers, and dates are identical in every track.

When the work in a position went beyond its official title, the position
carries a role note that is printed beside the title. The title itself is not
replaced, so every version of the resume agrees with references and public
profiles.

## Later: a manager agent

Today the order of steps is fixed, and you run them. A later stage (story S20
in the [backlog](scope.md)) adds a manager agent that is given a goal and
decides which specialist to call next.

The manager will change who chooses the order, and nothing else. Approval
gates, the code checks, and the limits on what each agent may see stay where
they are, enforced in code. The fixed workflow remains as the baseline the
manager is measured against.

## Known limits

- The checks read numbers written in digits. "Three teams" is not checked;
  "3 teams" is.
- Ownership wording is checked against a fixed list of verbs in English.
- Claim search is by keyword. Search over your own documents is planned (S5).
- Answers to the Reviewer's questions are added to the profile by hand.
- A passed review is not an approval; you approve the draft yourself.
- The browser interface approves claims but does not edit them yet.
- The designed PDF has one template. The DOCX export is deliberately plain.
