# AI OS

A small, cross-platform AI operating-system runtime that runs under existing
operating systems such as Linux, macOS, and Windows.

## What It Does

- Turns plain-English requests into a visible structured plan.
- Executes a directed task graph with deterministic status transitions.
- Provides bounded agents for files, Python execution, web fetches, memory, and
  scheduling.
- Stores durable task state, artifacts, memory, and logs in a local workspace.
- Blocks risky nodes until explicit approval is granted.
- Exports task bundles for debugging, replay, and audit.
- Indexes and reads workspace files without escaping the workspace root.
- Uses only the Python standard library for the core runtime.
- Provides a stable Python service API for embedding.
- Includes workspace health checks and release-oriented test commands.

## Quick Start

```bash
python -m ai_os "summarize these files and save the results"
python -m ai_os "remember project name is Atlas"
python -m ai_os "run python print(2 + 2)"
python -m ai_os "schedule weekly status update"
python -m ai_os "list files in workspace"
```

By default, AI OS stores data in `.aios_workspace/`. Override that with:

```bash
AI_OS_WORKSPACE=/path/to/workspace python -m ai_os "research https://example.com"
```

## CLI Commands

```bash
python -m ai_os "your request"
python -m ai_os plan "your request"
python -m ai_os tasks
python -m ai_os inspect TASK_ID
python -m ai_os resume TASK_ID
python -m ai_os approve TASK_ID NODE_ID
python -m ai_os export TASK_ID
python -m ai_os artifacts
python -m ai_os memory
python -m ai_os schedules
python -m ai_os logs
python -m ai_os health
python -m ai_os --json health
```

## Project Layout

- `ai_os/models.py` - core data model: tasks, nodes, artifacts, logs, memory.
- `ai_os/planner.py` - plain-English to task graph planning.
- `ai_os/engine.py` - task graph execution kernel.
- `ai_os/agents.py` - bounded workers that execute nodes through tools.
- `ai_os/tools.py` - file, browser, Python, memory, and scheduler tools.
- `ai_os/store.py` - JSON-backed durable workspace storage.
- `ai_os/cli.py` - local command-line interface.
- `tests/` - MVP coverage for planner, execution, memory, and scheduling.

## Safety Model

The MVP is intentionally conservative:

- Python code runs in a subprocess with timeout and a task-scoped working
  directory.
- File writes are constrained to the AI OS workspace.
- Web access uses read-only HTTP GET requests.
- Risky operations are represented as plan nodes that can be blocked for later
  approval instead of silently acting.
- Task graph validation rejects missing dependencies and dependency cycles.

## Stronger MVP Features

- `plan` prints the structured task graph without executing it.
- `approve` grants a blocked node permission to continue.
- `resume` restarts a task from durable state.
- `export` writes `task-bundle.json` with task state, artifacts, logs, and
  permission grants.
- Memory search uses term overlap, recency, and importance weighting.
- File tools support report creation, workspace indexing, and safe text reads.

## Python API

```python
from ai_os import AiOsService

service = AiOsService.for_workspace(".aios_workspace")
task = service.run("run python print(2 + 2)")
```

## Production Notes

See [OPERATIONS.md](OPERATIONS.md) for health checks, backup/recovery, and
configuration. See [SECURITY.md](SECURITY.md) for current controls and remaining
hardening work.

## Verification

```bash
python -m unittest discover -v
python -m compileall ai_os tests
python -m ai_os --json health
```
