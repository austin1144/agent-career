"""Smoke tests for the Streamlit page: it renders, and approval works from the page."""

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest
from test_workflow import StandIns, make_application
from test_writer import make_profile

from agent_career.schemas.application import ApplicationStore
from agent_career.schemas.knowledge_base import load_profile, save_profile
from agent_career.workflow.pipeline import advance

APP = str(Path(__file__).parents[1] / "app.py")


@pytest.fixture
def data_dir(tmp_path, monkeypatch) -> Path:
    monkeypatch.setenv("AGENT_CAREER_DATA_DIR", str(tmp_path))
    # An empty value stops the page loading a real key from .env during tests.
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")
    profile = make_profile()
    save_profile(profile, tmp_path / "profile.json")
    app = make_application("product_owner")
    store = ApplicationStore(tmp_path / "applications")
    advance(app, profile, StandIns().agents(), save=store.save)
    store.save(app)
    return tmp_path


def page_text(at: AppTest) -> str:
    parts = [element.value for element in (*at.markdown, *at.subheader, *at.header)]
    return "\n".join(str(part) for part in parts)


def test_applications_page_shows_a_reviewed_draft(data_dir) -> None:
    at = AppTest.from_file(APP, default_timeout=30).run()

    assert not at.exception
    text = page_text(at)
    assert "Product Owner · Reviewed" in text
    assert "Own and prioritize the pricing product roadmap." in text
    assert any("No Claude API key" in warning.value for warning in at.warning)


def test_draft_can_be_approved_from_the_page(data_dir) -> None:
    at = AppTest.from_file(APP, default_timeout=30).run()

    next(b for b in at.button if b.label == "Approve this draft").click().run()

    assert not at.exception
    saved = ApplicationStore(data_dir / "applications").load("acme-po")
    assert saved.approval_is_current
    assert any("You approved this version." in success.value for success in at.success)


def test_claims_can_be_approved_from_the_profile_page(data_dir) -> None:
    at = AppTest.from_file(APP, default_timeout=30).run()
    at.sidebar.radio[0].set_value("Career profile").run()

    # Inside a form, the selection is sent together with the submit click.
    at.multiselect[0].set_value(["ds-unapproved"])
    next(b for b in at.button if b.label == "Approve selected claims").click().run()

    assert not at.exception
    profile = load_profile(data_dir / "profile.json")
    assert next(c for c in profile.claims if c.claim_id == "ds-unapproved").approved_for_use


def test_missing_profile_is_explained(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("AGENT_CAREER_DATA_DIR", str(tmp_path))

    at = AppTest.from_file(APP, default_timeout=30).run()

    assert not at.exception
    assert any("No profile found" in error.value for error in at.error)


def test_new_application_can_be_created_from_the_page(data_dir) -> None:
    at = AppTest.from_file(APP, default_timeout=30).run()

    at.text_input[0].set_value("Beta Engineer")
    at.text_input[1].set_value("Senior ML Engineer")
    at.text_area[0].set_value("We need an engineer who ships models.")
    next(b for b in at.button if b.label == "Create").click().run()

    assert not at.exception
    created = ApplicationStore(data_dir / "applications").load("beta-engineer")
    assert created.target_title == "Senior ML Engineer"
    assert created.state.value == "new"


def test_a_claim_can_be_edited_and_approved_from_the_page(data_dir) -> None:
    at = AppTest.from_file(APP, default_timeout=30).run()
    at.sidebar.radio[0].set_value("Career profile").run()
    next(s for s in at.selectbox if s.label == "Claim to edit").set_value("ds-unapproved").run()

    at.text_area[0].set_value("Developed pricing models in Python.")
    next(c for c in at.checkbox if c.label.startswith("Approve this claim")).check()
    next(b for b in at.button if b.label == "Save claim").click().run()

    assert not at.exception
    profile = load_profile(data_dir / "profile.json")
    claim = next(c for c in profile.claims if c.claim_id == "ds-unapproved")
    assert claim.text == "Developed pricing models in Python."
    assert claim.approved_for_use
    assert any("Saved ds-unapproved and approved it" in s.value for s in at.success)
    assert list((data_dir / "profile_history").glob("*.json"))


def test_editing_an_approved_claim_from_the_page_unapproves_it(data_dir) -> None:
    at = AppTest.from_file(APP, default_timeout=30).run()
    at.sidebar.radio[0].set_value("Career profile").run()
    next(s for s in at.selectbox if s.label == "Claim to edit").set_value("po-roadmap").run()

    at.text_area[0].set_value("Own the roadmap for pricing products.")
    next(b for b in at.button if b.label == "Save claim").click().run()

    assert not at.exception
    profile = load_profile(data_dir / "profile.json")
    claim = next(c for c in profile.claims if c.claim_id == "po-roadmap")
    assert claim.text == "Own the roadmap for pricing products."
    assert not claim.approved_for_use
