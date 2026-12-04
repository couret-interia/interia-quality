"""
ai_apply.py

InterIA Quality v4 – AI Apply

Apply edits described in ai_response.json to the local files.

Each edit is expected to have the following structure:

{
  "file": "path/to/file.py",
  "kind": "python_function_refactor",
  "location": {"start_line": 10, "end_line": 42},
  "old_snippet": "the \"\\nold\" \n# code...",
  "new_snippet": "The \"\\nNew\" \n# code...",
  "rationale": "why this is better"
}

Safety rules:
- If ai_response.json is missing or malformed, no changes are applied.
- All edits must match their exact original line range before any write.
- Unsafe paths, overlapping edits and invalid Python are rejected.
- For each modified file, a backup copy is created once:
  <filename>.interia-ai-backup
"""

from __future__ import annotations

import json
import io
from pathlib import Path
from .safe_files import project_file, replace_file, validate_content
from typing import Any, Dict, List

AI_RESPONSE_PATH = Path("ai_response.json")

def load_ai_response() -> Dict[str, Any]:
    """Load ai_response.json or raise JSONDecodeError, FileNotFoundError if missing."""
    if not AI_RESPONSE_PATH.exists():
        raise FileNotFoundError(
            f"{AI_RESPONSE_PATH} not found. "
            "You must create it from an external AI using ai_request.json."
        )
    try:
        return json.loads(AI_RESPONSE_PATH.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise FileNotFoundError(
            f"{AI_RESPONSE_PATH} JSON decoding failed: {e}. \n---\n"
            "💡 Load ai_response.json in 🔑 JSON Tool: http://127.0.0.1:8000/interia_quality/board/ai_preview.html#tools\n"
            "🧩 When AI say like full implementation of old snip or not provided, copy snippet line from request/plan to old_snippet in ai_response.json\n"
            "🧪 You must verify if the double quotes `\"` bein escaped like this: \n "
            "\"snippets\": \"\\\"\\\"\\\"docstr\\\"\\\"\\\"\\nsame=\\\"think\\\"\\n#in code.\","
        )


def _get_location_lines(edit: dict) -> list[int]:
    """Require exact, ordered integer line numbers from the response schema."""
    loc = edit.get("location")
    if not isinstance(loc, dict):
        raise ValueError("location must contain integer start_line and end_line")
    start, end = loc.get("start_line"), loc.get("end_line")
    if type(start) is not int or type(end) is not int or start < 1 or end < start:
        raise ValueError("location must contain positive, ordered integer line numbers")
    return [start, end]


def _prepare_edits(path, edits):
    original = path.read_bytes().decode("utf-8")
    ranges = []
    for edit in edits:
        start, end = _get_location_lines(edit)
        if start < 1 or end < start:
            raise ValueError(f"Invalid edit location in {path}")
        if any(not (end < a or b < start) for a, b in ranges):
            raise ValueError(f"Overlapping edits in {path}")
        ranges.append((start, end))
    text = original
    for edit in sorted(edits, key=lambda e: _get_location_lines(e)[1], reverse=True):
        start, end = _get_location_lines(edit)
        old, new = edit.get("old_snippet"), edit.get("new_snippet")
        if not isinstance(old, str) or not old or not isinstance(new, str):
            raise ValueError(f"Invalid snippets in {path}")
        lines = io.StringIO(text, newline='').readlines()
        if end > len(lines):
            raise ValueError(f"Edit outside file in {path}")
        window = "".join(lines[start - 1:end])
        ending = "\r\n" if window.endswith("\r\n") else window[-1:] if window.endswith(("\n", "\r")) else ""
        if old != window and (not ending or old + ending != window):
            raise ValueError(f"Stale or ambiguous snippet in {path}:{start}-{end}")
        replacement = new
        if ending and new and not new.endswith(("\n", "\r")):
            replacement += ending
        text = "".join(lines[:start - 1]) + replacement + "".join(lines[end:])
    validate_content(path, text)
    return original, text


def apply_edits_for_file(path: Path, file_edits: List[Dict[str, Any]]) -> bool:
    path = project_file(path)
    original, text = _prepare_edits(path, file_edits)
    if text == original:
        return False
    replace_file(path, original, text, ".interia-ai-backup")
    return True


def apply_all_edits(data: Dict[str, Any]) -> None:
    """Validate the entire response before writing; replace each file atomically."""
    if not isinstance(data, dict) or not isinstance(data.get("edits", []), list):
        raise ValueError("Expected an object containing an edits list")
    grouped = {}
    for edit in data.get("edits", []):
        if not isinstance(edit, dict) or not isinstance(edit.get("file"), str):
            raise ValueError("Every edit needs a file path")
        path = project_file(edit["file"])
        grouped.setdefault(path, []).append(edit)
    prepared = [(path, *_prepare_edits(path, edits)) for path, edits in grouped.items()]
    for path, original, text in prepared:
        if text != original:
            replace_file(path, original, text, ".interia-ai-backup")
            print(f"Applied edits with a pre-write backup: {path}")


def main() -> int:
    """CLI entry to apply AI-suggested edits from ai_response.json."""
    try:
        data = load_ai_response()
        apply_all_edits(data)
    except (OSError, ValueError, SyntaxError, TypeError) as e:
        print(f"⚠️  {e}")
        return 1

    return 0

if __name__ == "__main__":
    raise SystemExit(main())
