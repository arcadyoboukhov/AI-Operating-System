import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path

from ai_os.cli import main
from ai_os.engine import TaskGraphEngine
from ai_os.exceptions import ApprovalError, TaskGraphError, WorkspaceError
from ai_os.health import run_health_checks
from ai_os.models import Task, TaskNode, TaskStatus
from ai_os.planner import Planner
from ai_os.service import AiOsService
from ai_os.store import WorkspaceStore


class AiOsTests(unittest.TestCase):
    def test_memory_request_is_saved(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            store = WorkspaceStore(temp_dir)
            task = Planner().plan("remember project codename is Atlas")

            result = TaskGraphEngine(store).run(task)

            self.assertIs(result.status, TaskStatus.DONE)
            self.assertEqual(store.list_memory()[0]["text"], "project codename is Atlas")

    def test_python_request_runs_in_workspace(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            store = WorkspaceStore(temp_dir)
            task = Planner().plan("run python print(2 + 2)")

            result = TaskGraphEngine(store).run(task)

            self.assertIs(result.status, TaskStatus.DONE)
            self.assertEqual(result.nodes[-1].output["stdout"].strip(), "4")

    def test_file_report_creates_artifact(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            store = WorkspaceStore(temp_dir)
            task = Planner().plan("summarize these files and draft a report")

            result = TaskGraphEngine(store).run(task)

            self.assertIs(result.status, TaskStatus.DONE)
            artifacts = store.list_artifacts()
            self.assertTrue(artifacts)
            self.assertEqual(artifacts[-1]["description"], "Generated Markdown report")

    def test_scheduler_request_creates_schedule(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            store = WorkspaceStore(temp_dir)
            task = Planner().plan("schedule weekly status update")

            result = TaskGraphEngine(store).run(task)

            self.assertIs(result.status, TaskStatus.DONE)
            self.assertEqual(store.list_schedules()[0]["cadence"], "weekly")

    def test_risky_request_blocks_until_approved(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            store = WorkspaceStore(temp_dir)
            task = Planner().plan("delete old files and draft a report")

            blocked = TaskGraphEngine(store).run(task)

            self.assertIs(blocked.status, TaskStatus.BLOCKED)
            risky_node = blocked.nodes[-1]
            self.assertTrue(risky_node.requires_approval)
            self.assertFalse(risky_node.approved)

            store.approve_node(blocked.id, risky_node.id)
            resumed = TaskGraphEngine(store).run(store.load_task(blocked.id))

            self.assertIs(resumed.status, TaskStatus.DONE)
            self.assertTrue(store.list_permissions())

    def test_workspace_file_index_and_read(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            store = WorkspaceStore(temp_dir)
            note = store.safe_path("notes", "hello.txt")
            note.parent.mkdir(parents=True)
            note.write_text("hello workspace", encoding="utf-8")

            list_task = Planner().plan("list files in workspace")
            list_result = TaskGraphEngine(store).run(list_task)
            self.assertIs(list_result.status, TaskStatus.DONE)
            self.assertTrue(any(item["path"] == "notes/hello.txt" for item in list_result.nodes[-1].output["files"]))

            read_task = Planner().plan("read file notes/hello.txt")
            read_result = TaskGraphEngine(store).run(read_task)
            self.assertEqual(read_result.nodes[-1].output["text"], "hello workspace")

    def test_export_task_bundle_contains_logs_and_artifacts(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            store = WorkspaceStore(temp_dir)
            task = Planner().plan("summarize these files and draft a report")
            result = TaskGraphEngine(store).run(task)

            bundle_path = store.export_task_bundle(result.id)

            self.assertTrue(bundle_path.exists())
            self.assertIn("task-bundle.json", bundle_path.name)

    def test_engine_rejects_missing_dependency(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            store = WorkspaceStore(temp_dir)
            task = Task(
                objective="bad graph",
                assumptions=[],
                nodes=[TaskNode(objective="bad node", agent="general", dependencies=["missing"])],
            )

            with self.assertRaises(TaskGraphError):
                TaskGraphEngine(store).run(task)

    def test_engine_rejects_dependency_cycle(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            store = WorkspaceStore(temp_dir)
            first = TaskNode(objective="first", agent="general")
            second = TaskNode(objective="second", agent="general", dependencies=[first.id])
            first.dependencies = [second.id]
            task = Task(objective="cycle", assumptions=[], nodes=[first, second])

            with self.assertRaises(TaskGraphError):
                TaskGraphEngine(store).run(task)

    def test_python_timeout_is_captured(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            store = WorkspaceStore(temp_dir)
            task = Planner().plan("run python import time; time.sleep(10)")
            task.nodes[-1].input_context["code"] = "import time\ntime.sleep(10)"
            task.nodes[-1].input_context["timeout_seconds"] = 1

            result = TaskGraphEngine(store).run(task)

            self.assertIs(result.status, TaskStatus.DONE)
            self.assertTrue(result.nodes[-1].output["timed_out"])

    def test_health_report_is_ok_for_new_workspace(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            store = WorkspaceStore(temp_dir)

            report = run_health_checks(store)

            self.assertTrue(report.ok)
            self.assertTrue(all("name" in check for check in [item.to_dict() for item in report.checks]))

    def test_service_api_runs_task(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            service = AiOsService.for_workspace(temp_dir)

            result = service.run("run python print('service-ok')")

            self.assertIs(result.status, TaskStatus.DONE)
            self.assertEqual(result.nodes[-1].output["stdout"].strip(), "service-ok")

    def test_cli_json_output_is_machine_readable(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            output = StringIO()
            with redirect_stdout(output):
                code = main(["--workspace", temp_dir, "--json", "plan", "run python print(1)"])

            self.assertEqual(code, 0)
            self.assertEqual(__import__("json").loads(output.getvalue())["status"], "planned")

    def test_cli_health_command(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            output = StringIO()
            with redirect_stdout(output):
                code = main(["--workspace", temp_dir, "--json", "health"])

            self.assertEqual(code, 0)
            self.assertTrue(__import__("json").loads(output.getvalue())["ok"])

    def test_safe_path_rejects_workspace_escape(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            store = WorkspaceStore(temp_dir)

            with self.assertRaises(WorkspaceError):
                store.safe_path("..", "outside.txt")

    def test_approving_node_that_does_not_need_approval_fails(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            store = WorkspaceStore(temp_dir)
            result = TaskGraphEngine(store).run(Planner().plan("run python print(1)"))

            with self.assertRaises(ApprovalError):
                store.approve_node(result.id, result.nodes[0].id)

    def test_unsupported_workspace_schema_fails_fast(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            root.mkdir(exist_ok=True)
            (root / "manifest.json").write_text('{"schema_version": 999}', encoding="utf-8")

            with self.assertRaises(WorkspaceError):
                WorkspaceStore(root)


if __name__ == "__main__":
    unittest.main()
