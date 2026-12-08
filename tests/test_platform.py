import io
import json
import time
from pathlib import Path
from zipfile import ZipFile, ZipInfo

import pytest
from fastapi.testclient import TestClient
from hypothesis import given
from hypothesis import strategies as st

from forge import archive as ar
from forge import providers, store
from forge.web import app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "ROOT", tmp_path)
    with TestClient(app) as c:
        c.headers["Authorization"] = "Bearer " + app.state.token
        yield c


def zipdata(files):
    b = io.BytesIO()
    with ZipFile(b, "w") as z:
        for k, v in files:
            z.writestr(k, v)
    return b.getvalue()


def create(c, fixture="standard", cap=3, upload=True, mode="simulation"):
    r = c.post(
        "/api/projects",
        data={
            "name": "QA",
            "prompt": "Make a scheduler",
            "mode": mode,
            "fixture": fixture,
            "cap": cap,
        },
        files={"upload": ("input.zip", zipdata([("source.md", "Seed file")]))}
        if upload
        else {},
    )
    assert r.status_code == 201, r.text
    return "/api/projects/" + r.json()["id"]


def wait(c, url, states):
    for _ in range(300):
        p = c.get(url).json()
        if p["state"] in states:
            return p
        time.sleep(0.01)
    pytest.fail(str(p))


@pytest.mark.parametrize("fixture,repairs", [("standard", 0), ("repair", 1)])
def test_complete_handoffs(client, fixture, repairs):
    url = create(client, fixture)
    assert client.post(url + "/approve").status_code == 409
    assert client.post(url + "/start").is_success
    p = wait(client, url, ["AWAITING_APPROVAL", "FAILED"])
    assert p["state"] == "AWAITING_APPROVAL", p
    assert p["repairs"] == repairs
    stage_order = [a["stage"] for a in p["artifacts"]]
    assert stage_order == (
        [0, 1, 2, 3, 4, 1, 2, 3, 4, 5] if repairs else list(range(6))
    )
    ids = [e["seq"] for e in p["events"]]
    assert ids == sorted(set(ids))
    final = url + "/artifacts/" + str(p["artifacts"][-1]["id"])
    assert client.get(final).status_code == 409
    assert client.post(url + "/approve").is_success
    for a in p["artifacts"]:
        blob = client.get(url + "/artifacts/" + str(a["id"])).content
        assert ar.digest(blob) == a["sha"]
        with ZipFile(io.BytesIO(blob)) as z:
            assert z.read("source.md") == b"Seed file"
            assert {k: ar.digest(z.read(k)) for k in z.namelist()} == json.loads(
                a["manifest"]
            )
    assert client.post(url + "/start").status_code == 409
    assert client.get(url).json()["state"] == "COMPLETED"
    assert json.loads(p["tests"][0]["report"])["passed"] == (repairs == 0)


def test_cap(client):
    u = create(client, "repair", 0)
    client.post(u + "/start")
    assert wait(client, u, ["FAILED"])["error"] == "Repair limit reached"


def test_retry(client):
    u = create(client, "failure")
    client.post(u + "/start")
    assert len(wait(client, u, ["FAILED"])["artifacts"]) == 1
    client.post(u + "/retry")
    assert len(wait(client, u, ["AWAITING_APPROVAL"])["artifacts"]) == 6


def test_parallel_and_isolation(client):
    a, b = create(client), create(client)
    for u in (a, b):
        client.post(u + "/start")
    p = wait(client, a, ["AWAITING_APPROVAL"])
    wait(client, b, ["AWAITING_APPROVAL"])
    assert (
        client.get(b + "/artifacts/" + str(p["artifacts"][0]["id"])).status_code == 404
    )


def test_recovery(client):
    u = create(client)
    with store.db() as c:
        c.execute("update projects set state='RUNNING'")
    store.init()
    assert client.get(u).json()["state"] == "PAUSED"
    assert client.post(u + "/resume").is_success
    assert len(wait(client, u, ["AWAITING_APPROVAL"])["artifacts"]) == 6


def test_cancel(client):
    u = create(client)
    assert client.post(u + "/cancel").is_success
    assert client.post(u + "/start").status_code == 409


def test_live_disabled(client):
    u = create(client, upload=False, mode="live")
    with store.db() as c:
        c.execute("update workers set enabled=0 where id=1")
    client.post(u + "/start")
    assert wait(client, u, ["BLOCKED"])["artifacts"] == []


def test_auth(client):
    del client.headers["Authorization"]
    assert client.get("/api/projects").status_code == 401
    assert client.post("/login", json={"token": "wrong"}).status_code == 401
    assert client.post("/login", json={"token": app.state.token}).is_success
    assert client.get("/api/settings").is_success
    assert (
        client.post(
            "/api/projects", headers={"origin": "https://example.org"}
        ).status_code
        == 403
    )


