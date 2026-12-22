"""List names and sizes only for the roots explicitly listed in a private case."""

import json
import os
import sys
from pathlib import Path

from archive import plain, safe
from review import Review


def collect(roots):
    def walk(alias, root, folder):
        try:
            plain(folder)
            entries = sorted(os.scandir(folder), key=lambda item: item.name)
        except (OSError, ValueError) as e:
            yield {
                "root": alias,
                "path": folder.relative_to(root).as_posix(),
                "status": "blocked",
                "reason": str(e),
            }
            return
        for entry in entries:
            p = Path(entry.path)
            name = p.relative_to(root).as_posix()
            row = {"root": alias, "path": name}
            if entry.name.lower() in {
                ".git",
                ".ssh",
                ".aws",
                ".gnupg",
                ".venv",
                "node_modules",
                "__pycache__",
            } or entry.name.lower().startswith(".env"):
                yield {**row, "status": "excluded"}
                continue
            try:
                safe(name)
                st = plain(p)
                if entry.is_dir(follow_symlinks=False):
                    yield from walk(alias, root, p)
                elif entry.is_file(follow_symlinks=False):
                    yield {
                        **row,
                        "status": "found",
                        "bytes": st.st_size,
                        "links": st.st_nlink,
                    }
                else:
                    yield {**row, "status": "special"}
            except (ValueError, OSError) as e:
                yield {**row, "status": "blocked", "reason": str(e)}

    for alias, root in roots.items():
        yield from walk(alias, root, root)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Usage: collect.py CASE_DIR")
    for row in collect(Review(sys.argv[1]).roots):
        print(json.dumps(row, ensure_ascii=False))
