import json
import os
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills/project-archive/scripts"))
sys.path.insert(0, str(ROOT / "examples"))
from collect import collect
from demo import dump, make
from review import Review, read, token


class Case(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.top = Path(folder.name) / "demo"
        self.path = make(self.top)
        self.log = self.top / "orbit/test/step.log"
        self.r = Review(self.path)

    def grant(self, obj):
        self.r.emit(obj)
        self.r.approve(obj["phase"], token(obj), "simulated decision in test")

    def mark(self, key, choice):
        item = next(i for i in self.r.rows() if i["id"] == key)
        return {
            key: {
                "guard": item["guard"],
                "revision": item["revision"],
                "choice": choice,
            }
        }

    def start(self):
        self.grant(self.r.docs())
        self.r.set_marks(self.mark("log", "candidate"))
        self.grant(self.r.plan())
        return self.r.pack()

    def finish(self):
        self.start()
        restored = self.r.drill()
        self.assertEqual(
            (restored / "files/project/main.py").read_text(), 'print("orbit")\n'
        )
        self.assertTrue((restored / "files/shared/palette.txt").is_file())
        self.assertFalse((restored / "files/project/test/step.log").exists())
        obj = self.r.cleanup("Code and shared palette restored")
        self.r.emit(obj)
        with self.assertRaises(ValueError):
            self.r.preflight(token(obj))
        self.grant(obj)
        return token(obj)

    def test_clean_roundtrip(self):
        key = self.finish()
        allowed = Review(self.path).preflight(key)
        self.assertEqual([Path(i["path"]) for i in allowed], [self.log.resolve()])
        self.assertTrue(self.log.is_file())

    def test_separate_decisions(self):
        with self.assertRaises(ValueError):
            self.r.plan()
        self.grant(self.r.docs())
        report = self.r.plan()
        self.assertEqual(report["possible_bytes"], 0)
        with self.assertRaises(ValueError):
            self.r.pack()
        self.grant(report)
        self.r.pack()
        with self.assertRaises(FileNotFoundError):
            self.r.cleanup("no drill")
        self.r.drill()
        obj = self.r.cleanup("fixture")
        self.assertEqual(obj["files"], [])
        with self.assertRaises(ValueError):
            self.grant(obj)

    def test_stale_docs(self):
        self.grant(self.r.docs())
        (self.path / "notes/项目.md").write_text("revised", encoding="utf-8")
        with self.assertRaises(ValueError):
            self.r.plan()

    def test_report_edit(self):
        report = self.r.docs()
        md = self.r.emit(report)
        md.write_text("alternate", encoding="utf-8")
        with self.assertRaises(ValueError):
            self.r.approve("docs", token(report), "test")

    def test_stale_content_after_approval(self):
        key = self.finish()
        self.log.write_bytes(b"important new content")
        with self.assertRaises(ValueError):
            self.r.preflight(key)
        row = next(i for i in self.r.plan()["files"] if i["id"] == "log")
        self.assertTrue(row["stale"])
        self.assertEqual(row["choice"], "undecided")

    def test_marks_across_sessions(self):
        self.grant(self.r.docs())
        mark = self.mark("cue", "showcase")
        self.r.set_marks(mark)
        reopened = Review(self.path)
        self.assertEqual(reopened.marks["cue"]["choice"], "showcase")
        with self.assertRaises(ValueError):
            reopened.set_marks(mark)
        self.grant(reopened.plan())
        reopened.set_marks(self.mark("frame", "keep"))
        with self.assertRaises(ValueError):
            reopened.pack()

    def test_shared_or_protected(self):
        self.grant(self.r.docs())
        self.r.set_marks(self.mark("palette", "candidate"))
        a = self.r.plan()
        self.assertFalse(any(r["eligible"] for r in a["files"]))
        with self.assertRaises(ValueError):
            self.grant(a)

    def test_hard_link(self):
        try:
            os.link(self.log, self.log.with_suffix(".copy"))
        except OSError:
            self.skipTest("no hard links")
        self.grant(self.r.docs())
        self.r.set_marks(self.mark("log", "candidate"))
        self.assertEqual(self.r.plan()["possible_bytes"], 0)

    def test_metadata_and_archive_change(self):
        z = self.start()
        self.r.drill()
        with zipfile.ZipFile(z) as f:
            names = f.namelist()
            self.assertNotIn("case.json", names)
            self.assertNotIn("marks.json", names)
            self.assertNotIn(
                str(self.top),
                json.dumps(json.loads(f.read("index.json")), ensure_ascii=False),
            )
            self.assertNotIn("conversation-B", f.read("manifest.json").decode())
        with z.open("ab") as f:
            f.write(b"change")
        with self.assertRaises(ValueError):
            self.r.cleanup("fixture")

    def test_collection_exclusions(self):
        (self.top / "orbit/.env").write_bytes(b"ignored")
        rows = list(collect(self.r.roots))
        self.assertEqual(len([r for r in rows if r["status"] == "found"]), 5)
        self.assertEqual(
            next(r for r in rows if r["path"] == ".env")["status"], "excluded"
        )
        self.assertFalse((self.path / "marks.json").exists())

    def test_post_approval_report_change(self):
        key = self.finish()
        (self.path / "review" / ("cleanup-" + key + ".md")).write_text(
            "modified", encoding="utf-8"
        )
        with self.assertRaises(ValueError):
            self.r.preflight(key)

    def test_gallery_data_escape(self):
        self.grant(self.r.docs())
        inv = self.path / "inventory.json"
        items = read(inv)
        items[0]["purpose"] = "</script><img src=x>"
        dump(inv, items)
        page = self.r.gallery().read_text(encoding="utf8")
        self.assertNotIn(items[0]["purpose"], page)
        self.assertEqual(page.count("</script>"), 1)


if __name__ == "__main__":
    unittest.main()
