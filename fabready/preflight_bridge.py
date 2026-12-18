"""Bridge to the KiCad Preflight engine — reuse, never modify, never fork.

FabReady depends on Preflight as its checking engine (SPEC.md §2). This
module locates a Preflight source tree, in order:

1. ``$FABREADY_PREFLIGHT_SRC`` (explicit path to a Preflight checkout)
2. an installed ``preflight`` package importable on ``sys.path``
3. the known sibling checkout ``~/workspace/agentic-spikes/kicad-preflight-src``

Only Preflight's *parsing and constants* are imported here (BOM CSV
parsing and header aliases, the placeholder-MPN set, the S-expression
parser). If none of the locations work, :class:`BridgeUnavailable` is
raised with a user-readable message — callers turn that into a clean
usage error, never a traceback and never a home-grown fallback parser.
"""

import importlib
import os
import sys
from pathlib import Path

_DEFAULT_SRC = Path.home() / "workspace" / "agentic-spikes" / "kicad-preflight-src"


class BridgeUnavailable(RuntimeError):
    """No usable KiCad Preflight engine could be located/imported."""


_cache = {}


def _load():
    if "bom" in _cache:
        return _cache
    candidates = []
    env = os.environ.get("FABREADY_PREFLIGHT_SRC")
    if env:
        candidates.append(Path(env).expanduser())
    candidates.append(None)  # plain import (installed package)
    candidates.append(_DEFAULT_SRC)
    errors = []
    for cand in candidates:
        try:
            if cand is not None:
                if not (cand / "preflight" / "bom.py").exists():
                    errors.append(f"{cand}: no preflight/bom.py there")
                    continue
                if str(cand) not in sys.path:
                    sys.path.insert(0, str(cand))
            bom = importlib.import_module("preflight.bom")
            bomchecks = importlib.import_module("preflight.bomchecks")
            sexpr = importlib.import_module("preflight.sexpr")
        except Exception as exc:  # untrusted location: any failure = try next
            errors.append(f"{cand or 'installed package'}: {exc}")
            continue
        _cache.update(bom=bom, bomchecks=bomchecks, sexpr=sexpr,
                      source=str(cand) if cand else "installed package")
        return _cache
    raise BridgeUnavailable(
        "KiCad Preflight engine not found. Set FABREADY_PREFLIGHT_SRC to "
        "a kicad-preflight checkout. Tried: " + "; ".join(errors))


def bom_module():
    return _load()["bom"]


def placeholder_mpns():
    """Preflight's placeholder-MPN set (bomchecks.PLACEHOLDER_MPNS)."""
    return set(_load()["bomchecks"].PLACEHOLDER_MPNS)


def sexpr_module():
    return _load()["sexpr"]


def source_description():
    return _load()["source"]
