# AI OS Security Notes

AI OS is designed as a local, workspace-scoped orchestration runtime. It is not
yet a hardened multi-tenant cloud service.

## Current Controls

- Workspace path confinement for file reads and writes.
- Approval gates for external-action and irreversible-risk task nodes.
- Python execution runs in a task workspace with a timeout.
- Browser fetches are read-only HTTP GET requests with byte and timeout limits.
- Execution logs, task state, artifacts, and permission grants are persisted for
  auditability.
- Workspace schema version is checked at startup.

## Important Limits

- Python execution is subprocess-isolated but not container-sandboxed.
- Browser automation is fetch-only, not a full remote browser sandbox.
- JSON storage is appropriate for local MVP and single-user operation, not high
  concurrency.
- No authentication layer is provided by the CLI runtime.

## Production Hardening Still Recommended

- Run Python tools inside containers or OS sandboxes.
- Move state to PostgreSQL or another transactional database for concurrent use.
- Add signed audit logs if tamper evidence matters.
- Add authentication and authorization before exposing any network API.
- Run dependency and static analysis scans before packaging.

