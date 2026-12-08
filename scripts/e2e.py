"""Exercise the production React build through a real server using Chromium."""

import io
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.request import urlopen
from zipfile import ZipFile

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "reports"


def run():
    with tempfile.TemporaryDirectory() as data, sync_playwright() as pw:
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        url = f"http://127.0.0.1:{port}"
        with (REPORT / "raw/e2e-server.log").open("w") as log:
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
                cwd=ROOT,
                env={**os.environ, "FORGE_DATA": data},
                stdout=log,
                stderr=log,
            )
            try:
                for _ in range(150):
                    try:
                        with urlopen(url, timeout=1):
                            break
                    except OSError:
                        time.sleep(0.1)
                browser = pw.chromium.launch(channel=os.getenv("FORGE_BROWSER"))
                page = browser.new_page(
                    viewport={"width": 1340, "height": 890}, accept_downloads=True
                )
                page.goto(url)
                page.get_by_label("Access token").fill(
                    (Path(data) / "access-token").read_text()
                )
                page.get_by_text("Unlock workbench").click()
                page.get_by_label("Project name").fill("Scheduler configuration")
                page.get_by_label("Master prompt").fill(
                    "Create a scheduler with a 30-second interval and verify the configuration."
                )
                b = io.BytesIO()
                with ZipFile(b, "w") as z:
                    z.writestr("original.md", "User input")
                page.get_by_label("Source ZIP").set_input_files(
                    {
                        "name": "seed.zip",
                        "mimeType": "application/zip",
                        "buffer": b.getvalue(),
                    }
                )
                page.get_by_label("Simulation scenario").select_option("repair")
                page.get_by_text("Start project →").click()
                expect(page.get_by_text("AWAITING APPROVAL", exact=True)).to_be_visible(
                    timeout=20000
                )
                page.get_by_role("button", name="Artifacts", exact=True).click()
                expect(
                    page.get_by_text("Awaiting approval", exact=True)
                ).to_be_visible()
                page.get_by_role("button", name="Project", exact=True).click()
                page.on("dialog", lambda d: d.accept())
                page.get_by_text("Approve delivery").click()
                expect(page.get_by_text("COMPLETED", exact=True)).to_be_visible()
                page.screenshot(path=REPORT / "dashboard.png", full_page=True)
                page.get_by_role("button", name="Artifacts", exact=True).click()
                with page.expect_download() as download:
                    page.get_by_text("Download ZIP").last.click()
                (REPORT / "sample").mkdir(exist_ok=True)
                path = REPORT / "sample/approved-simulation.zip"
                download.value.save_as(path)
                with ZipFile(path) as z:
                    assert (
                        z.testzip() is None and z.read("original.md") == b"User input"
                    )
                    assert json.loads(z.read("forge_evidence/TEST_RESULTS.json"))[
                        "passed"
                    ]
                projects = page.request.get(url + "/api/projects").json()
                detail = page.request.get(
                    url + "/api/projects/" + projects[0]["id"]
                ).json()
                (REPORT / "sample/project.json").write_text(
                    json.dumps(detail, indent=2)
                )
                for a in detail["artifacts"]:
                    r = page.request.get(
                        url + f"/api/projects/{detail['id']}/artifacts/{a['id']}"
                    )
                    assert r.ok
                    (
                        REPORT / "sample" / f"{a['id']:02d}-stage-{a['stage'] + 1}.zip"
                    ).write_bytes(r.body())
                print(
                    "PASS browser login, ZIP upload, repair, six-stage handoff, approval, final download and evidence"
                )
                browser.close()
            finally:
                server.terminate()
                server.wait(timeout=10)


if __name__ == "__main__":
    run()
