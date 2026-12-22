"""Local review workflow. Never deletes source files. Run in a private case directory."""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import os
import re
import tempfile
from pathlib import Path

import history
from archive import (
    Archive,
    check_names,
    encoded,
    once,
    plain,
    require,
    resolve_file,
    safe,
    sha,
    verify,
)

SCHEMA = "project-archive/review-1"
CHOICES = {
    "keep": "必须保留",
    "showcase": "展示精选",
    "archive": "收入归档",
    "regenerate": "可再生成",
    "candidate": "清理候选",
    "undecided": "待定",
}
INCLUDE = {"keep", "archive", "showcase"}
PHASES = ("docs", "plan", "cleanup")


def token(data):
    return hashlib.sha256(encoded(data)).hexdigest()


def read(p):
    return json.loads(p.read_text(encoding="utf-8-sig"))


def text(value):
    require(isinstance(value, str) and value.strip(), "Expected nonempty text")
    return value


def line(value):
    return (
        html.escape(str(value))
        .replace("|", "&#124;")
        .replace("\n", " ")
        .replace("\r", " ")
        .replace("[", "&#91;")
        .replace("]", "&#93;")
        .replace("`", "&#96;")
    )


def update(path, obj):
    if path.exists():
        plain(path)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        f.write(encoded(obj))
    os.replace(f.name, path)


def signature(path):
    st = plain(path)
    code = sha(path)
    end = plain(path)
    require(
        (st.st_size, st.st_mtime_ns, st.st_ino)
        == (end.st_size, end.st_mtime_ns, end.st_ino),
        f"Changing input {path}",
    )
    return {"bytes": st.st_size, "sha256": code}


