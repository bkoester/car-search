"""Curated maintenance / warranty reference (data/reference.json).

Hand-maintained because no free feed carries routine hybrid service
intervals: NHTSA bulletins only cover defects. Each item says whether its
figure was read from the manufacturer's own guide ('official') or from
dealer/owner sources ('reported'), so the UI can tell Ben which to double
check in the model-year manual."""
from __future__ import annotations

import json
from pathlib import Path

_PATH = Path(__file__).with_name("data") / "reference.json"
_CACHE: dict | None = None


def _load() -> dict:
    global _CACHE
    if _CACHE is None:
        _CACHE = json.loads(_PATH.read_text())
    return _CACHE


def for_vehicle(make: str | None, model: str | None) -> dict:
    """Make entry, extended by a 'MAKE:MODELKEY' entry when one exists."""
    data = _load()
    mk = (make or "").upper()
    base = data.get(mk) or data["_default"]
    out = {"make": mk, "maintenance": list(base.get("maintenance", [])),
           "warranty": dict(base.get("warranty", {})), "sources": list(base.get("sources", [])),
           "notes": list(base.get("notes", []))}
    key = f"{mk}:{(model or '').upper().split(' ')[0]}"
    extra = data.get(key)
    if extra:
        out["maintenance"] = extra.get("maintenance", []) + out["maintenance"]
        out["warranty"].update(extra.get("warranty", {}))
        out["sources"] += extra.get("sources", [])
        out["notes"] += extra.get("notes", [])
    return out
