from __future__ import annotations

import html.parser
import json
import subprocess
import sys
import urllib.request
from pathlib import Path
from typing import Any

from .config import AiOsConfig
from .models import Artifact, MemoryItem, Schedule
from .store import WorkspaceStore


class TextExtractor(html.parser.HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []

    def handle_data(self, data: str) -> None:
        text = data.strip()
        if text:
            self.parts.append(text)

    def text(self) -> str:
        return "\n".join(self.parts)


class ToolContext:
    def __init__(self, store: WorkspaceStore, task_id: str, config: AiOsConfig | None = None) -> None:
        self.store = store
        self.task_id = task_id
        self.config = config or AiOsConfig(workspace=store.root)
        self.workspace = store.task_workspace(task_id)


class FileTool:
    def write_text(self, context: ToolContext, filename: str, text: str, description: str) -> dict[str, Any]:
        safe_name = Path(filename).name
        path = context.workspace / safe_name
        path.write_text(text, encoding="utf-8")
        artifact = Artifact(
            task_id=context.task_id,
            kind="text",
            path=str(path),
            description=description,
        )
        context.store.add_artifact(artifact)
        return {"path": str(path), "artifact_id": artifact.id}

    def write_json(self, context: ToolContext, filename: str, payload: Any, description: str) -> dict[str, Any]:
        text = json.dumps(payload, indent=2, sort_keys=True)
        return self.write_text(context, filename, text, description)

    def list_files(self, context: ToolContext) -> dict[str, Any]:
        files = []
        for path in sorted(context.store.root.rglob("*")):
            if path.is_file():
                files.append(
                    {
                        "path": str(path.relative_to(context.store.root)),
                        "bytes": path.stat().st_size,
                    }
                )
        artifact = self.write_json(context, "workspace-index.json", files, "Workspace file index")
        return {"files": files, "artifact": artifact}

    def read_text(self, context: ToolContext, relative_path: str, limit: int | None = None) -> dict[str, Any]:
        path = context.store.safe_path(relative_path)
        if not path.is_file():
            return {"status": "blocked", "reason": f"File not found: {relative_path}"}
        limit = limit or context.config.max_read_bytes
        text = path.read_text(encoding="utf-8", errors="replace")[:limit]
        return {"path": str(path), "text": text, "truncated": path.stat().st_size > limit}


class MemoryTool:
    def retrieve(self, context: ToolContext, query: str) -> dict[str, Any]:
        return {"memories": context.store.search_memory(query)}

    def write(
        self,
        context: ToolContext,
        text: str,
        scope: str = "semantic",
        tags: list[str] | None = None,
        importance: int = 1,
    ) -> dict[str, Any]:
        item = MemoryItem(text=text, scope=scope, task_id=context.task_id, tags=tags or [], importance=importance)
        context.store.add_memory(item)
        return {"memory_id": item.id, "text": item.text}


class BrowserTool:
    def fetch(self, context: ToolContext, url: str | None, request: str) -> dict[str, Any]:
        if not url:
            return {"status": "blocked", "reason": "No URL provided for browser task.", "request": request}

        req = urllib.request.Request(url, headers={"User-Agent": "AIOS-MVP/0.1"})
        with urllib.request.urlopen(req, timeout=context.config.browser_timeout_seconds) as response:
            content_type = response.headers.get("content-type", "")
            body = response.read(context.config.max_web_bytes).decode("utf-8", errors="replace")

        if "html" in content_type:
            parser = TextExtractor()
            parser.feed(body)
            readable = parser.text()
        else:
            readable = body

        file_result = FileTool().write_text(
            context,
            "web-source.txt",
            readable[: context.config.max_read_bytes],
            f"Readable content fetched from {url}",
        )
        return {"url": url, "content_type": content_type, "artifact": file_result}


class PythonTool:
    def run(self, context: ToolContext, code: str, timeout_seconds: int | None = None) -> dict[str, Any]:
        timeout_seconds = timeout_seconds or context.config.python_timeout_seconds
        code_path = context.workspace / "run.py"
        code_path.write_text(code, encoding="utf-8")
        try:
            result = subprocess.run(
                [sys.executable, str(code_path)],
                cwd=context.workspace,
                capture_output=True,
                text=True,
                timeout=timeout_seconds,
                check=False,
            )
            returncode = result.returncode
            stdout = result.stdout
            stderr = result.stderr
            timed_out = False
        except subprocess.TimeoutExpired as exc:
            returncode = 124
            stdout = (exc.stdout or "") if isinstance(exc.stdout, str) else ""
            stderr = "Python execution timed out."
            timed_out = True
        output = (
            "## Python execution\n\n"
            f"Exit code: `{returncode}`\n\n"
            "### stdout\n\n"
            f"```text\n{stdout}\n```\n\n"
            "### stderr\n\n"
            f"```text\n{stderr}\n```\n"
        )
        artifact = FileTool().write_text(context, "python-result.md", output, "Python execution output")
        return {
            "returncode": returncode,
            "stdout": stdout,
            "stderr": stderr,
            "timed_out": timed_out,
            "artifact": artifact,
        }


class SchedulerTool:
    def create(self, context: ToolContext, request: str, cadence: str) -> dict[str, Any]:
        schedule = Schedule(title=request[:80], cadence=cadence, request=request, next_run=self._next_run_label(cadence))
        context.store.add_schedule(schedule)
        return {"schedule_id": schedule.id, "cadence": cadence, "title": schedule.title, "next_run": schedule.next_run}

    def _next_run_label(self, cadence: str) -> str:
        if cadence == "daily":
            return "next daily run"
        if cadence == "weekly":
            return "next weekly run"
        if cadence == "monthly":
            return "next monthly run"
        return "pending one-time run"
