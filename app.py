"""Streamlit interface for the career copilot.

Start it from the project folder with:

    uv run streamlit run app.py

The page only displays and edits records through the same functions the
command line uses. Every rule (approved claims only, code checks, allowed
moves) is enforced in those functions, not here.
"""

import json
import os

import streamlit as st
from dotenv import load_dotenv

from agent_career.schemas.application import (
    Application,
    ApplicationStore,
    InvalidMoveError,
    State,
    new_application,
)
from agent_career.schemas.draft import draft_items, render_cover_letter, render_resume
from agent_career.schemas.knowledge_base import (
    HISTORY_FOLDER,
    CareerProfile,
    OwnershipLevel,
    RoleLens,
    approve_claims,
    edit_claim,
    experience_years,
    get_track,
    load_profile,
    save_profile,
)
from agent_career.workflow import paths
from agent_career.workflow.export import export_application, traceability_rows
from agent_career.workflow.pipeline import (
    RunLog,
    advance,
    approve_draft,
    real_agents,
    reject,
    restart_from_match,
    waiting_on,
)

load_dotenv()
st.set_page_config(page_title="Career Copilot", layout="wide")

STATE_LABELS = {
    State.NEW: "New",
    State.JD_ANALYZED: "Job description analysed",
    State.EVIDENCE_MATCHED: "Evidence matched",
    State.DRAFTED: "Drafted",
    State.REVIEWED: "Reviewed",
    State.NEEDS_CLARIFICATION: "Needs your answers",
    State.APPROVED: "Approved",
    State.EXPORTED: "Exported",
    State.REJECTED: "Rejected",
}


def has_api_key() -> bool:
    return bool(os.environ.get("ANTHROPIC_API_KEY"))


def position_titles(profile: CareerProfile) -> dict[str, str]:
    return {
        position.position_id: f"{position.title}, {job.employer}"
        for job in profile.employment
        for position in job.positions
    }


def claim_rows(profile: CareerProfile) -> list[dict[str, object]]:
    titles = position_titles(profile)
    projects = {project.project_id: project.project_name for project in profile.projects}
    return [
        {
            "Claim ID": claim.claim_id,
            "Approved": claim.approved_for_use,
            "Claim": claim.text,
            "Belongs to": titles.get(claim.position_id or "")
            or projects.get(claim.project_id or "", ""),
            "Ownership": claim.ownership_level.value,
            "Lens": claim.role_lens.value if claim.role_lens else "",
            "Depth": claim.depth.value,
        }
        for claim in profile.claims
    ]


# --- Profile page ------------------------------------------------------------


def edit_claim_section(profile: CareerProfile) -> None:
    st.subheader("Edit a claim")
    claims = {claim.claim_id: claim for claim in profile.claims}
    claim_id = st.selectbox("Claim to edit", list(claims))
    claim = claims[claim_id]
    levels = [level.value for level in OwnershipLevel]
    lenses = ["none", *[lens.value for lens in RoleLens]]
    status = "approved" if claim.approved_for_use else "not approved"
    st.caption(f"Currently {status}. Depth: {claim.depth.value}.")

    # Keys include the claim ID so the fields refresh when another claim is chosen.
    with st.form(f"edit_claim_{claim_id}"):
        text = st.text_area("Wording", value=claim.text, height=110, key=f"text_{claim_id}")
        left, right = st.columns(2)
        level = left.selectbox(
            "Ownership level",
            levels,
            index=levels.index(claim.ownership_level.value),
            key=f"level_{claim_id}",
            help="led, owned, built, contributed, supported. A draft may not use "
            "stronger wording than this level allows.",
        )
        lens = right.selectbox(
            "Role lens",
            lenses,
            index=lenses.index(claim.role_lens.value if claim.role_lens else "none"),
            key=f"lens_{claim_id}",
        )
        approve = st.checkbox(
            "Approve this claim as written above", key=f"approve_{claim_id}"
        )
        if not st.form_submit_button("Save claim"):
            return
        try:
            changed = edit_claim(
                profile,
                claim_id,
                text=text,
                ownership_level=OwnershipLevel(level),
                role_lens=None if lens == "none" else RoleLens(lens),
                clear_role_lens=lens == "none",
            )
        except ValueError as error:
            st.error(str(error))
            return
        newly_approved = approve_claims(profile, [claim_id]) if approve else []
        if not changed and not newly_approved:
            st.info("Nothing changed.")
            return
        save_profile(profile, paths.profile_path())
        st.session_state["profile_message"] = (
            f"Saved {claim_id}"
            + (" and approved it." if approve else "; it is not approved.")
            + f" The profile is now version {profile.version}."
        )
        st.rerun()



