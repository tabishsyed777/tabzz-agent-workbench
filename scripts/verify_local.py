"""Collect reproducible HTTP, SSE, archive and restart evidence without provider charges."""

import hashlib
import io
import json
import os
import platform
import resource
import socket
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from zipfile import ZipFile

import httpx

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "reports"


def main():
    sample = REPORT / "sample"
    sample.mkdir(parents=True, exist_ok=True)
    timings = []
    with (
        tempfile.TemporaryDirectory() as data,
        (REPORT / "raw/http-server.log").open("w") as log,
    ):
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        url = f"http://127.0.0.1:{port}"

        def start():
            server = subprocess.Popen(
                [
                    sys.executable,
                    "-m",
                    "uvicorn",
                    "forge.web:app",
                    "--host",
                    "127.0.0.1",
                    "--port",
                    str(port),
                ],
                env={**os.environ, "FORGE_DATA": data},
                cwd=ROOT,
                stdout=log,
                stderr=log,
            )
            for _ in range(150):
                try:
                    if httpx.get(url, trust_env=False).is_success:
                        return server
                except httpx.TransportError:
                    pass
                time.sleep(0.05)
            server.terminate()
            raise RuntimeError("Server startup failed")

        server = start()
        try:
            with httpx.Client(
                base_url=url,
                headers={
                    "Authorization": "Bearer "
                    + (Path(data) / "access-token").read_text()
                },
                trust_env=False,
            ) as c:
                assert "Tabzz Agent Workbench" in c.get("/").text
                for index, scenario in enumerate(
                    ["repair", "standard", "standard", "standard", "standard"]
                ):
                    b = io.BytesIO()
                    with ZipFile(b, "w") as z:
                        z.writestr("original.md", "Original project source")
                    begin = time.perf_counter()
                    r = c.post(
                        "/api/projects",
                        data={
                            "name": "Scheduler",
                            "prompt": "Check a 30-second interval",
                            "fixture": scenario,
                        },
                        files={"upload": ("seed.zip", b.getvalue())},
                    )
                    r.raise_for_status()
                    u = "/api/projects/" + r.json()["id"]
                    created = time.perf_counter()
                    c.post(u + "/start").raise_for_status()
                    with c.stream("GET", u + "/events") as stream:
                        for line in stream.iter_lines():
                            if (
                                line.startswith("data:")
                                and json.loads(line[5:])["kind"] == "REVIEW_COMPLETED"
                            ):
                                break
                    end = time.perf_counter()
                    p = c.get(u).json()
                    assert p["state"] == "AWAITING_APPROVAL"
                    a = p["artifacts"][-1]["id"]
                    assert c.get(f"{u}/artifacts/{a}").status_code == 409
                    c.post(u + "/approve").raise_for_status()
                    final = c.get(f"{u}/artifacts/{a}")
                    final.raise_for_status()
                    assert (
                        hashlib.sha256(final.content).hexdigest()
                        == p["artifacts"][-1]["sha"]
                    )
                    timings.append(
                        {
                            "scenario": scenario,
                            "create_ms": 1000 * (created - begin),
                            "until_review_event_ms": 1000 * (end - created),
                        }
                    )
                    if index == 0:
                        saved = c.get(u).json()
                        (sample / "project.json").write_text(
                            json.dumps(saved, indent=2)
                        )
                        for art in saved["artifacts"]:
                            raw = c.get(f"{u}/artifacts/{art['id']}").content
                            assert hashlib.sha256(raw).hexdigest() == art["sha"]
                            with ZipFile(io.BytesIO(raw)) as z:
                                assert z.testzip() is None
                                assert (
                                    z.read("original.md") == b"Original project source"
                                )
                                assert json.loads(art["manifest"]) == {
                                    n: hashlib.sha256(z.read(n)).hexdigest()
                                    for n in z.namelist()
                                }
                            (
                                sample / f"{art['id']:02d}-stage-{art['stage'] + 1}.zip"
                            ).write_bytes(raw)
                        print(
                            "PASS repair, API approval barrier, source preservation and every manifest"
                        )
                server.terminate()
                server.wait(timeout=10)
                server = start()
                assert c.get(u).json()["state"] == "COMPLETED"
                assert c.get(f"{u}/artifacts/{a}").content == final.content
                print(
                    "PASS process restart, final artifact persistence and event replay"
                )
        finally:
            server.terminate()
            server.wait(timeout=10)
    standard = [
        v["until_review_event_ms"] for v in timings if v["scenario"] == "standard"
    ]
    (REPORT / "benchmarks.json").write_text(
        json.dumps(
            {
                "platform": platform.platform(),
                "machine": platform.machine(),
                "python": platform.python_version(),
                "seed_bytes": len(b.getvalue()),
                "runs": timings,
                "standard_median_ms": statistics.median(standard),
                "standard_p95_inclusive_ms": statistics.quantiles(
                    standard, n=100, method="inclusive"
                )[94],
                "children_maxrss_platform_units": resource.getrusage(
                    resource.RUSAGE_CHILDREN
                ).ru_maxrss,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