class Review:
    def __init__(self, folder, *, history_only=False):
        self.here = Path(folder).resolve(strict=True)
        self.cfg = read(resolve_file(self.here, "case.json"))
        self.name = text(self.cfg["id"])
        self.out = self.here / "review"
        self.out.mkdir(exist_ok=True)
        plain(self.out)
        self.roots = {}
        for alias, location in ({} if history_only else self.cfg["roots"]).items():
            require(re.fullmatch(r"[a-zA-Z0-9_-]+", alias), alias)
            root = (self.here / text(location)).absolute()
            plain(root)
            root = root.resolve(strict=True)
            require(
                root.is_dir()
                and not self.here.is_relative_to(root)
                and not root.is_relative_to(self.here),
                "Keep case and sources separate",
            )
            require(
                not any(
                    root.is_relative_to(old) or old.is_relative_to(root)
                    for old in self.roots.values()
                ),
                "Overlapping roots",
            )
            self.roots[alias] = root
        require(
            self.cfg["sources"]
            and (history_only or (self.roots and self.cfg["notes"])),
            "Specify sources, roots and approved-note candidates",
        )
        for s in self.cfg["sources"]:
            text(s["ref"])
            text(s["scope"])
            require(s["access"] in ("read", "partial", "missing", "excluded"), s["ref"])
        self.markfile = self.here / "marks.json"
        self.marks = (
            read(resolve_file(self.here, "marks.json"))
            if self.markfile.exists()
            else {}
        )

    def docs(self):
        paths = self.cfg["notes"]
        check_names(paths)
        docs = {}
        for n in paths:
            require(
                n.startswith("notes/")
                and n.endswith((".md", ".txt", ".jsonl", ".json")),
                "Use UTF-8 notes/ paths",
            )
            path = resolve_file(self.here, n)
            text(path.read_text(encoding="utf-8-sig"))
            docs[n] = signature(path)
        snapshot = history.draft(self)
        return {
            **({"history": snapshot} if snapshot else {}),
            "schema": SCHEMA,
            "phase": "docs",
            "project": self.name,
            "scope": self.cfg,
            "files": docs,
            "roots": {k: str(v) for k, v in self.roots.items()},
        }

    def rows(self):
        rows = []
        ids = set()
        for item in read(resolve_file(self.here, "inventory.json")):
            for key in (
                "id",
                "root",
                "path",
                "stage",
                "origin",
                "purpose",
                "reason",
                "recovery",
                "suggest",
                "role",
            ):
                text(item[key])
            key = item["id"]
            require(
                re.fullmatch(r"[A-Za-z0-9_-]+", key)
                and key not in ids
                and key not in ("__proto__", "constructor", "prototype"),
                "Invalid or duplicate ID",
            )
            ids.add(key)
            require(
                item["suggest"] in CHOICES and isinstance(item["protected"], bool), key
            )
            require(re.fullmatch(r"[a-z][a-z0-9_-]*", item["role"]), key)
            require(item["root"] in self.roots, key)
            target = resolve_file(self.roots[item["root"]], item["path"])
            stat = plain(target)
            row = {
                **item,
                "file": str(target),
                "links": stat.st_nlink,
                "mtime_ns": stat.st_mtime_ns,
                "identity": str(stat.st_ino),
                **signature(target),
            }
            row["guard"] = token(row)
            m = self.marks.get(key)
            stale = m is not None and m.get("guard") != row["guard"]
            choice = "undecided" if stale else m["choice"] if m else item["suggest"]
            require(choice in CHOICES, key)
            row.update(
                stale=stale,
                choice=choice,
                marked=m is not None and not stale,
                revision=token(m),
            )
            row["eligible"] = (
                choice == "candidate"
                and row["marked"]
                and not row["protected"]
                and row["links"] == 1
                and item.get("disposable") is True
                and item.get("role") in ("cache", "validation", "intermediate")
            )
            row["dest"] = "files/" + item["root"] + "/" + safe(item["path"])
            rows.append(row)
        require(rows, "Inventory is empty")
        check_names([r["dest"] for r in rows])
        return rows

    def plan(self):
        doc = self.docs()
        self.approved(doc)
        rows = self.rows()
        require(
            not set(self.marks).difference(r["id"] for r in rows),
            "Orphaned marks. Reconcile with the owner before continuing.",
        )
        return {
            "schema": SCHEMA,
            "phase": "plan",
            "project": self.name,
            "docs": token(doc),
            **({"history": doc["history"]} if "history" in doc else {}),
            "files": rows,
            "include_bytes": sum(r["bytes"] for r in rows if r["choice"] in INCLUDE),
            "possible_bytes": sum(r["bytes"] for r in rows if r["eligible"]),
        }

    def set_marks(self, items):
        self.approved(self.docs())
        require(
            not self.markfile.exists()
            or read(resolve_file(self.here, "marks.json")) == self.marks,
            "Marks changed in another session",
        )
        by_id = {r["id"]: r for r in self.rows()}
        require(items, "No changes")
        for key, m in items.items():
            require(
                key in by_id
                and m["guard"] == by_id[key]["guard"]
                and m["revision"] == by_id[key]["revision"]
                and m["choice"] in CHOICES,
                f"Stale or invalid mark {key}",
            )
        clean = {
            key: {"choice": m["choice"], "guard": m["guard"]}
            for key, m in items.items()
        }
        update(self.markfile, {**self.marks, **clean})
        self.marks.update(clean)

    def page(self, obj):
        phase = obj["phase"]
        title = {
            "docs": "文档与收集范围",
            "plan": "归档方案和清理候选",
            "cleanup": "最终删除报告",
        }[phase]
        parts = [f"# {line(self.name)} · {title}", f"报告编号　`{token(obj)}`"]
        if phase == "docs":
            parts += ["## 来源与缺口"]
            parts += [
                f"- {s['access']} · {line(s['ref'])} · {line(s['scope'])}"
                for s in self.cfg["sources"]
            ]
            parts += ["## 请逐篇查阅正文"]
            parts += [
                f"- {line(name)} · {data['bytes']} B · {data['sha256']}"
                for name, data in sorted(obj["files"].items())
            ]
        else:
            if phase == "plan":
                parts += [
                    f"归档素材 {obj['include_bytes']:,} B，另加笔记与索引。符合初筛的清理候选 {obj['possible_bytes']:,} B。标记不构成删除授权。"
                ]
                parts += [
                    "|编号 / 阶段|相对路径|大小 B|来源及功能|理由及恢复方法|建议 → 选择|归档|清理|",
                    "|---|---|---:|---|---|---|---|---|",
                ]
            else:
                parts += [
                    f"恢复测试　{line(obj['test'])}",
                    f"包摘要　{obj['zip_sha256']}",
                    f"仅限下列 {len(obj['files'])} 个文件，共 {obj['possible_bytes']:,} B。均未进包。实际可回收空间受文件系统影响。请确认数据损失与恢复成本。",
                    "|编号|绝对路径|大小 B|来源及功能|删除理由及恢复代价|SHA-256|",
                    "|---|---|---:|---|---|---|",
                ]
            for r in obj["files"]:
                common = [
                    r["bytes"],
                    r["origin"] + " / " + r["purpose"],
                    r["reason"] + " / " + r["recovery"],
                ]
                if phase == "plan":
                    status = (
                        "过期需复核"
                        if r["stale"]
                        else "已标记"
                        if r["marked"]
                        else "建议"
                    )
                    cells = [
                        r["id"] + " / " + r["stage"],
                        r["root"] + "/" + r["path"],
                        *common,
                        CHOICES[r["suggest"]]
                        + " → "
                        + CHOICES[r["choice"]]
                        + " · "
                        + status,
                        "收入" if r["choice"] in INCLUDE else "仅本地",
                        "候选"
                        if r["eligible"]
                        else "保护"
                        if r["protected"]
                        else "不删除",
                    ]
                else:
                    cells = [r["id"], r["file"], *common, r["sha256"]]
                parts.append("|" + "|".join(line(x) for x in cells) + "|")
        if "history" in obj:
            parts.extend(
                ["", "## 私有会话与经验去向", "", *history.describe(obj["history"])]
            )
        split = 5 if phase == "cleanup" else 3
        return (
            "\n\n".join(parts[:split]) + "\n\n" + "\n".join(parts[split:]) + "\n"
        ).encode("utf8")

    def stem(self, obj):
        return self.out / (obj["phase"] + "-" + token(obj))

    def emit(self, obj):
        stem = self.stem(obj)
        once(stem.with_suffix(".json"), encoded(obj))
        once(stem.with_suffix(".md"), self.page(obj))
        return stem.with_suffix(".md")

    def approval(self, obj):
        return self.stem(obj).with_suffix(".approved.json")

    def approved(self, obj):
        p = self.approval(obj)
        require(
            p.exists(),
            f"Missing or stale {obj['phase']} approval. Review the current report.",
        )
        require(
            resolve_file(
                self.out, self.stem(obj).with_suffix(".json").name
            ).read_bytes()
            == encoded(obj)
            and resolve_file(
                self.out, self.stem(obj).with_suffix(".md").name
            ).read_bytes()
            == self.page(obj),
            "Approved report changed",
        )
        rec = read(resolve_file(self.out, p.name))
        require(
            rec["digest"] == token(obj) and text(rec["decision"]), "Invalid approval"
        )

    def approve(self, phase, digest, decision):
        require(
            phase in PHASES and re.fullmatch("[a-f0-9]{64}", digest), "Unknown approval"
        )
        p = self.out / (phase + "-" + digest + ".json")
        obj = read(resolve_file(self.out, p.name))
        require(
            obj["phase"] == phase
            and token(obj) == digest
            and resolve_file(self.out, p.with_suffix(".md").name).read_bytes()
            == self.page(obj),
            "Report changed",
        )
        fresh = (
            self.docs()
            if phase == "docs"
            else self.plan()
            if phase == "plan"
            else self.cleanup(obj["test"])
        )
        require(token(fresh) == digest, "Inputs changed since review")
        if phase == "plan":
            require(
                all(
                    not r["protected"] or r["choice"] != "candidate"
                    for r in obj["files"]
                ),
                "Resolve protected cleanup candidates",
            )
            require(
                all(r["choice"] != "undecided" for r in obj["files"]),
                "Resolve undecided or stale choices",
            )
        if phase == "cleanup":
            require(obj["files"], "No deletion requested")
        once(
            self.approval(obj),
            encoded({"digest": digest, "decision": text(decision), "phase": phase}),
        )

    def bundle(self):
        plan = self.plan()
        self.approved(plan)
        return plan, self.out / (token(plan) + ".zip")

    def pack(self):
        plan, z = self.bundle()
        doc = self.docs()
        require(token(doc) == plan["docs"], "Notes changed")
        snapshots = doc.get("history", {})
        names = list(doc["files"]) + [
            n for n in snapshots.get("files", {}) if n.startswith("notes/")
        ]
        job = Archive(
            self.here,
            {
                "id": self.name,
                "review": token(plan),
                "notes": names,
                "entry": "index.json",
            },
        )
        for name, info in doc["files"].items():
            job.add(name, ["knowledge"], expected=info["sha256"])
        index = []
        for r in plan["files"]:
            if r["choice"] not in INCLUDE:
                continue
            roles = sorted(
                {r["role"], "showcase"} if r["choice"] == "showcase" else {r["role"]}
            )
            job.add(r["path"], roles, r["dest"], r["sha256"], self.roots[r["root"]])
            index.append(
                {
                    "id": r["id"],
                    "path": r["dest"],
                    "stage": r["stage"],
                    "purpose": r["purpose"],
                    "roles": roles,
                }
            )
        if snapshots:
            history.add_notes(job, snapshots)
        meta = encoded({"id": self.name, "notes": names, "files": index})
        name = "review/" + token(plan) + "-index.json"
        once(self.here / name, meta)
        job.add(name, ["knowledge"], "index.json", hashlib.sha256(meta).hexdigest())
        require(not z.with_suffix(".receipt.json").exists(), "Archive receipt exists")
        if snapshots.get("packages"):
            history.publish(self, snapshots, job, z)
        else:
            job.pack(z)
            once(
                z.with_suffix(".receipt.json"),
                encoded({"plan": token(plan), "sha256": sha(z)}),
            )
        return z

    def check_zip(self):
        plan, z = self.bundle()
        receipt = read(resolve_file(self.out, z.with_suffix(".receipt.json").name))
        expected = {"plan": token(plan), "sha256": sha(resolve_file(self.out, z.name))}
        if plan.get("history", {}).get("packages"):
            expected["private"] = history.check_private(self, z, plan["history"])
        require(
            receipt == expected,
            "Archive changed",
        )
        return plan, z, receipt["sha256"]

    def drill(self):
        _plan, z, code = self.check_zip()
        dest = Path(tempfile.mkdtemp(prefix="drill-", dir=self.out)) / "restored"
        result = verify(z, dest)
        report = {
            "zip_sha256": code,
            "verified": result,
            "restored": dest.relative_to(self.out).as_posix(),
        }
        if _plan.get("history", {}).get("packages"):
            report["private"] = history.restore_private(
                z, _plan["history"], dest.parent
            )
        update(z.with_suffix(".drill.json"), report)
        return dest

    def cleanup(self, test):
        plan, z, code = self.check_zip()
        drill = read(resolve_file(self.out, z.with_suffix(".drill.json").name))
        require(drill["zip_sha256"] == code, "Restore this archive first")
        require(
            set(drill.get("private", {}))
            == set(plan.get("history", {}).get("packages", {})),
            "Restore all private packages first",
        )
        candidates = [r for r in plan["files"] if r["eligible"]]
        return {
            "schema": SCHEMA,
            "phase": "cleanup",
            "project": self.name,
            "plan": token(plan),
            "zip_sha256": code,
            "drill": drill,
            "test": text(test),
            "files": candidates,
            "possible_bytes": plan["possible_bytes"],
        }

    def preflight(self, digest):
        require(re.fullmatch("[a-f0-9]{64}", digest), "Invalid digest")
        obj = read(resolve_file(self.out, "cleanup-" + digest + ".json"))
        require(obj["phase"] == "cleanup" and token(obj) == digest, "Unexpected report")
        fresh = self.cleanup(obj["test"])
        require(token(fresh) == digest, "Stale cleanup report")
        self.approved(fresh)
        return [
            {"path": r["file"], "sha256": r["sha256"], "bytes": r["bytes"]}
            for r in fresh["files"]
        ]

    def gallery(self):
        plan = self.plan()
        rows = [
            {
                **{
                    k: r[k]
                    for k in (
                        "id",
                        "stage",
                        "path",
                        "purpose",
                        "origin",
                        "reason",
                        "recovery",
                        "root",
                        "choice",
                        "bytes",
                        "guard",
                        "marked",
                        "protected",
                        "revision",
                    )
                },
                "url": Path(r["file"]).as_uri(),
            }
            for r in plan["files"]
        ]
        payload = (
            json.dumps({"items": rows, "labels": CHOICES}, ensure_ascii=False)
            .replace("<", "\\u003c")
            .replace(">", "\\u003e")
            .replace("&", "\\u0026")
        )
        template = (Path(__file__).parent.parent / "assets/review.html").read_text(
            encoding="utf8"
        )
        path = self.out / ("gallery-" + token(plan) + ".html")
        once(path, template.replace("/*DATA*/", payload).encode("utf8"))
        return path


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("case", type=Path)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("docs", "plan", "pack", "drill", "gallery", "status", "history"):
        sub.add_parser(name)
    approve = sub.add_parser("approve")
    approve.add_argument("phase", choices=PHASES)
    approve.add_argument("digest")
    approve.add_argument(
        "decision", help="Record an actual user decision or a reference to it"
    )
    sub.add_parser("cleanup").add_argument(
        "test", help="Describe the successful functional check in the restored copy"
    )
    sub.add_parser("preflight").add_argument("digest")
    sub.add_parser("import-marks").add_argument("file", type=Path)
    mark = sub.add_parser("mark")
    mark.add_argument("choice", choices=CHOICES)
    mark.add_argument("ids", nargs="+")
    a = ap.parse_args()
    r = Review(a.case, history_only=a.cmd == "history")
    if a.cmd in ("docs", "plan", "cleanup"):
        obj = r.cleanup(a.test) if a.cmd == "cleanup" else getattr(r, a.cmd)()
        print(r.emit(obj))
    elif a.cmd == "history":
        meta = history.draft(r)
        require(
            meta,
            "Supply private/messages.jsonl or private/experience.jsonl, or record the source gap in case.json",
        )
        print("\n".join(history.describe(meta)))
    elif a.cmd == "approve":
        r.approve(a.phase, a.digest, a.decision)
        print("Recorded", a.phase, a.digest)
    elif a.cmd == "import-marks":
        r.set_marks(read(a.file))
        print("Marks saved. Generate a new plan.")
    elif a.cmd == "mark":
        by_id = {i["id"]: i for i in r.rows()}
        r.set_marks(
            {
                i: {
                    "choice": a.choice,
                    "guard": by_id[i]["guard"],
                    "revision": by_id[i]["revision"],
                }
                for i in a.ids
            }
        )
        print("Marks saved. Generate a new plan.")
    elif a.cmd == "preflight":
        print(json.dumps(r.preflight(a.digest), ensure_ascii=False, indent=2))
    elif a.cmd == "status":
        doc = r.docs()
        print("Project", r.name, "| marks", len(r.marks), "| docs", token(doc))
        if "history" in doc:
            print("\n".join(history.describe(doc["history"])))
        if not r.approval(doc).exists():
            print("Review docs")
        elif not (r.here / "inventory.json").exists():
            print("Prepare inventory")
        else:
            plan = r.plan()
            print("Plan", token(plan), "approved", r.approval(plan).is_file())
            print("Stored files", *[p.name for p in r.out.glob(token(plan) + ".*")])
            for item in r.out.glob("cleanup-*.json"):
                if ".approved." not in item.name:
                    report = read(resolve_file(r.out, item.name))
                    if report.get("plan") == token(plan):
                        print(
                            "Cleanup report",
                            item.name,
                            "approval on file",
                            r.approval(report).exists(),
                            "| run preflight again before use",
                        )
    else:
        result = getattr(r, a.cmd)()
        print(result)
        if a.cmd == "pack":
            for kind in read(result.with_suffix(".receipt.json")).get("private", {}):
                print("Private", result.with_suffix("." + kind + ".zip"))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError) as e:
        raise SystemExit(str(e))