def profile_page(profile: CareerProfile) -> None:
    st.header("Career profile")
    message = st.session_state.pop("profile_message", None)
    if message:
        st.success(message)
    approved = sum(1 for claim in profile.claims if claim.approved_for_use)
    years = experience_years(profile)
    first, second, third, fourth = st.columns(4)
    first.metric("Claims approved", f"{approved} of {len(profile.claims)}")
    second.metric("Profile version", profile.version)
    third.metric("Years worked", years["total"])
    fourth.metric("Tracks", len(profile.tracks))

    st.subheader("Claims")
    st.caption(
        "The Writer uses approved claims only. Approve a claim when you could defend "
        "it, as written, in an interview. Editing a claim removes its approval, so "
        "you approve the new wording."
    )
    rows = claim_rows(profile)
    lenses = sorted({row["Lens"] for row in rows if row["Lens"]})
    left, right = st.columns(2)
    lens = left.selectbox("Role lens", ["All", *lenses])
    status = right.selectbox("Status", ["All", "Not approved", "Approved"])
    shown = [
        row
        for row in rows
        if (lens == "All" or row["Lens"] == lens)
        and (
            status == "All"
            or (status == "Approved") == row["Approved"]
        )
    ]
    st.dataframe(shown, hide_index=True, width="stretch")

    unapproved = [row["Claim ID"] for row in rows if not row["Approved"]]
    with st.form("approve_claims"):
        chosen = st.multiselect("Claims to approve", unapproved)
        if st.form_submit_button("Approve selected claims") and chosen:
            approve_claims(profile, chosen)
            save_profile(profile, paths.profile_path())
            st.success(f"Approved {len(chosen)} claim(s).")
            st.rerun()

    edit_claim_section(profile)

    st.subheader("Tracks")
    st.dataframe(
        [
            {
                "Track": track.track_id,
                "Headline": track.headline,
                "Leads with": track.preferred_lens.value,
                "Key skills": ", ".join(track.key_skills),
            }
            for track in profile.tracks
        ],
        hide_index=True,
        width="stretch",
    )

    st.subheader("Earlier versions")
    history = paths.profile_path().parent / HISTORY_FOLDER
    saved = sorted(history.glob("*.json")) if history.exists() else []
    if saved:
        st.write(
            f"{len(saved)} earlier version(s) are kept in `{history}`: "
            + ", ".join(path.stem.split(".")[-1] for path in saved)
        )
    else:
        st.write("None yet. Each change made from now on keeps the version it replaced.")

    st.subheader("Experience")
    for job in profile.employment:
        for position in job.positions:
            note = f" ({position.role_note})" if position.role_note else ""
            st.write(
                f"**{position.title}{note}**, {job.employer}: "
                f"{position.start} to {position.end or 'present'}"
            )


# --- Applications page -------------------------------------------------------


def new_application_form(profile: CareerProfile, store: ApplicationStore) -> None:
    with (
        st.expander("Start a new application", expanded=not store.list_ids()),
        st.form("new_application"),
    ):
        name = st.text_input("Short name", placeholder="acme-ai-po")
        title = st.text_input("Target job title", placeholder="AI Product Owner")
        track = st.selectbox(
            "Track", ["None", *[track.track_id for track in profile.tracks]]
        )
        context = st.text_input("Company context (optional)")
        jd_text = st.text_area("Job description", height=240)
        if not st.form_submit_button("Create"):
            return
        if not (name.strip() and title.strip() and jd_text.strip()):
            st.error("A name, a job title and the job description are required.")
            return
        try:
            app = new_application(
                name,
                jd_text.strip(),
                title.strip(),
                company_context=context.strip(),
                track_id=None if track == "None" else track,
            )
        except ValueError as error:
            st.error(str(error))
            return
        if store.exists(app.application_id):
            st.error(f"An application named {app.application_id} already exists.")
            return
        store.save(app)
        st.session_state["selected_application"] = app.application_id
        st.rerun()


