from __future__ import annotations

import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .store import WorkspaceStore


@dataclass(slots=True)
class HealthCheck:
    name: str
    ok: bool
    detail: str

    def to_dict(self) -> dict[str, Any]:
        return {"name": self.name, "ok": self.ok, "detail": self.detail}


@dataclass(slots=True)
class HealthReport:
    ok: bool
    checks: list[HealthCheck] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {"ok": self.ok, "checks": [check.to_dict() for check in self.checks]}


def run_health_checks(store: WorkspaceStore) -> HealthReport:
    checks = [
        _path_check("workspace", store.root, should_be_dir=True),
        _path_check("tasks", store.tasks_dir, should_be_dir=True),
        _path_check("artifacts", store.artifacts_dir, should_be_dir=True),
        _path_check("logs", store.logs_dir, should_be_dir=True),
        _json_list_check("memory", store.memory_file),
        _json_list_check("schedules", store.schedule_file),
        _json_list_check("permissions", store.permissions_file),
        HealthCheck("python", bool(sys.executable), sys.executable or "missing"),
    ]
    return HealthReport(ok=all(check.ok for check in checks), checks=checks)


def _path_check(name: str, path: Path, should_be_dir: bool = False) -> HealthCheck:
    exists = path.exists()
    ok = exists and (not should_be_dir or path.is_dir())
    return HealthCheck(name, ok, str(path))


def _json_list_check(name: str, path: Path) -> HealthCheck:
    try:
        payload = WorkspaceStore.read_json_file(path, default=[])
    except Exception as exc:
        return HealthCheck(name, False, str(exc))
    return HealthCheck(name, isinstance(payload, list), str(path))

