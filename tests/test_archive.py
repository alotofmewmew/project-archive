import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

sys.path.insert(
    0, str(Path(__file__).resolve().parents[1] / "skills/project-archive/scripts")
)
from archive import Archive, check_names, sha, verify


class Smoke(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.r = Path(t.name)
        (self.r / "声 音").mkdir()
        (self.r / "声 音/曲子.wav").write_bytes(b"abc")
        (self.r / "notes.md").write_text("hello")
        self.a = Archive(self.r, {"id": "tiny"})
        self.a.add("声 音/曲子.wav", ["project"])
        self.a.add("声 音/曲子.wav", ["showcase"])
        self.a.add("notes.md", ["project"])
        self.z = self.r / "test.zip"

    def test_restore(self):
        self.a.pack(self.z)
        r = self.r / "新 目录"
        self.assertEqual(verify(self.z, r, "showcase")["verified_files"], 1)
        self.assertFalse((r / "notes.md").exists())
        self.assertEqual(sha(r / "声 音/曲子.wav"), sha(self.r / "声 音/曲子.wav"))
        with self.assertRaises(ValueError):
            verify(self.z, r)
        with self.assertRaises(ValueError):
            self.a.pack(self.z)

    def test_integrity(self):
        self.a.pack(self.z)
        z2 = self.r / "bad.zip"
        with zipfile.ZipFile(self.z) as zi, zipfile.ZipFile(z2, "w") as zo:
            for n in zi.namelist():
                zo.writestr(n, b"HELLO" if n == "notes.md" else zi.read(n))
        with self.assertRaises(ValueError):
            verify(z2)

    def test_paths(self):
        for bad in [
            ["../out"],
            ["A", "a"],
            ["dir/x", "Dir/y"],
            ["a", "a/b"],
            ["con.txt"],
            ["d:/foo"],
            ["/abc"],
            ["Á.txt", "Á.txt"],
            ["a\\b"],
        ]:
            with self.assertRaises(ValueError):
                check_names(bad)

    def test_reserved_paths(self):
        for x in ["Restore-Selection.json", "restore-selection.json/foo"]:
            with self.assertRaises(ValueError):
                check_names([x])
        self.z.with_name(self.z.name + ".sha256").write_text(
            "existing", encoding="utf8"
        )
        with self.assertRaises(ValueError):
            self.a.pack(self.z)
        self.assertFalse(self.z.exists())

    def test_bad_source(self):
        self.a.add("notes.md", ["project"], expected="f" * 64)
        with self.assertRaises(ValueError):
            self.a.pack(self.z)
        self.assertFalse(self.z.exists())

    def test_repeatability(self):
        self.a.pack(self.z)
        z2 = self.r / "second.zip"
        self.a.pack(z2)
        self.assertEqual(sha(self.z), sha(z2))


if __name__ == "__main__":
    unittest.main()
