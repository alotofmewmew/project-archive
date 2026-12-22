import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills/project-archive/scripts"))
sys.path.insert(0, str(ROOT / "examples"))
import history
from demo import dump
from history_demo import lines, sample
from review import Review, read, token


class PrivateHistory(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = sample(Path(folder.name) / "case-study")
        self.inbox = self.path / "private"
        self.msg = self.inbox / "messages.jsonl"
        self.cards = self.inbox / "experience.jsonl"
        self.r = Review(self.path)

    def modify(self, **settings):
        cfg = read(self.path / "case.json")
        cfg["history"] = settings
        dump(self.path / "case.json", cfg)
        self.r = Review(self.path)

    def rows(self, path):
        return [json.loads(s) for s in path.read_text(encoding="utf-8").splitlines()]

    def approve(self, obj):
        self.r.emit(obj)
        self.r.approve(obj["phase"], token(obj), "synthetic approval for tests")

    def package(self):
        self.approve(self.r.docs())
        self.approve(self.r.plan())
        return self.r.pack()

    def test_default_scope_and_recovery(self):
        z = self.package()
        with zipfile.ZipFile(z) as f:
            self.assertIn("notes/experience.md", f.namelist())
            body = f.read("notes/experience.md").decode()
            self.assertIn("混音前试听", body)
            self.assertNotIn("memory-1", body)
            self.assertIn("lesson-1", body)
            self.assertIn(
                "notes/experience.jsonl", json.loads(f.read("index.json"))["notes"]
            )
            for name in f.namelist():
                data = f.read(name)
                for private in ("以后做这种", "conversation-A/m1", "SKILL.md.source"):
                    self.assertNotIn(private.encode(), data)
        dest = self.r.drill()
        conversation = dest.parent / "conversations"
        experience = dest.parent / "experience"
        msgs = self.rows(conversation / "messages.jsonl")
        self.assertEqual([m["id"] for m in msgs], ["m1", "m2", "m3", "m5", "m6"])
        self.assertEqual(msgs[0]["text"], self.rows(self.msg)[0]["text"])
        self.assertEqual(msgs[0]["attachments"][0]["ref"], "sketch.png")
        self.assertFalse((conversation / "attachments").exists())
        self.assertEqual(read(conversation / "coverage.json")["mode"], "standard")
        self.assertIn(
            "conversation-B",
            [
                s["ref"]
                for s in read(conversation / "coverage.json")["sources"]
                if s["access"] == "missing"
            ],
        )
        self.assertEqual(len(self.rows(experience / "index.jsonl")), 3)
        self.assertEqual(
            read(experience / "memory/memory-1/record.json")["state"], "proposed"
        )
        self.assertTrue((experience / "agents/rule-1/files/AGENTS.md.source").exists())
        self.assertTrue((experience / "skill/skill-1/files/SKILL.md.source").exists())
        self.assertFalse((experience / "lesson").exists())
        self.assertFalse(list(dest.parent.rglob("SKILL.md")))
        self.assertFalse(list(dest.parent.rglob("AGENTS.md")))
        self.assertFalse(self.r.cleanup("fixture")["files"])

    def test_full_requires_explicit_selection(self):
        self.modify(mode="full")
        with self.assertRaises(ValueError):
            self.r.docs()
        self.modify(mode="standard", native=["export.txt"])
        with self.assertRaises(ValueError):
            self.r.docs()

    def test_full_records_and_attachments(self):
        self.modify(
            mode="full", full_decision="synthetic full coverage", native=["export.txt"]
        )
        (self.inbox / "native").mkdir()
        (self.inbox / "native/export.txt").write_bytes(b"fixture only")
        z = self.package()
        with zipfile.ZipFile(z.with_suffix(".conversations.zip")) as f:
            self.assertEqual(f.read("native/export.txt"), b"fixture only")
            self.assertEqual(
                f.read("attachments/sketch.png"),
                (self.inbox / "attachments/sketch.png").read_bytes(),
            )
            self.assertIn(b"frame 1", f.read("messages.jsonl"))
        with zipfile.ZipFile(z) as f:
            self.assertFalse(
                any(
                    "native/" in n or n.endswith("messages.jsonl") for n in f.namelist()
                )
            )

    def test_raw_change_invalidates_decision(self):
        self.approve(self.r.docs())
        records = self.rows(self.msg)
        records[0]["text"] += " change"
        lines(self.msg, records)
        with self.assertRaises(ValueError):
            self.r.plan()

    def test_card_change_invalidates_decision(self):
        self.approve(self.r.docs())
        (self.inbox / "artifacts/skill-1/SKILL.md").write_text(
            "revised", encoding="utf8"
        )
        with self.assertRaises(ValueError):
            self.r.plan()

    def test_full_missing_asset(self):
        self.modify(mode="full", full_decision="fixture")
        records = self.rows(self.msg)
        records[0]["attachments"][0]["file"] = "moved.png"
        lines(self.msg, records)
        with self.assertRaises(FileNotFoundError):
            self.r.docs()

    def test_private_damage_stops_cleanup(self):
        z = self.package()
        self.r.drill()
        with z.with_suffix(".experience.zip").open("ab") as f:
            f.write(b"changed")
        with self.assertRaises(ValueError):
            self.r.cleanup("fixture")

    def test_no_implicit_copy_into_notes(self):
        items = self.rows(self.cards)
        for x in items:
            x.pop("document", None)
        lines(self.cards, items)
        draft = history.draft(self.r)
        self.assertNotIn("notes/experience.md", draft["files"])
        self.assertEqual(draft, history.draft(self.r))
        self.assertFalse(list(self.r.out.glob("*.zip")))

    def test_non_visible_roles_rejected(self):
        for role in ("system", "developer", "reasoning", "unknown"):
            records = self.rows(self.msg)
            records[0]["role"] = role
            lines(self.msg, records)
            with self.assertRaises(ValueError):
                self.r.docs()

    def test_dangling_evidence_rejected(self):
        items = self.rows(self.cards)
        items[0]["evidence"] = ["conversation-A/m4"]
        lines(self.cards, items)
        with self.assertRaises(ValueError):
            self.r.docs()

    def test_traversal_rejected(self):
        items = self.rows(self.cards)
        items[1]["files"] = ["../../messages.jsonl"]
        lines(self.cards, items)
        with self.assertRaises(ValueError):
            self.r.docs()

    def test_text_fidelity_and_attachment_gaps(self):
        rows = self.rows(self.msg)
        rows[0].update(
            text="  A\r\n```\n## [[档案]]\t ",
            attachments=[{"name": "no-longer-available"}],
            private_notes="not part of contract",
        )
        lines(self.msg, rows)
        draft = history.draft(self.r)
        base = self.path / draft["draft"] / "conversations"
        records = self.rows(base / "messages.jsonl")
        self.assertEqual(records[0]["text"], rows[0]["text"])
        self.assertNotIn("private_notes", records[0])
        self.assertIn("````text", (base / "transcript.md").read_text(encoding="utf8"))
        self.assertEqual(draft["missing_attachments"], 1)

    def test_source_without_messages(self):
        self.msg.unlink()
        self.cards.unlink()
        self.modify(mode="standard")
        snapshot = self.r.docs()["history"]
        self.assertEqual(snapshot["packages"], {})
        self.assertEqual(snapshot["messages"], 0)

    def test_history_without_project_inventory(self):
        cfg = read(self.path / "case.json")
        dump(self.path / "case.json", {"id": cfg["id"], "sources": cfg["sources"]})
        r = Review(self.path, history_only=True)
        info = history.draft(r)
        folder = self.path / info["draft"]
        self.assertEqual(
            (folder / "experience/agents/rule-1/files/AGENTS.md.source").read_bytes(),
            (self.inbox / "artifacts/rule-1/AGENTS.md").read_bytes(),
        )
        self.assertEqual(
            (folder / "experience/skill/skill-1/files/SKILL.md.source").read_bytes(),
            (self.inbox / "artifacts/skill-1/SKILL.md").read_bytes(),
        )
        self.assertTrue((folder / "notes/experience.md").is_file())
        self.assertFalse(list(r.out.glob("*.zip")))


if __name__ == "__main__":
    unittest.main()
