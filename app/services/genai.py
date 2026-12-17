"""GenAI change summary and impact explanation services.

Port of ChangeSummaryService.java and ImpactExplanationService.java.
"""

from uuid import UUID

from psycopg import AsyncConnection

from app.repositories import ai as ai_repo
from app.services import ollama

_CHANGE_SUMMARY_SYSTEM_PROMPT = """\
You summarize technical document changes.

Use ONLY the supplied change data.
Do not invent requirements, implementation details,
affected systems, or consequences that are not present
in the supplied context.

Produce one concise technical paragraph."""

_IMPACT_EXPLANATION_SYSTEM_PROMPT = """\
You explain why a technical document was flagged
as impacted by a document change.

Use ONLY the supplied structured evidence.
Do not invent dependencies, scores, requirements,
or technical behavior.

Explain:
1. what changed,
2. how the relationship path connects the documents,
3. why the affected document should be reviewed.

Clearly distinguish facts from inference.
Keep the response concise and technical."""


async def summarize_change(conn: AsyncConnection, change_event_id: UUID) -> str:
    ctx = await ai_repo.get_change_context(conn, change_event_id)
    prompt = (
        f"Changed document:\n{ctx.file_name}\n\n"
        f"Lines added: {ctx.lines_added}\n"
        f"Lines removed: {ctx.lines_removed}\n\n"
        f"Existing change summary:\n{ctx.change_summary}\n\n"
        f"Diff:\n{ctx.diff}\n"
    )
    generated = await ollama.generate(prompt, system_prompt=_CHANGE_SUMMARY_SYSTEM_PROMPT)
    async with conn.transaction():
        await ai_repo.save_generation(
            conn,
            generation_type="CHANGE_SUMMARY",
            change_event_id=change_event_id,
            affected_file_id=None,
            model_name=ollama.current_model(),
            source_context=prompt,
            generated_text=generated,
        )
    return generated


async def explain_impact(
    conn: AsyncConnection, change_event_id: UUID, affected_file_id: UUID
) -> str:
    ctx = await ai_repo.get_impact_context(conn, change_event_id, affected_file_id)
    prompt = (
        f"Changed document:\n{ctx.changed_file_name}\n\n"
        f"Affected document:\n{ctx.affected_file_name}\n\n"
        f"Impact level:\n{ctx.impact_level}\n\n"
        f"Impact score:\n{ctx.impact_score}\n\n"
        f"Impact depth:\n{ctx.impact_depth}\n\n"
        f"Number of paths:\n{ctx.path_count}\n\n"
        f"Minimum path confidence:\n{ctx.min_confidence}\n\n"
        f"Relationship path:\n{ctx.path}\n\n"
        f"Relationship types:\n{ctx.relationship_path}\n\n"
        f"Direct relationship confidence:\n{ctx.relationship_confidence}\n\n"
        f"Relationship evidence:\n{ctx.evidence}\n"
    )
    generated = await ollama.generate(prompt, system_prompt=_IMPACT_EXPLANATION_SYSTEM_PROMPT)
    async with conn.transaction():
        await ai_repo.save_generation(
            conn,
            generation_type="IMPACT_EXPLANATION",
            change_event_id=change_event_id,
            affected_file_id=affected_file_id,
            model_name=ollama.current_model(),
            source_context=prompt,
            generated_text=generated,
        )
    return generated
