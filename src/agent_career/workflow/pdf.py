"""Builds the designed PDF resume and cover letter with Typst.

The design lives in `templates/*.typ` and never changes per application. Code
fills it with the approved draft and facts from the profile, passed as data,
so no text is retyped by a model on the way into the document.
"""

import json
from pathlib import Path

import typst

from agent_career.schemas.draft import (
    CoverLetterDraft,
    ResumeDraft,
    cover_letter_blocks,
)
from agent_career.schemas.knowledge_base import CareerProfile, Track

TEMPLATES = Path(__file__).resolve().parent.parent / "templates"
_MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def _pretty_date(date: str | None) -> str:
    if date is None:
        return "Present"
    year, _, month = date.partition("-")
    return f"{_MONTHS[int(month) - 1]} {year}" if month else year


def pretty_period(start: str, end: str | None) -> str:
    first, last = _pretty_date(start), _pretty_date(end)
    return first if first == last else f"{first} – {last}"


def _header(profile: CareerProfile, track: Track | None) -> dict[str, object]:
    contact = profile.contact
    details = (
        [contact.phone, contact.email, contact.location, contact.linkedin, contact.github]
        if contact
        else []
    )
    return {
        "name": contact.full_name if contact else "",
        "headline": track.headline if track else profile.headline,
        "contact": [detail for detail in details if detail],
    }


def resume_data(
    draft: ResumeDraft, profile: CareerProfile, track: Track | None = None
) -> dict[str, object]:
    """The resume as plain data for the template: approved text plus profile facts."""
    bullets = {section.position_id: section.bullets for section in draft.sections}
    key_skills = set(track.key_skills) if track else set()
    return {
        **_header(profile, track),
        "summary": draft.summary.text,
        "key_skills": [skill for skill in draft.skills if skill in key_skills],
        "skills": [skill for skill in draft.skills if skill not in key_skills],
        "languages": [
            {"name": language.name, "proficiency": language.proficiency}
            for language in profile.languages
        ],
        "education": [
            {"year": entry.year[:4], "degree": entry.degree, "institution": entry.institution}
            for entry in profile.education
        ],
        "training": [
            {"year": entry.year[:4], "name": entry.name} for entry in profile.training
        ],
        "employment": [
            {
                "employer": job.employer,
                "country": job.country,
                "period": pretty_period(job.start, job.end),
                "positions": [
                    {
                        "title": position.title,
                        "note": position.role_note
                        if position.role_note and (track is None or track.show_role_notes)
                        else None,
                        "period": pretty_period(position.start, position.end),
                        "bullets": [
                            bullet.text for bullet in bullets.get(position.position_id, [])
                        ],
                    }
                    for position in job.positions
                ],
            }
            for job in profile.employment
        ],
    }


def cover_letter_data(
    draft: CoverLetterDraft, profile: CareerProfile, track: Track | None = None
) -> dict[str, object]:
    return {
        **_header(profile, track),
        "paragraphs": [block.text for block in cover_letter_blocks(draft, profile)],
    }


def _compile(template: str, data: dict[str, object]) -> bytes:
    return typst.compile(
        str(TEMPLATES / template),
        format="pdf",
        root=str(TEMPLATES),
        font_paths=[str(TEMPLATES / "fonts")],
        ignore_system_fonts=True,
        sys_inputs={"data": json.dumps(data)},
    )


def resume_pdf(
    draft: ResumeDraft, profile: CareerProfile, track: Track | None = None
) -> bytes:
    return _compile("resume.typ", resume_data(draft, profile, track))


def cover_letter_pdf(
    draft: CoverLetterDraft, profile: CareerProfile, track: Track | None = None
) -> bytes:
    return _compile("cover_letter.typ", cover_letter_data(draft, profile, track))
