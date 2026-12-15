"""Compatibility wrapper for the self-contained skill parser."""
import importlib.util
from pathlib import Path
import sys

_TARGET = Path(__file__).resolve().parents[1] / ".agents/skills/office-doc-processor/scripts/parse_docs.py"
_SPEC = importlib.util.spec_from_file_location("_office_skill_parse_docs", _TARGET)
_MOD = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_MOD)

ENGINES = _MOD.ENGINES
IMAGES = _MOD.IMAGES
OFFICE = _MOD.OFFICE
digest = _MOD.digest
ensure_loopback_no_proxy = _MOD.ensure_loopback_no_proxy
extract = _MOD.extract
find_cached = _MOD.find_cached
inside = _MOD.inside
main = _MOD.main
products = _MOD.products
publish = _MOD.publish

if __name__ == "__main__":
    sys.exit(main())
