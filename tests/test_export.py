import csv
import io

import pytest
from streamlit.testing.v1 import AppTest
from test_app import APP
from test_workflow import StandIns, make_application
from test_writer import make_profile

from agent_career.schemas.application import ApplicationStore, InvalidMoveError, State
from agent_career.schemas.draft import cover_letter_blocks, resume_blocks
from agent_career.schemas.knowledge_base import get_track, save_profile
from agent_career.workflow.export import (
    docx_text,
    export_application,
    traceability_csv,
    traceability_rows,
)
from agent_career.workflow.pipeline import advance, approve_draft, restart_from_match


def approved_application(track_id: str | None = "product_owner"):
    app, profile = make_application(track_id), make_profile()
    advance(app, profile, StandIns().agents())
    approve_draft(app, profile)
    return app, profile


def test_export_writes_documents_whose_text_is_the_approved_text(tmp_path) -> None:
    app, profile = approved_application()

    *_, resume, letter, matrix = export_application(app, profile, tmp_path)

    draft = app.latest.draft
    track = get_track(profile, "product_owner")
    assert docx_text(resume) == [b.text for b in resume_blocks(draft.resume, profile, track)]
    assert docx_text(letter) == [
        b.text for b in cover_letter_blocks(draft.cover_letter, profile)
    ]
    assert "Sam Sample" in docx_text(resume)[0]
    assert "Data Product Owner" in docx_text(resume)
    assert matrix.read_text(encoding="utf-8").startswith("requirement_id,requirement,")
    assert app.state is State.EXPORTED
    assert app.exports[-1].version == 1


def test_export_is_refused_without_an_approval(tmp_path) -> None:
    app, profile = make_application(), make_profile()
    advance(app, profile, StandIns().agents())

    with pytest.raises(InvalidMoveError, match="Only an approved application"):
        export_application(app, profile, tmp_path)

    assert list(tmp_path.iterdir()) == []


def test_export_is_refused_when_the_draft_changed_after_approval(tmp_path) -> None:
    app, profile = approved_application()
    app.latest.draft.resume.summary.text = "Edited after approval."

    with pytest.raises(InvalidMoveError, match="changed after it was approved"):
        export_application(app, profile, tmp_path)


def test_export_is_refused_when_a_cited_claim_lost_its_approval(tmp_path) -> None:
    app, profile = approved_application()
    profile.claims[0].approved_for_use = False

    with pytest.raises(InvalidMoveError, match="no longer passes the code checks"):
        export_application(app, profile, tmp_path)


def test_an_exported_application_can_be_exported_again_or_restarted(tmp_path) -> None:
    app, profile = approved_application()
    export_application(app, profile, tmp_path)

    export_application(app, profile, tmp_path)
    assert len(app.exports) == 2
    assert app.state is State.EXPORTED

    restart_from_match(app)
    assert app.state is State.JD_ANALYZED


def test_matrix_links_requirements_claims_and_document_lines() -> None:
    app, profile = approved_application()

    rows = traceability_rows(app, profile)
    by_claim = {row["claim_id"]: row for row in rows}

    roadmap = by_claim["po-roadmap"]
    assert roadmap["requirement_id"] == "req-1"
    assert roadmap["match"] == "strong direct"
    assert roadmap["claim_approved"] == "yes"
    assert "resume section example-po, bullet 1" in roadmap["used_in"]
    assert "Own and prioritize the pricing product roadmap." in roadmap["document_text"]
    assert roadmap["evidence"] == "none recorded (self_reported)"

    # Matched to the requirement but not approved, so the draft does not use it.
    assert by_claim["ds-unapproved"]["claim_approved"] == "no"
    assert by_claim["ds-unapproved"]["used_in"] == ""

    # Used in the draft without being matched to a requirement: still listed.
    extra = by_claim["warning-logic"]
    assert extra["match"] == "not tied to a requirement"
    assert extra["requirement_id"] == ""
    assert extra["used_in"] == "resume section example-po, bullet 2"


def test_every_cited_line_of_the_draft_appears_in_the_matrix() -> None:
    app, profile = approved_application()
    rows = traceability_rows(app, profile)
    listed = " | ".join(row["used_in"] for row in rows)

    from agent_career.schemas.draft import draft_items

    for location, _, claim_ids in draft_items(app.latest.draft):
        if claim_ids:
            assert location in listed


def test_gaps_are_rows_without_a_claim() -> None:
    app, profile = approved_application()
    gap = app.match_report.rows[0].model_copy(
        update={"requirement_id": "req-2", "claims": [], "match_type": None,
                "strength": None, "gap": "No evidence.", "follow_up_question": "Any?"}
    )
    app.match_report.rows.append(gap)

    rows = traceability_rows(app, profile)
    parsed = list(csv.DictReader(io.StringIO(traceability_csv(rows))))

    gap_row = next(row for row in parsed if row["requirement_id"] == "req-2")
    assert gap_row["match"] == "gap"
    assert gap_row["claim_id"] == ""


def test_export_from_the_page(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("AGENT_CAREER_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")
    app, profile = approved_application()
    save_profile(profile, tmp_path / "profile.json")
    store = ApplicationStore(tmp_path / "applications")
    store.save(app)

    at = AppTest.from_file(APP, default_timeout=30).run()
    next(b for b in at.button if b.label == "Export PDF and DOCX").click().run()

    assert not at.exception
    assert store.load("acme-po").state is State.EXPORTED
    exported = tmp_path / "applications" / "acme-po" / "export"
    assert (exported / "resume.docx").exists()
    assert (exported / "resume.pdf").exists()


def pdf_text(path) -> str:
    from pypdf import PdfReader

    pages = [page.extract_text() for page in PdfReader(str(path)).pages]
    return " ".join(" ".join(pages).split())


def test_designed_pdf_carries_the_approved_text_and_record_facts(tmp_path) -> None:
    app, profile = approved_application()

    resume_file, letter_file, *_ = export_application(app, profile, tmp_path)

    resume = pdf_text(resume_file)
    draft = app.latest.draft
    assert draft.resume.summary.text in resume
    for section in draft.resume.sections:
        for bullet in section.bullets:
            assert bullet.text in resume
    assert "SAM SAMPLE" in resume
    assert "DATA PRODUCT OWNER" in resume  # the track's headline
    assert "also led the data team" in resume  # the role note, beside the title
    assert "Apr 2020" in resume
    assert "MSc AI" in resume
    # Headings must extract as words, or resume parsers cannot read the sections.
    for heading in ("PROFILE", "WORK EXPERIENCE", "SKILLS", "EDUCATION"):
        assert heading in resume

    letter = pdf_text(letter_file)
    for paragraph in draft.cover_letter.paragraphs:
        assert paragraph.text in letter


def test_dates_are_formatted_for_reading() -> None:
    from agent_career.workflow.pdf import pretty_period

    assert pretty_period("2020-04", "2022") == "Apr 2020 – 2022"
    assert pretty_period("2023", None) == "2023 – Present"
    assert pretty_period("2026", "2026") == "2026"


def test_engineering_track_hides_the_role_note_in_the_pdf() -> None:
    from agent_career.workflow.pdf import resume_data

    app, profile = approved_application("engineering")
    track = get_track(profile, "engineering")

    data = resume_data(app.latest.draft.resume, profile, track)

    assert data["headline"] == "Senior ML Engineer"
    assert all(p["note"] is None for job in data["employment"] for p in job["positions"])
    assert data["key_skills"] == ["Python"]
