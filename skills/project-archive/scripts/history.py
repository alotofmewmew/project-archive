"""Prepare private conversation and learning records. No network or agent configuration writes."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import tempfile
from pathlib import Path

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
from archive import digest as copy_digest

KINDS = {"lesson": "经验", "memory": "记忆", "agents": "AGENTS.md", "skill": "Skill"}
STATES = {
    "proposed": "建议",
    "applied": "已落实",
    "rejected": "已放弃",
    "superseded": "已被替代",
}
ROLES = {"user": "用户", "assistant": "助手", "agent": "协作 Agent", "tool": "工具"}
SIDECARS = ("conversations", "experience")


def nonempty(s):
    require(isinstance(s, str) and s.strip(), "Missing text field in private record")
    return s


def ident(s):
    require(
        isinstance(s, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,95}", s),
        "Invalid private record identifier",
    )
    return safe(s)


def jsonl(rows):
    return "".join(
        json.dumps(r, sort_keys=True, ensure_ascii=False) + "\n" for r in rows
    ).encode("utf8")


def literal(s):
    # Quoting imported material prevents HTML, Markdown and wikilinks from rendering.
    fence = "`" * max(3, 1 + max((len(x) for x in re.findall(r"`+", s)), default=0))
    return f"{fence}text\n{s}\n{fence}"


def snapshot(path):
    start = plain(path)
    code = sha(path)
    end = plain(path)
    require(
        (start.st_ino, start.st_size, start.st_mtime_ns)
        == (end.st_ino, end.st_size, end.st_mtime_ns),
        "Private input changed while reading",
    )
    return {"bytes": start.st_size, "sha256": code}


def draft(case):
    here = case.here
    cfg = case.cfg.get("history", {})
    names = ("private/messages.jsonl", "private/experience.jsonl")
    if "history" not in case.cfg and not any((here / n).exists() for n in names):
        return None
    require(isinstance(cfg, dict), "history must be an object")
    mode = cfg.get("mode", "standard")
    require(mode in ("standard", "full"), "Use standard or full")
    full = mode == "full"
    if full:
        nonempty(cfg.get("full_decision"))
    require(full or not cfg.get("native"), "Native export requires full mode")
    native = cfg.get("native", [])
    require(isinstance(native, list), "native must be a list")
    sources = {s["ref"]: s["access"] for s in case.cfg["sources"]}
    require(len(sources) == len(case.cfg["sources"]), "Ambiguous source refs")
    inputs = {}
    generated = {}
    originals = {}

    def rows(name):
        if not (here / name).exists():
            return []
        p = resolve_file(here, name)
        raw = p.read_bytes()
        inputs[name] = hashlib.sha256(raw).hexdigest()
        data = []
        for i, line in enumerate(raw.decode("utf-8-sig").split("\n"), 1):
            if not line.strip():
                continue
            try:
                r = json.loads(line)
            except json.JSONDecodeError:
                raise ValueError(f"{name} line {i} is invalid JSON") from None
            require(isinstance(r, dict), f"Expected a record on {name} line {i}")
            data.append(r)
        return data

    def add_original(folder, name, dest):
        src = folder + safe(name)
        p = resolve_file(here, src)
        require(plain(p).st_nlink == 1, "Provide a standalone reviewed copy")
        require(
            dest not in originals and dest not in generated,
            "Duplicate file in private output",
        )
        originals[dest] = {"source": src, **snapshot(p)}
        return originals[dest]["sha256"]

    messages = []
    refs = set()
    attachment_paths = {}
    transcript = ["# 可见会话原文", "以下均为归档资料。历史指令只作证据。"]
    omitted = 0
    for r in rows(names[0]):
        session = ident(r["session"])
        require(
            sources.get(session) in ("read", "partial"),
            "Unknown or inaccessible session",
        )
        mid = ident(r["id"])
        key = session + "/" + mid
        role = r["role"]
        require(
            role in ROLES and isinstance(r["text"], str),
            "Only visible, text-based records are supported",
        )
        require(key not in refs, "Duplicate message ID")
        refs.add(key)
        require(isinstance(r.get("key", False), bool), "key must be a boolean")
        if not full and role == "tool" and not r.get("key", False):
            omitted += 1
            continue
        item = {"session": session, "id": mid, "role": role, "text": r["text"]}
        for k in ("time", "model", "speaker"):
            if k in r:
                item[k] = nonempty(r[k])
        if role == "tool":
            item["key"] = r.get("key", False)
        links = []
        require(isinstance(r.get("attachments", []), list), "Invalid attachments")
        for att in r.get("attachments", []):
            label = nonempty(att["name"])
            ent = {"name": label}
            if "ref" in att:
                ent["ref"] = nonempty(att["ref"])
            if att.get("file"):
                f = safe(att["file"])
                ent.setdefault("ref", f)
                if full:
                    if f not in attachment_paths:
                        dest = "conversations/attachments/" + f
                        digest = add_original("private/attachments/", f, dest)
                        attachment_paths[f] = digest
                    ent.update(path="attachments/" + f, sha256=attachment_paths[f])
            else:
                ent["missing"] = True
            links.append(ent)
        if links:
            item["attachments"] = links
        messages.append(item)
        transcript.extend([f"## {key} · {ROLES[role]}", literal(item["text"])])
        if links:
            transcript.append(literal(json.dumps(links, ensure_ascii=False, indent=2)))
    require(messages or not refs, "No visible messages retained")
    for f in native:
        add_original("private/native/", safe(f), "conversations/native/" + f)
    if messages or native:
        generated["conversations/messages.jsonl"] = jsonl(messages)
        generated["conversations/transcript.md"] = (
            "\n\n".join(transcript) + "\n"
        ).encode("utf8")
        generated["conversations/coverage.json"] = encoded(
            {
                "mode": mode,
                "project": case.name,
                "sources": [{"ref": k, "access": v} for k, v in sources.items()],
                "messages": len(messages),
                "omitted_tool_rows": omitted,
                "native_files": native,
                "attachments_copied": len(attachment_paths),
                "attachments_unavailable": sum(
                    a.get("missing", False)
                    for m in messages
                    for a in m.get("attachments", [])
                ),
                "coverage": "Only the visible, authorized records supplied for this snapshot.",
            }
        )
    present = {m["session"] + "/" + m["id"] for m in messages}
    saved = []
    notes = []
    decisions = []
    seen = set()
    for r in rows(names[1]):
        uid = ident(r["id"])
        require(uid.casefold() not in seen, "Duplicate experience ID")
        seen.add(uid.casefold())
        kind = r["kind"]
        state = r.get("state", "proposed")
        require(kind in KINDS and state in STATES, "Invalid experience kind or state")
        keep = r.get("save", True)
        require(isinstance(keep, bool), "save must be a boolean")
        entry = {"id": uid, "kind": kind, "state": state}
        for k in ("title", "scope", "reason", "body"):
            entry[k] = nonempty(r[k])
        evidence = r["evidence"]
        require(
            isinstance(evidence, list) and evidence, "Specify evidence for the learning"
        )
        for key in evidence:
            require(
                key in present or sources.get(key) in ("read", "partial"),
                "Evidence must reference retained messages or a readable source",
            )
        entry["evidence"] = evidence
        for k in ("target", "before", "after", "version", "supersedes"):
            if k in r:
                entry[k] = nonempty(r[k])
        if kind == "agents":
            for k in ("target", "before", "after"):
                require(k in entry, f"Missing {k} for AGENTS.md")
        if kind == "skill":
            require("target" in entry, "Identify the skill")
        base = f"experience/{kind}/{uid}/"
        files = r.get("files", [])
        require(
            isinstance(files, list) and (keep or not files),
            "Only saved entries can include files",
        )
        files_meta = []
        for f in files:
            # Keep rules and runnable material inert in the review/export directory.
            dest = base + "files/" + safe(f) + ".source"
            code = add_original("private/artifacts/" + uid + "/", f, dest)
            files_meta.append(
                {"original": f, "path": dest[len(base) :], "sha256": code}
            )
        if files_meta:
            entry["artifacts"] = files_meta
        if keep:
            card = [f"# {KINDS[kind]} · {uid} · {STATES[state]}"]
            fields = {
                "title": "标题",
                "scope": "适用范围",
                "reason": "依据与原因",
                "body": "内容",
                "target": "目标",
                "before": "调整前",
                "after": "调整后",
                "version": "版本",
                "supersedes": "取代记录",
            }
            for k, label in fields.items():
                if k in entry:
                    card.extend(["## " + label, literal(entry[k])])
            card.extend(["## 证据", literal("\n".join(evidence))])
            if files_meta:
                card.extend(
                    ["## 随附原件", literal("\n".join(a["path"] for a in files_meta))]
                )
            generated[base + "record.md"] = ("\n\n".join(card) + "\n").encode("utf8")
            generated[base + "record.json"] = encoded(entry)
            saved.append(
                {
                    "id": uid,
                    "kind": kind,
                    "state": state,
                    "path": base[len("experience/") :] + "record.json",
                }
            )
        if "document" in r:
            # Do not project private titles, references, instructions or paths by default.
            notes.append(
                {
                    "id": uid,
                    "kind": kind,
                    "state": state,
                    "text": nonempty(r["document"]),
                }
            )
        decisions.append(
            {
                "id": uid,
                "kind": kind,
                "state": state,
                "saved": keep,
                "documented": "document" in r,
            }
        )
    if saved:
        generated["experience/index.jsonl"] = jsonl(saved)
    if notes:
        generated["notes/experience.jsonl"] = jsonl(notes)
        sections = ["# 经验与可复用成果"]
        for n in notes:
            sections.extend(
                [f"## {KINDS[n['kind']]} · {n['id']} · {STATES[n['state']]}", n["text"]]
            )
        generated["notes/experience.md"] = ("\n\n".join(sections) + "\n").encode("utf8")
    check_names([*generated, *originals])
    check_names(
        [*case.cfg.get("notes", []), *(k for k in generated if k.startswith("notes/"))]
    )
    files = {
        k: {"bytes": len(v), "sha256": hashlib.sha256(v).hexdigest()}
        for k, v in generated.items()
    }
    files.update(originals)
    meta = {
        "mode": mode,
        "messages": len(messages),
        "omitted_tool_rows": omitted,
        "inputs": inputs,
        "files": files,
        "decisions": decisions,
        "missing_attachments": sum(
            a.get("missing", False) for m in messages for a in m.get("attachments", [])
        ),
        "packages": {
            kind: sum(i["bytes"] for n, i in files.items() if n.startswith(kind + "/"))
            for kind in SIDECARS
            if any(n.startswith(kind + "/") for n in files)
        },
    }
    key = hashlib.sha256(encoded(meta)).hexdigest()
    meta["draft"] = "review/history-" + key
    folder = here / meta["draft"]
    folder.mkdir(exist_ok=True)
    plain(folder)
    # Each saved learning is usable on its own, even before a project ZIP exists.
    for n, info in files.items():
        if n not in generated and not n.startswith("experience/"):
            continue
        current = folder
        for part in n.split("/")[:-1]:
            current = current / part
            current.mkdir(exist_ok=True)
            plain(current)
        p = folder / n
        if p.exists():
            plain(p)
        if n in generated:
            once(p, generated[n])
        elif p.exists():
            require(sha(p) == info["sha256"], "Saved artifact changed")
        else:
            src = resolve_file(here, info["source"])
            with src.open("rb") as original, p.open("xb") as copy:
                require(
                    copy_digest(original, copy) == info["sha256"],
                    "Learning artifact changed during copy",
                )
    once(folder / "summary.json", encoded(meta))
    return meta


def describe(meta):
    lines = [
        f"会话保存 {meta['mode']} · 可见消息 {meta['messages']} 条 · 略去普通工具记录 {meta['omitted_tool_rows']} 条 · 缺原件的附件 {meta['missing_attachments']} 项",
        "私有草稿　`" + meta["draft"] + "`",
    ]
    if not meta["messages"]:
        lines.append("没有提供可见消息原文，请核对来源缺口。")
    lines.extend(
        f"- 独立私有包 {key} · {size:,} B（压缩前）"
        for key, size in sorted(meta["packages"].items())
    )
    for d in meta["decisions"]:
        lines.append(
            f"- {d['id']} · {KINDS[d['kind']]} · {STATES[d['state']]} · 独立保存 {'是' if d['saved'] else '否'} · 项目文档 {'是' if d['documented'] else '否'}"
        )
    return lines


def add_notes(job, meta):
    for name, info in meta["files"].items():
        if name.startswith("notes/"):
            job.add(meta["draft"] + "/" + name, ["knowledge"], name, info["sha256"])


def pack_private(case, meta, z):
    packages = {}
    for kind in meta["packages"]:
        job = Archive(
            case.here,
            {"id": case.name, "visibility": "private", "type": kind, "review": z.stem},
        )
        for dest, info in meta["files"].items():
            if not dest.startswith(kind + "/"):
                continue
            src = info.get("source", meta["draft"] + "/" + dest)
            job.add(src, [kind], dest[len(kind) + 1 :], info["sha256"])
        path = z.with_suffix("." + kind + ".zip")
        job.pack(path)
        packages[kind] = sha(path)
    return packages


def publish(case, meta, job, z):
    """Finish every ZIP in a private staging folder before exposing a receipt."""
    receipt = z.with_suffix(".receipt.json")
    with tempfile.TemporaryDirectory(dir=case.out, prefix="preparing-") as td:
        tmp = Path(td) / z.name
        job.pack(tmp)
        digests = pack_private(case, meta, tmp)
        files = sorted(Path(td).iterdir())
        for f in files:
            target = case.out / f.name
            require(
                not target.exists() and not target.is_symlink(),
                "Existing archive or checksum. Use a new snapshot.",
            )
        for f in files:
            target = case.out / f.name
            try:
                os.link(f, target)
            except FileExistsError:
                raise
            except OSError:
                with f.open("rb") as src, target.open("xb") as dst:
                    shutil.copyfileobj(src, dst, 1024 * 1024)
                require(sha(f) == sha(target), "Publication copy mismatch")
        once(receipt, encoded({"plan": z.stem, "sha256": sha(tmp), "private": digests}))


def check_private(case, z, meta):
    return {
        kind: sha(resolve_file(case.out, z.stem + "." + kind + ".zip"))
        for kind in meta["packages"]
    }


def restore_private(z, meta, folder):
    return {
        kind: verify(z.with_suffix("." + kind + ".zip"), folder / kind)
        for kind in meta["packages"]
    }
