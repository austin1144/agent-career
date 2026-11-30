"""Read-only lookups over the career profile, exposed to agents as tools.

Nothing here returns contact details, and nothing changes the profile.
"""

import re

from agent_career.schemas.knowledge_base import (
    CareerClaim,
    CareerProfile,
    Employment,
    Position,
)

_STOP_WORDS = frozenset(
    {
        "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "in", "is",
        "of", "on", "or", "that", "the", "to", "with", "using", "experience",
        "ability", "strong", "knowledge", "skills",
    }
)


def _tokens(text: str) -> set[str]:
    words = re.findall(r"[a-z0-9+#]+", text.casefold())
    return {word for word in words if len(word) > 1 and word not in _STOP_WORDS}


def _positions(profile: CareerProfile) -> dict[str, tuple[Employment, Position]]:
    return {
        position.position_id: (job, position)
        for job in profile.employment
        for position in job.positions
    }


def _period(start: str, end: str | None) -> str:
    return f"{start} to {end or 'present'}"


def claim_summary(profile: CareerProfile, claim: CareerClaim) -> dict[str, object]:
    """Everything an agent needs to judge one claim, in plain values."""
    summary: dict[str, object] = {
        "claim_id": claim.claim_id,
        "text": claim.text,
        "ownership_level": claim.ownership_level.value,
        "role_lens": claim.role_lens.value if claim.role_lens else None,
        "depth": claim.depth.value,
        "approved_for_use": claim.approved_for_use,
    }
    if claim.position_id:
        job, position = _positions(profile)[claim.position_id]
        summary["position"] = (
            f"{position.title}, {job.employer} ({_period(position.start, position.end)})"
        )
    if claim.project_id:
        project = next(p for p in profile.projects if p.project_id == claim.project_id)
        summary["project_id"] = project.project_id
        summary["project"] = f"{project.project_name}, {project.employer}"
    return summary


def _searchable_text(profile: CareerProfile, claim: CareerClaim) -> str:
    parts = [claim.text]
    if claim.position_id:
        parts.append(_positions(profile)[claim.position_id][1].title)
    if claim.project_id:
        project = next(p for p in profile.projects if p.project_id == claim.project_id)
        parts += [project.project_name, *project.technologies]
    return " ".join(parts).casefold()


def search_claims(
    profile: CareerProfile, query: str, limit: int = 8
) -> list[dict[str, object]]:
    """Rank claims by how many query words they contain. Simple keyword search."""
    query_tokens = _tokens(query)
    scored: list[tuple[int, int, CareerClaim]] = []
    for index, claim in enumerate(profile.claims):
        text = _searchable_text(profile, claim)
        score = sum(1 for token in query_tokens if token in text)
        if score:
            scored.append((score, index, claim))
    scored.sort(key=lambda item: (-item[0], item[1]))
    return [claim_summary(profile, claim) for _, _, claim in scored[:limit]]


def career_outline(profile: CareerProfile) -> dict[str, object]:
    """Positions, projects, education and skills, without the claims themselves."""
    return {
        "headline": profile.headline,
        "positions": [
            {
                "position_id": position.position_id,
                "title": position.title,
                "role_note": position.role_note,
                "employer": job.employer,
                "period": _period(position.start, position.end),
                "claim_count": sum(
                    1 for c in profile.claims if c.position_id == position.position_id
                ),
            }
            for job in profile.employment
            for position in job.positions
        ],
        "projects": [
            {
                "project_id": project.project_id,
                "name": project.project_name,
                "employer": project.employer,
                "claim_count": sum(
                    1 for c in profile.claims if c.project_id == project.project_id
                ),
            }
            for project in profile.projects
        ],
        "education": [f"{e.degree}, {e.institution} ({e.year})" for e in profile.education],
        "training": [f"{t.name} ({t.year})" for t in profile.training],
        "languages": [f"{lang.name}: {lang.proficiency}" for lang in profile.languages],
        "skills": sorted({skill.name for skill in profile.skills}),
    }


def claims_for(profile: CareerProfile, owner_id: str) -> list[dict[str, object]]:
    """All claims attached to one position or project."""
    return [
        claim_summary(profile, claim)
        for claim in profile.claims
        if owner_id in (claim.position_id, claim.project_id)
    ]


def project_details(profile: CareerProfile, project_id: str) -> dict[str, object] | None:
    """One project with its metrics, each labelled with kind and impact status."""
    project = next((p for p in profile.projects if p.project_id == project_id), None)
    if project is None:
        return None
    metrics = [m for m in profile.metrics if m.metric_id in project.metric_ids]
    return {
        "project_id": project.project_id,
        "name": project.project_name,
        "employer": project.employer,
        "timeframe": project.timeframe,
        "business_problem": project.business_problem,
        "objective": project.project_objective,
        "actual_role": project.actual_role,
        "technologies": project.technologies,
        "personal_contributions": project.personal_contributions,
        "team_contributions": project.team_contributions,
        "decisions_made": project.decisions_made,
        "deliverables": project.deliverables,
        "metrics": [
            {
                "name": metric.name,
                "value": metric.value,
                "unit": metric.unit,
                "kind": metric.kind.value,
                "impact_status": metric.impact_status.value,
                "notes": metric.notes,
            }
            for metric in metrics
        ],
        "claims": claims_for(profile, project_id),
    }