@pytest.mark.parametrize(
    "entries",
    [
        [("ordinary.md", "sk-ant-" + "x" * 30)],
        [("dir/../note.md", "text")],
        [("README.md", "a"), ("readme.md", "b")],
        [("a.env", "secret")],
        [("big.md", "x" * (ar.PER_FILE + 1))],
    ],
)
def test_reject_archive(client, entries):
    r = client.post(
        "/api/projects",
        data={"name": "A", "prompt": "B"},
        files={"upload": ("a.zip", zipdata(entries))},
    )
    assert r.status_code == 422
    assert client.get("/api/projects").json() == []


def test_link(tmp_path):
    i = ZipInfo("a.md")
    i.external_attr = 0o120777 << 16
    src = tmp_path / "t.zip"
    src.write_bytes(zipdata([(i, "b.md")]))
    with pytest.raises(ValueError):
        ar.unpack(src, tmp_path / "work")


def test_checksum(tmp_path):
    src = tmp_path / "x"
    src.write_bytes(zipdata([("x.md", "a")]))
    with pytest.raises(ValueError):
        ar.unpack(src, tmp_path / "dest", "mismatch")


@given(st.text(max_size=64))
def test_path_invariant(name):
    try:
        ar.check(name)
    except ValueError:
        return
    assert (
        not Path(name).is_absolute()
        and ".." not in Path(name).parts
        and "\\" not in name
    )


def test_snapshot_versions(tmp_path):
    source = tmp_path / "src"
    source.mkdir()
    (source / "a.md").write_text("first")
    a = ar.snapshot(source, tmp_path / "art")
    (source / "a.md").write_text("second")
    b = ar.snapshot(source, tmp_path / "art")
    assert a[0] != b[0] and a[1] != b[1]
    ar.unpack(tmp_path / "art" / a[0], tmp_path / "restore", a[1])
    assert (tmp_path / "restore/a.md").read_text() == "first"


def test_reviewer_cannot_write_code(tmp_path):
    o, _ = providers.fixture(0, {"prompt": "demo"})
    o.files["main.py"] = "print(1)"
    with pytest.raises(ValueError, match="Reviewer"):
        providers.apply(tmp_path, 0, o)


def test_corrupted_delivery(client):
    u = create(client)
    client.post(u + "/start")
    p = wait(client, u, ["AWAITING_APPROVAL"])
    with store.db() as c:
        a = c.execute("select path from artifacts order by id desc").fetchone()[0]
    (store.ROOT / p["id"] / "archives" / a).write_bytes(b"broken")
    assert client.post(u + "/approve").status_code == 409


def test_settings_and_templates(client):
    settings = client.get("/api/settings").json()
    assert len(settings["workers"]) == 5 and len(settings["templates"]) == 6
    assert client.put(
        "/api/workers/2",
        json={"model": "review-model", "tokens": 500, "timeout": 20, "enabled": False},
    ).is_success
    assert client.put("/api/workers/6", json={"model": "demo"}).status_code == 404
    assert (
        client.put("/api/workers/2", json={"model": "demo", "tokens": -1}).status_code
        == 422
    )
    assert client.put(
        "/api/templates/1", json={"body": "Record a development report"}
    ).is_success
    assert (
        client.get("/api/settings").json()["templates"][1]["body"]
        == "Record a development report"
    )
    assert client.put("/api/templates/6", json={"body": "test"}).status_code == 422


def test_pause_and_duplicate_start(client, monkeypatch):
    import asyncio

    from forge import engine

    original = engine.verification

    async def delayed(root, p):
        await asyncio.sleep(0.15)
        return await original(root, p)

    monkeypatch.setattr(engine, "verification", delayed)
    u = create(client)
    client.post(u + "/start")
    assert client.post(u + "/start").is_success
    assert client.post(u + "/pause").is_success
    p = wait(client, u, ["PAUSED"])
    assert p["step"] < 6
    client.post(u + "/resume")
    result = wait(client, u, ["AWAITING_APPROVAL"])
    assert [a["stage"] for a in result["artifacts"]] == list(range(6))


def test_sandbox_unavailable(monkeypatch, tmp_path):
    import asyncio

    from forge import sandbox

    monkeypatch.delenv("FORGE_TEST_IMAGE", raising=False)
    assert asyncio.run(sandbox.execute(tmp_path))["status"] == "NOT RUN"


def test_verify_missing_data(tmp_path):
    import asyncio

    from forge import engine

    (tmp_path / "ACCEPTANCE_CRITERIA.json").write_text(
        '{"expected":{"missing.json":null}}'
    )
    report = asyncio.run(engine.verification(tmp_path, {"mode": "simulation"}))
    assert not report["passed"] and report["acceptance_suite"]["failures"] == 1
    assert report["acceptance_suite"]["tracebacks"]


def test_disabled_model_lookup_without_credentials(client, monkeypatch):
    monkeypatch.setattr(providers, "credential", lambda worker: None)
    assert client.post("/api/workers/1/test").status_code == 409


def test_template_credential_rejected(client):
    assert (
        client.put("/api/templates/0", json={"body": "sk-ant-" + "q" * 30}).status_code
        == 422
    )


