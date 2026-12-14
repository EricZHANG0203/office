"""Check the current office environment, optionally refresh its Windows snapshot."""
import argparse
from importlib import import_module, metadata
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
PREFIX = Path(sys.prefix)
ENV = ROOT / "envs"
# Other Python packages are identified from Conda's file ownership records.
EXPLICIT_PINS = {"python", "pandoc", "typing-extensions", "libblas", "nomkl"}
DIST_RECORD = re.compile(
    r"Lib/site-packages/[^/]+\.(?:dist-info/METADATA|egg-info/PKG-INFO)", re.I
)


def dist_name(name):
    return re.sub(r"[-_.]+", "-", name).lower()


def conda_owners(prefix, record):
    """Map Python distribution names to Conda packages, including renamed packages."""
    for relative in record["files"]:
        if DIST_RECORD.fullmatch(relative):
            path = prefix / relative
            if not path.is_file():
                raise ValueError(f"Missing Conda file: {relative}")
            dist = metadata.Distribution.at(path.parent)
            yield dist_name(dist.name)


def check_fallbacks():
    """Before pip runs, refuse unpinned entries and Conda-owned distributions."""
    owners = set()
    for file in (PREFIX / "conda-meta").glob("*.json"):
        owners.update(conda_owners(PREFIX, json.loads(file.read_text(encoding="utf-8"))))
    if "pip" not in owners:
        raise ValueError("Missing Conda-managed pip in the target environment")
    for line in (ENV / "requirements.txt").read_text(encoding="utf-8-sig").splitlines():
        if not line or line.startswith("#"):
            continue
        if not re.fullmatch(r"[\w.-]+==[\w.+-]+", line):
            raise ValueError("Expected only pinned package names in requirements.txt")
        package = dist_name(line.split("==")[0])
        if package in owners:
            raise ValueError(f"Conda already provides {package}. Review the fallback pins.")


def snapshot():
    """Separate application pins, the exact local inventory and pip wheels."""
    records, pins, owners = [], [], {}
    for path in (PREFIX / "conda-meta").glob("*.json"):
        item = json.loads(path.read_text(encoding="utf-8"))
        if item["subdir"] not in {"win-64", "noarch"}:
            raise ValueError(f"Unexpected platform in {path.name}")
        records.append("{name}={version}={build}".format(**item))
        provided = set(conda_owners(PREFIX, item))
        for name in provided:
            if name in owners:
                raise ValueError(f"Multiple Conda owners for {name}")
            owners[name] = item["name"]
        if provided or item["name"] in EXPLICIT_PINS:
            version = item["version"]
            if item["name"] == "python":
                pins.append("python=" + ".".join(version.split(".")[:2]))
            elif item["name"] == "libblas":
                # The MKL build also brings in a second OpenMP runtime on Windows.
                if not item["build"].endswith("_netlib"):
                    raise ValueError("The office CUDA wheels require the tested Netlib BLAS configuration")
                pins.append("libblas=*=*_netlib")
            else:
                pins.append(f"{item['name']}=={version}")
    missing = EXPLICIT_PINS - {pin.split("=")[0] for pin in pins}
    if missing:
        raise ValueError(f"Missing Conda dependencies: {sorted(missing)}")
    variables = {}
    state = PREFIX / "conda-meta" / "state"
    if state.is_file():
        variables = json.loads(state.read_text(encoding="utf-8")).get("env_vars", {})
    flags = ("PYTHONUTF8", "PYTHONNOUSERSITE")
    if any(variables.get(key) != "1" for key in flags):
        raise ValueError("Check office environment variables in references/environment.md")
    yml = ["# Windows x64. Install Conda dependencies first, then requirements.txt.",
           "name: office", "channels:", "  - conda-forge", "  - defaults", "dependencies:"]
    yml.extend("  - " + spec for spec in sorted(pins))
    yml.append("variables:")
    yml.extend(f'  {key}: "1"' for key in flags)

    seen, wheels = set(), []
    for dist in metadata.distributions(path=[str(PREFIX / "Lib/site-packages")]):
        name = dist_name(dist.name)
        if name in seen:
            raise ValueError(f"Duplicate package metadata: {name}")
        seen.add(name)
        if name in owners:
            continue
        if (dist.read_text("INSTALLER") or "").strip() != "pip":
            raise ValueError(f"Unresolved package owner: {name}")
        if dist.read_text("direct_url.json"):
            raise ValueError(f"Check source of {name} before exporting")
        wheels.append(f"{name}=={dist.version}")
    req = ["# pip fallbacks only. Restore office.yml first. See the environment SOP for CUDA."]
    print(f"Snapshot: {len(records)} Conda packages ({len(owners)} Python distributions), "
          f"{len(wheels)} pip fallbacks")
    return {"office.yml": "\n".join(yml) + "\n",
            "conda-builds.txt": "# Inventory only. Use office.yml for restoration.\n" + "\n".join(sorted(records)) + "\n",
            "requirements.txt": "\n".join(req + sorted(wheels)) + "\n"}


