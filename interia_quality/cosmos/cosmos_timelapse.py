"""
cosmos_timelapse.py — InterIA COSMOS TIMELAPSE v1

Records snapshots of the Cosmos Map over time:

- saves timestamped copies in cosmos_history/
- builds/updates cosmos_timeline.json
"""

from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime
import json
import os
from pathlib import Path

from interia_quality.reports import write_json_report
from .cosmos_map import summarize_cosmos


def load_json(path: Path):
    """Return JSON from path"""
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


@contextmanager
def history_lock(history_dir):
    """Serialize timeline writers across processes; the OS releases the lock on exit."""
    with (history_dir / ".timeline.lock").open("a+b") as lock:
        lock.seek(0)
        if os.name == "nt":
            import msvcrt

            msvcrt.locking(lock.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl

            fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        yield


def recover_timeline(timeline_path, history_dir):
    """Include saved snapshots even if publication of the index was interrupted."""
    previous = load_json(timeline_path)
    entries = previous if isinstance(previous, list) else []
    seen = {json.dumps(entry, sort_keys=True) for entry in entries}
    for path in sorted(history_dir.glob("*.json")):
        entry = load_json(path)
        if not isinstance(entry, dict) or not isinstance(entry.get("timestamp"), str):
            continue
        fingerprint = json.dumps(entry, sort_keys=True)
        if fingerprint not in seen:
            entries.append(entry)
            seen.add(fingerprint)
    return sorted(entries, key=lambda entry: str(entry.get("timestamp", "")) if isinstance(entry, dict) else "")


def record_snapshot():
    """Records snapshots of the Cosmos Map JSON over time"""
    cosmos_path = Path("cosmos_map.json")
    if not cosmos_path.exists():
        print("❌ cosmos_map.json not found — run `make cosmos-map` first.")
        return 1

    cosmos = load_json(cosmos_path)
    try:
        summary = summarize_cosmos(cosmos)
    except (KeyError, TypeError):
        print("❌ Invalid cosmos_map.json — run `cosmos-map` first.")
        return 1

    hist_dir = Path("cosmos_history")
    hist_dir.mkdir(exist_ok=True)
    timeline_path = Path("cosmos_timeline.json")
    with history_lock(hist_dir):
        prefix = datetime.now().strftime("%Y-%m-%d_%H-%M-%S.%f")
        timestamp = prefix
        suffix = 0
        while (hist_dir / f"{timestamp}.json").exists():
            suffix += 1
            timestamp = f"{prefix}-{suffix:04d}"
        snap_path = hist_dir / f"{timestamp}.json"
        write_json_report(snap_path, {"timestamp": timestamp, "cosmos": cosmos, "summary": summary})
        print(f"Snapshot saved: {snap_path}")
        write_json_report(timeline_path, recover_timeline(timeline_path, hist_dir))
    print(f"🧭 Timeline updated: cosmos_timeline.json")

    return 0


def main():
    """Main function — InterIA COSMOS TIMELAPSE"""
    return record_snapshot()

if __name__ == "__main__":
    import sys
    sys.exit(main())
