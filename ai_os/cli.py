from __future__ import annotations

import argparse
import json
from pathlib import Path

from .config import AiOsConfig
from .engine import TaskGraphEngine
from .exceptions import AiOSError
from .health import run_health_checks
from .planner import Planner
from .store import WorkspaceStore

VERSION = "0.2.0"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="ai-os", description="Run the AI OS MVP locally.")
    parser.add_argument(
        "request",
        nargs="*",
        help="Natural language request, or: plan, tasks, inspect, resume, approve, export, artifacts, memory, schedules, logs, health",
    )
    parser.add_argument("--workspace", default=None)
    parser.add_argument("--json", action="store_true", help="Emit machine-readable JSON where possible.")
    parser.add_argument("--version", action="store_true", help="Print version and exit.")
    args = parser.parse_args(argv)

    if args.version:
        print(VERSION)
        return 0

    config = AiOsConfig.from_env()
    if args.workspace:
        config = AiOsConfig(
            workspace=Path(args.workspace),
            python_timeout_seconds=config.python_timeout_seconds,
            browser_timeout_seconds=config.browser_timeout_seconds,
            max_read_bytes=config.max_read_bytes,
            max_web_bytes=config.max_web_bytes,
        )
    store = WorkspaceStore(config.workspace)
    command = " ".join(args.request).strip()
    if not command:
        parser.print_help()
        return 0

    words = args.request
    action = words[0] if words else ""

    try:
        if command == "tasks":
            payload = [task.to_dict() for task in store.list_tasks()]
            return _emit_list(args.json, payload, lambda item: f"{item['id']} [{item['status']}] {item['objective']}")
        if command == "memory":
            return _emit_list(args.json, store.list_memory(), lambda item: f"{item['id']} [{item['scope']}] {item['text']}")
        if command == "schedules":
            return _emit_list(args.json, store.list_schedules(), lambda item: f"{item['id']} [{item['cadence']}] {item['title']}")
        if command == "logs":
            return _emit_list(args.json, store.list_logs(), _format_log)
        if command == "artifacts":
            return _emit_list(args.json, store.list_artifacts(), lambda item: f"{item['id']} [{item['task_id']}] {item['description']}: {item['path']}")
        if command == "health":
            report = run_health_checks(store)
            if args.json:
                _print_json(report.to_dict())
            else:
                print(f"Health: {'ok' if report.ok else 'failed'}")
                for check in report.checks:
                    print(f"- {'ok' if check.ok else 'fail'} {check.name}: {check.detail}")
            return 0 if report.ok else 1
        if action == "inspect" and len(words) == 2:
            _print_json(store.load_task(words[1]).to_dict())
            return 0
        if action == "resume" and len(words) == 2:
            completed = TaskGraphEngine(store, config=config).run(store.load_task(words[1]))
            _emit_task(args.json, completed)
            return 0 if completed.status.value == "done" else 1
        if action == "approve" and len(words) >= 3:
            reason = " ".join(words[3:]) or "Approved from CLI"
            task = store.approve_node(words[1], words[2], reason)
            payload = {"task_id": task.id, "node_id": words[2], "approved": True}
            if args.json:
                _print_json(payload)
            else:
                print(f"Approved node {words[2]} for task {task.id}")
            return 0
        if action == "export" and len(words) == 2:
            path = store.export_task_bundle(words[1])
            if args.json:
                _print_json({"path": str(path)})
            else:
                print(path)
            return 0
        if action == "plan" and len(words) > 1:
            _print_json(Planner().plan(" ".join(words[1:])).to_dict())
            return 0

        task = Planner().plan(command)
        completed = TaskGraphEngine(store, config=config).run(task)
        _emit_task(args.json, completed)
        return 0 if completed.status.value == "done" else 1
    except AiOSError as exc:
        if args.json:
            _print_json({"error": type(exc).__name__, "message": str(exc)})
        else:
            print(f"error: {exc}")
        return 2


def _emit_list(as_json: bool, payload: list[dict], formatter) -> int:
    if as_json:
        _print_json(payload)
    else:
        for item in payload:
            print(formatter(item))
    return 0


def _emit_task(as_json: bool, completed) -> None:
    if as_json:
        _print_json(completed.to_dict())
    else:
        _print_task(completed)


def _print_json(payload) -> None:
    print(json.dumps(payload, indent=2, sort_keys=True))


def _format_log(item: dict) -> str:
    node = f" {item['node_id']}" if item.get("node_id") else ""
    return f"{item['created_at']} [{item['level']}]{node} {item['message']}"


def _print_task(completed) -> None:
    print(f"Task {completed.id}: {completed.status.value}")
    print(f"Objective: {completed.objective}")
    print("Plan:")
    for node in completed.nodes:
        print(f"- {node.status.value}: {node.objective} ({node.agent})")
        if node.error:
            print(f"  error: {node.error}")
        if node.requires_approval and not node.approved:
            print(f"  approve: python -m ai_os approve {completed.id} {node.id}")
        if node.output.get("artifact"):
            print(f"  artifact: {node.output['artifact']['path']}")
