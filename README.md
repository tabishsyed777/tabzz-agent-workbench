# Tabzz Agent Workbench

I built a local workbench for following a software project from its first brief through development, testing, repair and delivery. Five configurable Claude workers share the work. Each handoff produces a source snapshot that I can inspect, and delivery requires my approval. The dashboard runs on my Mac. I can exercise the entire workflow in Simulation before authorizing any paid model calls.

## What I built

I wanted to answer three questions after a worker finished a task. What did it receive? What did it change? What evidence supports the result? The workbench keeps the brief, stage prompts, source archives, file hashes, events and test reports together. The Projects view shows where a run stopped. Its artifacts and reports let me inspect the corresponding revision.

The first worker translates the brief into requirements and acceptance criteria. The next three workers develop and integrate the project. The testing worker hands its output to a host-controlled verifier. The original reviewer returns for the sixth stage, with access to the accumulated evidence. I can inspect that evidence before approving the final download.

## One run, from failure to delivery

The included scheduler example starts with a requirement for a **30-second interval**. In the repair scenario, the first implementation sets it to **10 seconds**. The verifier reads the produced JSON, records the expected and observed values, and reports the mismatch. The engine sends the failed snapshot and its evidence back to core development. The next pass corrects the interval, repeats integration and verification, and reaches final review.

That extra pass explains why the [sample run](reports/sample/project.json) contains ten archives for six stages. The earlier failing revision remains available alongside the corrected one. See the [verification report](reports/FINAL.md) for the archive checksums and measured results.

## What has been verified

The recorded release checks passed 36 backend tests and four React component tests. The HTTP workflow exercised the repair loop, event stream, source preservation, archive integrity and restart behavior. An interactive browser run reached final approval. The standalone Playwright run encountered a macOS Chromium launch restriction. Live model generation and the Docker test runner still need end-to-end verification. These figures describe the recorded release in [reports/FINAL.md](reports/FINAL.md).

## Repository map

| Location | What to read there |
|---|---|
| [frontend/src](frontend/src) | React workbench, worker settings, project controls and evidence views |
| [forge/web.py](forge/web.py) | Local HTTP service, dashboard access, worker configuration and event streaming |
| [forge/engine.py](forge/engine.py) | Stage execution, repair decisions and collection of verification evidence |
| [forge/providers.py](forge/providers.py) | Simulation fixtures and the Anthropic provider adapter |
| [forge/archive.py](forge/archive.py) | Source validation, snapshot creation and archive integrity |
| [migrations](migrations) | SQLite schema for persistent project state |
| [prompts](prompts) | Instructions for each of the six stages |
| [scripts](scripts) | Startup, HTTP verification and browser workflow checks |

## Run on your Mac

From the extracted ClaudeForge directory, run:

```sh
./scripts/start
```

Open **http://127.0.0.1:8765** to open the workbench directly. Keep that Terminal window running. Press Control-C to stop. Python 3.12 and uv are required. The release ZIP includes the compiled React dashboard. Rebuilding the frontend requires Node.js and npm. Initial dependency installation needs internet access. After setup, simulation runs locally without API credentials.

## Try a complete handoff

1. In **Workbench**, enter a project name and paste your instructions into **Master prompt**. Optionally attach a ZIP of UTF-8 source files.
2. Choose **Simulation** and the **Acceptance test fails once** scenario. Start the project. This fixture exercises a scheduler configuration regardless of the brief. Your brief is preserved in its requirements document.
3. Watch **Project** for worker status, **Execution logs** for persisted events and **Test reports** for recorded expected and actual values. The verifier checks the scheduler interval. In the repair scenario the first value is 10 seconds against an expected 30 seconds. The lead developer receives the failed snapshot and test evidence.
4. Inspect **Artifacts** to see each archive, checksum and file manifest. The final download becomes available after **Approve delivery**. The included example in `reports/sample/` contains the original input file, stage reports and independent test evidence.

