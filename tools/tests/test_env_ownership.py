"""Restore manifests must never ask pip to reinstall a Conda-owned distribution."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from tools import check_env


class OwnershipTests(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.prefix = Path(root.name)
        self.meta = self.prefix / "conda-meta"
        self.meta.mkdir()
        (self.meta / "state").write_text(json.dumps(
            {"env_vars": {"PYTHONUTF8": "1", "PYTHONNOUSERSITE": "1"}}))
        active = patch.object(check_env, "PREFIX", self.prefix)
        active.start()
        self.addCleanup(active.stop)
        for name in check_env.EXPLICIT_PINS:
            self.record(name, [])

    def record(self, name, files):
        data = dict(name=name, version="3.12.12", build="test_netlib" if name == "libblas" else "test",
                    subdir="win-64", files=files)
        (self.meta / f"{name}.json").write_text(json.dumps(data))

    def distribution(self, name):
        folder = self.prefix / "Lib/site-packages" / f"{name}-1.0.dist-info"
        folder.mkdir(parents=True)
        path = folder / "METADATA"
        path.write_text(f"Metadata-Version: 2.1\nName: {name}\nVersion: 1.0\n")
        (folder / "INSTALLER").write_text("pip\n")
        return path.relative_to(self.prefix).as_posix()

    def test_renamed_conda_package_and_pip_fallback(self):
        self.record("matplotlib-base", [self.distribution("matplotlib")])
        self.distribution("reader_extra")
        files = check_env.snapshot()
        self.assertIn("matplotlib-base==3.12.12", files["office.yml"])
        self.assertIn("libblas=*=*_netlib", files["office.yml"])
        self.assertNotIn("matplotlib", files["requirements.txt"])
        self.assertIn("reader-extra==1.0", files["requirements.txt"])

    def test_detect_ownership_conflicts_and_missing_metadata(self):
        path = self.distribution("shared")
        self.record("one", [path])
        self.record("two", [path])
        with self.assertRaisesRegex(ValueError, "Multiple Conda owners"):
            check_env.snapshot()
        self.record("two", ["Lib/site-packages/missing-1.0.dist-info/METADATA"])
        with self.assertRaisesRegex(ValueError, "Missing Conda file"):
            check_env.snapshot()

    def test_fresh_solve_can_add_but_not_replace_project_pins(self):
        baseline = "name: office\ndependencies:\n  - reader==1.0\n"
        expanded = baseline + "  - helper==2.0\n"
        self.assertEqual(check_env.extra_conda_specs(baseline, expanded), ["helper==2.0"])
        for changed in (expanded.replace("1.0", "2.0"), expanded.replace("office", "base"),
                        expanded.replace("  - reader==1.0\n", "")):
            self.assertFalse(check_env.extra_conda_specs(baseline, changed))

    def test_bootstrap_never_overwrites_conda_with_pip(self):
        self.record("pip", [self.distribution("pip")])
        self.record("renamed", [self.distribution("test_reader")])
        with patch.object(check_env, "ENV", self.prefix):
            file = self.prefix / "requirements.txt"
            file.write_text("other==1.0\n", encoding="utf-8")
            check_env.check_fallbacks()
            file.write_text("test-reader==2.0\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Conda already provides"):
                check_env.check_fallbacks()
