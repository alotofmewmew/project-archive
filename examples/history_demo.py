"""Synthetic case for the two private sidecars. Does not grant any approvals."""

import json
import sys
from pathlib import Path

from demo import make


def lines(path, records):
    path.write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in records),
        encoding="utf8",
    )


def sample(destination):
    case = make(destination)
    area = case / "private"
    (area / "attachments").mkdir(parents=True)
    (area / "artifacts/rule-1").mkdir(parents=True)
    (area / "artifacts/skill-1").mkdir(parents=True)
    (area / "attachments/sketch.png").write_bytes(
        (case.parent / "orbit/art/轨道.png").read_bytes()
    )
    conversation = [
        {
            "id": "m1",
            "role": "user",
            "text": "以后做这种节拍原型，先让我听一遍纯节拍。\n这张草图也请保留。",
            "attachments": [{"name": "早期草图", "file": "sketch.png"}],
        },
        {"id": "m2", "role": "assistant", "text": "我会把无伴奏试听放在混音前。"},
        {
            "id": "m3",
            "role": "agent",
            "speaker": "sound",
            "text": "长尾盖住了下一拍，改短后节拍更清楚。",
        },
        {"id": "m4", "role": "tool", "key": False, "text": "frame 1 / frame 2"},
        {
            "id": "m5",
            "role": "tool",
            "key": True,
            "text": "cue.wav · 16000 Hz · 8000 samples",
        },
        {
            "id": "m6",
            "role": "assistant",
            "text": "已在这个原型的 AGENTS.md 补充试听顺序，并写了一份音频检查 Skill 草案。",
        },
    ]
    lines(
        area / "messages.jsonl",
        [{"session": "conversation-A", **m} for m in conversation],
    )
    rule = "混音前试听纯节拍。"
    (area / "artifacts/rule-1/AGENTS.md").write_text(rule + "\n", encoding="utf8")
    (area / "artifacts/skill-1/SKILL.md").write_text(
        "---\nname: cue-review\ndescription: Review the timing of a short cue.\n---\n\n先单听节拍，再检查混音是否遮住下一拍。\n",
        encoding="utf8",
    )
    lines(
        area / "experience.jsonl",
        [
            {
                "id": "memory-1",
                "kind": "memory",
                "title": "节拍试听偏好",
                "scope": "同类节拍原型",
                "reason": "用户明确提出试听顺序",
                "body": "优先交付无伴奏试听。",
                "evidence": ["conversation-A/m1"],
            },
            {
                "id": "rule-1",
                "kind": "agents",
                "state": "applied",
                "title": "加入混音前检查",
                "scope": "本原型",
                "reason": "避免混音遮盖触发时刻",
                "body": rule,
                "target": "AGENTS.md",
                "before": "没有规定试听顺序",
                "after": rule,
                "files": ["AGENTS.md"],
                "evidence": ["conversation-A/m1", "conversation-A/m6"],
                "document": "原型制作规范增加混音前试听。",
            },
            {
                "id": "skill-1",
                "kind": "skill",
                "title": "短音检查流程",
                "scope": "节拍与音频",
                "reason": "同一个问题可以跨作品复查",
                "body": "单听原音、合听混音、定位下一拍。",
                "target": "cue-review",
                "version": "draft-1",
                "files": ["SKILL.md"],
                "evidence": ["conversation-A/m3", "conversation-A/m6"],
                "document": "整理了短音复核 Skill 草案，尚未启用。",
            },
            {
                "id": "lesson-1",
                "kind": "lesson",
                "state": "applied",
                "title": "短尾提示音",
                "scope": "本原型",
                "reason": "长衰减掩盖下一拍",
                "body": "用下一拍可辨度评价音色。",
                "evidence": ["conversation-A/m3"],
                "save": False,
                "document": "缩短提示音衰减，给下一拍留下听觉空间。",
            },
        ],
    )
    return case


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Usage: history_demo.py NEW_DIRECTORY")
    print(sample(Path(sys.argv[1])))
