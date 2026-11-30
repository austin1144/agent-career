"""Resume and cover letter drafts, and the code checks every draft must pass.

The checks here are deterministic. They do not judge writing quality; they
decide whether a draft says only what the approved evidence supports.
"""

import re

from pydantic import Field

from agent_career.schemas.knowledge_base import (
    CareerClaim,
    CareerProfile,
    ImpactStatus,
    Metric,
    MetricKind,
    OwnershipLevel,
    Record,
    Track,
    experience_years,
)


class Bullet(Record):
    text: str = Field(min_length=1)
    claim_ids: list[str] = Field(
        min_length=1, description="IDs of the approved claims this bullet relies on."
    )


class PositionSection(Record):
    position_id: str = Field(min_length=1)
    bullets: list[Bullet] = Field(default_factory=list)


class ResumeDraft(Record):
    summary: Bullet = Field(description="Two or three sentences, with the claims behind them.")
    sections: list[PositionSection] = Field(
        description="One section per position that has bullets. Titles, employers and "
        "dates are added from the profile; do not write them."
    )
    skills: list[str] = Field(
        default_factory=list,
        description="Skills to list, chosen from the candidate's recorded skills.",
    )


class Paragraph(Record):
    text: str = Field(min_length=1)
    claim_ids: list[str] = Field(
        default_factory=list,
        description="Claims behind any statement about the candidate's experience. "
        "Empty only for a greeting, motivation or closing with no such statement.",
    )


class CoverLetterDraft(Record):
    paragraphs: list[Paragraph] = Field(min_length=1)


class ApplicationDraft(Record):
    resume: ResumeDraft
    cover_letter: CoverLetterDraft


class DraftProblem(Record):
    location: str
    rule: str
    message: str


def draft_items(draft: ApplicationDraft) -> list[tuple[str, str, list[str]]]:
    """Every checked piece of a draft as (location, text, claim_ids).

    The location strings are the shared names for places in a draft: the code
    checks, the Reviewer's findings and the Writer's revisions all use them.
    """
    items = [("resume summary", draft.resume.summary.text, draft.resume.summary.claim_ids)]
    for section in draft.resume.sections:
        for number, bullet in enumerate(section.bullets, start=1):
            items.append(
                (
                    f"resume section {section.position_id}, bullet {number}",
                    bullet.text,
                    bullet.claim_ids,
                )
            )
    for number, paragraph in enumerate(draft.cover_letter.paragraphs, start=1):
        items.append(
            (f"cover letter paragraph {number}", paragraph.text, paragraph.claim_ids)
        )
    return items


# --- Numbers -----------------------------------------------------------------

_NUMBER = re.compile(r"(?<![A-Za-z])(\d[\d,]*(?:\.\d+)?)\s?([kKmM])?(?![A-Za-z])")
_SCALE = {"k": 1_000, "m": 1_000_000}


def numbers_in(text: str) -> set[float]:
    """Every number written in digits, with 300k and 300,000 read as the same."""
    found = set()
    for digits, suffix in _NUMBER.findall(text):
        value = float(digits.replace(",", "").rstrip("."))
        found.add(round(value * _SCALE.get(suffix.lower(), 1), 6))
    return found


def _sentences(text: str) -> list[str]:
    return [part for part in re.split(r"(?<=[.!?])\s+", text) if part]


_ESTIMATE_WORDS = re.compile(
    r"\b(estimated?|estimates?|projected|potential(ly)?|expected|forecast|"
    r"approximately|around|roughly|up to)\b",
    re.IGNORECASE,
)
_RESULT_WORDS = re.compile(
    r"\b(saved?|saving|savings|reduced?|reducing|reduction|cut|avoided|recovered|"
    r"increased?|generated|delivered|achieved|gained|improved)\b",
    re.IGNORECASE,
)
_USABLE_STATUSES = {ImpactStatus.MEASURED, ImpactStatus.REALIZED, ImpactStatus.ESTIMATED}

# --- Ownership verbs ---------------------------------------------------------

_VERB_FAMILIES: dict[str, frozenset[str]] = {
    "led": frozenset({"led", "lead", "leading", "headed", "directed", "spearheaded"}),
    "owned": frozenset({"owned", "own", "owning", "accountable"}),
    "built": frozenset(
        {
            "built", "build", "building", "developed", "develop", "developing",
            "designed", "implemented", "created", "engineered", "deployed",
            "architected",
        }
    ),
}
_FAMILIES_BY_LEVEL: dict[OwnershipLevel, frozenset[str]] = {
    OwnershipLevel.LED: frozenset({"led", "owned"}),
    OwnershipLevel.OWNED: frozenset({"owned"}),
    OwnershipLevel.BUILT: frozenset({"built"}),
    OwnershipLevel.CONTRIBUTED: frozenset(),
    OwnershipLevel.SUPPORTED: frozenset(),
}


def _words(text: str) -> set[str]:
    return set(re.findall(r"[a-z]+", text.casefold()))


