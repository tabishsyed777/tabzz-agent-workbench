"""Execute Python unittest inside an existing local image with no host credentials."""

import asyncio
import json
import os
import re
import shutil
from uuid import uuid4

RUNNER = """import json,sys,unittest
sys.path.insert(0,'/src')
suite=unittest.defaultTestLoader.discover('/src',pattern='test*.py')
result=unittest.TextTestRunner(stream=sys.stdout,verbosity=2).run(suite)
print(json.dumps({'executed':result.testsRun,'failed':len(result.failures),'errors':len(result.errors),'skipped':len(result.skipped)}))
sys.exit(0 if result.testsRun>0 and result.wasSuccessful() and not result.skipped else 1)
"""


async def execute(root):
    docker = shutil.which("docker")
    image = os.getenv("FORGE_TEST_IMAGE", "")
    if not docker or not re.fullmatch(r"sha256:[a-f0-9]{64}", image):
        return {
            "status": "NOT RUN",
            "reason": "Local Docker CLI and pinned FORGE_TEST_IMAGE required",
        }
    name = "forge-" + uuid4().hex
    args = [
        docker,
        "run",
        "--rm",
        "--name",
        name,
        "--pull=never",
        "--network=none",
        "--read-only",
        "--user=65534:65534",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
        "--pids-limit=48",
        "--cpus=1",
        "--memory=256m",
        "--log-driver=none",
        "--tmpfs",
        "/tmp:rw,noexec,nosuid,size=16m",
        "--mount",
        f"type=bind,src={root},dst=/src,readonly",
        "--workdir=/src",
        "--entrypoint=python",
        image,
        "-IBS",
        "-c",
        RUNNER,
    ]
    proc = await asyncio.create_subprocess_exec(
        *args, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT
    )
    output = bytearray()
    try:
        async with asyncio.timeout(60):
            while chunk := await proc.stdout.read(8192):
                output.extend(chunk)
                if len(output) > 131072:
                    raise ValueError("Sandbox log limit exceeded")
            code = await proc.wait()
    except BaseException:
        if proc.returncode is None:
            proc.kill()
        await proc.wait()
        cleanup = await asyncio.create_subprocess_exec(
            docker,
            "rm",
            "-f",
            name,
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL,
        )
        await asyncio.wait_for(cleanup.wait(), 10)
        raise
    log = output.decode(errors="replace")
    if code in (125, 126, 127):
        return {"status": "NOT RUN", "reason": "Container startup failed", "log": log}
    try:
        counts = json.loads(log.splitlines()[-1])
    except (ValueError, IndexError):
        counts = {}
    return {
        "status": "PASSED" if code == 0 and counts.get("executed", 0) > 0 else "FAILED",
        "exit_code": code,
        "log": log,
        "counts": counts,
    }
