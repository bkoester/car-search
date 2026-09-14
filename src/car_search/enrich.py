"""Free-API enrichment, cached per (year, make, model, powertrain).

NHTSA safety stars + complaint counts (from the SafetyRatings API, present only
for crash-tested vehicles), recall counts (from recallsByVehicle, which covers
essentially everything), and EPA fuel-economy data (combined MPG, hybrid type,
electric range). All keyless government APIs; a model-year's data never
changes, so each key is fetched once and cached forever.

EPA model names don't line up with Marketcheck's:
  - Hybrids are often their own EPA model ("Accord Hybrid" vs "Accord").
  - Recent years mangle trim into the name ("Camry HEV FF LE", "Prius PHEV SE").
So instead of an exact lookup we pull the full model list for (year, make),
keep candidates containing the base model name, and rank them by the listing's
powertrain — PHEV prefers /phev|plug|prime|energi/, HEV prefers /hev|hybrid/.
A miss stays silent: the car just shows no MPG, never an error.
"""
from __future__ import annotations

import datetime
import json
import re
import time
import urllib.parse
import urllib.request

NHTSA = "https://api.nhtsa.gov/SafetyRatings"
NHTSA_RECALLS = "https://api.nhtsa.gov/recalls/recallsByVehicle"
EPA = "https://www.fueleconomy.gov/ws/rest"

PT_PREFER = {
    # BMW/Mercedes plug-ins carry no "plug" in the EPA name: 330e, 530e xDrive, S 580e
    "PHEV": re.compile(r"phev|plug|prime|energi|\b\d{2,3}e\b", re.I),
    "HEV": re.compile(r"hev|hybrid", re.I),
}


