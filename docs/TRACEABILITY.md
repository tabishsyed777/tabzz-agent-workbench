# Specification traceability

| Specification sections | Implementation and evidence | Status or limitation |
|---|---|---|
| 1–6 · platform, hardware, architecture and workers | forge/store.py, forge/engine.py, prompts/, scripts/verify_local.py | Five workers, six stages. Simulation executes locally. SQLite SQL migrations, plain CSS, SSE and explicit transitions used. |
| 7 · authentication and connections | forge/providers.py, forge/web.py, Workers screen | Independent model/key configuration. Live model lookup and Messages calls unverified. |
| 8–9 · prompts and communication | forge/providers.py, forge/engine.py, attempts table | Stored effective prompts, bounded excerpts, validated model result and host-created execution record. Structured task tracking is partial. |
| 10–11 · snapshots and workspaces | forge/archive.py, forge/sandbox.py, tests/test_platform.py, reports/sample | Full snapshots with SHA-256. Git deltas, arbitrary binary uploads and sandbox runtime verification outstanding. |
| 12–13 · state and repair | forge/engine.py, forge/web.py, reports/sample/project.json | Bounded project-level loop targets lead developer. Per-defect routing and targeted-only reruns outstanding. |
| 14–17 · dashboard, events, storage and API | frontend/src/, forge/web.py, migrations/, reports/raw/http-workflow.log | Core screens, replay, logs, manifests and approval. No monetary budget, chart dashboard or normalized table for every requested entity. |
| 18, 23 · security | SECURITY.md, tests/test_platform.py, reports/security.json | Static and behavioral checks executed. Container isolation and exhaustive security cases outstanding. |
| 19–22, 24 · test suites | tests/, frontend/src/main.test.tsx, scripts/e2e.py, scripts/verify_local.py | Backend, frontend, property, HTTP and restart evidence. Direct Playwright runner blocked by local browser process permissions. Some browser cases outstanding. |
| 25–28 · benchmarks, quality, evidence and recovery | reports/benchmarks.json, reports/FINAL.md, store.init | Small local workload only. Exhaustive long-running/load and mid-call crash scenarios outstanding. |
| 29–32 · structure, docs, CI and phases | README.md, SECURITY.md, scripts/, .github/workflows/verify.yml | Local package and CI definition. Hosted CI has not run. |
| 33–35 · acceptance and delivery | reports/FINAL.md, reports/sample/ | Partial verification. Live sign-off requires authorized credentials, a working sandbox and real execution evidence. |
