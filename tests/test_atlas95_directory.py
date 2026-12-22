import tempfile
import unittest
from pathlib import Path
from code_analyzer.language_providers._atlas_engine.directory_716_1995 import analyze_directory


class DirectoryTests(unittest.TestCase):
    def test_selection_and_symlinks(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "sub").mkdir()
            source = " 100001 BEGIN, ATLAS PROGRAM 'P' $\n 100002 TERMINATE, ATLAS PROGRAM 'P' $"
            (root / "a.as").write_text(source)
            (root / "sub" / "b.atlas").write_text(source)
            (root / "other.txt").write_text("ignored")
            (root / "link.as").symlink_to(root / "a.as")
            flat = analyze_directory(root, recursive=False)
            self.assertEqual(["a.as"], [f["path"] for f in flat["files"]])
            full = analyze_directory(root)
            self.assertEqual(["a.as", "sub/b.atlas"], [f["path"] for f in full["files"]])
            self.assertEqual("link.as", full["skipped"][0]["path"])


if __name__ == "__main__":
    unittest.main()
