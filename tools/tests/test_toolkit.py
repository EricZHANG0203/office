"""Keep private inputs, local configuration and Git rules out of publication mistakes."""
import io
from pathlib import Path
from shutil import copyfile
import tempfile
import unittest
import zipfile

from tools.export_toolkit import FILES, ROOT, archive, collect


class ToolkitTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        for name in FILES:
            target = self.root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            copyfile(ROOT / name, target)

    def test_private_files_excluded(self):
        for name in ("raw/source.pdf", "工作/事项.md", "draft.md", "tools/private.py",
                     "envs/office.local.ini", "envs/update-review.md", "AI.md",
                     ".agents/skills/other/SKILL.md", ".cache/backup.zip"):
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"private input")
        with zipfile.ZipFile(io.BytesIO(archive(collect(self.root)))) as bundle:
            self.assertEqual(set(bundle.namelist()), FILES)
            self.assertNotIn(b"private input", [bundle.read(name) for name in bundle.namelist()])
            self.assertIsNone(bundle.testzip())

    def test_rule_and_content_checks(self):
        ignore = self.root / ".gitignore"
        original = ignore.read_bytes()
        ignore.write_bytes(original + b"\n!/raw/\n")
        with self.assertRaises(ValueError):
            collect(self.root)
        ignore.write_bytes(original)
        (self.root / "AGENTS.md").write_text("X:" + "/local/workspace", encoding="utf-8")
        with self.assertRaises(ValueError):
            collect(self.root)
