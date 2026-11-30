"""Exports an approved application: DOCX documents and the traceability matrix."""

import csv
import io
from datetime import UTC, datetime
from pathlib import Path

from docx import Document
from docx.shared import Pt

from agent_career.schemas.application import (
    Application,
    Export,
    InvalidMoveError,
    State,
    draft_hash,
)
from agent_career.schemas.draft import (
    Block,
    cover_letter_blocks,
    draft_items,
    draft_problems,
    resume_blocks,
)
from agent_career.schemas.knowledge_base import CareerProfile, get_track
from agent_career.workflow.pdf import cover_letter_pdf, resume_pdf

TRACEABILITY_COLUMNS = [
    "requirement_id",
    "requirement",
    "priority",
    "match",
    "claim_id",
    "claim",
    "claim_approved",
    "claim_depth",
    "evidence",
    "used_in",
    "document_text",
]


def build_docx(blocks: list[Block]) -> Document:
    """Lay out blocks as a plain, single-column document that parsers read well."""
    document = Document()
    document.styles["Normal"].font.name = "Calibri"
    document.styles["Normal"].font.size = Pt(11)
    for block in blocks:
        if block.kind == "name":
            document.add_heading(block.text, level=0)
        elif block.kind == "heading":
            document.add_heading(block.text, level=1)
        elif block.kind == "position":
            document.add_heading(block.text, level=2)
        elif block.kind == "bullet":
            document.add_paragraph(block.text, style="List Bullet")
        elif block.kind == "headline":
            document.add_paragraph().add_run(block.text).bold = True
        else:
            document.add_paragraph(block.text)
    return document


def docx_text(path: Path) -> list[str]:
    """The text of each paragraph in a DOCX file, in order."""
    return [paragraph.text for paragraph in Document(str(path)).paragraphs]


def traceability_rows(app: Application, profile: CareerProfile) -> list[dict[str, str]]:
    """One row per requirement and supporting claim, with where the claim is used.

    Gaps appear as rows with no claim. Document text that relies on a claim not
    matched to any requirement appears as a row with no requirement, so every
    factual line of the document is in the matrix.
    """
    if app.match_report is None:
        return []
    claims = {claim.claim_id: claim for claim in profile.claims}
    evidence = {record.evidence_id: record for record in profile.evidence}
    items = draft_items(app.latest.draft) if app.latest else []

    def evidence_of(claim_id: str) -> str:
        claim = claims.get(claim_id)
        if claim is None:
            return ""
        return "; ".join(
            f"{evidence_id} ({evidence[evidence_id].verification_status.value})"
            for evidence_id in claim.evidence_ids
            if evidence_id in evidence
        ) or f"none recorded ({claim.verification_status.value})"

    def uses_of(claim_id: str) -> tuple[str, str]:
        used = [(location, text) for location, text, ids in items if claim_id in ids]
        return (
            " | ".join(location for location, _ in used),
            " | ".join(text for _, text in used),
        )

    rows: list[dict[str, str]] = []
    matched_claims: set[str] = set()
    for row in app.match_report.rows:
        base = {
            "requirement_id": row.requirement_id,
            "requirement": row.requirement_text,
            "priority": row.priority.value,
        }
        if not row.claims:
            rows.append({**base, "match": "gap"})
            continue
        for claim in row.claims:
            matched_claims.add(claim.claim_id)
            current = claims.get(claim.claim_id)
            used_in, text = uses_of(claim.claim_id)
            rows.append(
                {
                    **base,
                    "match": f"{row.strength.value} {row.match_type.value}",
                    "claim_id": claim.claim_id,
                    "claim": current.text if current else claim.text,
                    "claim_approved": "yes" if current and current.approved_for_use else "no",
                    "claim_depth": claim.depth.value,
                    "evidence": evidence_of(claim.claim_id),
                    "used_in": used_in,
                    "document_text": text,
                }
            )

    unmatched = sorted(
        {claim_id for _, _, ids in items for claim_id in ids} - matched_claims
    )
    for claim_id in unmatched:
        current = claims.get(claim_id)
        used_in, text = uses_of(claim_id)
        rows.append(
            {
                "match": "not tied to a requirement",
                "claim_id": claim_id,
                "claim": current.text if current else "",
                "claim_approved": "yes" if current and current.approved_for_use else "no",
                "claim_depth": current.depth.value if current else "",
                "evidence": evidence_of(claim_id),
                "used_in": used_in,
                "document_text": text,
            }
        )
    return [{column: row.get(column, "") for column in TRACEABILITY_COLUMNS} for row in rows]


def traceability_csv(rows: list[dict[str, str]]) -> str:
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=TRACEABILITY_COLUMNS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return buffer.getvalue()


def export_application(
    app: Application,
    profile: CareerProfile,
    folder: Path,
    now: datetime | None = None,
) -> list[Path]:
    """Write the approved resume and cover letter, as designed PDF and plain DOCX,
    and the traceability matrix, to `folder`.

    Refused unless the latest draft carries a current approval and still passes
    the code checks against the profile as it is today.
    """
    if app.state not in (State.APPROVED, State.EXPORTED) or app.latest is None:
        raise InvalidMoveError(
            f"Only an approved application can be exported; this one is {app.state.value}."
        )
    if not app.approval_is_current:
        raise InvalidMoveError(
            "The draft changed after it was approved, so it cannot be exported. "
            "Start again and approve the new draft."
        )
    problems = draft_problems(app.latest.draft, profile)
    if problems:
        listed = "; ".join(f"{p.location}: {p.message}" for p in problems)
        raise InvalidMoveError(
            f"The approved draft no longer passes the code checks. {listed}"
        )

    track = get_track(profile, app.track_id) if app.track_id else None
    draft = app.latest.draft
    folder.mkdir(parents=True, exist_ok=True)
    resume_file, letter_file = folder / "resume.pdf", folder / "cover_letter.pdf"
    resume, letter, matrix = (
        folder / "resume.docx",
        folder / "cover_letter.docx",
        folder / "traceability.csv",
    )
    resume_file.write_bytes(resume_pdf(draft.resume, profile, track))
    letter_file.write_bytes(cover_letter_pdf(draft.cover_letter, profile, track))
    build_docx(resume_blocks(draft.resume, profile, track)).save(str(resume))
    build_docx(cover_letter_blocks(draft.cover_letter, profile)).save(str(letter))
    matrix.write_text(traceability_csv(traceability_rows(app, profile)), encoding="utf-8")

    at = now or datetime.now(UTC)
    files = [resume_file, letter_file, resume, letter, matrix]
    app.exports.append(
        Export(
            version=app.latest.version,
            content_hash=draft_hash(draft),
            exported_at=at,
            files=[path.name for path in files],
        )
    )
    if app.state is State.APPROVED:
        app.move_to(State.EXPORTED, f"version {app.latest.version}", now=at)
    return files
