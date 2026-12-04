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

import sys
from pathlib import Path
from tempfile import TemporaryDirectory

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

def _run_portal() -> int:
    from .portal import run_portal

    return run_portal(run_command, Path.cwd())


def _copy_board_tree(force: bool = False) -> int:
    """Install the packaged board, replacing the existing copy with --force."""
    target = Path.cwd() / "interia_quality" / "board"
    source = resources.files("interia_quality") / "board"
    if not source.is_dir():
        print("❌ Board assets are missing from the installed package.")
        return 1
    if isinstance(source, Path) and source.resolve() == target.resolve():
        print("ℹ️ The board is already available in this checkout.")
        return 0
    if target.is_symlink() or target.parent.is_symlink():
        print("❌ Board installation requires a regular destination directory.")
        return 1
    if target.exists() and not (force and target.is_dir()):
        print(f"⚠️ Existing destination: {target}. Use init-board --force to replace a board directory.")
        return 1

    def copy_assets(src, dst: Path) -> None:
        dst.mkdir()
        for item in src.iterdir():
            if item.is_dir():
                copy_assets(item, dst / item.name)
            else:
                (dst / item.name).write_bytes(item.read_bytes())

    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=target.parent) as tmp:
            stage, previous = Path(tmp) / "new", Path(tmp) / "previous"
            copy_assets(source, stage)
            if target.exists():
                if not force:
                    print(f"⚠️ Destination appeared during installation: {target}")
                    return 1
                target.rename(previous)
            try:
                stage.rename(target)
            except OSError:
                if previous.exists():
                    previous.rename(target)
                raise
    except OSError as error:
        print(f"❌ Board installation failed: {error}")
        return 1
    print(f"✅ Board copied to {target}")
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
        force = "--force" in extra_args or "-f" in extra_args
        return _copy_board_tree(force=force)

    func = commands.get(cmd)

    if func:
        return func()

    print(f"❌ Unknown command: {cmd!r}")
    print("Use `interia-quality --help` for available commands.")
    return 1


def main() -> int:
    """Entry point for the `interia-quality` script."""
    args = sys.argv[1:]

    # no args → run quality engine
    if not args:
        return _run_quality_engine()

    cmd = args[0]
    extra = args[1:]
    return run_command(cmd, extra)

if __name__ == "__main__":
    raise SystemExit(main())
