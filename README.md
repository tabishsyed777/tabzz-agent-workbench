# Tabzz Agent Workbench

**A local multi-agent software engineering workbench, originally called ClaudeForge.** Submit a project brief, optionally attach source code, and follow five specialized workers through six stages. Each handoff leaves a ZIP you can inspect. The final download opens after you review the evidence and approve delivery.

**Project status — early development, partially verified.** The local Simulation workflow has exercised a failing acceptance check, a successful repair, artifact integrity, restart recovery and owner approval. Live Claude generation and Docker execution still need end-to-end verification. [Release verification report](reports/FINAL.md)

## Contents

| The workflow | Running it | Development and evidence |
|---|---|---|
| [What I built](#what-i-built) | [Simulation and Live modes](#simulation-and-live-modes) | [Testing strategy](#testing-strategy) |
| [Project status](#project-status) | [Authentication and accounts](#authentication-and-accounts) | [Security model](#security-model) |
| [How it works](#how-it-works) | [Tech stack](#tech-stack) | [Repository layout](#repository-layout) |
| [The five workers](#the-five-workers) | [Getting started on macOS](#getting-started-on-macos) | [Roadmap](#roadmap) |
| [Artifact handoff](#artifact-handoff) | [Dashboard](#dashboard) | [Honesty principles](#honesty-principles) |
| [Workflow states and the repair loop](#workflow-states-and-the-repair-loop) | [Troubleshooting](#troubleshooting) | [Known limitations](#known-limitations) · [Contributing](#contributing) · [License](#license) |

## What I built

I wanted to answer three questions about a piece of AI-generated software. What did each worker receive? What did it change? Which check supports its claim that the work is ready? I built a local dashboard and a Python orchestrator that keep the brief, effective prompts, source snapshots, events and test results together.

The scheduler example shows why I keep the intermediate work. The brief calls for a 30-second interval. The first implementation sets it to 10. You can inspect the failed revision, see the two values in the test report, and compare it with the revision that passed. Both are preserved in the [sample run](reports/sample/project.json).

## Project status

| Area | Evidence in this repository |
|---|---|
| Backend, persistence and frontend | The recorded release passed 36 backend tests and four React component tests. The production frontend build passed. |
| Simulation, repair and approval | The HTTP workflow carried uploaded source through all six stages, exercised a failed check and repair, and verified the final download gate. |
| Artifact integrity and recovery | The HTTP verifier checked ZIP integrity, manifest hashes, final artifact persistence after restart and event replay. |
| Browser | An interactive run reached final approval. The recorded standalone Playwright run was blocked at Chromium launch by macOS process permissions. |
| Live provider | The adapter exists and its transport was tested with a local fixture. End-to-end model generation with a billable account was not run in the release audit. |
| Generated-code sandbox | A Docker runner is implemented. The audited machine lacked the Docker CLI, so container execution remains unverified. |

For individual checks, raw output, coverage and outstanding findings, see the [verification report](reports/FINAL.md) and [implementation traceability](docs/TRACEABILITY.md).

## How it works

```mermaid
flowchart TD
    A[Dashboard: brief and optional source ZIP] --> B[FastAPI and workflow engine]
    B --> C[1. Review and acceptance criteria]
    C --> D[2. Core development]
    D --> E[3. Feature development]
    E --> F[4. Integration]
    F --> G[5. Testing and host verification]
    G -->|Failed acceptance check, repairs available| D
    G -->|Passed| H[6. Final review by worker 1]
    H --> I[Owner approval]
    I --> J[Final ZIP download]
    B --> K[(SQLite events and project state)]
    K -->|Server-sent events| L[Dashboard execution log]
```

The engine selects the next stage, prepares a fresh attempt directory, checks the previous snapshot and records the result. Workers supply structured file changes. The host decides whether required outputs are present and the run can advance. [Workflow engine](forge/engine.py)

## The five workers

| Worker | Responsibility | Required stage documents |
|---|---|---|
| 1 · Independent reviewer | Read the brief, define measurable acceptance criteria and assign work. Return for final review at stage six. | `REQUIREMENTS.md`, `REVIEW.md`, `IMPLEMENTATION_PLAN.md`, `ACCEPTANCE_CRITERIA.json`, `TASK_ASSIGNMENTS.json`; later, `FINAL_REVIEW.md` |
| 2 · Lead developer | Establish the core implementation and record its status. Receive the failed snapshot when a repair is needed. | `DEVELOPMENT_REPORT.md`, `IMPLEMENTATION_STATUS.json` |
| 3 · Feature developer | Complete features and record what works in the current revision. | `FEATURES_REPORT.md`, `FEATURE_STATUS.json` |
| 4 · Integration developer | Integrate components and explain configuration, deployment and optimization decisions. | `INTEGRATION_REPORT.md`, `CONFIGURATION_GUIDE.md`, `DEPLOYMENT_GUIDE.md`, `OPTIMIZATION_REPORT.md` |
| 5 · Testing engineer | Produce the test plan and submit the revision for host-controlled checks. | `TEST_PLAN.md`; the host writes verification evidence separately |

Each worker has its own model, token limit, timeout and enabled setting. Pydantic validates the returned summary, decision and file map. The host restricts the reviewer to review documents and protects prior reports, existing test files and its evidence directory from worker edits. [Provider and output validation](forge/providers.py)

## Artifact handoff

1. The engine verifies the preceding archive checksum and extracts the source into a new attempt directory.
2. It applies validated changes, checks stage outputs and creates a versioned ZIP with a SHA-256 checksum and per-file manifest.
3. It writes the snapshot atomically and commits the stage result and artifact reference to SQLite.
4. The next stage takes that revision as input. Earlier snapshots remain available for inspection.

In the sample, `05-stage-5.zip` captures the first verification pass. The repair starts at stage two, so `06-stage-2.zip` follows it. The tenth archive contains stage six. The sequence number identifies the revision even when the stage repeats. [Sample archives](reports/sample)

## Workflow states and the repair loop

A project moves from `CREATED` through `QUEUED` and `RUNNING`. Its current stage identifies what the worker is doing. Successful final review leads to `AWAITING_APPROVAL`. Owner approval moves the project to `COMPLETED` and releases the final download.

Pause and cancel take effect at a stage boundary. An interrupted run recovers as paused. Resuming retries the uncommitted stage and can repeat a billable provider call. A blocked or failed run retains its history for inspection.

A failed acceptance check sends the failed snapshot and evidence to core development, followed by features, integration and testing again. The dashboard defaults to three repairs and accepts zero through five **per project**. The scheduler example needs one. When a check still fails after the limit, inspect the recorded failure before retrying.

## Simulation and Live modes

| | Simulation | Live |
|---|---|---|
| Input and output | Preserves your brief and runs a deterministic scheduler fixture | Sends the brief and bounded excerpts of project files to the configured Claude model |
| Credentials and cost | Runs locally without provider keys or model charges | Requires authorized Anthropic credentials and incurs API charges |
| What it exercises | Handoffs, deliberate failures, repair, approval and recovery | Model-generated work for your brief, subject to verification |
| Failure behavior | Select a successful handoff, an acceptance failure or a developer failure | Provider errors block the run for inspection |

Use Simulation to learn the workbench. Choose Live when you want the workers to implement your own brief and you authorize the cost.

## Authentication and accounts

The Mac launcher binds to loopback and gives local dashboard visitors an HTTP-only session cookie. Anyone who can connect locally can open the workbench. API requests require a session or the local bearer token. The dashboard credential and the provider key serve different purposes.

For Live, open **Workers** and save a model ID and an authorized Anthropic API key for each enabled worker. Saved keys use the OS credential store. Alternatively, supply `FORGE_CLAUDE_1_KEY` through `FORGE_CLAUDE_5_KEY` in the server environment. These take precedence over saved keys. **Test saved connection** makes a real model lookup. Keep keys out of briefs, uploads and prompt templates.

## Tech stack

| Layer | Implementation |
|---|---|
| Dashboard | React, TypeScript, CSS and Vite |
| Local service | Python 3.12, FastAPI, Pydantic and asyncio |
| Persistence and events | SQLite in WAL mode, versioned SQL migrations and Server-Sent Events |
| Workers and artifacts | Anthropic SDK, deterministic Python fixtures, ZIP archives and SHA-256 manifests |
| Verification | pytest, Hypothesis, HTTPX, Vitest, React Testing Library and Playwright; a separate Docker-compatible runner for generated Python tests |

## Getting started on macOS

Install Git, Python 3.12 and uv. The compiled dashboard is included. Node.js and npm are needed when rebuilding it. The first dependency sync needs internet access.

```sh
git clone https://github.com/tabishsyed777/tabzz-agent-workbench.git
cd tabzz-agent-workbench
./scripts/start
```

Open [the local dashboard](http://127.0.0.1:8765/) and keep the terminal running. Press Control-C there to stop the server. Private project data defaults to `~/.claudeforge`. Set `FORGE_DATA` to use a different directory. Existing data, environment and Keychain names retain the original ClaudeForge spelling.

**Try the repair example**

1. In **Workbench**, name the project `Scheduler demo`. Enter “Configure the scheduler to run every 30 seconds and verify the interval.” Leave **Source ZIP** empty.
2. Choose **Simulation**, **Acceptance test fails once** and a repair limit of **1**. Click **Start project**.
3. Open **Test reports** to compare the expected interval of 30 with the first observed value of 10. Follow the next attempt in **Execution logs**.
4. Inspect the corrected archive in **Artifacts**. After final review, choose **Approve delivery** to enable the final ZIP download.

## Dashboard

| View | What you can do |
|---|---|
| Workbench / Projects | Submit a brief and optional UTF-8 source ZIP, select the mode and reopen earlier projects. |
| Project | Inspect state and stage. Pause, resume, cancel, retry or approve when the corresponding action is available. |
| Workers / Prompt templates | Configure worker connections and edit the instructions for each stage. |
| Artifacts | Inspect version history, checksums, file manifests and downloadable revisions. |
| Test reports / Execution logs | Compare expected and observed results and trace the events around a handoff or failure. |

## Testing strategy

Run these commands from the repository root. The frontend checks and browser scenario require their respective dependencies. The HTTP verifier uses temporary project data and writes verification output under `reports/`.

```sh
uv sync --locked
uv run ruff check forge tests scripts
uv run mypy forge
uv run pytest --cov=forge
(cd frontend && npm ci && npm run lint && npm run coverage && npm run build)
uv run python scripts/verify_local.py
uv run playwright install chromium
uv run python scripts/e2e.py
```

The release recorded 87.09% backend line coverage, 96.32% orchestration coverage, 97.50% archive-validation coverage and 85.21% frontend line coverage. These measurements describe the recorded test run. The [HTTP verifier](scripts/verify_local.py) separately checks behavior through the running service, including the approval barrier, original source, manifest hashes and event replay. [Recorded results](reports/FINAL.md)

## Security model

The service assumes a trusted, single-owner machine. ZIP validation checks paths, entry types, duplicate names, file count and decompressed size. Secret scanning is heuristic. Review both the uploaded source and the material you allow Live mode to send to a provider. [Security model](SECURITY.md)

The host can compare JSON acceptance values as inert data. Executing generated Python tests requires a local Docker-compatible runtime and a trusted image containing Python. Set `FORGE_TEST_IMAGE` to the immutable local image ID. The runner requests an unprivileged user, a read-only source mount, disabled networking and resource limits. Inspect its design and the release audit before relying on it for untrusted code. [Sandbox runner](forge/sandbox.py)

## Repository layout

| Path | Contents |
|---|---|
| [forge/](forge/) | API, persistence, stage engine, providers, archive validation and verification |
| [frontend/](frontend/) | React source, component tests and compiled dashboard |
| [prompts/](prompts/) · [migrations/](migrations/) | Six stage templates and versioned SQLite schema |
| [tests/](tests/) · [scripts/](scripts/) | Backend tests, Mac launcher, HTTP verifier and browser scenario |
| [reports/](reports/) · [docs/](docs/) | Recorded results, sample artifacts, traceability and third-party notices |
| [.github/workflows/](.github/workflows/) | CI checks and verification artifact upload |

## Roadmap

| Open work | What would establish completion |
|---|---|
| Live provider and sandbox verification | An owner-authorized run with recorded model output, container test results and approval evidence |
| Browser coverage | Reproducible browser runs through success, failure, repair and recovery |
| Richer verification and repair | Project-specific checks and defect-specific routing with preserved failing and passing examples |
| Cost controls and scale | Enforced monetary limits and measurements on larger projects and longer runs |

## Honesty principles

A worker’s summary explains what it attempted. A test result identifies what actually ran. Keep both with the revision they describe. Preserve failed attempts when a later repair passes, label fixtures as Simulation, and report blocked or unexecuted checks with the reason. A passing JSON check establishes the observed value of that document; broader behavior needs its own tests.

## Known limitations

- Simulation always exercises the scheduler fixture. Arbitrary project generation requires Live mode.
- The generated-code runner supports Python standard-library unittest discovery. Node projects, pytest-only suites and dependency installation require additional runner support.
- The token budget applies to each completion. There is no project-wide dollar cap. Resumed attempts and bounded retries can add charges.
- Local performance measurements use small sequential fixtures. They do not establish throughput for large projects or concurrent teams.
- Snapshot creation and database commit are separate operations. A crash between them can leave an unreferenced archive.

## Troubleshooting

| Symptom | What to check |
|---|---|
| Dashboard will not open | Read the startup output, check Python 3.12 and uv, and confirm port 8765 is available. Use the loopback URL printed by the launcher. |
| Simulation builds the scheduler for a different brief | This is the fixture. Open the review archive to see your submitted brief. |
| Live connection fails | In **Workers**, check the model ID, enabled setting, authorized key and any environment override. Confirm the account has model access and available quota. |
| Generated-code tests did not run | Check the execution mode, Docker runtime, immutable image ID and presence of discoverable unittest tests. Read the report for the recorded reason. |
| A handoff fails or a project resumes as paused | Inspect the last committed archive and execution events before retrying. Resuming can repeat work from the interrupted stage. |
| Final ZIP is unavailable | Check that the project reached final review, inspect its evidence, then approve delivery. |

## Contributing

Work against an isolated data directory, keep changes focused and include reproducible evidence for workflow changes. For changes to the engine, exercise success, failure, restart and approval. Update the status table when recorded evidence changes. [Contributing guide](CONTRIBUTING.md)

## License

The GitHub repository contains an [MIT license](LICENSE). The imported ClaudeForge source also carries a separate [original rights notice](SOURCE-NOTICE). Their terms differ; the applicable licensing for the imported source remains unresolved. Third-party notices are in [docs/licenses](docs/licenses/).
