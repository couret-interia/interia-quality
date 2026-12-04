"""Loopback HTTP portal for packaged board assets and generated reports."""

import hmac
import json
import secrets
import webbrowser
from contextlib import redirect_stdout
from http import HTTPStatus
from http.server import HTTPServer, SimpleHTTPRequestHandler
from io import StringIO
from pathlib import Path

BOARD = Path("interia_quality/board")
REPORTS = {
    "ai_request.json", "ai_response.json", "bib_galaxy.json", "cosmos_map.json",
    "cosmos_map_summary.json", "cosmos_timeline.json", "interia_multiverse_3d.json",
    "latex_explorer.json", "latex_galaxy.json", "latex_galaxy_summary.json",
    "quality_report.json", "refactor_plan.json",
}
COMMANDS = (
    "check", "refactor-plan", "refactor-apply", "ai-request", "ai-prompt",
    "ai-summary", "ai-apply", "cosmos-map", "cosmos-timelapse", "latex-galaxy",
    "latex-explorer", "bib-galaxy",
)


def make_server(root: Path, run_command, port: int = 8000) -> HTTPServer:
    root = root.resolve()
    token = secrets.token_urlsafe(32)

    class Handler(SimpleHTTPRequestHandler):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=str(root), **kwargs)

        def end_headers(self):
            self.send_header("Cache-Control", "no-store")
            self.send_header("Cross-Origin-Resource-Policy", "same-origin")
            self.send_header("X-Content-Type-Options", "nosniff")
            super().end_headers()

        def valid_host(self):
            return self.headers.get("Host") == f"127.0.0.1:{self.server.server_port}"

        def json_response(self, status, data):
            body = json.dumps(data, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def send_head(self):
            if not self.valid_host():
                self.send_error(HTTPStatus.FORBIDDEN)
                return None
            try:
                path = Path(self.translate_path(self.path))
                relative = path.relative_to(root)
                allowed = (
                    relative.is_relative_to(BOARD)
                    and path.suffix in {".html", ".js", ".css", ".svg", ".png", ".ico"}
                ) or relative.as_posix() in REPORTS
                if allowed and path.resolve() == path and path.is_file():
                    return super().send_head()
            except (OSError, RuntimeError, ValueError):
                pass
            self.send_error(HTTPStatus.NOT_FOUND)
            return None

        def do_GET(self):
            if self.path == "/api/session" and self.valid_host():
                self.json_response(HTTPStatus.OK, {"token": token, "commands": COMMANDS})
                return
            super().do_GET()

        def do_POST(self):
            if self.path != "/api/command":
                self.send_error(HTTPStatus.NOT_FOUND)
                return
            origin = f"http://127.0.0.1:{self.server.server_port}"
            supplied = self.headers.get("X-InterIA-Token", "")
            if not (
                self.valid_host()
                and self.headers.get("Origin") == origin
                and supplied.isascii()
                and hmac.compare_digest(supplied, token)
            ):
                self.send_error(HTTPStatus.FORBIDDEN)
                return

            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= 512 or self.headers.get_content_type() != "application/json":
                    raise ValueError("Invalid request body")
                command = json.loads(self.rfile.read(length)).get("command")
            except (UnicodeError, ValueError, AttributeError):
                self.send_error(HTTPStatus.BAD_REQUEST)
                return
            if command not in COMMANDS:
                self.send_error(HTTPStatus.BAD_REQUEST)
                return

            output = StringIO()
            try:
                with redirect_stdout(output):
                    status = run_command(command, []) or 0
            except Exception:
                self.log_error("InterIA command %s failed", command)
                self.json_response(HTTPStatus.INTERNAL_SERVER_ERROR, {"exit_code": 1, "output": ""})
                return
            self.json_response(HTTPStatus.OK, {"exit_code": status, "output": output.getvalue()})

    return HTTPServer(("127.0.0.1", port), Handler)


def run_portal(run_command, root: Path) -> int:
    if not (root / BOARD / "interia_portal.html").is_file():
        print("❌ Board missing. Run interia-quality init-board in this project.")
        return 1
    try:
        server = make_server(root, run_command)
    except OSError as error:
        print(f"❌ Could not start the portal: {error}")
        return 1

    url = f"http://127.0.0.1:{server.server_port}/{BOARD.as_posix()}/interia_portal.html"
    print(f"🌐 {url}")
    try:
        with server:
            webbrowser.open(url)
            server.serve_forever()
    except KeyboardInterrupt:
        print("🛑 Stopping the portal.")
    return 0
