#!/usr/bin/env python3
"""
cli.py — InterIA Quality Pack v4 CLI

This module exposes the `interia-quality` command via pyproject.toml.

Usage examples:
    interia-quality
    interia-quality refactor-plan
    interia-quality ai-request
    interia-quality cosmos-map
    interia-quality init-board
"""

from __future__ import annotations

from io import TextIOWrapper
import os
import shutil
import sys
import tempfile
from pathlib import Path

import importlib.resources as resources

def _run_quality_engine() -> int:
    """Run the main quality engine (equivalent to `make quality`)."""
    from . import engine
    return engine.main()


def _run_refactor_plan() -> int:
    """Build the refactor plan (refactor_plan.json + .md)."""
    from .refactor import plan
    return plan.main()


def _run_refactor_apply() -> int:
    """Apply safe refactors from refactor_plan.json."""
    from .refactor import apply
    return apply.main()


def _run_ai_request() -> int:
    """Build ai_request.json from refactor_plan.json."""
    from .refactor import ai_bridge
    return ai_bridge.main_build()


def _run_ai_prompt() -> int:
    """Build ai_prompt.txt from ai_request.json (and refactor plan if needed)."""
    from .refactor import ai_bridge
    return ai_bridge.main_prompt()


def _run_ai_summary() -> int:
    """Summarize ai_response.json."""
    from .refactor import ai_bridge
    return ai_bridge.main_summary()


def _run_ai_apply() -> int:
    """Apply AI edits from ai_response.json."""
    from .refactor import ai_apply
    return ai_apply.main()


def _run_cosmos_map() -> int:
    """Build cosmos_map.json and cosmos_map_summary.json."""
    from .cosmos import cosmos_map
    return cosmos_map.main()


def _run_cosmos_timelapse() -> int:
    """Record a snapshot into cosmos_history and update cosmos_timeline.json."""
    from .cosmos import cosmos_timelapse
    return cosmos_timelapse.main()


def _run_latex_explorer() -> int:
    """Build LaTeX Explorer galaxy from all .tex files."""
    from .galaxy import latex_explorer
    return latex_explorer.main()


def _run_latex_galaxy() -> int:
    """Build LaTeX galaxy (latex_galaxy.json) from all .tex files."""
    from .doctor import latex_galaxy
    return latex_galaxy.main()


def _run_bib_galaxy() -> int:
    """Build BibTeX galaxy (bib_galaxy.json) from all .bib + .tex files."""
    from .galaxy import bibtex_galaxy
    return bibtex_galaxy.main()

import http.server
import socketserver
import threading
import webbrowser
import time
from contextlib import suppress


class _PortalRequestHandler(http.server.SimpleHTTPRequestHandler):
    """Read-only portal: packaged assets and explicitly named project reports."""

    REPORTS = frozenset({
        "quality_report.json", "refactor_plan.json", "ai_request.json",
        "ai_response.json", "cosmos_map.json", "cosmos_map_summary.json",
        "cosmos_timeline.json", "latex_galaxy.json", "bib_galaxy.json",
        "latex_explorer.json", "latex_galaxy_summary.json",
        "interia_multiverse_map.json", "interia_multiverse_matrix.json",
        "interia_multiverse_gravity.json", "interia_multiverse_3d.json",
        "interia_multiverse_bridges.json",
    })

    def end_headers(self):
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def _allowed(self):
        from urllib.parse import urlsplit, unquote
        parsed = urlsplit(self.path)
        host = self.headers.get("Host", "")
        expected = "127.0.0.1:" + str(self.server.server_address[1])
        if host != expected or self.headers.get("Origin") not in (None, "http://" + expected):
            self.send_error(403)
            return False
        if parsed.query:
            self.send_error(405, "Read-only portal; run commands in the terminal")
            return False
        name = unquote(parsed.path).lstrip("/")
        if ".." in Path(name).parts or "\\" in name:
            self.send_error(404)
            return False
        project = Path(self.directory).resolve()
        prefix = "interia_quality/board/"
        if name.startswith(prefix):
            # Serve trusted installed assets, never arbitrary project HTML.
            root = Path(__file__).parent / "board"
            candidate = root / name[len(prefix):]
        elif name in self.REPORTS:
            root = project
            candidate = project / name
        else:
            self.send_error(404)
            return False
        if candidate.is_symlink() or not candidate.resolve().is_relative_to(root.resolve()) or not candidate.is_file():
            self.send_error(404)
            return False
        self._asset_path = str(candidate)
        return True

    def translate_path(self, path):
        return self._asset_path

    def do_GET(self):
        if self._allowed():
            super().do_GET()

    def do_HEAD(self):
        if self._allowed():
            super().do_HEAD()

    def do_POST(self):
        self.send_error(405, "Read-only portal; run commands in the terminal")


