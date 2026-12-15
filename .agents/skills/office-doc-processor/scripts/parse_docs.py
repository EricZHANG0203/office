"""Extract selected raw/ files locally. Keep verified versions under parsed/."""
import argparse
from collections import Counter
from hashlib import file_digest, sha256
from importlib.metadata import version
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from time import sleep

OFFICE = {".docx", ".pptx", ".xlsx"}
IMAGES = {".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff", ".webp"}
ENGINES = {
    "mineru": OFFICE | IMAGES | {".pdf"},
    "markitdown": OFFICE | {".pdf", ".csv", ".html", ".htm", ".xls"},
}


def digest(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def inside(root, path):
    if not path.resolve().is_relative_to(root.resolve()):
        raise ValueError(f"Path escapes {root.name}: {path}")
    return path


def products(folder):
    files = {}
    for path in sorted(folder.rglob("*")):
        if path.is_symlink() or path.is_junction():
            raise ValueError("Linked result is not portable")
        if path.is_file() and (path.suffix.lower() == ".md" or "images" in path.relative_to(folder).parts):
            files[path.relative_to(folder).as_posix()] = digest(path)
    return files


def find_cached(parent, key):
    for folder in sorted(parent.glob(key[:16] + "-*"), reverse=True):
        try:
            inside(parent, folder)
            record = json.loads(inside(folder, folder / "manifest.json").read_text(encoding="utf-8"))
            if record["key"] == key and record["products"] == products(folder):
                result = inside(folder, folder / record["markdown"])
                if record["markdown"] in record["products"] and result.is_file():
                    return result
        except (OSError, ValueError, KeyError, TypeError):
            continue
    return None


def publish(work, target):
    """A Windows scanner may briefly hold a new output file open."""
    for delay in (0.1, 0.3, 0.6, None):
        try:
            work.rename(target)
            return
        except OSError as exc:
            if (delay is None or getattr(exc, "winerror", None) not in {5, 32, 33}
                    or target.exists() or not work.is_dir()):
                raise
            sleep(delay)


def ensure_loopback_no_proxy(env):
    """Keep MinerU's local 127.0.0.1 API off external HTTP proxies."""
    raw = env.get("NO_PROXY") or env.get("no_proxy") or ""
    tokens = [item.strip() for item in raw.split(",") if item.strip()]
    if "*" in tokens:
        return
    lower = {item.lower() for item in tokens}
    for host in ("127.0.0.1", "localhost"):
        if host not in lower:
            tokens.append(host)
            lower.add(host)
    value = ",".join(tokens)
    if os.name == "nt":
        for key in [k for k in env if k.lower() == "no_proxy"]:
            del env[key]
        env["NO_PROXY"] = value
    else:
        env["NO_PROXY"] = value
        env["no_proxy"] = value


def extract(task, source, engine, lang):
    rel = source.relative_to(task / "raw")
    parent = inside(task / "parsed", task / "parsed" / rel)
    metadata = dict(source=rel.as_posix(), sha256=digest(source), engine=engine,
                    version=version(engine), options=["-m", "auto", "-b", "pipeline", "-l", lang]
                    if engine == "mineru" else [])
    key = sha256(json.dumps(metadata, sort_keys=True).encode()).hexdigest()
    cached = find_cached(parent, key)
    if cached:
        return "reused", cached

    exe = Path(sys.prefix) / "Scripts" / (engine + ".exe")
    tmp = task / "tmp"
    tmp.mkdir(exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix=key[:16] + "-", dir=tmp))
    env = os.environ.copy()
    if engine == "mineru":
        env.setdefault("MINERU_MODEL_SOURCE", "local")
        ensure_loopback_no_proxy(env)
        command = [exe, "-p", source, "-o", work, *metadata["options"]]
    else:
        command = [exe, source, "-o", work / (source.stem + ".md")]
    log = tmp / (work.name + ".log")
    with log.open("wb") as stream:
        result = subprocess.run(command, env=env, stdout=stream, stderr=subprocess.STDOUT)
    if result.returncode:
        raise ValueError(f"{engine} exit {result.returncode}, see {log}")
    markdown = list(work.rglob("*.md"))
    if len(markdown) != 1 or not markdown[0].read_text(encoding="utf-8-sig").strip():
        raise ValueError(f"Missing, empty or ambiguous Markdown in {work}")
    if digest(source) != metadata["sha256"]:
        raise ValueError("Source changed while parsing. Retry after saving it.")
    name = markdown[0].relative_to(work).as_posix()
    metadata.update(key=key, products=products(work), markdown=name)
    (work / "manifest.json").write_text(json.dumps(metadata, ensure_ascii=False, indent=2),
                                        encoding="utf-8")
    parent.mkdir(parents=True, exist_ok=True)
    target = parent / work.name
    publish(work, target)
    return "parsed", target / name


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task", type=Path, help="Task folder containing raw/")
    parser.add_argument("files", nargs="*", help="Optional file names relative to raw/")
    parser.add_argument("--engine", choices=["auto", *ENGINES], default="auto")
    parser.add_argument("--lang", choices=["ch", "en"], default="ch")
    args = parser.parse_intermixed_args()
    task = args.task.resolve()
    raw = task / "raw"
    if not raw.is_dir():
        parser.error("Expected a task with a raw/ directory")
    for folder in (raw, task / "parsed", task / "tmp"):
        if folder.is_symlink() or folder.is_junction():
            parser.error(f"Expected a regular directory: {folder}")
    if args.files:
        if any(Path(f).anchor or ".." in Path(f).parts for f in args.files):
            parser.error("Only relative paths under raw/ are accepted")
        sources = list(dict.fromkeys(raw / f for f in args.files))
    else:
        sources = sorted(p for p in raw.rglob("*") if p.is_file())
    counts = Counter()
    for source in sources:
        rel = source.relative_to(raw)
        ext = source.suffix.lower()
        engine = args.engine
        if engine == "auto":
            engine = "mineru" if ext == ".pdf" or ext in IMAGES else "markitdown"
        try:
            inside(raw, source)
            if not source.is_file():
                raise FileNotFoundError(rel)
            if source.name.startswith("~$") or ext not in ENGINES[engine]:
                status, info = "skipped", "locked/unsupported or read directly"
            else:
                status, info = extract(task, source, engine, args.lang)
        except (OSError, ValueError, ImportError, subprocess.SubprocessError) as exc:
            status, info = "failed", str(exc)
        counts[status] += 1
        print(f"{status}: {rel} -> {info}", flush=True)
    print(f"total={len(sources)}", *(f"{k}={counts[k]}" for k in ("parsed", "reused", "skipped", "failed")))
    return 1 if counts["failed"] else 0


if __name__ == "__main__":
    sys.exit(main())
