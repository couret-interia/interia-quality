"""Confine edits to regular project files and replace only validated content."""
import os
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
    if path.read_bytes().decode('utf-8') != original:
        raise ValueError(f'File changed during preparation: {path}')
    backup = path.with_name(path.name + backup_suffix)
    if backup.is_symlink() or (backup.exists() and not backup.is_file()):
        raise ValueError(f'Refusing symlink backup: {backup}')
    # Exclusive creation prevents overwriting a previous recovery point.
    if not backup.exists():
        with backup.open('x', encoding='utf-8', newline='') as stream:
            stream.write(original)
            stream.flush()
            os.fsync(stream.fileno())
    fd, temporary = tempfile.mkstemp(prefix='.' + path.name, dir=path.parent)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8', newline='') as stream:
            stream.write(text)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temporary, path.stat().st_mode)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
