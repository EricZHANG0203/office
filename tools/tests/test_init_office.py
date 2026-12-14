"""Exercise the Windows bootstrap without installing packages or changing any environment."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
SHELL = shutil.which("pwsh.exe") or shutil.which("powershell.exe")


@unittest.skipUnless(os.name == "nt" and SHELL, "Windows PowerShell required")
class BootstrapTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name)
        self.repo = self.work / "tool kit"
        (self.repo / "tools").mkdir(parents=True)
        (self.repo / "envs").mkdir()
        self.ini = self.repo / "envs/office.local.ini"
        for rel in ("tools/init_office.ps1", "envs/office.yml", "envs/requirements.txt"):
            shutil.copyfile(ROOT / rel, self.repo / rel)
        # Mock only the manager. Never create a real environment or touch the network here.
        self.manager = self.work / "mock conda.ps1"
        self.manager.write_text("""
$args -join ' ' | Add-Content -LiteralPath $env:CALLS -Encoding ascii
if ($args[0] -eq 'info') { Write-Output $env:INFO; exit 0 }
if ($args -contains '--dry-run') { Write-Output '{}'; exit 0 }
exit 17
""", encoding="ascii")
        self.calls = self.work / "calls"
        self.info = dict(platform="win-64", root_prefix=str(self.work / "base"),
                         envs=[], envs_dirs=[str(self.work / "envs")])

    def invoke(self, *options, fail=False):
        env = os.environ.copy()
        for key in ("OFFICE_PREFIX", "CONDA_PREFIX", "CONDA_DEFAULT_ENV", "CONDA_EXE"):
            env.pop(key, None)
        env.update(CALLS=str(self.calls), INFO=json.dumps(self.info), USERPROFILE=str(self.work))
        result = subprocess.run(
            [SHELL, "-NoProfile", "-NonInteractive", "-File", self.repo / "tools/init_office.ps1",
             "-CondaExe", self.manager, *options], cwd=self.work, env=env,
            capture_output=True, timeout=60,
        )
        self.assertEqual(result.returncode != 0, fail, result.stdout + result.stderr)
        return self.calls.read_text(encoding="ascii").splitlines()

    def test_plan_only_outside_repo(self):
        calls = self.invoke("-DryRun")
        self.assertEqual(len(calls), 2)
        self.assertIn("env create --prefix", calls[1])
        self.assertIn(str(self.work / "envs/office"), calls[1])
        self.assertIn("--dry-run", calls[1])
        self.assertFalse(self.ini.exists())
        self.assertFalse((self.work / "envs").exists())

    def test_creation_failure_does_not_bind(self):
        calls = self.invoke("-Prefix", "new office", fail=True)
        self.assertIn(str(self.work / "new office"), calls[-1])
        self.assertNotIn("--dry-run", calls[-1])
        self.assertFalse(self.ini.exists())

    def test_refuses_base_nonempty_and_ambiguous(self):
        self.invoke("-Prefix", self.info["root_prefix"], fail=True)
        self.invoke("-Prefix", self.repo, fail=True)
        self.info["envs"] = [str(self.work / k / "office") for k in ("a", "b")]
        for path in self.info["envs"]:
            Path(path).mkdir(parents=True)
        calls = self.invoke(fail=True)
        self.assertTrue(all(call == "info --json" for call in calls))
        self.assertFalse(self.ini.exists())

    def test_explicit_existing_prefix_check_only(self):
        original = b"OFFICE_PREFIX=unrelated\n"
        self.ini.write_bytes(original)
        verified = self.repo / "tools/checked"
        (self.repo / "tools/check_env.py").write_text(
            "from pathlib import Path\nimport sys\n"
            "Path(__file__).with_name('checked').write_text(sys.prefix, encoding='utf8')\n",
            encoding="ascii",
        )
        pending = (Path(sys.prefix) / "conda-meta/office-init.pending").exists()
        calls = self.invoke("-Prefix", sys.prefix, fail=pending)
        self.assertEqual(calls, ["info --json"])
        if pending:
            self.assertFalse(verified.exists())
        else:
            self.assertEqual(Path(verified.read_text(encoding="utf8")), Path(sys.prefix))
        self.assertEqual(self.ini.read_bytes(), original)

    def test_resume_does_not_accept_foreign_or_stale_prefix(self):
        prefix = self.work / "incomplete"
        meta = prefix / "conda-meta"
        meta.mkdir(parents=True)
        (prefix / "python.exe").touch()
        (meta / "history").touch()
        self.invoke("-Prefix", prefix, "-Resume", fail=True)
        marker = meta / "office-init.pending"
        marker.write_text("different manifests", encoding="ascii")
        self.invoke("-Prefix", prefix, "-Resume", fail=True)
        self.assertFalse(self.ini.exists())
        self.assertEqual(marker.read_text(encoding="ascii"), "different manifests")
