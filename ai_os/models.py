from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any
from uuid import uuid4


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid4().hex[:12]}"


class NodeStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    BLOCKED = "blocked"
    FAILED = "failed"
    DONE = "done"


class TaskStatus(str, Enum):
    PLANNED = "planned"
    RUNNING = "running"
    BLOCKED = "blocked"
    FAILED = "failed"
    DONE = "done"


class RiskLevel(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class PermissionLevel(str, Enum):
    READ_ONLY = "read-only"
    DRAFT_ONLY = "draft-only"
    LOCAL_WRITE = "local-write"
    EXTERNAL_ACTION = "external-action"
    IRREVERSIBLE = "irreversible"


@dataclass(slots=True)
class TaskNode:
    objective: str
    agent: str
    tools_allowed: list[str] = field(default_factory=list)
    dependencies: list[str] = field(default_factory=list)
    expected_output: str = ""
    input_context: dict[str, Any] = field(default_factory=dict)
    failure_policy: dict[str, Any] = field(default_factory=lambda: {"retries": 1})
    permission_level: PermissionLevel = PermissionLevel.READ_ONLY
    requires_approval: bool = False
    approved: bool = False
    id: str = field(default_factory=lambda: new_id("node"))
    status: NodeStatus = NodeStatus.PENDING
    output: dict[str, Any] = field(default_factory=dict)
    error: str | None = None
    attempts: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "objective": self.objective,
            "agent": self.agent,
            "tools_allowed": self.tools_allowed,
            "dependencies": self.dependencies,
            "expected_output": self.expected_output,
            "input_context": self.input_context,
            "failure_policy": self.failure_policy,
            "permission_level": self.permission_level.value,
            "requires_approval": self.requires_approval,
            "approved": self.approved,
            "status": self.status.value,
            "output": self.output,
            "error": self.error,
            "attempts": self.attempts,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "TaskNode":
        node = cls(
            objective=data["objective"],
            agent=data["agent"],
            tools_allowed=list(data.get("tools_allowed", [])),
            dependencies=list(data.get("dependencies", [])),
            expected_output=data.get("expected_output", ""),
            input_context=dict(data.get("input_context", {})),
            failure_policy=dict(data.get("failure_policy", {"retries": 1})),
            permission_level=PermissionLevel(data.get("permission_level", PermissionLevel.READ_ONLY.value)),
            requires_approval=bool(data.get("requires_approval", False)),
            approved=bool(data.get("approved", False)),
            id=data.get("id", new_id("node")),
        )
        node.status = NodeStatus(data.get("status", NodeStatus.PENDING.value))
        node.output = dict(data.get("output", {}))
        node.error = data.get("error")
        node.attempts = int(data.get("attempts", 0))
        return node


@dataclass(slots=True)
class Task:
    objective: str
    assumptions: list[str]
    nodes: list[TaskNode]
    risk_level: RiskLevel = RiskLevel.LOW
    expected_deliverables: list[str] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)
    id: str = field(default_factory=lambda: new_id("task"))
    status: TaskStatus = TaskStatus.PLANNED
    created_at: str = field(default_factory=now_iso)
    updated_at: str = field(default_factory=now_iso)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "objective": self.objective,
            "assumptions": self.assumptions,
            "risk_level": self.risk_level.value,
            "expected_deliverables": self.expected_deliverables,
            "tags": self.tags,
            "status": self.status.value,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "nodes": [node.to_dict() for node in self.nodes],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Task":
        task = cls(
            objective=data["objective"],
            assumptions=list(data.get("assumptions", [])),
            nodes=[TaskNode.from_dict(item) for item in data.get("nodes", [])],
            risk_level=RiskLevel(data.get("risk_level", RiskLevel.LOW.value)),
            expected_deliverables=list(data.get("expected_deliverables", [])),
            tags=list(data.get("tags", [])),
            id=data.get("id", new_id("task")),
        )
        task.status = TaskStatus(data.get("status", TaskStatus.PLANNED.value))
        task.created_at = data.get("created_at", now_iso())
        task.updated_at = data.get("updated_at", now_iso())
        return task


@dataclass(slots=True)
class Artifact:
    task_id: str
    kind: str
    path: str
    description: str
    metadata: dict[str, Any] = field(default_factory=dict)
    id: str = field(default_factory=lambda: new_id("artifact"))
    created_at: str = field(default_factory=now_iso)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "task_id": self.task_id,
            "kind": self.kind,
            "path": self.path,
            "description": self.description,
            "metadata": self.metadata,
            "created_at": self.created_at,
        }


@dataclass(slots=True)
class MemoryItem:
    text: str
    scope: str = "semantic"
    task_id: str | None = None
    tags: list[str] = field(default_factory=list)
    importance: int = 1
    id: str = field(default_factory=lambda: new_id("memory"))
    created_at: str = field(default_factory=now_iso)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "text": self.text,
            "scope": self.scope,
            "task_id": self.task_id,
            "tags": self.tags,
            "importance": self.importance,
            "created_at": self.created_at,
        }


@dataclass(slots=True)
class Schedule:
    title: str
    cadence: str
    request: str
    next_run: str | None = None
    id: str = field(default_factory=lambda: new_id("schedule"))
    created_at: str = field(default_factory=now_iso)
    enabled: bool = True

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "title": self.title,
            "cadence": self.cadence,
            "request": self.request,
            "next_run": self.next_run,
            "created_at": self.created_at,
            "enabled": self.enabled,
        }


@dataclass(slots=True)
class PermissionGrant:
    task_id: str
    node_id: str
    level: PermissionLevel
    reason: str
    granted_by: str = "local-user"
    id: str = field(default_factory=lambda: new_id("grant"))
    created_at: str = field(default_factory=now_iso)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "task_id": self.task_id,
            "node_id": self.node_id,
            "level": self.level.value,
            "reason": self.reason,
            "granted_by": self.granted_by,
            "created_at": self.created_at,
        }


@dataclass(slots=True)
class ExecutionLog:
    task_id: str
    message: str
    node_id: str | None = None
    level: str = "info"
    id: str = field(default_factory=lambda: new_id("log"))
    created_at: str = field(default_factory=now_iso)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "task_id": self.task_id,
            "node_id": self.node_id,
            "level": self.level,
            "message": self.message,
            "created_at": self.created_at,
        }
