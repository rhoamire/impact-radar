"""Unit tests for relationship evidence, FastMCP tools, and FastAPI route registration."""

from app.main import create_app
from app.mcp_server import mcp
from app.services import relationship_evidence


def test_evidence_detects_source_depends_on_target():
    ev = relationship_evidence.analyze(
        "QA Test Plan",
        "QA validates Payment Service Design using /payments and payment_intent_id.",
        "Payment Service Design",
        "Implements /payments, returning payment_intent_id and payment_status.",
    )
    assert ev.source_mentions_target is True
    assert ev.source_has_dependency_language is True
    assert ev.directional_signal == "SOURCE_DEPENDS_ON_TARGET"
    assert ev.suggested_relationship_type == "depends_on"
    assert "/payments" in ev.shared_identifiers
    assert "payment_intent_id" in ev.shared_identifiers


def test_evidence_detects_reference_without_dependency_language():
    ev = relationship_evidence.analyze(
        "API Notes",
        "See Observability Runbook for details.",
        "Observability Runbook",
        "Monitors latency and error budgets.",
    )
    assert ev.directional_signal == "SOURCE_REFERENCES_TARGET"
    assert ev.suggested_relationship_type == "references"


def test_evidence_undetermined_when_no_mentions():
    ev = relationship_evidence.analyze(
        "Doc A",
        "Handles /payments. endpoint.",
        "Doc B",
        "Logs /payments, metrics.",
    )
    assert ev.directional_signal == "UNDETERMINED"
    assert ev.suggested_relationship_type is None
    assert ev.shared_identifiers == ["/payments"]


async def test_fastmcp_exposes_impact_radar_tools():
    tools = await mcp.list_tools()
    by_name = {t.name: t for t in tools}
    assert set(by_name) == {"analyze_impact", "explain_relationship", "summarize_change"}
    assert by_name["analyze_impact"].annotations.read_only_hint is True
    assert by_name["explain_relationship"].annotations.read_only_hint is True
    assert by_name["summarize_change"].annotations.read_only_hint is False


def test_fastapi_registers_all_migrated_routes_and_mcp_mount():
    app = create_app()
    paths = set(app.openapi()["paths"].keys())
    mount_paths = {getattr(r, "path", None) for r in app.routes}
    expected = {
        "/api/files",
        "/api/files/{file_id}/graph",
        "/api/files/{file_id}/impact",
        "/api/files/{file_id}/versions",
        "/api/versions/{version_id}/change",
        "/api/embeddings/{file_id}",
        "/api/semantic-search/{file_id}",
        "/api/files/{file_id}/candidates",
        "/api/candidates/{candidate_id}/accept",
        "/api/candidates/{candidate_id}/reject",
        "/api/candidates/{candidate_id}/undo",
        "/api/semantic-candidates/{candidate_id}",
        "/api/semantic-candidates/{file_id}",
        "/api/semantic-candidates/{file_id}/scores",
        "/api/semantic-evaluation",
        "/api/genai/changes/{change_event_id}/summary",
        "/api/genai/changes/{change_event_id}/impact/{affected_file_id}/explanation",
    }
    assert expected <= paths
    assert "/mcp" in mount_paths