def _start_portal_server(port: int) -> socketserver.TCPServer:
    """Bind a read-only portal to loopback, capturing the project directory."""
    from functools import partial
    handler = partial(_PortalRequestHandler, directory=str(Path.cwd()))
    return socketserver.TCPServer(("127.0.0.1", port), handler)


def _open_portal_url(url: str) -> None:
    """Open the portal URL in the default browser with a fallback message."""
    try:
        webbrowser.open(url)
    except Exception:
        print(f"ℹ️  Please open {url} in your browser.")


def _run_server_loop(httpd: socketserver.TCPServer) -> None:
    """Run the HTTP server in a background daemon thread."""

    def serve() -> None:
        """Run the HTTP server until it is stopped.

        Any exception raised by the underlying server loop is suppressed so that
        the CLI does not crash on transient server errors.
        """
        with suppress(Exception):
            httpd.serve_forever()

    thread = threading.Thread(target=serve, daemon=True)
    thread.start()


def _wait_for_server_shutdown(httpd: socketserver.TCPServer) -> None:
    """Block until Ctrl+C is pressed, then shut down the server."""
    print("👉 Press Ctrl+C in this terminal to stop the server.")
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("🛑 Stopping server...")
        httpd.shutdown()
        httpd.server_close()


def _run_portal() -> int:
    """
    Start a local HTTP server and open the InterIA board portal.

    - Serves board assets and named reports on http://127.0.0.1:8765
    - Opens interia_quality/board/interia_portal.html in the default browser
    - Runs until Ctrl+C
    """
    port = 8765
    url = f"http://127.0.0.1:{port}/interia_quality/board/interia_portal.html"

    try:
        httpd = _start_portal_server(port)
    except OSError as exc:
        print(f"Unable to start portal: {exc}")
        return 1

    _run_server_loop(httpd)

    print(f"🌐 Local server started on http://127.0.0.1:{port}")
    print(f"📡 Opening portal: {url}")
    _open_portal_url(url)

    _wait_for_server_shutdown(httpd)
    return 0


def _copy_board_tree(force: bool = False) -> int:
    """
    Copy the installed `interia_quality/board` into the current repository.

    Target layout:
        ./interia_quality/board/...

    This is useful when the package was installed via pip and we want the
    HTML/CSS/JS locally in a repo.

    Copy completely before replacing an existing board. Restore the previous
    directory if publication fails; keep it recoverable if restoration fails.
    """
    target_root = Path.cwd() / "interia_quality" / "board"

    board_root = resources.files("interia_quality") / "board"
    if not board_root.is_dir():
        print("Board assets are missing from the installed package.")
        return 1
    if any(p.is_symlink() for p in (target_root, target_root.parent)):
        print("Refusing a symlink board destination.")
        return 1
    if isinstance(board_root, Path) and target_root.resolve() == board_root.resolve():
        print("Board assets are already available in this source checkout.")
        return 0
    if target_root.exists():
        if not target_root.is_dir():
            print("Refusing a board destination that is not a directory.")
            return 1
        if not force:
            print("Board already exists. Use init-board --force to replace it.")
            return 1

    def copy_traversable(src, dst: Path) -> None:
        """Recursively copy a Traversable tree into a local filesystem directory."""
        dst.mkdir(parents=True, exist_ok=True)
        for entry in src.iterdir():
            if entry.is_dir():
                copy_traversable(entry, dst / entry.name)
            else:
                (dst / entry.name).write_bytes(entry.read_bytes())

    staging = None
    installed = False
    try:
        target_root.parent.mkdir(parents=True, exist_ok=True)
        staging = Path(tempfile.mkdtemp(prefix=".interia-board-", dir=target_root.parent))
        prepared, previous = staging / "prepared", staging / "previous"
        print(f"📁 Copying board assets into {target_root}")
        copy_traversable(board_root, prepared)
        # Recheck after the copy; a new destination must not be overwritten
        # without --force, and symlinks are never valid destinations.
        if any(p.is_symlink() for p in (target_root, target_root.parent)):
            raise OSError("Board destination became a symlink during preparation")
        if target_root.exists():
            if not force or not target_root.is_dir():
                raise OSError("Board destination changed during preparation")
            os.replace(target_root, previous)
        try:
            os.replace(prepared, target_root)
            installed = True
        except BaseException:
            if previous.exists():
                try:
                    os.replace(previous, target_root)
                except OSError as exc:
                    print(f"Previous board retained at {previous}; restoration failed: {exc}")
            raise
    except OSError as exc:
        print(f"Unable to install board: {exc}")
        return 1
    finally:
        # Never delete the only recovery copy after a failed publication.
        if staging is not None and (installed or not (staging / "previous").exists()):
            try:
                shutil.rmtree(staging)
            except OSError as exc:
                print(f"Temporary board files retained at {staging}: {exc}")
    print("✅ Board copied. You can now open files under interia_quality/board/ in this repo.")
    return 0


