from __future__ import annotations

import json
import os
import threading
from pathlib import Path
from typing import Any

from .exceptions import ApprovalError, WorkspaceError
from .models import Artifact, ExecutionLog, MemoryItem, PermissionGrant, Schedule, Task

SCHEMA_VERSION = 1


class WorkspaceStore:
    """JSON-backed storage rooted inside one AI OS workspace."""

    def __init__(self, root: str | Path = ".aios_workspace") -> None:
        self.root = Path(root).expanduser().resolve()
        self._lock = threading.RLock()
        self.manifest_file = self.root / "manifest.json"
        self.tasks_dir = self.root / "tasks"
        self.artifacts_dir = self.root / "artifacts"
        self.logs_dir = self.root / "logs"
        self.memory_file = self.root / "memory.json"
        self.schedule_file = self.root / "schedules.json"
        self.permissions_file = self.root / "permissions.json"
        self._init()

    def _init(self) -> None:
        with self._lock:
            for directory in (self.root, self.tasks_dir, self.artifacts_dir, self.logs_dir):
                directory.mkdir(parents=True, exist_ok=True)
            if not self.manifest_file.exists():
                self._write_json(
                    self.manifest_file,
                    {
                        "schema_version": SCHEMA_VERSION,
                        "storage": "json-local",
                    },
                )
            self._validate_manifest()
            for file_path in (self.memory_file, self.schedule_file, self.permissions_file):
                if not file_path.exists():
                    self._write_json(file_path, [])

    def task_workspace(self, task_id: str) -> Path:
        workspace = self.artifacts_dir / task_id
        workspace.mkdir(parents=True, exist_ok=True)
        return workspace

    def save_task(self, task: Task) -> None:
        with self._lock:
            self._write_json(self.tasks_dir / f"{task.id}.json", task.to_dict())

    def load_task(self, task_id: str) -> Task:
        return Task.from_dict(self._read_json(self.tasks_dir / f"{task_id}.json"))

    def list_tasks(self) -> list[Task]:
        return [
            Task.from_dict(self._read_json(path))
            for path in sorted(self.tasks_dir.glob("*.json"))
        ]

    def approve_node(self, task_id: str, node_id: str, reason: str = "Approved from CLI") -> Task:
        with self._lock:
            task = self.load_task(task_id)
            for node in task.nodes:
                if node.id == node_id:
                    if not node.requires_approval:
                        raise ApprovalError(f"node {node_id} does not require approval")
                    node.approved = True
                    self.add_permission(PermissionGrant(task_id=task_id, node_id=node_id, level=node.permission_level, reason=reason))
                    self.save_task(task)
                    return task
            raise ApprovalError(f"node {node_id} was not found in task {task_id}")

    def reset_blocked_nodes(self, task: Task) -> Task:
        for node in task.nodes:
            if node.status.value == "blocked" and (not node.requires_approval or node.approved):
                node.status = type(node.status).PENDING
                node.error = None
        self.save_task(task)
        return task

    def add_artifact(self, artifact: Artifact) -> None:
        with self._lock:
            path = self.artifacts_dir / "index.json"
            items = self._read_json(path, default=[])
            items.append(artifact.to_dict())
            self._write_json(path, items)

    def list_artifacts(self) -> list[dict[str, Any]]:
        return self._read_json(self.artifacts_dir / "index.json", default=[])

    def list_task_artifacts(self, task_id: str) -> list[dict[str, Any]]:
        return [item for item in self.list_artifacts() if item.get("task_id") == task_id]

    def add_memory(self, item: MemoryItem) -> None:
        with self._lock:
            items = self._read_json(self.memory_file, default=[])
            items.append(item.to_dict())
            self._write_json(self.memory_file, items)

    def list_memory(self) -> list[dict[str, Any]]:
        return self._read_json(self.memory_file, default=[])

    def search_memory(self, query: str, limit: int = 5) -> list[dict[str, Any]]:
        terms = {part.lower() for part in query.split() if len(part) > 2}
        scored = []
        for item in self.list_memory():
            text = item["text"].lower()
            score = sum(1 for term in terms if term in text)
            if score:
                scored.append((score + int(item.get("importance", 1)), item))
        scored.sort(key=lambda pair: (pair[0], pair[1].get("created_at", "")), reverse=True)
        return [item for _, item in scored[:limit]]

    def add_schedule(self, schedule: Schedule) -> None:
        with self._lock:
            items = self._read_json(self.schedule_file, default=[])
            items.append(schedule.to_dict())
            self._write_json(self.schedule_file, items)

    def list_schedules(self) -> list[dict[str, Any]]:
        return self._read_json(self.schedule_file, default=[])

    def add_permission(self, grant: PermissionGrant) -> None:
        with self._lock:
            items = self._read_json(self.permissions_file, default=[])
            items.append(grant.to_dict())
            self._write_json(self.permissions_file, items)

    def list_permissions(self) -> list[dict[str, Any]]:
        return self._read_json(self.permissions_file, default=[])

    def add_log(self, log: ExecutionLog) -> None:
        with self._lock:
            path = self.logs_dir / f"{log.task_id}.jsonl"
            with path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(log.to_dict(), sort_keys=True) + "\n")
                handle.flush()
                os.fsync(handle.fileno())

    def list_logs(self, task_id: str | None = None) -> list[dict[str, Any]]:
        paths = [self.logs_dir / f"{task_id}.jsonl"] if task_id else sorted(self.logs_dir.glob("*.jsonl"))
        rows: list[dict[str, Any]] = []
        for path in paths:
            if not path.exists():
                continue
            with path.open("r", encoding="utf-8") as handle:
                rows.extend(json.loads(line) for line in handle if line.strip())
        return rows

    def safe_path(self, *parts: str) -> Path:
        path = (self.root / Path(*parts)).resolve()
        if self.root != path and self.root not in path.parents:
            raise WorkspaceError("path escapes AI OS workspace")
        return path

    def export_task_bundle(self, task_id: str) -> Path:
        task = self.load_task(task_id)
        bundle = {
            "task": task.to_dict(),
            "artifacts": self.list_task_artifacts(task_id),
            "logs": self.list_logs(task_id),
            "permissions": [item for item in self.list_permissions() if item.get("task_id") == task_id],
        }
        path = self.task_workspace(task_id) / "task-bundle.json"
        self._write_json(path, bundle)
        return path

    @staticmethod
    def read_json_file(path: Path, default: Any | None = None) -> Any:
        if not path.exists():
            if default is not None:
                return default
            raise WorkspaceError(f"missing JSON file: {path}")
        try:
            with path.open("r", encoding="utf-8") as handle:
                return json.load(handle)
        except json.JSONDecodeError as exc:
            raise WorkspaceError(f"invalid JSON in {path}: {exc}") from exc

    def _read_json(self, path: Path, default: Any | None = None) -> Any:
        return self.read_json_file(path, default)

    def _write_json(self, path: Path, payload: Any) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        temp_path = path.with_suffix(path.suffix + ".tmp")
        with temp_path.open("w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2, sort_keys=True)
            handle.flush()
            os.fsync(handle.fileno())
        temp_path.replace(path)

    def _validate_manifest(self) -> None:
        manifest = self._read_json(self.manifest_file, default={})
        version = int(manifest.get("schema_version", 0))
        if version != SCHEMA_VERSION:
            raise WorkspaceError(f"unsupported workspace schema version {version}")