def test_existing_tests_protected(tmp_path):
    (tmp_path / "test_original.py").write_text("original")
    o, _ = providers.fixture(2, {"fixture": "standard", "repairs": 0})
    o.files["test_original.py"] = "changed"
    with pytest.raises(ValueError, match="immutable"):
        providers.apply(tmp_path, 2, o)
    assert (tmp_path / "test_original.py").read_text() == "original"


def test_bad_model_schema():
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        providers.Outcome.model_validate_json('{"decision":"ready"}')


def test_trusted_runner_tracebacks():
    from forge.trusted_checks import run

    checks = [
        {"present": True, "file": "a.json", "expected": 0, "actual": 1},
        {"present": True, "file": "b.json", "expected": "x", "actual": "x"},
    ]
    r = run(checks)
    assert r["executed"] == 2 and r["failures"] == 1 and not r["passed"]
    assert "AssertionError" in r["tracebacks"][0]
    assert not run([])["passed"]


def test_file_count_limit(tmp_path, monkeypatch):
    monkeypatch.setattr(ar, "COUNT", 1)
    p = tmp_path / "x.zip"
    p.write_bytes(zipdata([("a.md", "a"), ("b.md", "b")]))
    with pytest.raises(ValueError, match="count"):
        ar.unpack(p, tmp_path / "work")
    src = tmp_path / "src"
    src.mkdir()
    for name in ("a.md", "b.md"):
        (src / name).write_text("demo")
    with pytest.raises(ValueError, match="limits"):
        ar.snapshot(src, tmp_path / "out")
    assert not list((tmp_path / "out").iterdir())


def test_snapshot_link_rejected(tmp_path):
    root = tmp_path / "src"
    root.mkdir()
    (tmp_path / "text.md").write_text("test")
    (root / "linked.md").symlink_to(tmp_path / "text.md")
    with pytest.raises(ValueError, match="link"):
        ar.snapshot(root, tmp_path / "out")


def test_broken_zip(client):
    r = client.post(
        "/api/projects",
        data={"name": "QA", "prompt": "Verify"},
        files={"upload": ("bad.zip", b"invalid")},
    )
    assert r.status_code == 422


def test_mocked_provider_json_and_usage(monkeypatch):
    import asyncio

    import httpx2 as httpx
    from anthropic import AsyncAnthropic

    monkeypatch.setenv("FORGE_CLAUDE_2_KEY", "fixture-credential")

    def respond(request):
        assert request.url.path.endswith("/messages")
        assert (
            request.headers.get("x-api-key") == "fixture-credential"
            or request.headers.get("authorization") == "Bearer fixture-credential"
        )
        return httpx.Response(
            200,
            json={
                "id": "fixture",
                "type": "message",
                "role": "assistant",
                "content": [
                    {
                        "type": "text",
                        "text": json.dumps(
                            {"summary": "OK", "decision": "ready", "files": {}}
                        ),
                    }
                ],
                "model": "fixture",
                "stop_reason": "end_turn",
                "usage": {"input_tokens": 4, "output_tokens": 2},
            },
        )

    def client(**kw):
        return AsyncAnthropic(
            **kw, http_client=httpx.AsyncClient(transport=httpx.MockTransport(respond))
        )

    monkeypatch.setattr(providers, "AsyncAnthropic", client)
    output, usage = asyncio.run(
        providers.live(
            {"id": 2, "enabled": True, "model": "fixture", "timeout": 5, "tokens": 256},
            "review",
            "project",
        )
    )
    assert output.summary == "OK" and usage["output_tokens"] == 2


def test_live_missing_key(monkeypatch):
    import asyncio

    monkeypatch.setattr(providers, "credential", lambda _: None)
    with pytest.raises(ValueError, match="missing"):
        asyncio.run(
            providers.live({"id": 1, "enabled": True, "model": "example"}, "a", "b")
        )


def test_mocked_live_bad_output_stops_after_one_retry(client, monkeypatch):
    async def invalid(*args):
        providers.Outcome.model_validate_json("{}")

    monkeypatch.setattr(providers, "live", invalid)
    u = create(client, upload=False, mode="live")
    client.post(u + "/start")
    p = wait(client, u, ["BLOCKED"])
    assert (
        sum(e["kind"] == "OUTPUT_RETRY" for e in p["events"]) == 1
        and not p["artifacts"]
    )


def test_mocked_live_blocks_without_sandbox(client, monkeypatch):
    async def simulated_response(w, system, payload):
        stage = store.STAGES.index(json.loads(payload)["stage"])
        return providers.fixture(
            stage, {"prompt": "fixture", "fixture": "standard", "repairs": 0}
        )

    monkeypatch.setattr(providers, "live", simulated_response)
    monkeypatch.delenv("FORGE_TEST_IMAGE", raising=False)
    u = create(client, upload=False, mode="live")
    client.post(u + "/start")
    p = wait(client, u, ["BLOCKED"])
    assert p["step"] == 4 and "NOT RUN" in p["error"]
    assert client.post(u + "/approve").status_code == 409
