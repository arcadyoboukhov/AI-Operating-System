from __future__ import annotations

from .agents import Agent, default_agents
from .config import AiOsConfig
from .exceptions import TaskGraphError
from .models import ExecutionLog, NodeStatus, Task, TaskStatus, now_iso
from .store import WorkspaceStore
from .tools import ToolContext


class TaskGraphEngine:
    """The AI OS task graph kernel."""

    def __init__(self, store: WorkspaceStore, agents: dict[str, Agent] | None = None, config: AiOsConfig | None = None) -> None:
        self.store = store
        self.agents = agents or default_agents()
        self.config = config or AiOsConfig(workspace=store.root)

    def run(self, task: Task) -> Task:
        self._validate_task(task)
        self.store.reset_blocked_nodes(task)
        self.store.save_task(task)
        self._log(task.id, "Task accepted by graph engine")
        task.status = TaskStatus.RUNNING

        while True:
            runnable = self._runnable_nodes(task)
            if not runnable:
                break
            for node in runnable:
                self._run_node(task, node.id)
                self.store.save_task(task)

        if all(node.status is NodeStatus.DONE for node in task.nodes):
            task.status = TaskStatus.DONE
            self._log(task.id, "Task completed")
        elif any(node.status is NodeStatus.FAILED for node in task.nodes):
            task.status = TaskStatus.FAILED
            self._log(task.id, "Task failed", level="error")
        elif any(node.status is NodeStatus.BLOCKED for node in task.nodes):
            task.status = TaskStatus.BLOCKED
            self._log(task.id, "Task blocked")
        else:
            task.status = TaskStatus.BLOCKED
            self._log(task.id, "Task has no runnable nodes")

        task.updated_at = now_iso()
        self.store.save_task(task)
        return task

    def _runnable_nodes(self, task: Task):
        done = {node.id for node in task.nodes if node.status is NodeStatus.DONE}
        return [
            node
            for node in task.nodes
            if node.status is NodeStatus.PENDING and all(dep in done for dep in node.dependencies)
        ]

    def _run_node(self, task: Task, node_id: str) -> None:
        node = next(item for item in task.nodes if item.id == node_id)
        if node.requires_approval and not node.approved:
            node.status = NodeStatus.BLOCKED
            node.error = f"Approval required for {node.permission_level.value}"
            self._log(task.id, node.error, node.id)
            return

        agent = self.agents.get(node.agent)
        if agent is None:
            node.status = NodeStatus.FAILED
            node.error = f"No agent registered for {node.agent}"
            self._log(task.id, node.error, node.id, "error")
            return

        node.status = NodeStatus.RUNNING
        node.attempts += 1
        self._log(task.id, f"Running node: {node.objective}", node.id)
        try:
            context = ToolContext(self.store, task.id, self.config)
            node.output = agent.run(node, context)
            if node.output.get("status") == "blocked":
                node.status = NodeStatus.BLOCKED
                node.error = node.output.get("reason")
                self._log(task.id, node.error or "Node blocked", node.id)
            else:
                node.status = NodeStatus.DONE
                self._log(task.id, f"Node done: {node.objective}", node.id)
        except Exception as exc:
            max_retries = int(node.failure_policy.get("retries", 0))
            node.error = str(exc)
            if node.attempts <= max_retries:
                node.status = NodeStatus.PENDING
                self._log(task.id, f"Retrying node after error: {exc}", node.id, "warning")
            else:
                node.status = NodeStatus.FAILED
                self._log(task.id, f"Node failed: {exc}", node.id, "error")
        finally:
            task.updated_at = now_iso()

    def _log(self, task_id: str, message: str, node_id: str | None = None, level: str = "info") -> None:
        self.store.add_log(ExecutionLog(task_id=task_id, node_id=node_id, level=level, message=message))

    def _validate_task(self, task: Task) -> None:
        node_ids = {node.id for node in task.nodes}
        for node in task.nodes:
            missing = [dep for dep in node.dependencies if dep not in node_ids]
            if missing:
                raise TaskGraphError(f"node {node.id} has missing dependencies: {', '.join(missing)}")

        visiting: set[str] = set()
        visited: set[str] = set()
        by_id = {node.id: node for node in task.nodes}

        def visit(node_id: str) -> None:
            if node_id in visited:
                return
            if node_id in visiting:
                raise TaskGraphError("task graph contains a dependency cycle")
            visiting.add(node_id)
            for dep in by_id[node_id].dependencies:
                visit(dep)
            visiting.remove(node_id)
            visited.add(node_id)

        for node in task.nodes:
            visit(node.id)
