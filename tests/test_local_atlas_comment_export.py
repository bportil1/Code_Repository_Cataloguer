"""Local synthetic tests for source-anchored comment export."""
import io
import json
from pathlib import Path
import tempfile
import unittest
import zipfile

from code_analyzer.group_analysis import analyze_and_index_group
from code_analyzer.language_providers.inventory import resolve_source_scope
from code_analyzer.source_index import SourceIndex
from code_analyzer.structured_export import export_group


class CommentExportTests(unittest.TestCase):
    def test_generic_and_standard_profiles(self):
        for profile in (None, "ieee-716-1989", "ieee-716-1995"):
            with self.subTest(profile=profile), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                (root / "a.as").write_text("C T0510 description$\nC T0300 test group 1$\n      APPLY X$\n", encoding="utf-8")
                (root / "b.as").write_text("B T0700 test group 2$\nC unfinished", encoding="utf-8")
                scope = resolve_source_scope(root, {"mode": "repository", "language": "atlas"})
                index = SourceIndex(root)
                request = {"scope": scope["scope"], "selection_id": scope["selection_id"]}
                if profile:
                    request["dialect"] = {"profile": profile}
                group = analyze_and_index_group(index, request)
                output = io.BytesIO()
                manifest = export_group(index, group["analysis_revision"], output,
                                        snapshot_id=group["analysis_snapshot"]["snapshot_id"])
                with zipfile.ZipFile(output) as archive:
                    comments = [json.loads(line) for line in archive.read("comments.jsonl").splitlines()]
                    self.assertEqual(len(comments), 4)
                    self.assertEqual([x["count"] for x in manifest["comment_coverage"]], [2, 2])
                    self.assertEqual(comments[2]["comment"]["kind"], "branch")
                    self.assertFalse(comments[3]["comment"]["terminated"])
                    for item in comments:
                        source = (root / item["path"]).read_text(encoding="utf-8")
                        span = item["comment"]["span"]
                        self.assertEqual(source[span["start"]["offset"]:span["end"]["offset"]],
                                         item["comment"]["text"])
                (root / "a.as").write_text("changed", encoding="utf-8")
                with self.assertRaises(ValueError):
                    export_group(index, group["analysis_revision"], io.BytesIO(),
                                 snapshot_id=group["analysis_snapshot"]["snapshot_id"])
                output = io.BytesIO()
                result = export_group(index, group["analysis_revision"], output,
                                      snapshot_id=group["analysis_snapshot"]["snapshot_id"], allow_historical=True)
                self.assertEqual(result["status"]["state"], "stale")


if __name__ == "__main__":
    unittest.main()
