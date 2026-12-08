import asyncio
import fcntl
import hmac
import json
import os
import secrets
from contextlib import asynccontextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Annotated, Literal
from uuid import UUID, uuid4

import keyring
from anthropic import APIError, AsyncAnthropic
from fastapi import FastAPI, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import archive as ar
from . import core, engine
from . import providers as pr
from . import store as s

tasks: set[asyncio.Task] = set()


@asynccontextmanager
async def lifespan(app):
    s.ROOT.mkdir(mode=0o700, exist_ok=True, parents=True)
    with (s.ROOT / "server.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        s.init()
        token = s.ROOT / "access-token"
        if not token.exists():
            with os.fdopen(
                os.open(token, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w"
            ) as f:
                f.write(secrets.token_urlsafe(32))
        app.state.token = token.read_text()
        app.state.dashboard_session = secrets.token_urlsafe(32)
        try:
            yield
        finally:
            pending = list(tasks)
            for t in pending:
                t.cancel()
            await asyncio.gather(*pending, return_exceptions=True)


app = FastAPI(title="Tabzz Agent Workbench", lifespan=lifespan)
app.include_router(core.router)
app.add_middleware(
    TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"]
)


@app.middleware("http")
async def guard(req: Request, next_call):
    if req.url.path.startswith(("/api", "/docs", "/openapi", "/redoc")):
        auth = req.headers.get("authorization", "").removeprefix(
            "Bearer "
        ) or req.cookies.get("forge", "")
        session = req.cookies.get("forge_dashboard", "")
        if not (
            hmac.compare_digest(auth.encode(), app.state.token.encode())
            or hmac.compare_digest(session.encode(), app.state.dashboard_session.encode())
        ):
            return JSONResponse({"detail": "Enter your local access token"}, 401)
    if req.method != "GET" and req.headers.get("origin") not in (
        None,
        str(req.base_url).rstrip("/"),
    ):
        return JSONResponse({"detail": "Cross-origin request rejected"}, 403)
    if req.method in ("POST", "PUT"):
        length = req.headers.get("content-length", "")
        if (
            not length.isdecimal()
            or len(length) > 12
            or int(length) > ar.LIMIT + 128000
        ):
            return JSONResponse({"detail": "Request size limit"}, 413)
    res = await next_call(req)
    res.headers["X-Content-Type-Options"] = "nosniff"
    res.headers["Cache-Control"] = "no-store"
    res.headers["Content-Security-Policy"] = (
        "default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; object-src 'none'"
    )
    return res


class Login(BaseModel):
    token: str = Field(max_length=200)


@app.post("/login")
def login(body: Login):
    if not hmac.compare_digest(body.token.encode(), app.state.token.encode()):
        raise HTTPException(401, "Invalid access token")
    res = JSONResponse({"ok": True})
    res.set_cookie("forge", body.token, httponly=True, samesite="strict")
    return res


@app.get("/api/health")
def health():
    return {"service": "ClaudeForge", "ready": True}


def project(c, pid):
    p = c.execute("select * from projects where id=?", (str(pid),)).fetchone()
    if not p:
        raise HTTPException(404, "Unknown project")
    return dict(p)


@app.post("/api/projects", status_code=201, response_model=core.ProjectRef)
async def create(
    name: Annotated[str, Form(min_length=1, max_length=100)],
    prompt: Annotated[str, Form(min_length=1, max_length=16000)],
    mode: Annotated[Literal["simulation", "live"], Form()] = "simulation",
    fixture: Annotated[Literal["standard", "repair", "failure"], Form()] = "standard",
    cap: Annotated[int, Form(ge=0, le=5)] = 3,
    upload: UploadFile | None = None,
):
    if not name.strip() or not prompt.strip() or ar.SECRET.search(prompt + "\n" + name):
        raise HTTPException(422, "Enter a nonempty name and credential-free prompt")
    if mode == "live" and fixture != "standard":
        raise HTTPException(422, "Fixtures require simulation")
    pid = str(uuid4())
    seed = None
    if upload:
        blob = await upload.read(ar.LIMIT + 1)
        if len(blob) > ar.LIMIT:
            raise HTTPException(413, "Archive exceeds limit")
        with TemporaryDirectory(dir=s.ROOT) as tmp:
            file = Path(tmp) / "input.zip"
            file.write_bytes(blob)
            try:
                ar.unpack(file, Path(tmp) / "source")
            except (ValueError, OSError) as exc:
                raise HTTPException(422, "Unsupported or invalid project ZIP") from exc
            seed = ar.digest(blob)
            (s.ROOT / pid).mkdir()
            file.rename(s.ROOT / pid / "input.zip")
    with s.db() as c:
        c.execute(
            "insert into projects(id,name,prompt,mode,state,cap,fixture,seed,seed_hash) values(?,?,?,?,'CREATED',?,?,?,?)",
            (
                pid,
                name,
                prompt,
                mode,
                cap,
                fixture,
                "input.zip" if seed else None,
                seed,
            ),
        )
        s.event(c, pid, 0, "PROJECT_CREATED", mode)
    return {"id": pid, "mode": mode}


@app.get("/api/projects", response_model=list[core.ProjectSummary])
def projects():
    with s.db() as c:
        return s.rows(c, "select id,name,state,mode from projects order by rowid desc")


@app.get("/api/projects/{pid}")
def detail(pid: UUID):
    with s.db() as c:
        p = project(c, pid)
        for key, sql in {
            "artifacts": "select id,stage,sha,manifest,created from artifacts",
            "events": "select * from events",
            "tests": "select * from tests",
            "attempts": "select id,stage,result,started from attempts",
        }.items():
            p[key] = s.rows(c, sql + " where project=? order by rowid", (str(pid),))
        return p


@app.post("/api/projects/{pid}/{action}")
async def control(
    pid: UUID, action: Literal["start", "pause", "resume", "cancel", "retry", "approve"]
):
    with s.db() as c:
        c.execute("begin immediate")
        p = project(c, pid)
        id = p["id"]
        state = p["state"]
        if action in ("start", "resume", "retry") and state in ("RUNNING", "QUEUED"):
            return {"state": state}
        valid = {
            "start": ["CREATED"],
            "pause": ["RUNNING", "QUEUED"],
            "cancel": [
                "RUNNING",
                "QUEUED",
                "CREATED",
                "PAUSED",
                "AWAITING_APPROVAL",
                "BLOCKED",
                "FAILED",
            ],
            "resume": ["PAUSED"],
            "retry": ["BLOCKED", "FAILED"],
            "approve": ["AWAITING_APPROVAL"],
        }
        if state not in valid[action]:
            raise HTTPException(409, "Action unavailable in current state")
        if action == "approve":
            latest = c.execute(
                "select report from tests where project=? order by id desc limit 1",
                (id,),
            ).fetchone()
            if p["step"] != 6 or not latest or not json.loads(latest[0])["passed"]:
                raise HTTPException(409, "Mandatory verification incomplete")
            a = c.execute(
                "select * from artifacts where project=? order by id desc limit 1",
                (id,),
            ).fetchone()
            if (
                ar.digest((s.ROOT / id / "archives" / a["path"]).read_bytes())
                != a["sha"]
            ):
                raise HTTPException(409, "Final snapshot integrity failed")
            c.execute("insert into approvals(project) values(?)", (id,))
            s.change(c, id, "COMPLETED", "APPROVED", "Owner approved delivery")
        elif action in ("pause", "cancel"):
            target = "PAUSED" if action == "pause" else "CANCELLED"
            if state in ("RUNNING", "QUEUED"):
                c.execute("update projects set control=? where id=?", (target, id))
                s.event(c, id, p["step"], "CONTROL_REQUESTED", target)
            else:
                s.change(c, id, target, "CONTROL", action)
        else:
            c.execute("update projects set error='' where id=?", (id,))
            s.change(c, id, "QUEUED", "PROJECT_QUEUED", action)
            t = asyncio.create_task(engine.run(id))
            tasks.add(t)
            t.add_done_callback(tasks.discard)
    return {"accepted": True}


@app.get("/api/projects/{pid}/events")
async def stream(pid: UUID, request: Request, after: int = 0):
    with s.db() as c:
        project(c, pid)

    async def replay():
        cursor = max(after, int(request.headers.get("last-event-id", "0")))
        while not await request.is_disconnected():
            with s.db() as c:
                events = s.rows(
                    c,
                    "select * from events where project=? and seq>? order by seq limit 100",
                    (str(pid), cursor),
                )
            for e in events:
                cursor = e["seq"]
                yield f"id: {cursor}\ndata: {json.dumps(e)}\n\n"
            await asyncio.sleep(0.25)

    return StreamingResponse(replay(), media_type="text/event-stream")


@app.get("/api/projects/{pid}/artifacts/{aid}")
def download(pid: UUID, aid: int):
    with s.db() as c:
        p = project(c, pid)
        a = c.execute(
            "select * from artifacts where project=? and id=?", (str(pid), aid)
        ).fetchone()
        if not a:
            raise HTTPException(404)
        if a["stage"] == 5 and p["state"] != "COMPLETED":
            raise HTTPException(409, "Approval required")
        path = s.ROOT / str(pid) / "archives" / a["path"]
        if not path.is_file() or ar.digest(path.read_bytes()) != a["sha"]:
            raise HTTPException(409, "Artifact integrity failure")
        return FileResponse(
            path, filename=f"{aid:03}_{s.STAGES[a['stage']].lower()}.zip"
        )


@app.get("/api/settings")
def settings():
    with s.db() as c:
        return {
            "workers": s.rows(c, "select * from workers"),
            "templates": s.rows(c, "select * from templates order by stage"),
            "roles": s.ROLES,
        }


class Config(core.WorkerSettings):
    key: str | None = Field(default=None, max_length=500)


@app.put("/api/workers/{worker}")
def configure(worker: core.RecordID, body: Config):
    with core.transaction() as c:
        core.one(c, "select id from workers where id=?", (worker,))
        if body.key is not None:
            try:
                if body.key:
                    keyring.set_password("ClaudeForge", str(worker), body.key)
                elif keyring.get_password("ClaudeForge", str(worker)):
                    keyring.delete_password("ClaudeForge", str(worker))
            except keyring.errors.KeyringError:
                raise HTTPException(503, "OS credential store unavailable")
        c.execute(
            "update workers set model=?,enabled=?,tokens=?,timeout=? where id=?",
            (body.model, body.enabled, body.tokens, body.timeout, worker),
        )
    return {"saved": True}


@app.post("/api/workers/{worker}/test")
async def connection(worker: int):
    if worker not in range(1, 6):
        raise HTTPException(404)
    with s.db() as c:
        w = core.one(c, "select * from workers where id=?", (worker,))
    key = pr.credential(worker)
    if not key or not w["model"]:
        raise HTTPException(409, "Model and authorized key required")
    try:
        async with AsyncAnthropic(
            api_key=key, base_url="https://api.anthropic.com", max_retries=0, timeout=15
        ) as client:
            model = await client.models.retrieve(w["model"])
    except APIError as exc:
        raise HTTPException(502, "Model lookup failed") from exc
    return {"model": model.id, "verified": "model lookup only"}


class Template(BaseModel):
    body: str = Field(min_length=1, max_length=12000)


@app.put("/api/templates/{stage}")
def template(stage: int, data: Template):
    if stage not in range(6) or ar.SECRET.search(data.body):
        raise HTTPException(422)
    with s.db() as c:
        c.execute("update templates set body=? where stage=?", (data.body, stage))
    return {"saved": True}


dist = Path(__file__).resolve().parents[1] / "frontend/dist"
if dist.exists():
    @app.get("/", include_in_schema=False)
    def dashboard(req: Request):
        response = FileResponse(dist / "index.html")
        if (
            os.environ.get("FORGE_LOCAL_DASHBOARD") == "1"
            and req.client
            and req.client.host in {"127.0.0.1", "::1"}
            and req.url.hostname in {"127.0.0.1", "localhost"}
        ):
            response.set_cookie(
                "forge_dashboard", app.state.dashboard_session, httponly=True, samesite="strict"
            )
        return response

    app.mount("/", StaticFiles(directory=dist, html=True), name="console")
