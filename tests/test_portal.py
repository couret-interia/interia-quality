import http.client
import threading
import unittest
from subprocess import CompletedProcess
from unittest.mock import patch

from interia_quality.cli import _start_portal_server


class PortalTests(unittest.TestCase):
    def setUp(self):
        self.server = _start_portal_server(0)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.port = self.server.server_address[1]
        self.headers = {"Origin": f"http://127.0.0.1:{self.port}", "X-InterIA-Portal": "1"}

    def tearDown(self):
        self.server.shutdown()
        self.thread.join()
        self.server.server_close()

    def request(self, method, path, headers=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=3)
        try:
            conn.request(method, path, headers=headers or {})
            response = conn.getresponse()
            body = response.read()
            self.assertEqual(len(body), int(response.getheader("Content-Length")))
            return response.status, body.decode()
        finally:
            conn.close()

    @patch("interia_quality.cli.subprocess.run")
    def test_command_output_and_status(self, run):
        for code, expected in [(0, 200), (1, 500)]:
            run.return_value = CompletedProcess([], code, stdout="Vérification terminée.\n")
            status, text = self.request("POST", "/webcli.html?run=check", self.headers)
            self.assertEqual((status, text), (expected, run.return_value.stdout))
            self.assertEqual(run.call_args.args[0][-1], "check")

    @patch("interia_quality.cli.subprocess.run")
    def test_reads_and_invalid_requests_do_not_dispatch(self, run):
        self.assertEqual(self.request("GET", "/webcli.html")[0], 200)
        self.assertEqual(self.request("GET", "/webcli.html?run=check")[0], 405)
        self.assertEqual(self.request("POST", "/webcli.html?run=check")[0], 403)
        self.assertEqual(self.request("POST", "/webcli.html?run=unknown", self.headers)[0], 400)
        run.assert_not_called()


class InstalledBoardTests(unittest.TestCase):
    def test_force_on_package_checkout_preserves_assets(self):
        from pathlib import Path
        from interia_quality import cli
        root = Path(cli.__file__).resolve().parents[1]
        with patch("pathlib.Path.cwd", return_value=root):
            board = root / "interia_quality/board/interia_portal.html"
            before = board.read_bytes()
            self.assertEqual(cli.run_command("init-board", ["--force"]), 0)
            self.assertEqual(board.read_bytes(), before)
