"""Assemble the release audit from measured evidence."""

import json
from pathlib import Path
from xml.etree import ElementTree as ET

root = Path(__file__).resolve().parents[1] / "reports"


def read(name):
    return json.loads((root / name).read_text())


def tests(name):
    cases = ET.parse(root / name).findall(".//testcase")
    counts = [
        sum(case.find(k) is not None for case in cases)
        for k in ["failure", "error", "skipped"]
    ]
    return len(cases), len(cases) - sum(counts), *counts


coverage = read("coverage.json")
front = read("frontend-coverage.json")["total"]
p = read("sample/project.json")
bench = read("benchmarks.json")
security = read("security.json")
npm = read("npm-audit.json")["metadata"]["vulnerabilities"]
python = sum(len(d.get("vulns", [])) for d in read("python-audit.json")["dependencies"])
lines = [
    "# ClaudeForge verification report",
    "",
    "**PARTIALLY VERIFIED**. The simulated workflow preserved the seed file, routed a genuine acceptance failure through repair and delivered the final ZIP after owner approval. The live provider and Docker execution paths require separate verification.",
    "",
    "## Executed checks",
    "",
    "| Suite | Collected | Passed | Failed | Errors | Skipped | Evidence |",
    "|---|---:|---:|---:|---:|---:|---|",
]
for name, label in [
    ("unit.xml", "Backend unit, integration, defensive and property"),
    ("frontend.xml", "React component"),
]:
    lines.append("| " + " | ".join(map(str, [label, *tests(name), name])) + " |")
lines += [
    "",
    "The provider transport unit test uses a local HTTP fixture. Its initial test client used the previous HTTP library type and failed before issuing a request. The corrected fixture uses the SDK’s required httpx2 transport and the same response assertions. Historical output is in raw/backend-release.log.",
    "",
    "| Additional gate | Result | Evidence |",
    "|---|---|---|",
    "| React production build and TypeScript | Passed | raw/build.log |",
    "| Ruff lint and format, mypy, ESLint | Passed | raw/lint.log, raw/format-check.log, raw/mypy.log, raw/frontend-lint.log |",
    "| HTTP pipeline, event stream, artifact integrity, restart | Passed | raw/http-workflow.log, raw/http-server.log, sample/project.json |",
    "| Interactive browser repair | Reached final approval | raw/browser-observation.txt |",
    "| Standalone Playwright | Blocked at Chromium launch by macOS process permissions | raw/e2e-1.log, raw/e2e-2.log |",
    "| Live model generation and Docker sandbox | NOT RUN | No authorized billable run or local Docker CLI |",
    "",
    "## Coverage",
    "",
    "| Scope | Measured line coverage |",
    "|---|---:|",
    f"| Backend overall | {coverage['totals']['percent_covered']:.2f}% |",
    f"| Orchestration | {coverage['files']['forge/engine.py']['summary']['percent_covered']:.2f}% |",
    f"| Archive validation | {coverage['files']['forge/archive.py']['summary']['percent_covered']:.2f}% |",
    f"| Frontend | {front['lines']['pct']}% |",
    "",
    "Frontend statement and branch measurements are available separately in frontend-coverage.json. The isolated trusted verifier is also exercised in its own process. Container execution paths have limited automated coverage.",
    "",
    "## Worker verification",
    "",
    "| Worker | Role | Verified locally | Live connection |",
    "|---|---|---|---|",
]
for i, role in enumerate(
    [
        "Initial and final review",
        "Core development",
        "Features",
        "Integration",
        "Testing and verification",
    ],
    1,
):
    lines.append(
        f"| Claude {i} | {role} | Deterministic role fixture and artifact handoff | Unverified |"
    )
lines += [
    "",
    "## Artifact checks",
    "",
    "All ZIPs below were downloaded from the authenticated local API. The HTTP verifier checked CRCs, full-archive SHA-256, the hash of every manifest entry and preservation of the uploaded source. Manifests are in sample/project.json.",
    "",
    "| Sample ZIP | SHA-256 |",
    "|---|---|",
]
for a in p["artifacts"]:
    lines.append(f"| sample/{a['id']:02d}-stage-{a['stage'] + 1}.zip | `{a['sha']}` |")
lines += [
    "",
    "## Security findings",
    "",
    f"Final dependency audits reported {python} Python advisories and {npm['total']} npm advisories. The original frontend audit is preserved in raw/npm-audit-initial.json. Upgrading the test toolchain resolved its findings.",
    f"Bandit reported {len(security['results'])} findings. Full scanner details are in security.json.",
]
for issue in security["results"]:
    lines.append(
        f"- {issue['test_id']} in {issue['filename']} at line {issue['line_number']}. {issue['issue_text']}"
    )
lines += [
    "",
    "The XML API constructs JUnit output from measured test data. The sandbox tmpfs argument names a path inside the container. Static findings remain in the scanner output. Security acceptance for adversarial generated code requires a separate sandbox validation run.",
    "",
    "## Performance",
    "",
    f"Measured on {bench['platform']} with Python {bench['python']}. The {bench['seed_bytes']}-byte seed upload was exercised in {len(bench['runs'])} local runs. Standard runs reached the final review event in a median {bench['standard_median_ms']:.1f} ms and an inclusive sample p95 of {bench['standard_p95_inclusive_ms']:.1f} ms. This includes stream polling latency. Raw times and child-process peak RSS are in benchmarks.json. Small fixtures and sequential samples limit generalization.",
    "",
    "## Outstanding work",
    "",
    "The acceptance verifier supports expected JSON values and an optional Python unittest container. Rich project-specific verifiers, per-defect routing, a monetary budget, Git delta storage, full connection and cost telemetry, a complete browser scenario matrix, exported screenshots and long-running or large-project benchmarks remain outstanding. Every live worker is unverified. Read docs/TRACEABILITY.md for the mapping from specification sections to implemented features.",
]
(root / "FINAL.md").write_text("\n".join(lines) + "\n")
