"""Verified ZIP storage for Project Archive. Python 3.10+."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import stat
import tempfile
import unicodedata
import zipfile
from pathlib import Path

SCHEMA = "project-archive/0.1"
BUF = 1024 * 1024


def require(ok, message):
    if not ok:
        raise ValueError(message)


def safe(name):
    require(isinstance(name, str) and name and len(name) < 1024, "Bad path")
    for part in name.split("/"):
        require(
            part not in ("", ".", "..")
            and part == part.rstrip(" .")
            and not re.search(r'[\x00-\x1f\\:*?"<>|]', part),
            f"Unsafe path {name!r}",
        )
        require(
            not re.match(r"(?i)^(CON|NUL|PRN|AUX|LPT[1-9]|COM[1-9])(\.|$)", part),
            f"Nonportable name {name}",
        )
    return name


def portable_key(name):
    return unicodedata.normalize("NFC", safe(name)).casefold()


def plain(path):
    st = path.lstat()
    require(
        not stat.S_ISLNK(st.st_mode)
        and not getattr(st, "st_file_attributes", 0) & 1024,
        f"Link or reparse point: {path}",
    )
    return st


def resolve_file(root, name):
    plain(root)
    p = root
    for part in safe(name).split("/"):
        p = p / part
        st = plain(p)
    require(stat.S_ISREG(st.st_mode), f"Not a regular file: {name}")
    return p


def digest(stream, dst=None):
    h = hashlib.sha256()
    for chunk in iter(lambda: stream.read(BUF), b""):
        h.update(chunk)
        if dst is not None:
            dst.write(chunk)
    return h.hexdigest()


def sha(p):
    with Path(p).open("rb") as f:
        return digest(f)


def encoded(data):
    return (
        json.dumps(data, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    ).encode("utf8")


def once(path, data):
    if path.exists():
        require(
            path.is_file() and not path.is_symlink() and path.read_bytes() == data,
            f"Conflict: {path}",
        )
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as f:
        f.write(data)


def check_names(names):
    files = {"restore-selection.json"}
    dirs = {}
    for name in names:
        key = portable_key(name)
        require(key not in files and key not in dirs, f"Name collision: {name}")
        files.add(key)
        parts = name.split("/")
        for i in range(1, len(parts)):
            d = "/".join(parts[:i])
            k = portable_key(d)
            require(
                k not in files and dirs.setdefault(k, d) == d,
                f"Directory collision: {d}",
            )


class Archive:
    def __init__(self, root, metadata):
        self.root = Path(root).resolve(strict=True)
        self.meta = metadata
        self.items = {}
        self.roots = {}

    def add(self, source, roles, dest=None, expected=None, root=None):
        name = safe(dest or source)
        folder = Path(root or self.root).resolve(strict=True)
        p = resolve_file(folder, source)
        require(
            isinstance(roles, list)
            and roles
            and all(isinstance(r, str) and r for r in roles),
            "Specify roles",
        )
        if name in self.items:
            other, old, exp = self.items[name]
            require(
                p == other and not (exp and expected and exp != expected),
                f"Conflict at {name}",
            )
            roles = roles + old
            expected = exp or expected
        self.items[name] = (p, sorted(set(roles)), expected)
        self.roots[name] = folder

    def plan(self):
        check_names(["manifest.json", "checksums.sha256", *self.items])
        return [
            {"path": n, "roles": r, "bytes": p.stat().st_size}
            for n, (p, r, _) in sorted(self.items.items())
        ]

    def pack(self, destination):
        dest = Path(destination).absolute()
        require(
            not dest.exists() and not dest.is_symlink(),
            f"Use a new snapshot path: {dest}",
        )
        sidecar = dest.with_name(dest.name + ".sha256")
        require(
            not sidecar.exists() and not sidecar.is_symlink(),
            f"Checksum already exists: {sidecar}",
        )
        files = self.plan()
        require(files, "No files selected")
        dest.parent.mkdir(parents=True, exist_ok=True)
        require(
            shutil.disk_usage(dest.parent).free
            > sum(r["bytes"] for r in files) + 8 * BUF,
            "Insufficient free space",
        )
        with tempfile.TemporaryDirectory(dir=dest.parent, prefix="building-") as td:
            tmp = Path(td) / "payload.zip"
            with zipfile.ZipFile(tmp, "w", allowZip64=True, compresslevel=4) as z:
                for i, row in enumerate(files, 1):
                    name = row["path"]
                    p, _roles, expected = self.items[name]
                    folder = self.roots[name]
                    p = resolve_file(folder, p.relative_to(folder).as_posix())
                    pre = plain(p)
                    zi = zipfile.ZipInfo(name)
                    zi.file_size = pre.st_size
                    zi.external_attr = (stat.S_IFREG | 0o644) << 16
                    if p.suffix.lower() not in (
                        ".zip",
                        ".jpg",
                        ".mp4",
                        ".png",
                        ".pdf",
                        ".npz",
                        ".blend",
                        ".exr",
                        ".gz",
                    ):
                        zi.compress_type = zipfile.ZIP_DEFLATED
                    with (
                        p.open("rb") as f,
                        z.open(zi, "w", force_zip64=zi.file_size >= (1 << 31)) as out,
                    ):
                        row["sha256"] = digest(f, out)
                    require(
                        not expected or row["sha256"] == expected.lower(),
                        f"Unmatched trusted digest {name}",
                    )
                    post = plain(p)
                    require(
                        (pre.st_size, pre.st_mtime_ns, pre.st_ino)
                        == (post.st_size, post.st_mtime_ns, post.st_ino)
                        and pre.st_size == row["bytes"],
                        f"Changed while packing: {name}",
                    )
                    if i % 150 == 0:
                        print("Packed", i, "/", len(files), flush=True)
                manifest = encoded(
                    {"schema": SCHEMA, "project": self.meta, "files": files}
                )
                sums = checksums(manifest, files)
                z.writestr(zipfile.ZipInfo("manifest.json"), manifest)
                z.writestr(zipfile.ZipInfo("checksums.sha256"), sums)
            print("Re-reading and hashing ZIP members...", flush=True)
            verify(tmp)
            outer = sha(tmp)
            # Copy by no-clobber atomic link where possible. Fall back to exclusive creation.
            try:
                os.link(tmp, dest)
            except FileExistsError:
                raise
            except OSError:
                with tmp.open("rb") as a, dest.open("xb") as b:
                    shutil.copyfileobj(a, b, BUF)
                require(sha(dest) == outer, "Disk copy mismatch")
        once(
            dest.with_name(dest.name + ".sha256"),
            (outer + "  " + dest.name + "\n").encode("utf8"),
        )
        return json.loads(manifest)


def checksums(manifest, files):
    return (
        hashlib.sha256(manifest).hexdigest()
        + "  manifest.json\n"
        + "".join(r["sha256"] + "  " + r["path"] + "\n" for r in files)
    ).encode("utf8")


def read_index(z):
    entries = z.infolist()
    check_names([zi.filename for zi in entries])
    for zi in entries:
        require(
            not zi.is_dir() and not stat.S_ISLNK(zi.external_attr >> 16),
            f"Invalid member: {zi.filename}",
        )
    for n in ["manifest.json", "checksums.sha256"]:
        require(z.getinfo(n).file_size < 64 * BUF, "Index too large")
    raw = z.read("manifest.json")
    m = json.loads(raw)
    require(m.get("schema") == SCHEMA, "Unrecognized format")
    rows = m["files"]
    check_names(["manifest.json", "checksums.sha256", *(r["path"] for r in rows)])
    require(rows and len(rows) + 2 == len(entries), "Member count mismatch")
    for r in rows:
        require(
            z.getinfo(r["path"]).file_size == r["bytes"]
            and re.fullmatch("[0-9a-f]{64}", r["sha256"])
            and isinstance(r["roles"], list),
            r["path"],
        )
    require(
        z.read("checksums.sha256") == checksums(raw, rows), "Invalid checksums list"
    )
    return m


def verify(path, dest=None, role=None):
    with zipfile.ZipFile(path) as z:
        m = read_index(z)
        rows = [r for r in m["files"] if not role or role in r["roles"]]
        require(rows, "No members for this role")
        if dest is not None:
            dest = Path(dest)
            require(
                not dest.exists() and not dest.is_symlink(),
                "Restore requires a fresh directory",
            )
            dest.mkdir(parents=True)
            require(
                shutil.disk_usage(dest).free > sum(r["bytes"] for r in rows) + 2 * BUF,
                "Insufficient free space",
            )
        for row in rows:
            name = row["path"]
            with z.open(name) as data:
                if dest is not None:
                    p = dest / name
                    p.parent.mkdir(parents=True, exist_ok=True)
                    with p.open("xb") as f:
                        got = digest(data, f)
                else:
                    got = digest(data)
            require(got == row["sha256"], f"Integrity error: {name}")
        if dest is not None:
            if role:
                once(
                    dest / "restore-selection.json",
                    encoded({"role": role, "files": rows}),
                )
            else:
                for n in ["manifest.json", "checksums.sha256"]:
                    once(dest / n, z.read(n))
        return {
            "verified_files": len(rows),
            "bytes": sum(r["bytes"] for r in rows),
            "role": role or "all",
        }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("action", choices=["verify", "restore"])
    ap.add_argument("input", type=Path)
    ap.add_argument("output", type=Path, nargs="?")
    ap.add_argument("--role")
    a = ap.parse_args()
    if a.action in ("verify", "restore"):
        require(
            (a.action == "restore") == (a.output is not None),
            "Provide a new directory only for restore",
        )
        sidecar = a.input.with_name(a.input.name + ".sha256")
        if sidecar.exists():
            require(
                sha(a.input) == sidecar.read_text(encoding="utf8").split()[0],
                "ZIP digest mismatch",
            )
        print(verify(a.input, a.output, a.role))


if __name__ == "__main__":
    main()
