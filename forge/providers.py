import json
import os
from pathlib import Path
from typing import Literal

import keyring
from anthropic import AsyncAnthropic
from pydantic import BaseModel, Field

from . import archive, store

OUTPUTS = [
    [
        "REQUIREMENTS.md",
        "REVIEW.md",
        "IMPLEMENTATION_PLAN.md",
        "ACCEPTANCE_CRITERIA.json",
        "TASK_ASSIGNMENTS.json",
    ],
    ["DEVELOPMENT_REPORT.md", "IMPLEMENTATION_STATUS.json"],
    ["FEATURES_REPORT.md", "FEATURE_STATUS.json"],
    [
        "INTEGRATION_REPORT.md",
        "CONFIGURATION_GUIDE.md",
        "DEPLOYMENT_GUIDE.md",
        "OPTIMIZATION_REPORT.md",
    ],
    ["TEST_PLAN.md"],
    ["FINAL_REVIEW.md"],
]


class Outcome(BaseModel):
    summary: str = Field(min_length=1, max_length=4000)
    decision: Literal["ready", "blocked"]
    files: dict[str, str] = Field(max_length=80)


def credential(worker):
    value = os.getenv(f"FORGE_CLAUDE_{worker}_KEY")
    if value:
        return value
    try:
        return keyring.get_password("ClaudeForge", str(worker))
    except keyring.errors.KeyringError:
        return None


def context(root):
    result = {}
    budget = 24000
    for path in sorted(root.rglob("*"), key=lambda p: (p.suffix != ".md", str(p))):
        if not path.is_file():
            continue
        excerpt = path.read_text()[: min(3000, budget)]
        result[str(path.relative_to(root))] = excerpt
        budget -= len(excerpt)
    return result


def fixture(stage, project):
    files = {
        name: (
            json.dumps({"mode": "simulation", "stage": stage})
            if name.endswith(".json")
            else f"# {name.split('.')[0]}\nSimulation fixture for {store.ROLES[stage]}.\n"
        )
        for name in OUTPUTS[stage]
    }
    if stage == 0:
        files["REQUIREMENTS.md"] += "# Submitted brief\n" + project["prompt"]
        files["ACCEPTANCE_CRITERIA.json"] = json.dumps(
            {
                "expected": {
                    "forge_fixture/settings.json": {"interval": 30, "enabled": True}
                }
            }
        )
    if stage == 1:
        files["forge_fixture/settings.json"] = json.dumps(
            {
                "interval": 10
                if project["fixture"] == "repair" and not project["repairs"]
                else 30
            }
        )
    if stage == 2:
        files["forge_fixture/settings.json"] = json.dumps(
            {
                "interval": 10
                if project["fixture"] == "repair" and not project["repairs"]
                else 30,
                "enabled": True,
            }
        )
    return Outcome(
        summary=f"Generated {store.ROLES[stage]} fixture", decision="ready", files=files
    ), None


async def live(w, system, payload):
    key = credential(w["id"])
    if not w["enabled"] or not key or not w["model"]:
        raise ValueError("Worker connection is missing or disabled")
    async with AsyncAnthropic(
        api_key=key,
        timeout=w["timeout"],
        max_retries=0,
        base_url="https://api.anthropic.com",
    ) as client:
        reply = await client.messages.create(
            model=w["model"],
            max_tokens=w["tokens"],
            system=system,
            messages=[{"role": "user", "content": payload}],
        )
    body = "".join(b.text for b in reply.content if b.type == "text")
    return Outcome.model_validate_json(body), reply.usage.model_dump()


def apply(root, stage, outcome):
    archive.content(outcome.summary.encode())
    if outcome.decision != "ready":
        raise ValueError("Worker reported unresolved requirements")
    if not set(OUTPUTS[stage]) <= outcome.files.keys():
        raise ValueError("Missing required stage outputs")
    for name, value in outcome.files.items():
        archive.check(name)
        if any(
            str(p.relative_to(root)).casefold() == name.casefold()
            and str(p.relative_to(root)) != name
            for p in root.rglob("*")
        ):
            raise ValueError("Conflicting filename case")
        archive.content(value.encode())
        if not value.strip():
            raise ValueError("Empty worker output")
        if stage in (0, 5) and name not in OUTPUTS[stage]:
            raise ValueError("Reviewer cannot edit implementation")
        if (root / name).exists() and (
            Path(name).name.startswith("test") or "tests" in Path(name).parts
        ):
            raise ValueError("Existing tests are immutable")
        if (
            any(
                name.casefold() == v.casefold()
                for group in OUTPUTS[:stage]
                for v in group
            )
            or name.casefold().split("/")[0] == "forge_evidence"
        ):
            raise ValueError("Prior report or evidence is protected")
        if name.endswith(".json"):
            json.loads(value)
        path = root / name
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_text(value)
