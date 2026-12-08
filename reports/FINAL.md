# ClaudeForge verification report

**PARTIALLY VERIFIED**. The simulated workflow preserved the seed file, routed a genuine acceptance failure through repair and delivered the final ZIP after owner approval. The live provider and Docker execution paths require separate verification.

## Executed checks

| Suite | Collected | Passed | Failed | Errors | Skipped | Evidence |
|---|---:|---:|---:|---:|---:|---|
| Backend unit, integration, defensive and property | 36 | 36 | 0 | 0 | 0 | unit.xml |
| React component | 4 | 4 | 0 | 0 | 0 | frontend.xml |

The provider transport unit test uses a local HTTP fixture. Its initial test client used the previous HTTP library type and failed before issuing a request. The corrected fixture uses the SDK’s required httpx2 transport and the same response assertions. Historical output is in raw/backend-release.log.

| Additional gate | Result | Evidence |
|---|---|---|
| React production build and TypeScript | Passed | raw/build.log |
| Ruff lint and format, mypy, ESLint | Passed | raw/lint.log, raw/format-check.log, raw/mypy.log, raw/frontend-lint.log |
| HTTP pipeline, event stream, artifact integrity, restart | Passed | raw/http-workflow.log, raw/http-server.log, sample/project.json |
| Interactive browser repair | Reached final approval | raw/browser-observation.txt |
| Standalone Playwright | Blocked at Chromium launch by macOS process permissions | raw/e2e-1.log, raw/e2e-2.log |
| Live model generation and Docker sandbox | NOT RUN | No authorized billable run or local Docker CLI |

## Coverage

| Scope | Measured line coverage |
|---|---:|
| Backend overall | 87.09% |
| Orchestration | 96.32% |
| Archive validation | 97.50% |
| Frontend | 85.21% |

Frontend statement and branch measurements are available separately in frontend-coverage.json. The isolated trusted verifier is also exercised in its own process. Container execution paths have limited automated coverage.

## Worker verification

| Worker | Role | Verified locally | Live connection |
|---|---|---|---|
| Claude 1 | Initial and final review | Deterministic role fixture and artifact handoff | Unverified |
| Claude 2 | Core development | Deterministic role fixture and artifact handoff | Unverified |
| Claude 3 | Features | Deterministic role fixture and artifact handoff | Unverified |
| Claude 4 | Integration | Deterministic role fixture and artifact handoff | Unverified |
| Claude 5 | Testing and verification | Deterministic role fixture and artifact handoff | Unverified |

## Artifact checks

All ZIPs below were downloaded from the authenticated local API. The HTTP verifier checked CRCs, full-archive SHA-256, the hash of every manifest entry and preservation of the uploaded source. Manifests are in sample/project.json.

| Sample ZIP | SHA-256 |
|---|---|
| sample/01-stage-1.zip | `552503afb5c02d75a925f4b0901e572bea862a131c51d4cf3792554228553324` |
| sample/02-stage-2.zip | `40083cd3e4d49ea453abf311f013c5b1b670676a297f1237253cea5893ad6206` |
| sample/03-stage-3.zip | `474c97e0862b2f12b46d73dd482083d85361f1912263371314d7b0b30269245d` |
| sample/04-stage-4.zip | `c9d281e7f86bc9ff1e33f96ce94a104852b541a1dbaa9c11763bc1975bbb3e86` |
| sample/05-stage-5.zip | `8b7ac66cd5296e79b804c8bbade6be266e25c4f7c95dddcf4737f41489cb5d45` |
| sample/06-stage-2.zip | `80b33442f66249583c4fcaf77228059cb02e1888e0770c4fc2897cc475b40fe8` |
| sample/07-stage-3.zip | `4a1a66bc6314470dc928042b7ca8a7725f825004782c5568830763ae1a88131e` |
| sample/08-stage-4.zip | `4a1a66bc6314470dc928042b7ca8a7725f825004782c5568830763ae1a88131e` |
| sample/09-stage-5.zip | `d0367fefab2a34da689fb026c60855e6d4a46b1da14a3d081909133edd8adb0f` |
| sample/10-stage-6.zip | `8ff146cee838c089c88f53a5ef0c9a2931292e30ce46f531b18d9bc05cc06bbd` |

## Security findings

Final dependency audits reported 0 Python advisories and 0 npm advisories. The original frontend audit is preserved in raw/npm-audit-initial.json. Upgrading the test toolchain resolved its findings.
Bandit reported 2 findings. Full scanner details are in security.json.
- B405 in forge/engine.py at line 7. Using ElementTree to parse untrusted XML data is known to be vulnerable to XML attacks. Replace ElementTree with the equivalent defusedxml package, or make sure defusedxml.defuse_stdlib() is called.
- B108 in forge/sandbox.py at line 45. Probable insecure usage of temp file/directory.

The XML API constructs JUnit output from measured test data. The sandbox tmpfs argument names a path inside the container. Static findings remain in the scanner output. Security acceptance for adversarial generated code requires a separate sandbox validation run.

## Performance

Measured on macOS-27.3-arm64-arm-64bit with Python 3.12.16. The 143-byte seed upload was exercised in 5 local runs. Standard runs reached the final review event in a median 310.4 ms and an inclusive sample p95 of 322.6 ms. This includes stream polling latency. Raw times and child-process peak RSS are in benchmarks.json. Small fixtures and sequential samples limit generalization.

## Outstanding work

The acceptance verifier supports expected JSON values and an optional Python unittest container. Rich project-specific verifiers, per-defect routing, a monetary budget, Git delta storage, full connection and cost telemetry, a complete browser scenario matrix, exported screenshots and long-running or large-project benchmarks remain outstanding. Every live worker is unverified. Read docs/TRACEABILITY.md for the mapping from specification sections to implemented features.