def _json(url: str):
    req = urllib.request.Request(url, headers={
        "User-Agent": "car-search (personal)", "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.load(r)


def _items(menu) -> list[dict]:
    if not menu:
        return []
    items = menu.get("menuItem", [])
    return [items] if isinstance(items, dict) else list(items)


def _nhtsa(year: int, make: str, model: str) -> dict:
    out: dict = {}
    try:
        u = f"{NHTSA}/modelyear/{year}/make/{urllib.parse.quote(make)}/model/{urllib.parse.quote(model)}"
        results = _json(u).get("Results", [])
        if results:
            vid = results[0]["VehicleId"]
            detail = _json(f"{NHTSA}/VehicleId/{vid}").get("Results", [])
            if detail:
                d = detail[0]
                rated = lambda v: v if v and v != "Not Rated" else None
                out = {
                    "nhtsa_overall": rated(d.get("OverallRating")),
                    "nhtsa_front": rated(d.get("OverallFrontCrashRating")),
                    "nhtsa_side": rated(d.get("OverallSideCrashRating")),
                    "nhtsa_rollover": rated(d.get("RolloverRating")),
                    "complaints": d.get("ComplaintsCount"),
                    "recalls": d.get("RecallsCount"),
                }
    except Exception:
        pass
    # recallsByVehicle covers untested vehicles too — prefer it when it answers.
    try:
        q = urllib.parse.urlencode({"make": make, "model": model, "modelYear": year})
        rc = _json(f"{NHTSA_RECALLS}?{q}")
        cnt = rc.get("Count", rc.get("count"))
        if cnt is not None:
            out["recalls"] = cnt
    except Exception:
        pass
    return out


# The (year, make) -> model list is one HTTP call that serves every model of
# that make in the same run; memoized so a refresh doesn't refetch it 15 times.
_model_menu_cache: dict[tuple[int, str], list[str]] = {}


def _epa_models(year: int, make: str) -> list[str]:
    key = (year, make)
    if key not in _model_menu_cache:
        try:
            u = f"{EPA}/vehicle/menu/model?year={year}&make={urllib.parse.quote(make)}"
            _model_menu_cache[key] = [i["text"] for i in _items(_json(u))]
        except Exception:
            _model_menu_cache[key] = []
    return _model_menu_cache[key]


def _epa(year: int, make: str, model: str, powertrain: str) -> dict:
    try:
        base = (model or "").lower()
        cands = [m for m in _epa_models(year, make) if base and base.split()[0] in m.lower()
                 and (base in m.lower() or m.lower() in base or base.split()[0] == m.lower().split()[0])]
        # Marketcheck says "5 Series"; the EPA lists "530e xDrive Sedan", "540i Sedan"...
        series = re.match(r"^(\d)\s*series$", base)
        if series:
            cands = [m for m in _epa_models(year, make) if re.match(rf"^{series.group(1)}\d\d", m)]
        if not cands:
            return {}
        pref = PT_PREFER.get(powertrain or "")
        ranked = ([m for m in cands if pref and pref.search(m)] or cands)
        for name in ranked[:3]:
            u = f"{EPA}/vehicle/menu/options?year={year}&make={urllib.parse.quote(make)}&model={urllib.parse.quote(name)}"
            opts = _items(_json(u))
            if not opts:
                continue
            hybridish = [o for o in opts
                         if re.search(r"hybrid|phev|plug", o.get("text", ""), re.I)]
            vid = (hybridish or opts)[0]["value"]
            v = _json(f"{EPA}/vehicle/{vid}")
            rng = v.get("rangeA") or 0
            try:
                rng = int(float(str(rng).split("/")[0]))
            except (ValueError, TypeError):
                rng = 0
            mpg = int(v.get("comb08") or 0)
            if mpg:
                def hours(k):
                    try:
                        h = float(v.get(k) or 0)
                    except (ValueError, TypeError):
                        h = 0.0
                    return h or None      # EPA writes 0.0 when it has no figure
                return {
                    "epa_combined_mpg": mpg,
                    "epa_type": v.get("atvType") or None,
                    "epa_electric_range": rng or None,
                    "epa_charge240": hours("charge240"),   # hours to full at 240 V
                    "epa_charge120": hours("charge120"),   # usually blank at the EPA
                }
    except Exception:
        pass
    return {}


def backfill_charge(conn, limit: int = 30) -> int:
    """Ratings rows cached before the charge-time columns existed: re-read the
    EPA record for plug-ins that have a range but no 240 V figure yet."""
    rows = conn.execute("""SELECT year, make, model, powertrain FROM ratings
        WHERE epa_charge240 IS NULL AND epa_electric_range IS NOT NULL
          AND (powertrain='PHEV' OR epa_type LIKE 'Plug%') LIMIT ?""", (limit,)).fetchall()
    n = 0
    for r in rows:
        data = _epa(r["year"], r["make"], r["model"], r["powertrain"] or "")
        if data.get("epa_charge240"):
            conn.execute("UPDATE ratings SET epa_charge240=?, epa_charge120=? WHERE year=? AND make=? AND model=? AND powertrain=?",
                         (data["epa_charge240"], data.get("epa_charge120"), r["year"], r["make"], r["model"], r["powertrain"] or ""))
            n += 1
        else:  # nothing at the EPA either: mark so we stop asking
            conn.execute("UPDATE ratings SET epa_charge240=0 WHERE year=? AND make=? AND model=? AND powertrain=?",
                         (r["year"], r["make"], r["model"], r["powertrain"] or ""))
        conn.commit()
        time.sleep(0.2)
    return n


def enrich_missing(conn, limit: int = 40) -> int:
    """Fetch ratings for (model-year, powertrain) keys present in listings but
    not yet cached. Bounded per run so one refresh can't hammer the APIs."""
    rows = conn.execute("""
        SELECT DISTINCT l.year, l.make, l.model, l.powertrain FROM listings l
        LEFT JOIN ratings r ON r.year=l.year AND r.make=l.make AND r.model=l.model
             AND r.powertrain = COALESCE(l.powertrain,'')
        WHERE r.year IS NULL AND l.year IS NOT NULL AND l.make IS NOT NULL
          AND l.model IS NOT NULL
        LIMIT ?""", (limit,)).fetchall()
    now = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    for row in rows:
        y, mk, md, pt = row["year"], row["make"], row["model"], row["powertrain"] or ""
        data = {**_nhtsa(y, mk, md), **_epa(y, mk, md, pt)}
        conn.execute("""INSERT OR REPLACE INTO ratings
            (year, make, model, powertrain, nhtsa_overall, nhtsa_front, nhtsa_side,
             nhtsa_rollover, complaints, recalls, epa_combined_mpg, epa_type,
             epa_charge240, epa_charge120,
             epa_electric_range, fetched_at)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (y, mk, md, pt, data.get("nhtsa_overall"), data.get("nhtsa_front"),
             data.get("nhtsa_side"), data.get("nhtsa_rollover"), data.get("complaints"),
             data.get("recalls"), data.get("epa_combined_mpg"), data.get("epa_type"),
             data.get("epa_charge240"), data.get("epa_charge120"),
             data.get("epa_electric_range"), now))
        conn.commit()
        time.sleep(0.4)
    return len(rows) + backfill_charge(conn)
