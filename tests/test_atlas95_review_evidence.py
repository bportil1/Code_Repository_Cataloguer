"""Local review records are bound to working-tree contents."""
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from scripts.atlas95_review_evidence import fingerprint, repository_root, evidence_path

SCRIPT = Path(__file__).resolve().parents[1] / 'scripts' / 'atlas95_review_evidence.py'


class ReviewEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        subprocess.run(['git', 'init', '-q', str(self.root)], check=True)
        (self.root / 'source.as').write_text('C example note $\n', encoding='utf-8')
        subprocess.run(['git', '-C', str(self.root), 'add', 'source.as'], check=True)

    def cli(self, *args):
        return subprocess.run([sys.executable, str(SCRIPT), '--repo', str(self.root), *args],
                              capture_output=True, text=True)

    def test_record_and_invalidate(self):
        initial = self.cli('init')
        self.assertEqual(initial.returncode, 0, initial.stderr)
        revision = json.loads(initial.stdout)['checkout_sha256']
        result = self.cli('record', 'comment_boundaries', 'passed', '--note', 'Checked synthetic fixture')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)['checks']['comment_boundaries']['status'], 'passed')
        self.assertEqual(fingerprint(self.root), revision)
        (self.root / 'source.as').write_text('C changed note $\n', encoding='utf-8')
        self.assertNotEqual(self.cli('status').returncode, 0)
        self.assertTrue(evidence_path(self.root, revision).exists())
        self.assertEqual(self.cli('init').returncode, 0)

    def test_notes_and_duplicate_init(self):
        self.assertEqual(repository_root(self.root), self.root)
        self.assertEqual(self.cli('init').returncode, 0)
        self.assertNotEqual(self.cli('init').returncode, 0)
        self.assertNotEqual(self.cli('record', 'pah_instance', 'passed').returncode, 0)
        self.assertEqual(self.cli('record', 'pah_instance', 'pending').returncode, 0)

    def test_untracked_and_deleted_files_affect_identity(self):
        initial = fingerprint(self.root)
        (self.root / 'extra.py').write_text('x = 1\n', encoding='utf-8')
        self.assertNotEqual(fingerprint(self.root), initial)
        (self.root / 'extra.py').unlink()
        self.assertEqual(fingerprint(self.root), initial)
        (self.root / 'source.as').unlink()
        self.assertNotEqual(fingerprint(self.root), initial)


if __name__ == '__main__':
    unittest.main()