def actions(app: Application, profile: CareerProfile, store: ApplicationStore) -> None:
    waiting = waiting_on(app, profile)
    if app.last_error:
        st.error(app.last_error)
    if waiting:
        st.info(f"Next: {waiting}")

    run, approve, restart, close = st.columns(4)
    can_run = app.state in (
        State.NEW,
        State.JD_ANALYZED,
        State.EVIDENCE_MATCHED,
        State.DRAFTED,
    ) and not (waiting and not app.last_error)
    if run.button("Run next steps", disabled=not can_run or not has_api_key()):
        with st.spinner("The agents are working. This can take a few minutes."):
            advance(
                app,
                profile,
                real_agents(),
                log=RunLog(paths.run_log_path()),
                save=store.save,
            )
            store.save(app)
        st.rerun()
    if approve.button("Approve this draft", disabled=app.state is not State.REVIEWED):
        try:
            approve_draft(app, profile)
            store.save(app)
            st.rerun()
        except InvalidMoveError as error:
            st.error(str(error))
    can_restart = app.state in (
        State.REVIEWED,
        State.NEEDS_CLARIFICATION,
        State.APPROVED,
        State.EXPORTED,
    )
    if restart.button("Start again from the match", disabled=not can_restart):
        restart_from_match(app)
        store.save(app)
        st.rerun()
    if close.button("Reject application", disabled=app.state is State.REJECTED):
        reject(app)
        store.save(app)
        st.rerun()
    export_section(app, profile, store)
    if not has_api_key():
        st.warning(
            "No Claude API key found, so the agents cannot run. Add "
            "ANTHROPIC_API_KEY to the .env file in the project folder and restart."
        )


MIME_TYPES = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".csv": "text/csv",
}


def export_section(app: Application, profile: CareerProfile, store: ApplicationStore) -> None:
    if app.state not in (State.APPROVED, State.EXPORTED):
        return
    folder = store.folder / app.application_id / "export"
    label = "Export again" if app.state is State.EXPORTED else "Export PDF and DOCX"
    if st.button(label):
        try:
            export_application(app, profile, folder)
            store.save(app)
            st.rerun()
        except InvalidMoveError as error:
            st.error(str(error))
    if app.state is State.EXPORTED and app.exports:
        st.success(f"Exported version {app.exports[-1].version}. Files are in {folder}.")
        names = app.exports[-1].files
        for column, name in zip(st.columns(len(names)), names, strict=True):
            path = folder / name
            if path.exists():
                column.download_button(
                    name,
                    data=path.read_bytes(),
                    file_name=f"{app.application_id}-{name}",
                    mime=MIME_TYPES[path.suffix],
                )


def traceability_tab(app: Application, profile: CareerProfile) -> None:
    rows = traceability_rows(app, profile)
    if not rows:
        st.write("Available after the evidence match.")
        return
    st.caption(
        "From each requirement to the claims that support it, their evidence, and the "
        "lines of the draft that use them. Gaps are rows with no claim."
    )
    st.dataframe(rows, hide_index=True, width="stretch")


def requirements_tab(app: Application) -> None:
    if app.requirements is None:
        st.write("Not analysed yet.")
        return
    st.write(app.requirements.summary)
    st.dataframe(
        [
            {
                "ID": requirement.requirement_id,
                "Requirement": requirement.text,
                "Priority": requirement.priority.value,
                "Category": requirement.category.value,
                "Basis": requirement.basis.value,
                "Quote from the posting": requirement.source_quote or "",
            }
            for requirement in app.requirements.requirements
        ],
        hide_index=True,
        width="stretch",
    )


def match_tab(app: Application) -> None:
    if app.match_report is None:
        st.write("Not matched yet.")
        return
    rows = app.match_report.rows
    gaps = [row for row in rows if not row.claims]
    st.write(f"{len(rows) - len(gaps)} of {len(rows)} requirements matched; {len(gaps)} gap(s).")
    for row in rows:
        if row.claims:
            label = f"{row.requirement_id} · {row.strength.value} {row.match_type.value}"
        else:
            label = f"{row.requirement_id} · GAP"
        with st.expander(f"{label} · {row.requirement_text}"):
            st.write(row.explanation)
            for claim in row.claims:
                mark = "approved" if claim.approved_for_use else "not approved"
                st.write(f"- `{claim.claim_id}` ({mark}, {claim.depth.value}): {claim.text}")
            if row.gap:
                st.write(f"**Missing:** {row.gap}")
                st.write(f"**Question for you:** {row.follow_up_question}")


