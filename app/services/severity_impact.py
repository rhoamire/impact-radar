"""impact(B | change to A) = reach(A -> B) x severity(change, B).

Port of SeverityAwareImpactService.

Reach comes from the recursive graph analysis (unchanged). Severity comes from what actually
changed. Both are stored separately so the result stays explainable.

For a dependent reached through several hops, overlap is measured against the FIRST hop on its
best path (the document that directly consumes the changed one); deeper decay is already in reach.
"""

from collections.abc import Callable, Iterable
from decimal import Decimal
from uuid import UUID

from psycopg import AsyncConnection

from app.schemas.impact import ImpactPrediction
from app.scoring import severity as scorer
from app.scoring.javacompat import set_scale, to_decimal

HIGH = Decimal("0.75")  # same cut-offs as the SQL analysis, applied to the adjusted score
MEDIUM = Decimal("0.45")


def level_for(score: Decimal) -> str:
    if score >= HIGH:
        return "HIGH"
    if score >= MEDIUM:
        return "MEDIUM"
    return "LOW"


def apply(reach: ImpactPrediction, sev: scorer.ChangeSeverity) -> ImpactPrediction:
    reach_score = reach.reach_score if reach.reach_score is not None else reach.impact_score
    severity = set_scale(to_decimal(sev.severity), 4)
    impact = set_scale(reach_score * severity, 6)  # HALF_UP, never float round()

    return reach.model_copy(
        update={
            "impact_score": impact,
            "impact_level": level_for(impact),
            "reach_score": reach_score,
            "severity": severity,
            "severity_rationale": sev.rationale,
        }
    )


def _direct_dependents(reach: Iterable[ImpactPrediction]) -> dict[str, UUID]:
    # keyed by name, last one wins - same as the Java HashMap
    return {p.affected_file_name: p.affected_file_id for p in reach if p.impact_depth == 1}


def _first_hop_id(p: ImpactPrediction, direct: dict[str, UUID]) -> UUID | None:
    if p.impact_depth <= 1:
        return p.affected_file_id
    if p.path is None:
        return None
    hops = p.path.split(" -> ")
    return direct.get(hops[1]) if len(hops) > 1 else None


def first_hop_ids(reach: list[ImpactPrediction]) -> set[UUID]:
    direct = _direct_dependents(reach)
    ids = (_first_hop_id(p, direct) for p in reach)
    return {i for i in ids if i is not None}


def adjust(
    old_text: str,
    new_text: str,
    reach: list[ImpactPrediction],
    content_lookup: Callable[[UUID], str | None],
) -> list[ImpactPrediction]:
    """Pure core (testable without a database). Empty for cosmetic edits."""
    change = scorer.profile(old_text, new_text)
    if change.cosmetic:
        return []

    direct = _direct_dependents(reach)
    results = []
    for p in reach:
        first_hop = _first_hop_id(p, direct)
        dependent_text = content_lookup(first_hop) if first_hop is not None else None
        results.append(apply(p, scorer.assess(change, dependent_text)))

    # stable sort: impact desc, then depth asc (ties keep input order, like Java's stream)
    results.sort(key=lambda r: (-r.impact_score, r.impact_depth))
    return results


async def adjust_from_db(
    conn: AsyncConnection, old_text: str, new_text: str, reach: list[ImpactPrediction]
) -> list[ImpactPrediction]:
    """Fetches the needed first-hop documents in ONE query (the Java side did one per hop)."""
    ids = first_hop_ids(reach)
    contents: dict[UUID, str] = {}
    if ids:
        async with conn.cursor() as cur:
            await cur.execute(
                "SELECT file_id, content FROM file_versions "
                "WHERE is_current = TRUE AND file_id = ANY(%s)",
                (list(ids),),
            )
            contents = {r["file_id"]: r["content"] for r in await cur.fetchall()}
    return adjust(old_text, new_text, reach, contents.get)
