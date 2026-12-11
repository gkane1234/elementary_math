"""Register catalog types, then import specialization modules.

Catalog registration covers every skill. Modules under this package exist only
for framework wiring, hand-written producers, or real setting overrides.
"""

from __future__ import annotations

import importlib
import importlib.util
import os
from pathlib import Path
import sys

from ..core.scaffold import register_catalog_types

_HELPER_MODULES = {
    "__init__.py",
    "_framework_type.py",
    "_linear_type.py",
    "_graphing_type.py",
}


def _import_long_path_module(module_name: str, path: Path) -> None:
    """Load a discovered .py module via Windows extended-length path when MAX_PATH blocks FileFinder."""
    abs_path = str(path.resolve())
    if abs_path.startswith("\\\\?\\"):
        ext_path = abs_path
    elif abs_path.startswith("\\\\"):
        ext_path = f"\\\\?\\UNC\\{abs_path[2:]}"
    else:
        ext_path = f"\\\\?\\{abs_path}"
    if not os.path.isfile(ext_path):
        raise ModuleNotFoundError(f"No module named {module_name!r}", name=module_name)
    parent_name, _, attr_name = module_name.rpartition(".")
    parent_mod = importlib.import_module(parent_name) if parent_name else None
    spec = importlib.util.spec_from_file_location(module_name, ext_path)
    if spec is None or spec.loader is None:
        raise ModuleNotFoundError(f"No module named {module_name!r}", name=module_name)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = mod
    try:
        spec.loader.exec_module(mod)
    except Exception:
        sys.modules.pop(module_name, None)
        raise
    if parent_mod is not None:
        setattr(parent_mod, attr_name, mod)


def _import_descendants() -> None:
    package_dir = Path(__file__).parent
    for path in sorted(package_dir.rglob("*.py")):
        if path.name in _HELPER_MODULES:
            continue
        rel = path.relative_to(package_dir).with_suffix("")
        module_name = f"{__name__}." + ".".join(rel.parts)
        try:
            importlib.import_module(module_name)
        except ModuleNotFoundError as exc:
            if os.name == "nt" and exc.name == module_name:
                _import_long_path_module(module_name, path)
            else:
                raise


register_catalog_types()
_import_descendants()

__all__: list[str] = []
