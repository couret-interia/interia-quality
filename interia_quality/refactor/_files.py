"""Restrict edit targets and replace files without partial writes."""

import os
import stat
from pathlib import Path
from tempfile import NamedTemporaryFile


def project_file(value: str, root: Path) -> Path:
    if not isinstance(value, str) or not value:
        raise ValueError("Missing file path")
    path = Path(os.path.abspath(root / value))
    parts = path.relative_to(root).parts
    if ".git" in parts or path.resolve(strict=True) != path or not path.is_file():
        raise ValueError("Edit target must be a regular project file")
    return path


def replace_file(path: Path, original: bytes, updated: bytes, backup: bool = False) -> None:
    if path.read_bytes() != original:
        raise ValueError("File changed during refactoring")
    if backup:
        backup_path = path.with_suffix(path.suffix + ".interia-ai-backup")
        if backup_path.is_symlink():
            raise ValueError("The backup path is a symbolic link")
        try:
            with backup_path.open("xb") as stream:
                stream.write(original)
        except FileExistsError:
            if not backup_path.is_file():
                raise ValueError("The backup path is not a regular file")
    mode = stat.S_IMODE(path.stat().st_mode)
    with NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)
        try:
            stream.write(updated)
            stream.close()
            temporary.chmod(mode)
            if path.read_bytes() != original:
                raise ValueError("File changed during refactoring")
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)
