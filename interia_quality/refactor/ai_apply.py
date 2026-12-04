"""Apply exact, non-overlapping edits from a local AI response."""

import json
import re
from collections import defaultdict
from itertools import accumulate
from pathlib import Path

from ._files import project_file, replace_file

AI_RESPONSE_PATH = Path("ai_response.json")


def load_ai_response() -> dict:
    response = json.loads(AI_RESPONSE_PATH.read_text(encoding="utf-8"))
    if not isinstance(response, dict) or not isinstance(response.get("edits", []), list):
        raise ValueError("The AI response must have an edits array")
    return response


def _get_location_lines(edit: dict) -> tuple[int, int]:
    location = edit.get("location")
    if isinstance(location, dict):
        values = [location.get("start_line"), location.get("end_line")]
    elif isinstance(location, str):
        values = re.findall(r"\d+", location)
    else:
        raise ValueError("Missing edit location")
    if len(values) != 2 or not all(type(v) is int or (isinstance(v, str) and v.isdecimal()) for v in values):
        raise ValueError("Invalid edit line range")
    start, end = sorted(map(int, values))
    if start < 1:
        raise ValueError("Edit locations must be positive")
    return start, end


def _unique_match(source: str, snippet: str, start: int, end: int) -> int:
    first = source.find(snippet, start, end)
    if first >= 0 and source.find(snippet, first + 1, end) >= 0:
        raise ValueError("The old snippet has multiple matches")
    return first


def _proposed_edit(source: str, offsets: list[int], edit: dict):
    old, new = edit.get("old_snippet"), edit.get("new_snippet")
    if not isinstance(old, str) or not old or not isinstance(new, str) or not new:
        raise ValueError("An edit needs nonempty old and new snippets")
    if "\r\n" in source and "\n" not in source.replace("\r\n", ""):
        old = old.replace("\r\n", "\n").replace("\n", "\r\n")
        new = new.replace("\r\n", "\n").replace("\n", "\r\n")
    start, end = _get_location_lines(edit)
    if end >= len(offsets):
        raise ValueError("Edit location outside the file")
    left = offsets[max(start - 4, 0)]
    right = offsets[min(end + 3, len(offsets) - 1)]
    pos = _unique_match(source, old, left, right)
    if pos < 0:
        pos = _unique_match(source, old, 0, len(source))
    if pos < 0:
        print("ℹ️ Edit skipped because its original snippet has changed.")
        return None
    if source.startswith(new, pos) and new.startswith(old):
        return None
    return pos, pos + len(old), new


def apply_edits_for_file(path: Path, file_edits: list[dict]) -> bool:
    original = path.read_bytes()
    source = original.decode("utf-8")
    offsets = [0, *accumulate(len(line) for line in source.splitlines(keepends=True))]
    proposed = []
    for edit in file_edits:
        item = _proposed_edit(source, offsets, edit)
        if item is not None:
            proposed.append(item)

    previous = len(source)
    for start, end, new in sorted(proposed, reverse=True):
        if end > previous:
            raise ValueError("Overlapping edits for the same file")
        source = source[:start] + new + source[end:]
        previous = start
    updated = source.encode("utf-8")
    if updated != original:
        if path.suffix == ".py":
            compile(source, str(path), "exec")
        replace_file(path, original, updated, backup=True)
        return True
    return False


def apply_all_edits(data: dict) -> int:
    root = Path.cwd().resolve()
    files = defaultdict(list)
    failed = False
    for edit in data.get("edits", []):
        try:
            if not isinstance(edit, dict):
                raise ValueError("Every edit must be an object")
            path = project_file(edit.get("file"), root)
            if path == root / AI_RESPONSE_PATH or path.name.endswith(".interia-ai-backup"):
                raise ValueError("The edit response and backup files are reserved")
            files[path].append(edit)
        except (OSError, RuntimeError, ValueError) as error:
            print(f"⚠️ Edit rejected: {error}")
            failed = True
    for path, edits in files.items():
        try:
            if apply_edits_for_file(path, edits):
                print(f"✅ Edits applied to {path.relative_to(root)}. Original backup retained.")
        except (SyntaxError, UnicodeError, OSError, ValueError) as error:
            print(f"⚠️ Edits rejected for {path.name}: {error}")
            failed = True
    return int(failed)


def main() -> int:
    try:
        return apply_all_edits(load_ai_response())
    except (OSError, UnicodeError, ValueError) as error:
        print(f"❌ Could not apply {AI_RESPONSE_PATH}: {error}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