def draft_tab(app: Application, profile: CareerProfile) -> None:
    if not app.versions:
        st.write("No draft yet.")
        return
    numbers = [version.version for version in app.versions]
    chosen = st.selectbox("Version", numbers, index=len(numbers) - 1)
    version = next(v for v in app.versions if v.version == chosen)
    track = get_track(profile, app.track_id) if app.track_id else None
    if app.approval and app.approval.version == chosen:
        if app.approval_is_current:
            st.success("You approved this version.")
        else:
            st.warning("This version changed after you approved it.")

    resume, letter, sources = st.tabs(["Resume", "Cover letter", "Sources"])
    with resume:
        st.markdown(render_resume(version.draft.resume, profile, track))
    with letter:
        st.markdown(render_cover_letter(version.draft.cover_letter, profile))
    with sources:
        st.caption("Every line of the draft, with the claims it relies on.")
        claims = {claim.claim_id: claim for claim in profile.claims}
        for location, text, claim_ids in draft_items(version.draft):
            with st.expander(f"{location}: {text}"):
                if not claim_ids:
                    st.write("No claim cited; this text states nothing about your experience.")
                for claim_id in claim_ids:
                    claim = claims.get(claim_id)
                    st.write(f"- `{claim_id}`: {claim.text if claim else 'no longer in the profile'}")


def review_tab(app: Application) -> None:
    reviewed = [version for version in app.versions if version.review]
    if not reviewed:
        st.write("Not reviewed yet.")
        return
    if app.review_outcome:
        st.write(f"**Outcome:** {app.review_outcome.value.replace('_', ' ')}")
    for question in app.questions:
        st.warning(f"Question for you: {question}")
    for problem in app.code_problems:
        st.error(f"{problem.location}: {problem.message}")
    for version in reversed(reviewed):
        st.subheader(f"Review of version {version.version}")
        st.write(version.review.summary)
        if version.review.uncovered_requirement_ids:
            st.write(
                "Mandatory requirements not covered: "
                + ", ".join(version.review.uncovered_requirement_ids)
            )
        if not version.review.findings:
            st.write("No findings.")
            continue
        st.dataframe(
            [
                {
                    "Severity": finding.severity.value,
                    "Place": finding.location,
                    "Problem": finding.finding,
                    "Recommended": finding.recommended_action,
                    "Action": finding.action.value.replace("_", " "),
                }
                for finding in version.review.findings
            ],
            hide_index=True,
            width="stretch",
        )


def applications_page(profile: CareerProfile, store: ApplicationStore) -> None:
    st.header("Applications")
    new_application_form(profile, store)
    ids = store.list_ids()
    if not ids:
        st.write("No applications yet.")
        return

    selected = st.session_state.get("selected_application")
    chosen = st.selectbox(
        "Application", ids, index=ids.index(selected) if selected in ids else 0
    )
    app = store.load(chosen)
    st.subheader(f"{app.target_title} · {STATE_LABELS[app.state]}")
    if app.track_id:
        st.caption(f"Track: {app.track_id}")
    actions(app, profile, store)

    requirements, match, draft, review, traceability, history = st.tabs(
        ["Requirements", "Evidence match", "Draft", "Review", "Traceability", "History"]
    )
    with requirements:
        requirements_tab(app)
    with match:
        match_tab(app)
    with draft:
        draft_tab(app, profile)
    with review:
        review_tab(app)
    with traceability:
        traceability_tab(app, profile)
    with history:
        st.dataframe(
            [
                {
                    "When": move.at.strftime("%Y-%m-%d %H:%M"),
                    "From": STATE_LABELS[move.from_state],
                    "To": STATE_LABELS[move.to_state],
                    "Note": move.note,
                }
                for move in app.history
            ],
            hide_index=True,
            width="stretch",
        )


# --- Run log page ------------------------------------------------------------


def run_log_page() -> None:
    st.header("Run log")
    st.caption("One line per agent run and per step. It holds IDs and counts, no personal text.")
    path = paths.run_log_path()
    if not path.exists():
        st.write("Nothing has run yet.")
        return
    lines = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    st.dataframe(list(reversed(lines)), hide_index=True, width="stretch")


def main() -> None:
    st.sidebar.title("Career Copilot")
    page = st.sidebar.radio("Go to", ["Applications", "Career profile", "Run log"])
    if not paths.profile_path().exists():
        st.error(
            f"No profile found at {paths.profile_path()}. Create it first; see the "
            "usage guide."
        )
        return
    profile = load_profile(paths.profile_path())
    if page == "Applications":
        applications_page(profile, ApplicationStore(paths.applications_dir()))
    elif page == "Career profile":
        profile_page(profile)
    else:
        run_log_page()


main()
