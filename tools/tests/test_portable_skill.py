"""Verify the self-contained skill works when copied outside the office repository."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
SKILL_SRC = ROOT / ".agents/skills/office-doc-processor"
SHELL = shutil.which("pwsh.exe") or shutil.which("powershell.exe")
LINK_RE = re.compile(r"\[[^\]]+\]\(([^)]+)\)")


def make_mock_conda_env(path: Path, is_base: bool = False) -> Path:
    (path / "conda-meta").mkdir(parents=True, exist_ok=True)
    (path / "conda-meta/history").write_text("# mock history\n", encoding="ascii")
    (path / "python.exe").write_bytes(b"")
    if is_base:
        (path / "condabin").mkdir(parents=True, exist_ok=True)
        (path / "condabin/conda.bat").write_text("@echo off\n", encoding="ascii")
    return path


@unittest.skipUnless(os.name == "nt" and SHELL, "Windows PowerShell required")
class PortableSkillTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name)
        self.host_project = self.work / "other-project"
        self.skill = self.host_project / ".agents/skills/office-doc-processor"
        shutil.copytree(SKILL_SRC, self.skill)
        self.runner = self.skill / "scripts/run_in_office.bat"
        self.setup_ps1 = self.skill / "scripts/setup_office_runtime.ps1"
        self.parser = self.skill / "scripts/parse_docs.py"

    def clean_env(self, user_profile: Path) -> dict[str, str]:
        env = os.environ.copy()
        for key in (
            "OFFICE_PREFIX", "CONDA_PREFIX", "CONDA_DEFAULT_ENV", "CONDA_EXE",
            "MODELS_DATA_DIR", "MODELSCOPE_CACHE", "HF_HOME", "TORCH_HOME",
            "MINERU_TOOLS_CONFIG_JSON", "MINERU_MODEL_SOURCE",
        ):
            env.pop(key, None)
        env["USERPROFILE"] = str(user_profile)
        env["ProgramData"] = str(self.work / "empty-programdata")
        return env

    def run_ps1(self, env: dict[str, str], *args: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            [SHELL, "-NoProfile", "-NonInteractive", "-File", str(self.setup_ps1), *args],
            cwd=self.host_project, env=env, capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=60,
        )

    def run_bat(self, env: dict[str, str], *args: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            ["cmd.exe", "/c", str(self.runner), *args],
            cwd=self.host_project, env=env, capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=60,
        )

    def test_copied_skill_has_no_broken_local_links(self):
        md_files = [self.skill / "SKILL.md", *sorted((self.skill / "references").glob("*.md"))]
        for md in md_files:
            text = md.read_text(encoding="utf-8")
            for target in LINK_RE.findall(text):
                if target.startswith(("http://", "https://", "#")):
                    continue
                rel = target.split("#", 1)[0]
                resolved = (md.parent / rel).resolve()
                self.assertTrue(
                    resolved.is_relative_to(self.skill.resolve()) and resolved.exists(),
                    f"Broken or escaped link in {md.name}: {target}",
                )

    def test_portable_runner_discovery_and_guards(self):
        home = self.work / "home-runner"
        home.mkdir()
        env = self.clean_env(home)

        # Missing office environment
        missing = self.run_bat(env, "--where")
        self.assertNotEqual(missing.returncode, 0)
        self.assertIn("Could not find Conda environment", missing.stderr)

        # Refuse Conda base
        base = make_mock_conda_env(self.work / "base-conda", is_base=True)
        env_base = dict(env, OFFICE_PREFIX=str(base))
        refused = self.run_bat(env_base, "--where")
        self.assertNotEqual(refused.returncode, 0)
        self.assertIn("Refusing to use a Conda base", refused.stderr)

        # Ambiguous multiple office environments in environments.txt
        env_a = make_mock_conda_env(self.work / "condaA/envs/office")
        env_b = make_mock_conda_env(self.work / "condaB/envs/office")
        reg = home / ".conda/environments.txt"
        reg.parent.mkdir(parents=True)
        reg.write_text(f"{env_a}\n{env_b}\n", encoding="utf-8")
        ambig = self.run_bat(env, "--where")
        self.assertNotEqual(ambig.returncode, 0)
        self.assertIn("Multiple office environments found", ambig.stderr)

        # Unique office environment with etc/office-paths.ini
        reg.write_text(f"{env_a}\n", encoding="utf-8")
        models = self.work / "shared-models"
        ini = env_a / "etc/office-paths.ini"
        ini.parent.mkdir(parents=True)
        ini.write_text(
            f"MODELS_DATA_DIR={models}\n"
            f"MODELSCOPE_CACHE={models / 'modelscope'}\n"
            f"HF_HOME={models / 'huggingface'}\n"
            f"TORCH_HOME={models / 'torch'}\n"
            f"MINERU_TOOLS_CONFIG_JSON={models / 'mineru/mineru.json'}\n",
            encoding="utf-8",
        )
        ok = self.run_bat(env, "--where")
        self.assertEqual(ok.returncode, 0, ok.stdout + ok.stderr)
        self.assertIn(f'OFFICE_PREFIX="{env_a}"', ok.stdout)
        self.assertIn(f'MODELS_DATA_DIR="{models}"', ok.stdout)
        self.assertIn(f'MINERU_TOOLS_CONFIG_JSON="{models / "mineru/mineru.json"}"', ok.stdout)

        # Process env overrides office-paths.ini
        override_dir = self.work / "override-models"
        over = self.run_bat(dict(env, MODELS_DATA_DIR=str(override_dir)), "--where")
        self.assertEqual(over.returncode, 0, over.stdout + over.stderr)
        self.assertIn(f'MODELS_DATA_DIR="{override_dir}"', over.stdout)

    def test_preflight_check_and_models_binding(self):
        home = self.work / "home-setup"
        home.mkdir()
        env = self.clean_env(home)

        # 1. Missing Conda office -> exit 10
        r1 = self.run_ps1(env, "-Check", "-NoUserEnv")
        self.assertEqual(r1.returncode, 10, r1.stdout + r1.stderr)
        self.assertIn("STATUS_CONDA=MISSING", r1.stdout)
        self.assertIn("NEXT_ACTION=", r1.stdout)

        # 2. Register unique office, missing modelsData -> exit 11
        office_env = make_mock_conda_env(self.work / "condaOne/envs/office")
        reg = home / ".conda/environments.txt"
        reg.parent.mkdir(parents=True)
        reg.write_text(f"{office_env}\n", encoding="utf-8")
        r2 = self.run_ps1(env, "-Check", "-NoUserEnv")
        self.assertEqual(r2.returncode, 11, r2.stdout + r2.stderr)
        self.assertIn("STATUS_CONDA=OK", r2.stdout)
        self.assertIn("STATUS_MODELS_DIR=MISSING", r2.stdout)
        self.assertIn("NEXT_ACTION=", r2.stdout)

        # 3. Refuse system drive unless -AllowSystemDrive is passed
        models_dir = self.work / "modelsData"
        sys_drive = (os.environ.get("SystemDrive") or "").rstrip("\\").lower()
        if sys_drive and str(models_dir).lower().startswith(sys_drive):
            blocked = self.run_ps1(env, "-ModelsDir", str(models_dir), "-NoUserEnv")
            self.assertNotEqual(blocked.returncode, 0)
            self.assertFalse(models_dir.exists())

        # 4. Dry-run creates nothing
        dry = self.run_ps1(env, "-ModelsDir", str(models_dir), "-AllowSystemDrive", "-NoUserEnv", "-DryRun")
        self.assertEqual(dry.returncode, 0, dry.stdout + dry.stderr)
        self.assertIn("DRY_RUN=1", dry.stdout)
        self.assertFalse(models_dir.exists())
        self.assertFalse((office_env / "etc/office-paths.ini").exists())

        # 5. Actual bind creates layout + office-paths.ini and passes basic -Check
        bound = self.run_ps1(env, "-ModelsDir", str(models_dir), "-AllowSystemDrive", "-NoUserEnv")
        self.assertEqual(bound.returncode, 0, bound.stdout + bound.stderr)
        self.assertIn("STATUS_CONDA=OK", bound.stdout)
        self.assertIn("STATUS_MODELS_DIR=OK", bound.stdout)
        self.assertIn("STATUS_MINERU_MODELS=MISSING", bound.stdout)
        self.assertIn("READY=OK", bound.stdout)
        for sub in ("modelscope", "huggingface", "torch", "mineru"):
            self.assertTrue((models_dir / sub).is_dir())
        self.assertTrue((models_dir / "README.md").is_file())
        self.assertTrue((office_env / "etc/office-paths.ini").is_file())

        # 6. -RequireMinerU exits 12 until mineru.json points to an existing pipeline dir
        need_m = self.run_ps1(env, "-Check", "-RequireMinerU", "-NoUserEnv")
        self.assertEqual(need_m.returncode, 12, need_m.stdout + need_m.stderr)
        self.assertIn("STATUS_MINERU_MODELS=MISSING", need_m.stdout)

        pipe_dir = models_dir / "modelscope/models/mock-pipeline"
        pipe_dir.mkdir(parents=True)
        (models_dir / "mineru/mineru.json").write_text(
            json.dumps({"models-dir": {"pipeline": str(pipe_dir)}}),
            encoding="utf-8",
        )
        # Empty pipeline directory must still report MISSING
        empty_m = self.run_ps1(env, "-Check", "-RequireMinerU", "-NoUserEnv")
        self.assertEqual(empty_m.returncode, 12, empty_m.stdout + empty_m.stderr)
        self.assertIn("STATUS_MINERU_MODELS=MISSING", empty_m.stdout)

        (pipe_dir / "config.json").write_text("{}", encoding="utf-8")
        ready_m = self.run_ps1(env, "-Check", "-RequireMinerU", "-NoUserEnv")
        self.assertEqual(ready_m.returncode, 0, ready_m.stdout + ready_m.stderr)
        self.assertIn("STATUS_MINERU_MODELS=OK", ready_m.stdout)
        self.assertIn("READY=OK", ready_m.stdout)

        # Repo wrapper tools/setup_models.ps1 forwards exit codes cleanly
        wrapper = subprocess.run(
            [SHELL, "-NoProfile", "-NonInteractive", "-File", str(ROOT / "tools/setup_models.ps1"),
             "-Check", "-OfficePrefix", str(self.work / "nonexistent"), "-NoUserEnv"],
            cwd=ROOT, env=env, capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=60,
        )
        self.assertEqual(wrapper.returncode, 10, wrapper.stdout + wrapper.stderr)
        self.assertIn("STATUS_CONDA=MISSING", wrapper.stdout)

    def test_copied_skill_parses_document_outside_repo(self):
        task = self.host_project / "doc-task"
        raw = task / "raw"
        raw.mkdir(parents=True)
        (raw / "table.csv").write_text("item,count\nportable,42\n", encoding="utf-8")
        home = self.work / "home-real"
        home.mkdir()
        env = self.clean_env(home)
        env["OFFICE_PREFIX"] = sys.prefix
        res = self.run_bat(env, "python", "-X", "utf8", str(self.parser), str(task), "--engine", "markitdown")
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertIn("parsed=1", res.stdout)
        md, = (task / "parsed").rglob("*.md")
        self.assertIn("portable", md.read_text(encoding="utf-8"))

    def test_runner_preserves_and_enforces_loopback_no_proxy(self):
        home = self.work / "home-proxy"
        home.mkdir()
        env = self.clean_env(home)
        env["OFFICE_PREFIX"] = sys.prefix
        for key in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "NO_PROXY",
                    "http_proxy", "https_proxy", "all_proxy", "no_proxy"):
            env.pop(key, None)

        # Without proxy env vars, do not inject NO_PROXY for generic commands
        # (preserves Windows registry system proxy for pip / model downloads).
        r0 = self.run_bat(env, "python", "-c", "import os; print('NO_PROXY=' + os.environ.get('NO_PROXY', ''))")
        self.assertEqual(r0.returncode, 0, r0.stdout + r0.stderr)
        self.assertEqual(r0.stdout.strip(), "NO_PROXY=")

        # With HTTP_PROXY set, automatically enforce loopback NO_PROXY.
        r1 = self.run_bat(dict(env, HTTP_PROXY="http://127.0.0.1:7890"), "python", "-c",
                          "import os; print(os.environ.get('NO_PROXY', ''))")
        self.assertEqual(r1.returncode, 0, r1.stdout + r1.stderr)
        self.assertEqual(r1.stdout.strip(), "127.0.0.1,localhost")

        # Existing NO_PROXY entries are preserved without duplicates.
        r2 = self.run_bat(dict(env, HTTP_PROXY="http://127.0.0.1:7890", NO_PROXY="corp.local, localhost"),
                          "python", "-c", "import os; print(os.environ.get('NO_PROXY', ''))")
        self.assertEqual(r2.returncode, 0, r2.stdout + r2.stderr)
        self.assertEqual(r2.stdout.strip(), "corp.local, localhost,127.0.0.1")

        # Wildcard NO_PROXY is preserved untouched.
        r3 = self.run_bat(dict(env, HTTP_PROXY="http://127.0.0.1:7890", NO_PROXY="*"), "python", "-c",
                          "import os; print(os.environ.get('NO_PROXY', ''))")
        self.assertEqual(r3.returncode, 0, r3.stdout + r3.stderr)
        self.assertEqual(r3.stdout.strip(), "*")

        # Direct mineru invocation always gets loopback NO_PROXY even without proxy env vars.
        mock_mineru = self.work / "mineru.cmd"
        mock_mineru.write_text("@echo off\r\necho NO_PROXY=%NO_PROXY%\r\n", encoding="ascii")
        r4 = self.run_bat(env, str(mock_mineru))
        self.assertEqual(r4.returncode, 0, r4.stdout + r4.stderr)
        self.assertEqual(r4.stdout.strip(), "NO_PROXY=127.0.0.1,localhost")


if __name__ == "__main__":
    unittest.main()