def _allowed_verb_families(claims: list[CareerClaim]) -> set[str]:
    """A verb family is allowed by the claim's level, or by the claim's own wording."""
    allowed: set[str] = set()
    for claim in claims:
        allowed |= _FAMILIES_BY_LEVEL[claim.ownership_level]
        claim_words = _words(claim.text)
        allowed |= {
            family for family, verbs in _VERB_FAMILIES.items() if verbs & claim_words
        }
    return allowed


# --- The checks --------------------------------------------------------------


def _project_metrics(profile: CareerProfile, claims: list[CareerClaim]) -> list[Metric]:
    project_ids = {claim.project_id for claim in claims if claim.project_id}
    metric_ids = {
        metric_id
        for project in profile.projects
        if project.project_id in project_ids
        for metric_id in project.metric_ids
    }
    return [m for m in profile.metrics if m.metric_id in metric_ids and m.value is not None]


def _calendar_years(profile: CareerProfile) -> set[float]:
    dates = [
        date
        for job in profile.employment
        for position in job.positions
        for date in (position.start, position.end)
        if date
    ]
    dates += [entry.year for entry in profile.education]
    return {float(date[:4]) for date in dates}


def _check_text(
    location: str,
    text: str,
    claim_ids: list[str],
    profile: CareerProfile,
    claims_by_id: dict[str, CareerClaim],
) -> list[DraftProblem]:
    problems: list[DraftProblem] = []

    def problem(rule: str, message: str) -> None:
        problems.append(DraftProblem(location=location, rule=rule, message=message))

    claims: list[CareerClaim] = []
    for claim_id in claim_ids:
        claim = claims_by_id.get(claim_id)
        if claim is None:
            problem("unknown_claim", f"Claim {claim_id} is not in the profile.")
        elif not claim.approved_for_use:
            problem("unapproved_claim", f"Claim {claim_id} is not approved for use.")
        else:
            claims.append(claim)

    metrics = _project_metrics(profile, claims)
    usable = [m for m in metrics if m.impact_status in _USABLE_STATUSES]
    from_claim_text = set().union(*(numbers_in(claim.text) for claim in claims))
    firm = {m.value for m in usable if m.impact_status is not ImpactStatus.ESTIMATED}
    estimated = {m.value for m in usable if m.impact_status is ImpactStatus.ESTIMATED}
    baseline = {m.value for m in usable if m.kind is MetricKind.BASELINE}
    allowed = from_claim_text | firm | estimated | _calendar_years(profile)
    # Years worked are calculated from the record, and only count as support in
    # a sentence that is talking about years.
    years_worked = {float(n) for n in experience_years(profile).values()}

    for sentence in _sentences(text):
        speaks_of_years = bool(re.search(r"\byears?\b", sentence, re.IGNORECASE))
        for number in sorted(numbers_in(sentence)):
            if number in years_worked and speaks_of_years:
                continue
            if number not in allowed:
                problem(
                    "unsupported_number",
                    f"The number {number:g} is not in a cited claim or in a usable "
                    "metric of its project.",
                )
                continue
            if number in from_claim_text:
                continue
            if (
                number in estimated
                and number not in firm
                and not _ESTIMATE_WORDS.search(sentence)
            ):
                problem(
                    "estimate_stated_as_fact",
                    f"{number:g} is an estimate; say so in the same sentence.",
                )
            if number in baseline and _RESULT_WORDS.search(sentence):
                problem(
                    "baseline_stated_as_result",
                    f"{number:g} describes the situation before the work, not a result.",
                )

    used_families = {
        family for family, verbs in _VERB_FAMILIES.items() if verbs & _words(text)
    }
    for family in sorted(used_families - _allowed_verb_families(claims)):
        problem(
            "ownership_overstated",
            f"Wording from the '{family}' family is stronger than the cited claims "
            "support. Use the claim's own verb.",
        )
    return problems


def _claim_fits_position(
    claim: CareerClaim, position_id: str, profile: CareerProfile
) -> bool:
    if claim.position_id:
        return claim.position_id == position_id
    project = next(p for p in profile.projects if p.project_id == claim.project_id)
    employer = next(
        job.employer
        for job in profile.employment
        if any(position.position_id == position_id for position in job.positions)
    )
    return project.employer == employer


