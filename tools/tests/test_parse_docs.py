"""Integration checks with small synthetic CSV files. Requires office + MarkItDown."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

from tools import parse_docs as parse_docs_wrapper
from tools.parse_docs import ensure_loopback_no_proxy, publish

SCRIPT = Path(__file__).resolve().parents[1] / "parse_docs.py"


class ParseDocsTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.task = Path(temp.name)
        self.raw = self.task / "raw"
        self.source = self.raw / "中文 路径/试验.csv"
        self.source.parent.mkdir(parents=True)
        self.original = "名称,数量\n样品,123\n"
        self.source.write_text(self.original, encoding="utf-8")

    def parse(self, *files, expected=0):
        run = subprocess.run([sys.executable, "-X", "utf8", SCRIPT, self.task, *files],
                             encoding="utf-8", capture_output=True, timeout=90)
        self.assertEqual(run.returncode, expected, run.stdout + run.stderr)
        return run.stdout

    def test_versioned_results(self):
        self.assertIn("parsed=1", self.parse())
        result, = (self.task / "parsed").rglob("*.md")
        self.assertIn("123", result.read_text(encoding="utf-8"))
        self.assertIn("reused=1", self.parse())
        self.assertEqual(self.source.read_text(encoding="utf-8"), self.original)
        result.write_text("Edited", encoding="utf-8")
        self.assertIn("parsed=1", self.parse())
        self.assertEqual(result.read_text(encoding="utf-8"), "Edited")
        self.source.write_text("名称,数量\n样品,456\n", encoding="utf-8")
        self.assertIn("parsed=1", self.parse())
        bodies = [p.read_text(encoding="utf-8") for p in (self.task / "parsed").rglob("*.md")]
        self.assertEqual(len(bodies), 3)
        self.assertTrue(any("456" in text for text in bodies))
        self.assertFalse((self.task / "output").exists())

    def test_selection_and_failure_isolation(self):
        (self.raw / "notes.md").write_text("Read directly", encoding="utf-8")
        self.parse("../outside.csv", expected=2)
        self.assertFalse((self.task / "tmp").exists())
        out = self.parse("missing.csv", "notes.md", "--engine", "markitdown",
                         "中文 路径/试验.csv", expected=1)
        self.assertIn("total=3 parsed=1 reused=0 skipped=1 failed=1", out)

    @patch.object(parse_docs_wrapper._MOD, "sleep")
    def test_short_windows_lock(self, wait):
        locked = PermissionError("busy")
        locked.winerror = 5
        work = Mock()
        work.is_dir.return_value = True
        work.rename.side_effect = [locked, None]
        publish(work, self.task / "new")
        self.assertEqual(work.rename.call_count, 2)
        wait.assert_called_once()

        work.rename.side_effect = locked
        with self.assertRaises(PermissionError):
            publish(work, self.raw)
        self.assertEqual(work.rename.call_count, 3)

    def test_loopback_no_proxy_guard(self):
        env = {}
        ensure_loopback_no_proxy(env)
        self.assertEqual(env["NO_PROXY"], "127.0.0.1,localhost")

        env = {"NO_PROXY": "corp.local, localhost"}
        ensure_loopback_no_proxy(env)
        self.assertEqual(env["NO_PROXY"], "corp.local,localhost,127.0.0.1")

        env = {"NO_PROXY": "*"}
        ensure_loopback_no_proxy(env)
        self.assertEqual(env["NO_PROXY"], "*")


if __name__ == "__main__":
    unittest.main()