def gpu_check():
    import torch

    success = False
    for index in range(torch.cuda.device_count()):
        name = torch.cuda.get_device_name(index)
        try:
            value = (torch.ones(2, device=f"cuda:{index}") + 1).sum().item()
            if value != 4:
                raise RuntimeError(f"Wrong tensor sum {value}")
        except RuntimeError as error:
            print(f"WARN cuda:{index} {name}: {str(error).splitlines()[0]}")
        else:
            print(f"OK cuda:{index} {name}")
            success = True
    if not success:
        raise RuntimeError("No working CUDA device")


def extra_conda_specs(expected, current):
    """A fresh solve may add Python dependencies. Every project pin still has to match."""
    import yaml

    wanted = yaml.safe_load(expected)
    found = yaml.safe_load(current)
    if not isinstance(wanted, dict) or not isinstance(found, dict):
        return []
    required = wanted.pop("dependencies", None)
    installed = found.pop("dependencies", None)
    if wanted != found or not isinstance(required, list) or not isinstance(installed, list):
        return []
    if not all(isinstance(spec, str) for spec in required + installed):
        return []
    if required and set(required) < set(installed):
        return sorted(set(installed) - set(required))
    return []


def main():
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--gpu", action="store_true", help="Require at least one working CUDA device")
    mode = args.add_mutually_exclusive_group()
    mode.add_argument("--export", action="store_true", help="Update envs/ after checks pass")
    mode.add_argument("--before-pip", action="store_true", help="Check fallback ownership before installation")
    opts = args.parse_args()
    print(f"Python {sys.version.split()[0]} | {sys.executable}", flush=True)
    if opts.before_pip:
        check_fallbacks()
        return
    subprocess.run([sys.executable, "-m", "pip", "check"], check=True)
    # Load Pillow's image codecs before the DLLs bundled in the Windows torchvision wheel.
    for package in ("PIL.Image", "torch", "torchvision", "cv2", "thop",
                    "docx", "pptx", "openpyxl", "xlsxwriter", "pandas", "pymupdf", "pdfplumber"):
        import_module(package)
    for tool in ("mineru", "markitdown"):
        if not (PREFIX / "Scripts" / f"{tool}.exe").is_file():
            raise FileNotFoundError(tool)
        print(tool, metadata.version(tool))
    pandoc = PREFIX / "Library/bin/pandoc.exe"
    print(subprocess.check_output([pandoc, "--version"], encoding="utf-8").splitlines()[0])
    if opts.gpu:
        gpu_check()
    files = snapshot()
    if opts.export:
        ENV.mkdir(exist_ok=True)
        for name, content in files.items():
            path = ENV / name
            if path.exists() and path.read_text(encoding="utf-8") == content:
                continue
            temp = path.with_suffix(path.suffix + ".tmp")
            temp.write_text(content, encoding="utf-8", newline="\n")
            temp.replace(path)
            print("Updated", path)
    else:
        for name, content in files.items():
            if name == "conda-builds.txt" and not (ENV / name).exists():
                continue  # The exact machine inventory is intentionally local.
            path = ENV / name
            expected = path.read_text(encoding="utf-8-sig") if path.is_file() else ""
            if expected != content:
                extra = extra_conda_specs(expected, content) if name == "office.yml" else []
                if extra:
                    print("WARN Additional Conda dependencies:", ", ".join(extra))
                    continue
                if name == "conda-builds.txt":
                    print("WARN Conda builds differ. Check conda-builds.txt before refreshing.")
                else:
                    raise ValueError(f"Snapshot mismatch: {name}. Review changes before using --export.")
    print("OK office")


if __name__ == "__main__":
    try:
        main()
    except (ImportError, OSError, RuntimeError, ValueError, subprocess.CalledProcessError) as exc:
        sys.exit(f"ERROR {exc}")