| Stage | Worker | Responsibility |
|---|---|---|
| Review | Claude 1 | Requirements, measurable acceptance criteria, plan and task assignment |
| Core | Claude 2 | Foundational implementation |
| Features | Claude 3 | Complete features and address edge cases |
| Integration | Claude 4 | Integrate and document configuration, deployment and optimization |
| Verification | Claude 5 | Write tests and submit changes to host-controlled verification |
| Final review | Claude 1 | Review evidence and write a final report |

## Live connections

Open **Workers** and enter each worker's model ID and authorized Anthropic API key. Saving a key uses the operating system credential store. The model lookup button checks access to the saved model. You can alternatively set `FORGE_CLAUDE_1_KEY` through `FORGE_CLAUDE_5_KEY` in your own environment. Environment values take precedence over Keychain entries. Clear the variable to remove that override. Never put keys in briefs, uploads or templates.

The adapter calls the official Anthropic Messages API. Credentials from a consumer website session are unsupported. Live mode sends bounded excerpts of project files and the brief to the selected provider. Select Live and confirm the charge authorization in the creation form. The token limit applies to each completion. The platform currently has no dollar-denominated project spending cap. Malformed structured responses may trigger one further call on the same worker. A provider error blocks the run for manual review. No live calls were made in the included audit.

For live verification of a Python project, install a functioning local Docker-compatible runtime and prepare a trusted Linux image with a Python interpreter. Set `FORGE_TEST_IMAGE` to its immutable local image ID from `docker image inspect --format '{{.Id}}' IMAGE`. The runner uses a read-only mount, unprivileged user, no network and resource limits. It discovers standard-library unittest tests named test*.py and requires a nonempty passing suite with no skips. Node, pytest-only projects and arbitrary dependency installation inside the sandbox need additional runners. JSON acceptance criteria are independently checked on the host as inert data. Review the suitability of the criteria before delivery.

## Architecture, recovery and delivery

React and TypeScript are built by Vite. FastAPI serves the build and authenticated API from the same origin. One backend process owns a local advisory lock. SQLite WAL records projects, attempts, effective prompts, test reports, approvals and replayable events. A versioned SQL migration initializes the schema. The local single-process design uses sqlite3 transactions directly. Server-sent events deliver committed event changes to the browser.

Every attempt starts in a new directory. The host checks the previous ZIP checksum before extraction, validates worker outputs, writes an atomic versioned snapshot, then commits the stage and artifact reference together. A crash between filesystem and database commits may leave an unreferenced snapshot. Interrupted stages recover as paused. Resuming can repeat an uncommitted provider call, including its charge. Older published snapshots remain inspectable.

Pause and cancel requests take effect at the next stage boundary. On the final stage, completion enters approval unless cancelled. Retry re-runs an unsuccessful stage. A failed acceptance check routes the project to core development, followed by features, integration and verification, up to the selected repair limit. The current implementation uses one repair counter per project. User approval authorizes downloading the final ZIP. There is no automatic GitHub publishing operation.

## Development and evidence

```sh
uv sync --locked
(cd frontend && npm ci && npm run lint && npm run coverage && npm run build)
uv run pytest --cov=forge
uv run python scripts/verify_local.py
uv run playwright install chromium
uv run python scripts/e2e.py
```

Open `/docs` in the authenticated browser for the API. Set `FORGE_DATA` to change the default private data directory at `~/.claudeforge`. Use a separate data directory for each server. The HTTP verification script uses temporary databases and credentials.

See **reports/FINAL.md** for measured results and outstanding gates, **docs/TRACEABILITY.md** for implementation coverage, and **SECURITY.md** for the supported trust boundary.

## Project name and compatibility

Tabzz Agent Workbench was originally named ClaudeForge. The data directory, environment variables and Keychain service keep their original names so existing installations can find their projects and saved settings. Historical verification reports also use the original name.
