"""Local core records, including Live labels without provider execution."""

import asyncio
import sqlite3
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from forge import engine, store
from forge.web import app


@pytest.fixture
def root(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "ROOT", tmp_path)
    return tmp_path


@pytest.fixture
def client(root):
    with TestClient(app) as http:
        http.headers["authorization"] = "Bearer " + app.state.token
        yield http


def project(client):
    response = client.post(
        "/api/projects", data={"name": "Example", "prompt": "Review"}
    )
    assert response.status_code == 201, response.text
    return "/api/projects/" + response.json()["id"]


def test_crud_and_restart(root):
    with TestClient(app) as http:
        http.headers["authorization"] = "Bearer " + app.state.token
        p = project(http)
        assert http.get(p).json()["mode"] == "simulation"
        assert http.get("/api/projects").json()[0]["id"] == p.split("/")[-1]
        assert (
            http.put(p, json={"name": "Renamed", "prompt": "New prompt"}).status_code
            == 200
        )
        worker = http.post("/api/workers", json={"model": "fixture"})
        assert worker.status_code == 201
        wid = worker.json()["id"]
        w = f"/api/workers/{wid}"
        assert wid in [item["id"] for item in http.get("/api/workers").json()]
        assert http.put(w, json={"model": "revised"}).status_code == 200
        stages = p + "/stages"
        stage = stages + "/0"
        assert (
            http.post(
                stages, json={"number": 0, "name": "Review", "worker": wid}
            ).status_code
            == 201
        )
        assert (
            http.put(stage, json={"name": "Revised", "worker": wid}).status_code == 200
        )
        records = p + "/artifact-metadata"
        created = http.post(records, json={"stage": 0, "name": "draft"})
        assert created.status_code == 201
        artifact = records + "/" + str(created.json()["id"])
        assert created.json()["archive_id"] is None
        assert http.put(artifact, json={"name": "edited"}).status_code == 200

    with TestClient(app) as http:
        http.headers["authorization"] = "Bearer " + app.state.token
        assert http.get(p).json()["prompt"] == "New prompt"
        assert http.get(w).json()["model"] == "revised"
        assert http.get(stages).json() == [http.get(stage).json()]
        assert http.get(stage).json()["name"] == "Revised"
        assert http.get(records).json() == [http.get(artifact).json()]
        assert http.get(artifact).json()["name"] == "edited"
        for url in (p, w, stage):
            assert http.delete(url).status_code == 409
        # A failed project delete must also roll back deletion of its creation event.
        assert len(http.get(p).json()["events"]) == 1
        for url in (artifact, stage, w, p):
            assert http.delete(url).status_code == 204
            assert http.get(url).status_code == 404
            assert http.delete(url).status_code == 404


def test_integrity_and_validation(client):
    left, right = project(client), project(client)
    assert client.put(left, json={"name": "  ", "prompt": "Review"}).status_code == 422
    assert (
        client.post("/api/workers", json={"id": 1, "model": "fixture"}).status_code
        == 409
    )
    assert (
        client.post("/api/workers", json={"tokens": -1, "model": "fixture"}).status_code
        == 422
    )
    stage = {"number": 2, "name": "Review"}
    stages = left + "/stages"
    assert client.post(stages, json={**stage, "worker": 88}).status_code == 409
    assert client.post(stages, json=stage).status_code == 201
    assert client.post(stages, json=stage).status_code == 409
    assert client.post(stages, json={**stage, "number": -1}).status_code == 422
    assert client.get(right + "/stages/2").status_code == 404
    metadata = {"stage": 2, "name": "notes"}
    assert client.post(right + "/artifact-metadata", json=metadata).status_code == 409
    assert (
        client.post(
            left + "/artifact-metadata", json={**metadata, "sha": "fake"}
        ).status_code
        == 422
    )
    created = client.post(left + "/artifact-metadata", json=metadata)
    assert created.status_code == 201
    aid = created.json()["id"]
    assert client.get(left + f"/artifacts/{aid}").status_code == 404
    assert client.delete(right + f"/artifact-metadata/{aid}").status_code == 404
    assert client.get("/api/workers/" + "9" * 30).status_code == 422
    for suffix in ("/stages", "/artifact-metadata"):
        assert client.get(f"/api/projects/{uuid4()}{suffix}").status_code == 404


def test_deleted_default_worker_stays_deleted(client, monkeypatch):
    def unexpected_lookup(worker):
        pytest.fail("Deleted worker triggered a credential lookup")

    monkeypatch.setattr("forge.providers.credential", unexpected_lookup)
    assert client.delete("/api/workers/3").status_code == 204
    store.migrate()
    assert client.get("/api/workers/3").status_code == 404
    assert client.post("/api/workers/3/test").status_code == 404
    assert client.put("/api/workers/3", json={"model": "fixture"}).status_code == 404
    assert (
        client.post("/api/workers", json={"id": 3, "model": "fixture"}).status_code
        == 201
    )


