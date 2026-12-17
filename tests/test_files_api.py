"""Integration tests against the seed data in db/002_seed.sql (needs a live database)."""

import pytest

pytestmark = pytest.mark.db

API = "10000000-0000-0000-0000-000000000001"
PAYMENT = "10000000-0000-0000-0000-000000000003"
CHECKOUT = "10000000-0000-0000-0000-000000000004"
DB_SCHEMA = "10000000-0000-0000-0000-000000000006"
MISSING = "99999999-9999-9999-9999-999999999999"


def test_list_files_sorted_by_name(client):
    r = client.get("/api/files")
    assert r.status_code == 200
    names = [f["name"] for f in r.json()]
    assert names == sorted(names) and len(names) == 8
    assert set(r.json()[0]) == {"id", "name"}


def test_impact_matches_sql_function(client):
    r = client.get(f"/api/files/{API}/impact")
    assert r.status_code == 200
    by_name = {p["affectedFileName"]: p for p in r.json()}

    assert set(by_name) == {
        "Payment Service Design", "Checkout Service Design", "Mobile Client Specification",
        "QA Test Plan", "Deployment Runbook",
    }
    pay = by_name["Payment Service Design"]
    assert pay["impactDepth"] == 1 and pay["impactScore"] == 1.0 and pay["impactLevel"] == "HIGH"
    assert by_name["Checkout Service Design"]["impactScore"] == 0.85
    assert by_name["Mobile Client Specification"]["impactLevel"] == "MEDIUM"
    assert by_name["QA Test Plan"]["pathCount"] == 2
    assert by_name["Deployment Runbook"]["impactLevel"] == "LOW"
    # what-if view: reach == impact, no severity
    assert pay["reachScore"] == pay["impactScore"] and pay["severity"] is None


def test_impact_for_leaf_or_unknown_file_is_empty(client):
    assert client.get(f"/api/files/{MISSING}/impact").json() == []
    assert client.get(f"/api/files/{DB_SCHEMA}/impact").status_code == 200


def test_graph_shape_and_edge_direction(client):
    r = client.get(f"/api/files/{API}/graph")
    assert r.status_code == 200
    g = r.json()

    assert g["root"] == {
        "id": API, "name": "API Specification", "depth": 0,
        "impactScore": None, "impactLevel": "ROOT", "provenance": "ROOT",
    }
    assert len(g["nodes"]) == 5

    # Stored dependent -> dependency; only edges reachable from the root are returned.
    edges = {(e["source"], e["target"]) for e in g["edges"]}
    assert (PAYMENT, API) in edges and (CHECKOUT, PAYMENT) in edges
    assert all(set(e) == {"source", "target", "relationshipType", "provenance", "evidence"}
               for e in g["edges"])
    # Payment -> Database Schema points away from the root's dependents, so it is not reachable
    assert (PAYMENT, DB_SCHEMA) not in edges
    assert len(edges) == 6


def test_graph_unknown_file_is_404(client):
    assert client.get(f"/api/files/{MISSING}/graph").status_code == 404


def test_health_routes(client):
    assert client.get("/actuator/health").json() == {"status": "UP"}
    assert client.get("/actuator/health/liveness").json() == {"status": "UP"}
    assert client.get("/actuator/health/readiness").json() == {"status": "UP"}
