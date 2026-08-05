# AI OS Operations

## Runtime Model

AI OS is a local orchestration runtime. It stores all durable state under one
workspace directory and exposes both a CLI and a Python service API.

Default workspace:

```bash
.aios_workspace/
```

Override it with:

```bash
AI_OS_WORKSPACE=/srv/ai-os/workspace ai-os health
ai-os --workspace /srv/ai-os/workspace health
```

## Health Checks

```bash
ai-os health
ai-os --json health
```

The health report verifies:

- workspace directories
- JSON state files
- permission store
- Python interpreter availability

## Backups

Back up the entire workspace directory. The most important files are:

- `manifest.json`
- `tasks/*.json`
- `memory.json`
- `schedules.json`
- `permissions.json`
- `logs/*.jsonl`
- `artifacts/**`

## Recovery

To recover a task:

```bash
ai-os inspect TASK_ID
ai-os resume TASK_ID
ai-os export TASK_ID
```

If a task is blocked on approval:

```bash
ai-os approve TASK_ID NODE_ID "reason for approval"
ai-os resume TASK_ID
```

## Configuration

Environment variables:

- `AI_OS_WORKSPACE`
- `AI_OS_PYTHON_TIMEOUT_SECONDS`
- `AI_OS_BROWSER_TIMEOUT_SECONDS`
- `AI_OS_MAX_READ_BYTES`
- `AI_OS_MAX_WEB_BYTES`

## Release Checklist

```bash
python -m unittest discover -v
python -m compileall ai_os tests
python -m ai_os --json health
```

