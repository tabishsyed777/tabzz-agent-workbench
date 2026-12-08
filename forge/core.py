"""Local core records. Archive contents are managed by the download service."""

import sqlite3
from contextlib import contextmanager
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Path
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from . import store
from .archive import SECRET

router = APIRouter(prefix="/api")
RecordID = Annotated[int, Path(ge=0, le=9223372036854775807)]
Name = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)
]
Prompt = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=16000)
]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ProjectEdit(Input):
    name: Name
    prompt: Prompt


Mode = Literal["simulation", "live"]


class ProjectRef(BaseModel):
    id: UUID
    mode: Mode


class ProjectSummary(ProjectRef):
    name: str
    state: str


class WorkerSettings(Input):
    model: str = Field(max_length=100)
    enabled: bool = True
    tokens: int = Field(default=4096, ge=256, le=32000)
    timeout: int = Field(default=90, ge=5, le=600)


class WorkerCreate(WorkerSettings):
    id: int | None = Field(default=None, ge=1, le=2147483647)


class Worker(WorkerSettings):
    id: int


class StageEdit(Input):
    name: Name
    worker: int | None = Field(default=None, ge=1, le=2147483647)


class StageCreate(StageEdit):
    number: int = Field(ge=0, le=2147483647)


class Stage(StageCreate):
    project: UUID
    mode: Mode


class ArtifactEdit(Input):
    name: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)
    ]


class ArtifactCreate(ArtifactEdit):
    stage: int = Field(ge=0, le=2147483647)


class Artifact(ArtifactCreate):
    mode: Mode
    id: int
    project: UUID
    archive_id: int | None


@contextmanager
def transaction():
    try:
        with store.db() as c:
            c.execute("begin immediate")
            yield c
    except sqlite3.IntegrityError as exc:
        raise HTTPException(409, "Duplicate identifier or referenced record") from exc


def one(c, sql, args):
    row = c.execute(sql, args).fetchone()
    if row is None:
        raise HTTPException(404, "Record not found")
    return dict(row)


PROJECT_MODE = "(select mode from projects where id=project) as mode"


def parent(c, pid):
    return one(c, "select * from projects where id=?", (str(pid),))


@router.put("/projects/{pid}", response_model=ProjectSummary)
def edit_project(pid: UUID, body: ProjectEdit):
    if SECRET.search(body.prompt + "\n" + body.name):
        raise HTTPException(422, "Enter a credential-free name and prompt")
    with transaction() as c:
        project = parent(c, pid)
        if project["state"] != "CREATED":
            raise HTTPException(409, "Project has workflow history")
        c.execute(
            "update projects set name=?,prompt=? where id=?",
            (body.name, body.prompt, str(pid)),
        )
        return {**project, "name": body.name}


@router.delete("/projects/{pid}", status_code=204)
def delete_project(pid: UUID):
    with transaction() as c:
        project = parent(c, pid)
        if project["state"] != "CREATED" or project["seed"]:
            raise HTTPException(409, "Project owns workflow history or uploaded files")
        c.execute("delete from events where project=?", (str(pid),))
        c.execute("delete from projects where id=?", (str(pid),))


@router.get("/workers", response_model=list[Worker])
def workers():
    with store.db() as c:
        return store.rows(c, "select * from workers order by id")


@router.post("/workers", status_code=201, response_model=Worker)
def create_worker(body: WorkerCreate):
    with transaction() as c:
        cursor = c.execute(
            "insert into workers(id,model,enabled,tokens,timeout) values(:id,:model,:enabled,:tokens,:timeout)",
            body.model_dump(),
        )
        return {**body.model_dump(), "id": cursor.lastrowid}


@router.get("/workers/{worker}", response_model=Worker)
def worker_detail(worker: RecordID):
    with store.db() as c:
        return one(c, "select * from workers where id=?", (worker,))


@router.delete("/workers/{worker}", status_code=204)
def delete_worker(worker: RecordID):
    with transaction() as c:
        one(c, "select id from workers where id=?", (worker,))
        c.execute("delete from workers where id=?", (worker,))


@router.get("/projects/{pid}/stages", response_model=list[Stage])
def stages(pid: UUID):
    with store.db() as c:
        parent(c, pid)
        return store.rows(
            c,
            f"select *, {PROJECT_MODE} from stages where project=? order by number",
            (str(pid),),
        )


@router.post("/projects/{pid}/stages", status_code=201, response_model=Stage)
def create_stage(pid: UUID, body: StageCreate):
    with transaction() as c:
        project = parent(c, pid)
        c.execute(
            "insert into stages(project,number,name,worker) values(?,?,?,?)",
            (str(pid), body.number, body.name, body.worker),
        )
        return {**body.model_dump(), "project": pid, "mode": project["mode"]}


@router.get("/projects/{pid}/stages/{number}", response_model=Stage)
def stage_detail(pid: UUID, number: RecordID):
    with store.db() as c:
        return one(
            c,
            f"select *, {PROJECT_MODE} from stages where project=? and number=?",
            (str(pid), number),
        )


@router.put("/projects/{pid}/stages/{number}", response_model=Stage)
def edit_stage(pid: UUID, number: RecordID, body: StageEdit):
    with transaction() as c:
        row = one(
            c,
            f"update stages set name=?,worker=? where project=? and number=? returning *, {PROJECT_MODE}",
            (body.name, body.worker, str(pid), number),
        )
        return row


@router.delete("/projects/{pid}/stages/{number}", status_code=204)
def delete_stage(pid: UUID, number: RecordID):
    with transaction() as c:
        one(
            c,
            "delete from stages where project=? and number=? returning number",
            (str(pid), number),
        )


@router.get("/projects/{pid}/artifact-metadata", response_model=list[Artifact])
def artifacts(pid: UUID):
    with store.db() as c:
        parent(c, pid)
        return store.rows(
            c,
            f"select *, {PROJECT_MODE} from artifact_metadata where project=? order by id",
            (str(pid),),
        )


@router.post(
    "/projects/{pid}/artifact-metadata", status_code=201, response_model=Artifact
)
def create_artifact(pid: UUID, body: ArtifactCreate):
    with transaction() as c:
        parent(c, pid)
        return one(
            c,
            f"insert into artifact_metadata(project,stage,name) values(?,?,?) returning *, {PROJECT_MODE}",
            (str(pid), body.stage, body.name),
        )


@router.get("/projects/{pid}/artifact-metadata/{aid}", response_model=Artifact)
def artifact_detail(pid: UUID, aid: RecordID):
    with store.db() as c:
        return one(
            c,
            f"select *, {PROJECT_MODE} from artifact_metadata where project=? and id=?",
            (str(pid), aid),
        )


@router.put("/projects/{pid}/artifact-metadata/{aid}", response_model=Artifact)
def edit_artifact(pid: UUID, aid: RecordID, body: ArtifactEdit):
    with transaction() as c:
        return one(
            c,
            f"update artifact_metadata set name=? where project=? and id=? returning *, {PROJECT_MODE}",
            (body.name, str(pid), aid),
        )


@router.delete("/projects/{pid}/artifact-metadata/{aid}", status_code=204)
def delete_artifact(pid: UUID, aid: RecordID):
    with transaction() as c:
        row = one(
            c,
            "select archive_id from artifact_metadata where project=? and id=?",
            (str(pid), aid),
        )
        if row["archive_id"] is not None:
            raise HTTPException(409, "Record belongs to a stored archive")
        c.execute(
            "delete from artifact_metadata where project=? and id=?", (str(pid), aid)
        )
