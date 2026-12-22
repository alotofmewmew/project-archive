"""Generate a fictional mixed project and a draft for review. No approvals are issued."""

import json
import math
import struct
import sys
import wave
import zlib
from pathlib import Path


def dump(p, value):
    p.write_text(
        json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def make(where):
    top = Path(where)
    top.mkdir(parents=True, exist_ok=False)
    case = top / "case"
    project = top / "orbit"
    shared = top / "library"
    for d in (
        case / "notes",
        project / "test",
        project / "art",
        project / "audio",
        shared,
    ):
        d.mkdir(parents=True)
    (project / "main.py").write_text('print("orbit")\n', encoding="utf-8")
    (shared / "palette.txt").write_text("#1e494b #edcc85\n", encoding="utf-8")
    (project / "test/step.log").write_text("tick 1 ok\ntick 2 ok\n", encoding="utf-8")
    with wave.open(str(project / "audio/cue.wav"), "wb") as f:
        f.setparams((1, 2, 16000, 8000, "NONE", ""))
        f.writeframes(
            b"".join(
                struct.pack(
                    "<h",
                    int(4200 * math.sin(i * math.pi * 440 / 8000) * (1 - i / 8000)),
                )
                for i in range(8000)
            )
        )

    def chunk(key, data):
        return (
            struct.pack(">I", len(data))
            + key
            + data
            + struct.pack(">I", zlib.crc32(key + data))
        )

    pixels = bytearray()
    for y in range(180):
        pixels.append(0)
        for x in range(320):
            q = (x - 160) ** 2 + (y - 90) ** 2
            pixels.extend(
                (237, 204, 133)
                if q < 1024 or 4190 < q < 4370 or (x - 214) ** 2 + (y - 53) ** 2 < 74
                else (30, 73, 75)
            )
    (project / "art/轨道.png").write_bytes(
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", 320, 180, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(pixels))
        + chunk(b"IEND", b"")
    )
    dump(
        case / "case.json",
        {
            "id": "orbit-demo",
            "roots": {"project": "../orbit", "shared": "../library"},
            "sources": [
                {
                    "ref": "conversation-A",
                    "access": "read",
                    "scope": "虚构对话摘记。希望保留早期手感和节拍。",
                },
                {
                    "ref": "conversation-B",
                    "access": "missing",
                    "scope": "未提供，未推断其中的验收结论。",
                },
                {
                    "ref": "project + shared",
                    "access": "read",
                    "scope": "原型与共用色板，未包含外部游戏引擎。",
                },
            ],
            "notes": ["notes/项目.md", "notes/decisions.jsonl"],
        },
    )
    (case / "notes/项目.md").write_text(
        """# 环行 · 原型复盘

单键节奏游戏的概念研究。早期测试者希望明确下一拍，采用短衰减提示音和圆轨道。曾试过叠加长音，遮住了下一拍。色板被另一个原型共用，保留原件。第二段会话缺失，暂未确认完成状态。

[看轨道](../files/project/art/轨道.png) · [听提示音](../files/project/audio/cue.wav)

恢复时在解压根目录用 Python 3.10+ 执行 `python files/project/main.py` 检查输出 orbit。另查看 PNG 和 WAV。这里只保存命令行原型与视听草稿，无法运行完整游戏。
""",
        encoding="utf-8",
    )
    (case / "notes/decisions.jsonl").write_text(
        json.dumps(
            {
                "id": "d1",
                "source": "conversation-A",
                "decision": "缩短提示音",
                "evidence": "cue",
                "tradeoff": "保留节拍间的空白",
            },
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )
    inventory = []

    def add(
        key,
        path,
        stage,
        origin,
        purpose,
        why,
        recovery,
        suggest,
        role,
        protected=False,
        disposable=False,
        root="project",
    ):
        inventory.append(
            {
                "id": key,
                "path": path,
                "root": root,
                "stage": stage,
                "origin": origin,
                "purpose": purpose,
                "reason": why,
                "recovery": recovery,
                "suggest": suggest,
                "role": role,
                "protected": protected,
                "disposable": disposable,
            }
        )

    add(
        "code",
        "main.py",
        "原型",
        "最小原型",
        "启动检查",
        "后续迭代入口",
        "从包内恢复",
        "keep",
        "source",
        True,
    )
    add(
        "frame",
        "art/轨道.png",
        "美术",
        "早期构图试验",
        "构图草图",
        "解释轨道与提示音的关系",
        "从包内恢复",
        "showcase",
        "art",
    )
    add(
        "cue",
        "audio/cue.wav",
        "音乐",
        "音色实验",
        "提示音",
        "保留动作与声音关系",
        "从包内恢复",
        "archive",
        "audio",
    )
    add(
        "palette",
        "palette.txt",
        "美术",
        "公共素材库",
        "共享色板",
        "其他原型依赖",
        "备份在包内，保留原件",
        "keep",
        "dependency",
        True,
        False,
        "shared",
    )
    add(
        "log",
        "test/step.log",
        "验证",
        "调试运行",
        "逐拍日志",
        "两拍检查已通过，日志无手改",
        "原始日志不可恢复。可重跑测试获取新记录。",
        "candidate",
        "validation",
        False,
        True,
    )
    dump(case / "inventory.json", inventory)
    return case


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Usage: demo.py NEW_DIRECTORY")
    print(make(sys.argv[1]))
