"""Confine edits to regular project files and replace only validated content."""
import os
import stat
import tempfile
from pathlib import Path


def project_file(name):
    root = Path.cwd().resolve()
    relative = Path(name)
    if relative.is_absolute() or '..' in relative.parts or '.git' in relative.parts:
        raise ValueError(f'Unsafe project path: {name}')
    path = root / relative
    if any(p.is_symlink() for p in (path, *path.parents) if p != root):
        raise ValueError(f'Symlink paths are not editable: {name}')
    if not path.resolve().is_relative_to(root) or not path.is_file():
        raise ValueError(f'Expected an existing project file: {name}')
    return path


def validate_content(path, text):
    if path.suffix == '.py':
        compile(text, str(path), 'exec')


def replace_file(path, original, text, backup_suffix):
    """Preserve the first backup, then atomically replace one unchanged file."""
    path = project_file(path.relative_to(Path.cwd().resolve()))
    validate_content(path, text)
    source_stat = path.stat()
    if path.read_bytes().decode('utf-8') != original:
        raise ValueError(f'File changed during preparation: {path}')
    backup = path.with_name(path.name + backup_suffix)
    if backup.is_symlink() or (backup.exists() and not backup.is_file()):
        raise ValueError(f'Refusing symlink backup: {backup}')
    # Publish only a fully written backup, without replacing an earlier one.
    # A failed write/fsync must not leave a partial recovery point behind.
    if not backup.exists():
        backup_fd, backup_temporary = tempfile.mkstemp(prefix='.' + backup.name, dir=path.parent)
        try:
            with os.fdopen(backup_fd, 'w', encoding='utf-8', newline='') as stream:
                stream.write(original)
                stream.flush()
                os.fsync(stream.fileno())
            # link is atomic and refuses an existing destination, including a
            # symlink created since the check above. Failure aborts the edit.
            os.link(backup_temporary, backup)
        finally:
            os.unlink(backup_temporary)
    fd, temporary = tempfile.mkstemp(prefix='.' + path.name, dir=path.parent)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8', newline='') as stream:
            stream.write(text)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temporary, stat.S_IMODE(source_stat.st_mode))
        # Staging and flushing can take time. Do not overwrite an editor's
        # changes made since the initial check, or follow a replaced path.
        # This is a final precondition check, not an atomic compare-and-swap.
        path = project_file(path.relative_to(Path.cwd().resolve()))
        current_stat = path.stat()
        identity = ('st_dev', 'st_ino', 'st_size', 'st_mode', 'st_mtime_ns', 'st_ctime_ns')
        if (any(getattr(current_stat, key) != getattr(source_stat, key) for key in identity)
                or path.read_bytes().decode('utf-8') != original):
            raise ValueError(f'File changed during preparation: {path}')
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
