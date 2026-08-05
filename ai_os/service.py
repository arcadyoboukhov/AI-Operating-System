from __future__ import annotations

from pathlib import Path

from .config import AiOsConfig
from .engine import TaskGraphEngine
from .planner import Planner
from .store import WorkspaceStore


class AiOsService:
    """Stable application API for embedding AI OS outside the CLI."""

    def __init__(self, config: AiOsConfig | None = None) -> None:
        self.config = config or AiOsConfig.from_env()
        self.store = WorkspaceStore(self.config.workspace)
        self.planner = Planner()
        self.engine = TaskGraphEngine(self.store, config=self.config)

    @classmethod
    def for_workspace(cls, workspace: str | Path) -> "AiOsService":
        return cls(AiOsConfig(workspace=Path(workspace)))

    def plan(self, request: str):
        return self.planner.plan(request)

    def run(self, request: str):
        return self.engine.run(self.plan(request))

    def resume(self, task_id: str):
        return self.engine.run(self.store.load_task(task_id))

    def approve(self, task_id: str, node_id: str, reason: str = "Approved through service API"):
        return self.store.approve_node(task_id, node_id, reason)
