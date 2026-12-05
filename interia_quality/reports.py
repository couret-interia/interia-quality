"""Publish JSON reports without exposing partially written files to readers."""
import json
import os
from pathlib import Path
import stat
from tempfile import NamedTemporaryFile


def write_json_report(path, data):
    """Write strict JSON and replace the destination only after a complete write."""
    destination = Path(path)
    try:
        existing = destination.lstat()
    except FileNotFoundError:
        existing = None
    if existing is not None and not stat.S_ISREG(existing.st_mode):
        raise OSError(f"Report destination must be a regular file: {destination}")

    content = json.dumps(data, indent=2, allow_nan=False)
    temporary = None
    try:
        with NamedTemporaryFile(mode="w", encoding="utf-8", delete=False,
                                prefix=f".{destination.name}.", dir=destination.parent) as stream:
            temporary = Path(stream.name)
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        if existing is not None:
            temporary.chmod(stat.S_IMODE(existing.st_mode))
        os.replace(temporary, destination)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
