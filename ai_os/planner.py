from __future__ import annotations

import re
from pathlib import Path

from .models import PermissionLevel, RiskLevel, Task, TaskNode


class Planner:
    """MVP natural-language planner.

    This planner is intentionally deterministic. It can be swapped for an LLM
    planner later because it already emits the structured task schema.
    """

    def plan(self, request: str) -> Task:
        text = request.strip()
        lowered = text.lower()
        assumptions = ["Deterministic local planner used structured rules from plan.txt."]
        nodes: list[TaskNode] = [
            TaskNode(
                objective="Interpret request and retrieve relevant memory",
                agent="general",
                tools_allowed=["memory"],
                expected_output="Relevant memories and normalized goal",
                input_context={"request": text},
            )
        ]

        if self._looks_like_remember(lowered):
            nodes.append(
                TaskNode(
                    objective="Store useful user-provided memory",
                    agent="memory",
                    tools_allowed=["memory"],
                    dependencies=[nodes[0].id],
                    expected_output="Saved memory item",
                    input_context={"text": self._memory_text(text), "tags": self._tags(lowered)},
                    permission_level=PermissionLevel.LOCAL_WRITE,
                )
            )
            deliverables = ["saved memory"]
        elif "recall" in lowered or "what do you remember" in lowered or "search memory" in lowered:
            nodes.append(
                TaskNode(
                    objective="Search long-term memory",
                    agent="memory",
                    tools_allowed=["memory"],
                    dependencies=[nodes[0].id],
                    expected_output="Relevant memory matches",
                    input_context={"query": text},
                )
            )
            deliverables = ["memory search results"]
        elif "schedule" in lowered or "remind" in lowered or "weekly" in lowered:
            nodes.append(
                TaskNode(
                    objective="Create a persistent schedule entry",
                    agent="scheduler",
                    tools_allowed=["schedule"],
                    dependencies=[nodes[0].id],
                    expected_output="Schedule record",
                    input_context={"request": text, "cadence": self._cadence(lowered)},
                    permission_level=PermissionLevel.LOCAL_WRITE,
                )
            )
            deliverables = ["schedule entry"]
        elif "python" in lowered or "code" in lowered or "calculate" in lowered:
            nodes.append(
                TaskNode(
                    objective="Run Python in task workspace",
                    agent="python",
                    tools_allowed=["python"],
                    dependencies=[nodes[0].id],
                    expected_output="Captured stdout/stderr and generated artifacts",
                    input_context={"code": self._python_code(text)},
                    permission_level=PermissionLevel.LOCAL_WRITE,
                )
            )
            deliverables = ["python execution result"]
        elif self._has_url(text) or "research" in lowered or "browse" in lowered or "web" in lowered:
            fetch = TaskNode(
                objective="Fetch readable web content",
                agent="browser",
                tools_allowed=["browser"],
                dependencies=[nodes[0].id],
                expected_output="Fetched page text and source artifact",
                input_context={"url": self._first_url(text), "request": text},
            )
            nodes.append(fetch)
            nodes.append(
                TaskNode(
                    objective="Create research brief artifact",
                    agent="file",
                    tools_allowed=["file"],
                    dependencies=[fetch.id],
                    expected_output="Markdown research brief",
                    input_context={"request": text, "template": "research"},
                    permission_level=PermissionLevel.LOCAL_WRITE,
                )
            )
            deliverables = ["web source artifact", "research brief"]
        elif "list files" in lowered or "workspace files" in lowered:
            nodes.append(
                TaskNode(
                    objective="Index workspace files",
                    agent="file",
                    tools_allowed=["file"],
                    dependencies=[nodes[0].id],
                    expected_output="Workspace file index",
                    input_context={"operation": "list"},
                )
            )
            deliverables = ["workspace file index"]
        elif "read file" in lowered:
            nodes.append(
                TaskNode(
                    objective="Read a workspace file",
                    agent="file",
                    tools_allowed=["file"],
                    dependencies=[nodes[0].id],
                    expected_output="File contents",
                    input_context={"operation": "read", "path": self._path_after(text, "read file")},
                )
            )
            deliverables = ["file contents"]
        elif "file" in lowered or "report" in lowered or "summarize" in lowered:
            nodes.append(
                TaskNode(
                    objective="Create a report artifact in the workspace",
                    agent="file",
                    tools_allowed=["file"],
                    dependencies=[nodes[0].id],
                    expected_output="Markdown report artifact",
                    input_context={"request": text},
                    permission_level=PermissionLevel.LOCAL_WRITE,
                )
            )
            deliverables = ["workspace report"]
        else:
            nodes.append(
                TaskNode(
                    objective="Draft an execution note for the request",
                    agent="general",
                    tools_allowed=["file"],
                    dependencies=[nodes[0].id],
                    expected_output="Markdown note artifact",
                    input_context={"request": text},
                    permission_level=PermissionLevel.LOCAL_WRITE,
                )
            )
            deliverables = ["execution note"]

        risk = self._risk(lowered)
        if risk is not RiskLevel.LOW:
            assumptions.append("Risky external or irreversible actions require approval before execution.")
            for node in nodes[1:]:
                node.requires_approval = True
                if any(word in lowered for word in ("delete", "remove", "wipe")):
                    node.permission_level = PermissionLevel.IRREVERSIBLE
                elif any(word in lowered for word in ("send", "submit", "buy", "purchase")):
                    node.permission_level = PermissionLevel.EXTERNAL_ACTION

        return Task(
            objective=text,
            assumptions=assumptions,
            nodes=nodes,
            risk_level=risk,
            expected_deliverables=deliverables,
            tags=self._tags(lowered),
        )

    def _looks_like_remember(self, text: str) -> bool:
        return text.startswith("remember ") or "remember that" in text

    def _memory_text(self, text: str) -> str:
        return re.sub(r"^remember( that)?\s+", "", text, flags=re.IGNORECASE).strip()

    def _has_url(self, text: str) -> bool:
        return self._first_url(text) is not None

    def _first_url(self, text: str) -> str | None:
        match = re.search(r"https?://[^\s]+", text)
        return match.group(0) if match else None

    def _cadence(self, text: str) -> str:
        if "daily" in text:
            return "daily"
        if "weekly" in text:
            return "weekly"
        if "monthly" in text:
            return "monthly"
        return "one-time"

    def _python_code(self, text: str) -> str:
        match = re.search(r"python\s+(.+)", text, flags=re.IGNORECASE | re.DOTALL)
        if match:
            return match.group(1).strip()
        match = re.search(r"calculate\s+(.+)", text, flags=re.IGNORECASE | re.DOTALL)
        if match:
            expression = match.group(1).strip()
            return f"print({expression})"
        return "print('No Python code was provided.')"

    def _risk(self, text: str) -> RiskLevel:
        if any(word in text for word in ("delete", "remove", "wipe", "buy", "purchase", "submit payment")):
            return RiskLevel.HIGH
        if any(word in text for word in ("send", "submit", "email", "post", "upload")):
            return RiskLevel.MEDIUM
        return RiskLevel.LOW

    def _tags(self, text: str) -> list[str]:
        tags = []
        for tag in ("research", "python", "memory", "schedule", "file", "report"):
            if tag in text:
                tags.append(tag)
        return tags

    def _path_after(self, text: str, marker: str) -> str:
        value = text.split(marker, 1)[-1].strip()
        return Path(value).as_posix() if value else ""