def draft_problems(draft: ApplicationDraft, profile: CareerProfile) -> list[DraftProblem]:
    """Return every hard-rule violation in a draft. Empty means it passes."""
    claims_by_id = {claim.claim_id: claim for claim in profile.claims}
    position_ids = {p.position_id for job in profile.employment for p in job.positions}
    known_skills = {skill.name for skill in profile.skills}
    problems: list[DraftProblem] = []

    summary = draft.resume.summary
    problems += _check_text(
        "resume summary", summary.text, summary.claim_ids, profile, claims_by_id
    )

    seen_positions: set[str] = set()
    for section in draft.resume.sections:
        location = f"resume section {section.position_id}"
        if section.position_id not in position_ids:
            problems.append(
                DraftProblem(
                    location=location,
                    rule="unknown_position",
                    message=f"Position {section.position_id} is not in the profile.",
                )
            )
            continue
        if section.position_id in seen_positions:
            problems.append(
                DraftProblem(
                    location=location,
                    rule="duplicate_position",
                    message="Each position may have one section.",
                )
            )
        seen_positions.add(section.position_id)

        for number, bullet in enumerate(section.bullets, start=1):
            bullet_location = f"{location}, bullet {number}"
            problems += _check_text(
                bullet_location, bullet.text, bullet.claim_ids, profile, claims_by_id
            )
            for claim_id in bullet.claim_ids:
                claim = claims_by_id.get(claim_id)
                if claim and not _claim_fits_position(claim, section.position_id, profile):
                    problems.append(
                        DraftProblem(
                            location=bullet_location,
                            rule="claim_under_wrong_position",
                            message=f"Claim {claim_id} does not belong to this position.",
                        )
                    )

    for skill in draft.resume.skills:
        if skill not in known_skills:
            problems.append(
                DraftProblem(
                    location="resume skills",
                    rule="unknown_skill",
                    message=f"'{skill}' is not a recorded skill.",
                )
            )

    for number, paragraph in enumerate(draft.cover_letter.paragraphs, start=1):
        problems += _check_text(
            f"cover letter paragraph {number}",
            paragraph.text,
            paragraph.claim_ids,
            profile,
            claims_by_id,
        )
    return problems


# --- Rendering ---------------------------------------------------------------


def _period(start: str, end: str | None) -> str:
    return f"{start} to {end or 'present'}"


class Block(Record):
    """One piece of a finished document. Markdown and DOCX are both built from these."""

    kind: str  # name, contact, headline, heading, position, bullet, paragraph
    text: str


def resume_blocks(
    draft: ResumeDraft, profile: CareerProfile, track: Track | None = None
) -> list[Block]:
    """The resume as an ordered list of blocks.

    Names, contact details, titles, employers, dates, education and languages
    come from the profile here, in code. The model never writes them.
    """
    bullets = {section.position_id: section.bullets for section in draft.sections}
    blocks: list[Block] = []

    def add(kind: str, text: str) -> None:
        blocks.append(Block(kind=kind, text=text))

    if profile.contact:
        contact = profile.contact
        add("name", contact.full_name)
        details = [contact.phone, contact.email, contact.location, contact.linkedin, contact.github]
        add("contact", " | ".join(detail for detail in details if detail))
    headline = track.headline if track else profile.headline
    if headline:
        add("headline", headline)
    add("heading", "Profile")
    add("paragraph", draft.summary.text)
    add("heading", "Experience")

    for job in profile.employment:
        for position in job.positions:
            title = position.title
            if position.role_note and (track is None or track.show_role_notes):
                title += f" ({position.role_note})"
            add(
                "position",
                f"{title}, {job.employer} ({_period(position.start, position.end)})",
            )
            for bullet in bullets.get(position.position_id, []):
                add("bullet", bullet.text)

    if draft.skills:
        add("heading", "Skills")
        add("paragraph", ", ".join(draft.skills))
    if profile.education:
        add("heading", "Education")
        for entry in profile.education:
            add("bullet", f"{entry.degree}, {entry.institution} ({entry.year})")
    if profile.training:
        add("heading", "Training")
        for entry in profile.training:
            add("bullet", f"{entry.name} ({entry.year})")
    if profile.languages:
        add("heading", "Languages")
        for language in profile.languages:
            add("bullet", f"{language.name}: {language.proficiency}")
    return blocks


def cover_letter_blocks(draft: CoverLetterDraft, profile: CareerProfile) -> list[Block]:
    blocks = [Block(kind="paragraph", text=p.text) for p in draft.paragraphs]
    if profile.contact:
        blocks.append(Block(kind="paragraph", text=profile.contact.full_name))
    return blocks


_MARKDOWN = {
    "name": "# {}",
    "contact": "{}",
    "headline": "**{}**",
    "heading": "## {}",
    "position": "### {}",
    "bullet": "- {}",
    "paragraph": "{}",
}


def render_resume(
    draft: ResumeDraft, profile: CareerProfile, track: Track | None = None
) -> str:
    """Build the resume as Markdown from its blocks."""
    lines: list[str] = []
    previous = ""
    for block in resume_blocks(draft, profile, track):
        # Keep runs of bullets, and the name with its contact line, together.
        tight = (block.kind == "bullet" and previous == "bullet") or (
            block.kind == "contact" and previous == "name"
        )
        if lines and not tight:
            lines.append("")
        lines.append(_MARKDOWN[block.kind].format(block.text))
        previous = block.kind
    return "\n".join(lines) + "\n"


def render_cover_letter(draft: CoverLetterDraft, profile: CareerProfile) -> str:
    return "\n\n".join(block.text for block in cover_letter_blocks(draft, profile)) + "\n"
