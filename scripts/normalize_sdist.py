"""Repack a generated source distribution with stable tar and gzip metadata."""
import argparse
import gzip
from pathlib import Path
import tarfile
from tempfile import NamedTemporaryFile


def normalize(archive, epoch):
    temporary = None
    try:
        with NamedTemporaryFile(dir=archive.parent, delete=False) as raw:
            temporary = Path(raw.name)
            with tarfile.open(archive, "r:gz") as source, gzip.GzipFile(
                filename="", mode="wb", fileobj=raw, mtime=epoch,
            ) as compressed, tarfile.open(fileobj=compressed, mode="w") as target:
                members = sorted(source.getmembers(), key=lambda entry: entry.name)
                if len({member.name for member in members}) != len(members):
                    raise ValueError(f"{archive} contains duplicate members")
                for member in members:
                    entry = tarfile.TarInfo(member.name)
                    entry.type = member.type
                    entry.mtime = epoch
                    entry.size = member.size
                    entry.mode = 0o755 if member.isdir() or member.mode & 0o111 else 0o644
                    if member.isdir():
                        target.addfile(entry)
                    elif member.isreg():
                        with source.extractfile(member) as content:
                            target.addfile(entry, content)
                    else:
                        raise ValueError(f"{archive} contains a non-file member: {member.name}")
        temporary.replace(archive)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--epoch", type=int, required=True)
    args = parser.parse_args()
    normalize(args.archive, args.epoch)


if __name__ == "__main__":
    main()
