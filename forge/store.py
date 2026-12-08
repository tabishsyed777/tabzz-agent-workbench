import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(os.environ.get("FORGE_DATA", Path.home() / ".claudeforge"))
ROLES = [
    "Independent reviewer",
    "Lead developer",
    "Feature developer",
    "Integration developer",
    "Testing engineer",
    "Final independent reviewer",
]
WORKERS = [1, 2, 3, 4, 5, 1]
STAGES = [
    "REVIEWING",
    "DEVELOPING_CORE",
    "DEVELOPING_FEATURES",
    "INTEGRATING",
    "TESTING",
    "FINAL_REVIEW",
]


@contextmanager
def db():
    c = sqlite3.connect(ROOT / "forge.db", timeout=10)
    c.row_factory = sqlite3.Row
    c.execute("pragma foreign_keys=on")
    try:
        with c:
            yield c
    finally:
        c.close()


MIGRATIONS = Path(__file__).resolve().parents[1] / "migrations"


def migrate():
    ROOT.mkdir(mode=0o700, parents=True, exist_ok=True)
    with db() as c:
        c.execute("pragma journal_mode=WAL")
        c.execute("begin immediate")
        version = c.execute("pragma user_version").fetchone()[0]
        files = ["001_initial.sql", "002_core.sql"]
        if version > len(files):
            raise ValueError("Database requires a newer ClaudeForge version")
        for filename in files[version:]:
            # executescript commits the caller's transaction before executing SQL.
            statement = ""
            for line in (MIGRATIONS / filename).read_text().splitlines(True):
                statement += line
                if sqlite3.complete_statement(statement):
                    c.execute(statement)
                    statement = ""
            if statement.strip():
                raise ValueError(f"Incomplete migration: {filename}")
        if version < 2:
            for i in range(5):
                c.execute("insert or ignore into workers(id) values(?)", (i + 1,))
            for i in range(6):
                body = (MIGRATIONS.parent / "prompts" / f"{i + 1}.md").read_text()
                c.execute("insert or ignore into templates values(?,?)", (i, body))


def init():
    migrate()
    with db() as c:
        for p in c.execute(
            "select * from projects where state in ('RUNNING','QUEUED')"
        ):
            change(
                c,
                p["id"],
                "PAUSED",
                "RECOVERY",
                "Interrupted at a stage boundary. Resume to retry the uncommitted stage.",
            )


def event(c, p, step, kind, msg):
    c.execute(
        "insert into events(project,stage,kind,message) values(?,?,?,?)",
        (p, step, kind, msg),
    )


def change(c, p, state, kind, msg):
    c.execute("update projects set state=?,control='' where id=?", (state, p))
    event(
        c,
        p,
        c.execute("select step from projects where id=?", (p,)).fetchone()[0],
        kind,
        msg,
    )


def rows(c, sql, args=()):
    return [dict(r) for r in c.execute(sql, args)]
