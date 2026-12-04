import ast
import http.client
import json
import os
import threading
import unittest
from contextlib import contextmanager, redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from interia_quality import cli, engine
from interia_quality.portal import BOARD, make_server
from interia_quality.refactor import ai_apply, apply
from interia_quality.refactor._files import project_file


@contextmanager
def project_directory(path):
    previous = Path.cwd()
    os.chdir(path)
    try:
        yield
    finally:
        os.chdir(previous)


class QualityRegressions(unittest.TestCase):
    def test_quality_report_status_follows_check_result(self):
        with TemporaryDirectory() as tmp, project_directory(tmp), redirect_stdout(StringIO()):
            for ok in (True, False):
                report = {"fixture": {"ok": ok}}
                with patch.object(engine, "run_all", return_value=report):
                    self.assertEqual(engine.main(), int(not ok))
                self.assertEqual(json.loads(Path("quality_report.json").read_text()), report)

    def test_installed_board_and_explicit_replacement(self):
        with TemporaryDirectory() as tmp, project_directory(tmp), redirect_stdout(StringIO()):
            self.assertEqual(cli.run_command("init-board", []), 0)
            self.assertTrue((BOARD / "interia_portal.html").is_file())
            self.assertEqual(cli.run_command("init-board", []), 1)
            self.assertEqual(cli.run_command("init-board", ["--force"]), 0)

    def test_multiline_docstring_insertion_keeps_nested_decorator(self):
        with TemporaryDirectory() as tmp, project_directory(tmp), redirect_stdout(StringIO()):
            path = Path("example.py")
            path.write_text(
                "def total(\n    a: int,\n    b: int,\n):\n"
                "    @staticmethod\n    def helper():\n        return a + b\n"
                "    return helper()\n",
                encoding="utf-8",
            )
            plan = {"python": [
                {"type": "missing_docstring", "file": str(path.resolve()), "function": "total", "lines": [1, 8]},
                {"type": "missing_docstring", "file": str(path.resolve()), "function": "helper", "lines": [6, 7]},
            ]}
            self.assertEqual(apply.apply_docstring_suggestions(plan), 0)
            outer = ast.parse(path.read_text(encoding="utf-8")).body[0]
            self.assertTrue(ast.get_docstring(outer))
            self.assertTrue(ast.get_docstring(outer.body[1]))
            self.assertEqual(len(outer.body[1].decorator_list), 1)

    def test_ai_edits_keep_original_backup_and_reject_invalid_python(self):
        with TemporaryDirectory() as tmp, project_directory(tmp), redirect_stdout(StringIO()):
            path = Path("module.py")
            path.write_bytes(b"value = 1\r\n")
            edit = {"file": str(path), "location": {"start_line": 1, "end_line": 1}, "old_snippet": "value = 1\n"}
            self.assertEqual(ai_apply.apply_all_edits({"edits": [{**edit, "new_snippet": "value = 2\n"}]}), 0)
            self.assertEqual(path.read_bytes(), b"value = 2\r\n")
            backup = Path("module.py.interia-ai-backup")
            self.assertEqual(backup.read_bytes(), b"value = 1\r\n")
            broken = {**edit, "old_snippet": "value = 2\n", "new_snippet": "value =\n"}
            self.assertEqual(ai_apply.apply_all_edits({"edits": [broken]}), 1)
            self.assertEqual(path.read_bytes(), b"value = 2\r\n")
            self.assertEqual(backup.read_bytes(), b"value = 1\r\n")

    def test_project_boundary_uses_resolved_paths(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            project = root / "project"
            project.mkdir()
            inside = project / "example.txt"
            outside = root / "other.txt"
            inside.touch()
            outside.touch()
            self.assertEqual(project_file(str(inside), project), inside)
            with self.assertRaises(ValueError):
                project_file(str(outside), project)

    def test_portal_serves_board_and_runs_authenticated_post(self):
        with TemporaryDirectory() as tmp:
            project = Path(tmp)
            (project / BOARD).mkdir(parents=True)
            page = BOARD / "interia_portal.html"
            (project / page).write_text("<p>Board</p>", encoding="utf-8")
            (project / "other.txt").write_text("Project material", encoding="utf-8")
            seen = []

            def command(name, args):
                seen.append((name, args))
                print("héllo")
                return 1

            with make_server(project, command, port=0) as server:
                thread = threading.Thread(target=server.serve_forever)
                thread.start()
                connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=5)

                def request(method, path, body=None, headers=None):
                    connection.request(method, path, body, headers or {})
                    response = connection.getresponse()
                    return response.status, response.read()

                try:
                    origin = f"http://127.0.0.1:{server.server_port}"
                    self.assertEqual(request("GET", "/" + page.as_posix())[0], 200)
                    self.assertEqual(request("GET", "/other.txt")[0], 404)
                    status, payload = request("GET", "/api/session")
                    self.assertEqual(status, 200)
                    token = json.loads(payload)["token"]
                    data = json.dumps({"command": "check"})
                    headers = {"Content-Type": "application/json", "Origin": origin}
                    self.assertEqual(request("POST", "/api/command", data, headers)[0], 403)
                    headers["X-InterIA-Token"] = token
                    status, payload = request("POST", "/api/command", data, headers)
                    self.assertEqual(status, 200)
                    self.assertEqual(json.loads(payload), {"exit_code": 1, "output": "héllo\n"})
                    self.assertEqual(seen, [("check", [])])
                finally:
                    connection.close()
                    server.shutdown()
                    thread.join(timeout=5)


if __name__ == "__main__":
    unittest.main()
