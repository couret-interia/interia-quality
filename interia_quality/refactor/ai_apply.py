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

import re, json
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
    """Extract a [start_line, end_line] pair from an edit's location.

    The location may be a mapping with `start_line`/`end_line` keys or a
    string containing line numbers. The returned list is ordered so that the
    end line is always greater than or equal to the start line.
    """
    loc = edit.get("location") or {}
    lines = [0, 0]

    if isinstance(loc, dict):
        try:
            start = int(loc.get("start_line") or 0)
            end = int(loc.get("end_line") or 0)
        except (TypeError, ValueError):
            return lines
        if end < start:
            end = start
        return [start, end]

    if isinstance(loc, str):
        nums = [int(x) for x in re.findall(r'\d+', loc)]
        if len(nums) >= 2:
            lines = nums[:2]
            if lines[1] < lines[0]:
                lines[1] = lines[0]
            print(f"🔬 Snippet lines {lines} extracted from 'str' location: {loc}")
        return lines

    return lines


def _end_line(e: Dict[str, Any]) -> int:
    """Return the end line for an edit and normalise its location.

    When the `location` field is a string, this also updates the edit in
    place to use a structured mapping with `start_line` and `end_line`.

    - Helper for apply_edits_for_file to sort from bottom to top.
    - Only one Log message in _get_location_lines() by update object.
    """
    start, end = _get_location_lines(e)
    # Set missing keys
    loc = e.get("location")
    if isinstance(loc, str) or loc is None:
        e["location"] = {"start_line": start, "end_line": end}
    return end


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
    for edit in sorted(edits, key=_end_line, reverse=True):
        start, end = _get_location_lines(edit)
        old, new = edit.get("old_snippet"), edit.get("new_snippet")
        if not isinstance(old, str) or not old or not isinstance(new, str):
            raise ValueError(f"Invalid snippets in {path}")
        lines = text.splitlines(keepends=True)
        if end > len(lines):
            raise ValueError(f"Edit outside file in {path}")
        window = "".join(lines[start - 1:end])
        if window not in (old, old + "\n"):
            raise ValueError(f"Stale or ambiguous snippet in {path}:{start}-{end}")
        replacement = new
        if window.endswith("\n") and new and not new.endswith("\n"):
            replacement += "\n"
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