def legacy_database():
    pid = str(uuid4())
    with store.db() as c:
        c.executescript((store.MIGRATIONS / "001_initial.sql").read_text())
        c.execute(
            "insert into projects(id,name,mode,state) values(?,'old','simulation','RUNNING')",
            (pid,),
        )
        c.execute("insert into workers(id,model) values(2,'original')")
        c.execute(
            "insert into artifacts(id,project,stage,path,sha,manifest) values(17,?,5,'review.zip','old-hash','{}')",
            (pid,),
        )
        c.execute("insert into attempts(project,stage) values(?,3)", (pid,))
    return pid


def test_migration_preserves_legacy_and_indexes_new_archives(root):
    pid = legacy_database()
    store.migrate()
    store.migrate()
    with store.db() as c:
        assert c.execute("pragma user_version").fetchone()[0] == 2
        assert c.execute("select state from projects").fetchone()[0] == "RUNNING"
        assert (
            c.execute("select model from workers where id=2").fetchone()[0]
            == "original"
        )
        assert [
            x[0] for x in c.execute("select number from stages order by number")
        ] == [3, 5]
        assert tuple(
            c.execute("select id,archive_id,name from artifact_metadata").fetchone()
        ) == (17, 17, "review.zip")
        assert tuple(c.execute("select sha,manifest from artifacts").fetchone()) == (
            "old-hash",
            "{}",
        )
        c.execute(
            "insert into artifacts(project,stage,path) values(?,0,'new.zip')", (pid,)
        )
        assert c.execute("select count(*) from artifact_metadata").fetchone()[0] == 2
        assert not list(c.execute("pragma foreign_key_check"))
    with TestClient(app) as http:
        http.headers["authorization"] = "Bearer " + app.state.token
        assert (
            http.delete(f"/api/projects/{pid}/artifact-metadata/17").status_code == 409
        )


def test_failed_migration_rolls_back(root, monkeypatch):
    legacy_database()
    directory = root / "migrations"
    directory.mkdir()
    original = (store.MIGRATIONS / "002_core.sql").read_text()
    (directory / "002_core.sql").write_text(
        original + "\nINSERT INTO missing_table VALUES(1);\n"
    )
    monkeypatch.setattr(store, "MIGRATIONS", directory)
    with pytest.raises(sqlite3.OperationalError, match="missing_table"):
        store.migrate()
    with store.db() as c:
        assert c.execute("pragma user_version").fetchone()[0] == 1
        assert not c.execute(
            "select 1 from sqlite_master where name='stages'"
        ).fetchone()
        assert c.execute("select path from artifacts").fetchone()[0] == "review.zip"


def test_future_database_rejected(root):
    with store.db() as c:
        c.execute("pragma user_version=99")
    with pytest.raises(ValueError, match="newer"):
        store.migrate()
    with store.db() as c:
        assert c.execute("pragma user_version").fetchone()[0] == 99
        assert not list(c.execute("select name from sqlite_master"))


@pytest.mark.parametrize("mode", ["simulation", "live"])
def test_records_label_project_mode_without_starting_workers(client, mode):
    created = client.post(
        "/api/projects", data={"name": "Label", "prompt": "Review", "mode": mode}
    )
    assert created.json()["mode"] == mode
    base = "/api/projects/" + created.json()["id"]
    stage = client.post(base + "/stages", json={"number": 0, "name": "Review"})
    assert stage.json()["mode"] == mode
    artifact = client.post(
        base + "/artifact-metadata", json={"stage": 0, "name": "Notes"}
    )
    assert artifact.json()["mode"] == mode
    assert client.get(base + "/stages").json()[0]["mode"] == mode
    assert client.get(base + "/artifact-metadata").json()[0]["mode"] == mode
    assert client.get(base).json()["state"] == "CREATED"


def test_missing_worker_reports_failure_before_activity(client):
    p = project(client)
    assert client.delete("/api/workers/1").status_code == 204
    with store.db() as c:
        c.execute("update projects set state='QUEUED' where id=?", (p.split("/")[-1],))
    asyncio.run(engine.run(p.split("/")[-1]))
    result = client.get(p).json()
    assert result["state"] == "FAILED"
    assert [event["kind"] for event in result["events"]] == [
        "PROJECT_CREATED",
        "WORKER_MISSING",
    ]
    assert result["attempts"] == result["artifacts"] == []
