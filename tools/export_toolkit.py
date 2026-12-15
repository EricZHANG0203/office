"""Validate and optionally export the public toolkit without scanning task folders."""
import argparse
import hashlib
import io
from pathlib import Path
import re
import stat
import zipfile

ROOT = Path(__file__).resolve().parents[1]
SKILL = ".agents/skills/office-doc-processor"
REFERENCES = (
    "delivery", "document-parsing", "environment", "excel", "format-and-tools",
    "literature", "pdf", "pipeline", "powerpoint", "runtime", "tool-updates", "word",
)
SCRIPTS = ("parse_docs.py", "run_in_office.bat", "setup_office_runtime.ps1")
FILES = {
    ".gitattributes", ".gitignore", "AGENTS.md", "envs/office.yml", "envs/requirements.txt",
    "tools/check_env.py", "tools/parse_docs.py", "tools/run_in_office.bat",
    "tools/export_toolkit.py", "tools/init_office.ps1", "tools/setup_models.ps1",
    "tools/tests/test_env_ownership.py", "tools/tests/test_init_office.py",
    "tools/tests/test_office.py", "tools/tests/test_parse_docs.py",
    "tools/tests/test_portable_skill.py", "tools/tests/test_toolkit.py",
    f"{SKILL}/SKILL.md",
    *(f"{SKILL}/scripts/{name}" for name in SCRIPTS),
    *(f"{SKILL}/references/{name}.md" for name in REFERENCES),
}
# Only flag common mistakes. Review the actual text before sharing.
SENSITIVE = re.compile(
    r"(?i)(?:\b[a-z]:[\\/](?!/)|/(?:home|Users)/[^/\s]+/|"
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----|(?:gh[pousr]_|github_pat_|sk-)[\w-]{20,}|"
    r"https?://[^/\s]+:[^/\s]+@|(?:api[_-]?key|password|secret|token)\s*[:=]\s*['\"][a-z0-9_.-]{12,})"
)


def check_path(root, name):
    path = root
    for part in Path(name).parts:
        path /= part
        if path.is_symlink() or path.is_junction():
            raise ValueError(f"Linked path: {name}")
    info = path.stat()
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > 256 * 1024:
        raise ValueError(f"Unexpected file type, link count or size: {name}")
    return path


def collect(root):
    files = {}
    for name in sorted(FILES):
        data = check_path(root, name).read_bytes()
        content = data.decode("utf-8-sig")
        if "\0" in content or SENSITIVE.search(content):
            raise ValueError(f"Check {name} for binary data, local paths or credentials")
        if name == ".gitignore":
            active = [s for s in content.splitlines() if s and not s.startswith("#")]
            dirs = {f"!/{p.as_posix()}/" for f in FILES for p in Path(f).parents if p != Path(".")}
            allowed = dirs | {f"!/{f}" for f in FILES}
            if active[:1] != ["*"] or set(active[1:]) != allowed or len(active) != len(allowed) + 1:
                raise ValueError("Git exclusions and toolkit file list disagree")
        files[name] = data
    return files


def archive(files):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as out:
        for name in sorted(FILES):
            out.writestr(zipfile.ZipInfo(name), files[name], compress_type=zipfile.ZIP_DEFLATED)
    return buf.getvalue()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--zip", action="store_true", help="Write a local ZIP under .cache/")
    args = parser.parse_args()
    files = collect(ROOT)
    print("\n".join(files))
    print(f"Checked {len(files)} explicitly allowed files")
    if args.zip:
        data = archive(files)
        digest = hashlib.sha256(data).hexdigest()
        cache = ROOT / ".cache"
        if cache.is_symlink() or cache.is_junction():
            raise ValueError("Invalid cache directory")
        cache.mkdir(exist_ok=True)
        output = cache / f"office-toolkit-{digest[:12]}.zip"
        if not output.exists():
            with output.open("xb") as stream:
                stream.write(data)
        if output.is_symlink() or output.read_bytes() != data:
            raise ValueError("Archive verification failed")
        print(f"{output}\nSHA256 {digest}")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError) as exc:
        raise SystemExit(str(exc)) from exc
