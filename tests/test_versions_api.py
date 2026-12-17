"""POST /versions end-to-end against a real database.

Each test gets a throw-away document that the seed's Payment Service Design depends on, so a
change to it fans out through the seeded graph. Deleting the file cascades everything else.
"""

import uuid

import psycopg
import pytest

from tests.conftest import DB_URL
from tests.scoring.fixtures import PAYMENT_COSMETIC, PAYMENT_REWRITE, PAYMENT_V1

pytestmark = pytest.mark.db

SEED_PAYMENT = "10000000-0000-0000-0000-000000000003"


@pytest.fixture
def temp_file(client):
    file_id = uuid.uuid4()
    with psycopg.connect(DB_URL, autocommit=True) as c:
        c.execute(
            "INSERT INTO files (id, name, document_type) VALUES (%s, %s, 'specification')",
            (file_id, f"Temp Spec {file_id}"),
        )
        c.execute(
            """INSERT INTO file_versions (id, file_id, version_number, content, content_hash,
                                          is_current)
               VALUES (gen_random_uuid(), %s, 1, %s, 'sha-temp-v1', TRUE)""",
            (file_id, PAYMENT_V1),
        )
        # Payment depends on the temp file => changing the temp file impacts Payment and
        # everything downstream of Payment.
        c.execute(
            """INSERT INTO file_relationships (source_file_id, target_file_id, relationship_type,
                                               evidence)
               VALUES (%s, %s, 'depends_on', 'test fixture')""",
            (SEED_PAYMENT, file_id),
        )
    yield str(file_id)
    with psycopg.connect(DB_URL, autocommit=True) as c:
        c.execute("DELETE FROM files WHERE id = %s", (file_id,))


def _scalar(sql, *params):
    with psycopg.connect(DB_URL) as c:
        return c.execute(sql, params).fetchone()[0]


def test_substantive_rewrite_creates_version_event_and_predictions(client, temp_file):
    reach_before = {
        p["affectedFileName"]: p for p in client.get(f"/api/files/{temp_file}/impact").json()
    }
    assert len(reach_before) == 5

    r = client.post(f"/api/files/{temp_file}/versions", json={"content": PAYMENT_REWRITE})
    assert r.status_code == 201
    body = r.json()

    assert body["versionNumber"] == 2 and body["cosmetic"] is False
    assert body["linesAdded"] > 0 and body["linesRemoved"] > 0
    assert len(body["impact"]) == 5

    scores = [p["impactScore"] for p in body["impact"]]
    assert scores == sorted(scores, reverse=True)
    for p in body["impact"]:
        # impact = reach x severity, stored separately; reach matches the SQL analysis
        assert abs(p["impactScore"] - p["reachScore"] * p["severity"]) < 1e-5
        assert p["reachScore"] == reach_before[p["affectedFileName"]]["impactScore"]
        assert p["severityRationale"].startswith("Severity ")

    # persisted
    assert _scalar(
        "SELECT count(*) FROM impact_predictions WHERE change_event_id = %s",
        body["changeEventId"],
    ) == 5
    assert _scalar(
        "SELECT count(*) FROM file_versions WHERE file_id = %s AND is_current", temp_file
    ) == 1

    versions = client.get(f"/api/files/{temp_file}/versions").json()
    assert [(v["versionNumber"], v["current"]) for v in versions] == [(2, True), (1, False)]
    assert versions[0]["changeEventId"] == body["changeEventId"]
    assert versions[1]["changeEventId"] is None and versions[1]["linesAdded"] == 0

    change = client.get(f"/api/versions/{body['versionId']}/change").json()
    assert change["diffText"] == body["diff"]
    assert change["previousVersionNumber"] == 1 and change["newVersionNumber"] == 2
    assert change["fileId"] == temp_file and change["changeEventId"] == body["changeEventId"]
    assert change["linesAdded"] == body["linesAdded"]
    assert change["changeSummary"].startswith("Version 2 created from version 1:")


def test_cosmetic_edit_is_recorded_but_triggers_nothing(client, temp_file):
    r = client.post(f"/api/files/{temp_file}/versions", json={"content": PAYMENT_COSMETIC})
    assert r.status_code == 201
    body = r.json()

    assert body["cosmetic"] is True and body["impact"] == []
    assert _scalar(
        "SELECT count(*) FROM impact_predictions WHERE change_event_id = %s",
        body["changeEventId"],
    ) == 0
    assert "Cosmetic change" in _scalar(
        "SELECT change_summary FROM change_events WHERE id = %s", body["changeEventId"]
    )


def test_new_version_is_visible_to_an_immediate_read(client, temp_file):
    client.post(f"/api/files/{temp_file}/versions", json={"content": PAYMENT_REWRITE})
    assert client.get(f"/api/files/{temp_file}/versions").json()[0]["versionNumber"] == 2


def test_identical_content_is_rejected_and_changes_nothing(client, temp_file):
    r = client.post(f"/api/files/{temp_file}/versions", json={"content": PAYMENT_V1})
    assert r.status_code == 409
    assert _scalar("SELECT count(*) FROM file_versions WHERE file_id = %s", temp_file) == 1


def test_blank_content_is_rejected(client, temp_file):
    url = f"/api/files/{temp_file}/versions"
    assert client.post(url, json={"content": "  \n "}).status_code == 422
    assert client.post(url, json={}).status_code == 422


def test_unknown_file_is_404(client):
    r = client.post(f"/api/files/{uuid.uuid4()}/versions", json={"content": "x"})
    assert r.status_code == 404


def test_versions_of_unknown_file_is_empty_and_unknown_change_is_404(client):
    assert client.get(f"/api/files/{uuid.uuid4()}/versions").json() == []
    assert client.get(f"/api/versions/{uuid.uuid4()}/change").status_code == 404


def test_rolls_back_everything_when_a_step_fails(client, temp_file, monkeypatch):
    from app.services import versions as svc

    async def boom(*a, **k):
        raise RuntimeError("simulated failure after the version was inserted")

    monkeypatch.setattr(svc.docs, "store_predictions", boom)
    with pytest.raises(RuntimeError):
        client.post(f"/api/files/{temp_file}/versions", json={"content": PAYMENT_REWRITE})

    # still exactly one version, still current, no stray change event
    assert _scalar("SELECT count(*) FROM file_versions WHERE file_id = %s", temp_file) == 1
    assert _scalar(
        "SELECT count(*) FROM file_versions WHERE file_id = %s AND is_current", temp_file
    ) == 1
    assert _scalar("SELECT count(*) FROM change_events WHERE file_id = %s", temp_file) == 0
