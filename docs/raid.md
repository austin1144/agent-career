# RAID log

Last updated: 2026-11-30. Owner of every item: the project owner (solo project).

Review this log at the end of each story. Story IDs refer to
[scope.md](scope.md).

Likelihood and impact use Low, Medium, High.

## Risks

| ID | Risk | Likelihood | Impact | Mitigation | Status |
|---|---|---|---|---|---|
| R1 | A generated document states an achievement, number, or level of ownership the evidence does not support. | High | High | Code checks on numbers, estimate wording, and ownership verbs (S8); only approved claims reach the Writer (S3); human approval before export (S12). | Mitigated in code: approval gate, draft checks, and final approval tied to the exact draft (S3, S8, S12); unmeasured on real model output |
| R2 | Text inside a job description instructs the model to change its behaviour. | Medium | Medium | JD Analyst has no tools and no career data; later agents receive only validated structured output (S4); injection reference case (S13). | Partly mitigated; reference case missing |
| R3 | Confidential employer figures (for example project loss numbers) appear in a resume sent outside the company. | Medium | High | Classify evidence and metrics; block confidential items from output (S5); review at approval (S3). | Open |
| R4 | Personal and career data is sent to an external model provider. | Certain | Medium | Accepted by the owner for Claude only; contact details kept out of model calls (S7); logs hold IDs, not text (S12); recorded in the system card (S19). | Accepted, with controls to build |
| R5 | The Reviewer shares the Writer's blind spots because both use the same model. | Medium | Medium | Reviewer never sees the Writer's reasoning (S9); code checks are independent of both (S8); a separate reviewer model can be set; detection rate measured on seeded defects (S13). | Partly mitigated; detection rate unmeasured |
| R6 | Scope is too large for one person and the project stalls before an end-to-end result. | High | High | Build one thin path first (S4, S6, S7, S8) before widening; one story in progress at a time; Epics 7 and 8 last. | Open |
| R7 | Pydantic AI or the Claude API changes and breaks the agents; a model ID is retired. | Medium | Medium | Versions pinned in `uv.lock`; model ID in one setting; offline tests plus the regression run show a break quickly. | Mitigated |
| R8 | API spend grows without notice during evaluation runs. | Low | Low | Token counts logged per run (S12); small reference set; cheaper model for bulk evaluation if needed. | Open |
| R13 | Several claims describe the same work at different strengths (for example explored, built, led), taken from different versions of the resume. | Medium | High | Each is a separate unapproved claim; the owner approves only wording they can defend; the ownership check blocks stronger wording than the cited claim. | Open |
| R14 | A manager agent (S20) skips a step, loops, or spends far more than the fixed workflow. | Medium | Medium | Gates live in the tools and the application record, not in the manager's prompt; request and cost limits per run; compared against the fixed workflow on the reference cases. | Open; not built |
| R9 | Ownership levels and role lenses on the resume claims were inferred from wording and may be wrong. | Medium | Medium | All are unapproved; correct during review (S3). | Open |
| R10 | Retrieval returns a passage that does not support the claim, giving false confidence. | Medium | Medium | Passage shown to the owner before it is attached as evidence (S5); retrieval measured on reference queries (S13). | Open |
| R11 | The reference set is too small to trust the regression results. | Medium | Medium | Add a case for every defect found in real use; report counts with every percentage (S13). | Open |
| R12 | The profile is excluded from Git and has no backup, so a mistake or a lost Codespace destroys it. | Medium | High | Keep a dated copy outside the Codespace; decide on a private backup location. | Open; no backup today |

## Assumptions

| ID | Assumption | If wrong | Check by |
|---|---|---|---|
| A1 | A separately billed Claude API key is available; the Max plan does not cover API calls. | No agent can run. | Before S6 |
| A2 | The profile is small enough to search with simple tools; retrieval is needed only for evidence documents. | S6 needs retrieval over claims as well. | During S6 |
| A3 | One user on one machine; no accounts or access control needed. Applying for several job functions is handled by tracks (S7), not by accounts. Confirmed by the owner on 2026-11-30. | Epic 5 needs identity and permissions. | Confirmed |
| A4 | Self-reported evidence is acceptable when it is labelled as such. | Many claims become unusable until documents are found. | During S3 |
| A5 | The owner may lawfully keep and use the evidence documents added to the library. | Evidence library is limited to the owner's own notes. | Before S5 |
| A6 | Output is in English only. Confirmed by the owner on 2026-11-30. | Prompts and checks (ownership verbs, estimate wording) need other languages. | Confirmed |
| A7 | The end date of the current employment in the profile matches the resume. | Dates in every generated resume are wrong. | During S3 |

## Issues

| ID | Issue | Effect | Action | Status |
|---|---|---|---|---|
| I1 | The repository has no commits. | No history, no rollback; Definition of Done item 8 cannot be met. | First commit pushed to `develop` on 2026-11-30. | Closed |
| I2 | No agent has run against a real model; all agent tests use a scripted stand-in. | Quality on real job descriptions is unmeasured; prompts are untested. | Add the API key (D1), run one posting end to end, then add reference cases (S13). | Open |
| I3 | None of the 33 claims is approved. | The Writer refuses to run. | Owner to review and approve with `agent-career approve`. | Open |
| I4 | The role held during the one elaborated project is unconfirmed. | Ownership wording for that project may be wrong. | Owner confirmed on 2026-11-30: official title unchanged, with product owner responsibilities recorded as a role note. | Closed |
| I5 | Skill ratings were read from a graphic in the resume. | Some ratings may be off by one. | Owner to check. | Open |
| I6 | Approval is a plain true/false flag. | An edited claim stays approved. | Approval now stores a content fingerprint; an edit removes it. | Closed |
| I8 | The draft checks read only numbers written in digits and a fixed English verb list. | A number spelled out, or an unusual verb, passes unchecked. | Reviewer (S9) covers wording the code cannot; extend the lists as cases appear. | Open |
| I7 | Project time frames are free text. | Chronology cannot be checked for projects. | Convert to structured dates when elaborating (S2). | Open |

## Dependencies

| ID | Dependency | Needed for | Status |
|---|---|---|---|
| D1 | Claude API key in `.env` | Every agent run and the regression run | Not in place; deferred by the owner |
| D2 | Pydantic AI (`pydantic-ai-slim[anthropic]`) | All agents | Installed and pinned |
| D3 | uv and Python 3.12 | Everything | In place |
| D4 | The owner's time for elaboration sessions | S2, and the quality of every later output | Paused by choice |
| D5 | Evidence documents the owner can supply | S5, S6 | Not yet collected |
| D6 | A DOCX library (`python-docx`) | S15 | Installed and pinned |
| D10 | Typst (`typst` package) and the bundled Fira Sans font | S15, the designed PDF | Installed and pinned; font files and licence in the repository |
| D7 | Streamlit | S14 | Installed |
| D9 | The application record, run log, and reference cases (S11, S12, S13) | S20, the manager agent | Record and run log built; reference cases not started |
| D8 | S13 reference cases | Closing S4, S5, S6, S8, S9 | Not started |
