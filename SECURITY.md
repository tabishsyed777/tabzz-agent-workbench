# Local security model

ClaudeForge is a single-owner loopback application. Anyone with the local token can access all projects, change worker settings and request billable runs. Protect the data directory, the operating-system account and local backups. Share only reviewed artifacts. The service has no internet deployment or multi-user authorization model.

## Files and execution

The archive reader accepts a limited set of UTF-8 source types, validates path components and checks entry type, collisions, decompressed size and count. Limits are 12 MiB total, 512 KiB per file and 600 entries. Common secret-bearing paths and recognizable credentials cause rejection. Detection is heuristic. Proprietary or sensitive source needs owner review before live use. Uploaded code is never imported by the host verifier. Isolated attempt directories prevent accidental modification of earlier versions. They are not OS-level isolation of arbitrary host processes.

The Docker adapter runs project unittest discovery inside a trusted preinstalled image, with networking disabled and no credential environment or Docker socket in the container. A malicious test can misreport its own result. The independent JSON comparison and human review provide separate evidence. Container runtime behavior and its resource limits were not verified on this machine.

## Provider and UI boundaries

Workers return structured text and file changes. The backend validates paths, stage output requirements and declared roles. Models cannot directly approve a project, execute host shell commands or publish to a repository. File content and prior reports arrive as untrusted project data. Prompt injection remains possible. Credentials are supplied only to the relevant provider client. Model output and test logs can contain arbitrary data. The browser renders those as text.

The Mac startup script enables automatic dashboard sessions for loopback clients. Anyone able to connect locally can open the dashboard and control the workspace. A local bearer token or HTTP-only SameSite cookie authenticates API, stream and artifact access. Host checks and same-origin checks constrain browser requests. Loopback HTTP requires a trusted local environment. Secret detectors cannot identify every credential embedded in ordinary text. Sandbox reports and user-supplied prompts may contain sensitive application data.

## Audit records

See reports/security.json, reports/python-audit.json, reports/npm-audit.json and the security section of reports/FINAL.md. Dependency audits describe the available advisory databases at execution time. Retain raw failure and scanner evidence when making fixes.