def print_help() -> int:
    """Print CLI help."""
    prog = Path(sys.argv[0]).name
    print("InterIA Quality Pack v4 — CLI")
    print(f"Usage: {prog} [command]")
    print("")
    print("Core commands (CLI):")
    print("  (no command)        Run quality engine (default)")
    print("  check               Run quality engine")
    print("  refactor-plan       Build refactor plan")
    print("  refactor-apply      Apply safe refactors")
    print("  ai-request          Build ai_request.json from refactor_plan.json")
    print("  ai-prompt           Build ai_prompt.txt (LLM-ready prompt)")
    print("  ai-summary          Summarize ai_response.json")
    print("  ai-apply            Apply AI edits")
    print("  cosmos-map          Build cosmos_map.json + summary")
    print("  cosmos-timelapse    Append a snapshot to cosmos_history + timeline")
    print("  latex-galaxy        Build LaTeX galaxy")
    print("  latex-explorer      Build LaTeX Explorer galaxy")
    print("  bib-galaxy          Build BibTeX galaxy")
    print("  init-board          Copy board HTML/CSS/JS into ./interia_quality/board")
    print("                      (use `init-board --force` to overwrite)")
    print("  portal              Start a local server and open the InterIA Portal")
    print("")
    print("Advanced features (via Makefile in the full pack):")
    print("  multiverse-*        Multiverse mapping, gravity, bridges, 3D explorer")
    print("  *-html              Serve local HTTP and open board visualisations")
    print("  portal-*            Portal launcher (board HTML entry point)")
    print("")
    print("The CLI acts on the current working directory.")
    return 0


def run_command(cmd: str, extra_args: list[str]) -> int:
    """
    Execute the corresponding function for the given command.
    """
    commands = {
        "-h": print_help,
        "--help": print_help,
        "help": print_help,
        "check": _run_quality_engine,
        "quality": _run_quality_engine,
        "refactor-plan": _run_refactor_plan,
        "refactor-apply": _run_refactor_apply,
        "ai-request": _run_ai_request,
        "ai-prompt": _run_ai_prompt,
        "ai-summary": _run_ai_summary,
        "ai-apply": _run_ai_apply,
        "cosmos-map": _run_cosmos_map,
        "cosmos-timelapse": _run_cosmos_timelapse,
        "latex-galaxy": _run_latex_galaxy,
        "bib-galaxy": _run_bib_galaxy,
        "latex-explorer": _run_latex_explorer,
        "portal": _run_portal,
    }

    # Special handling for init-board (supports --force)
    if cmd == "init-board":
        if any(arg not in ("--force", "-f") for arg in extra_args):
            print("Unknown init-board option. Supported option: --force")
            return 1
        force = "--force" in extra_args or "-f" in extra_args
        return _copy_board_tree(force=force)

    if extra_args:
        print(f"Unexpected arguments for {cmd!r}: {extra_args!r}")
        return 1

    func = commands.get(cmd)

    if func:
        return func()

    print(f"❌ Unknown command: {cmd!r}")
    print("Use `interia-quality --help` for available commands.")
    return 1


def main() -> int:
    """Entry point for the `interia-quality` script."""
    # Redirected Windows output can use a legacy code page. Keep diagnostics
    # and command exit codes available when that encoding lacks a character.
    if isinstance(sys.stdout, TextIOWrapper) and sys.stdout.errors in {"strict", "surrogateescape"}:
        sys.stdout.reconfigure(errors="backslashreplace")
    args = sys.argv[1:]

    # no args → run quality engine
    if not args:
        return _run_quality_engine()

    cmd = args[0]
    extra = args[1:]
    return run_command(cmd, extra)

if __name__ == "__main__":
    raise SystemExit(main())
