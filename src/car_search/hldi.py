"""IIHS-HLDI insurance loss results per model: how much insurers paid out for a
vehicle relative to the average of all passenger vehicles (100), for six
coverages — collision, property damage liability, comprehensive, personal
injury protection, medical payment, bodily injury liability — plus the
all-coverage index. This is the vehicle half of a premium; the other half is
the driver, so it is a comparison tool, not a quote.

Source: the JSON behind iihs.org/ratings/insurance-losses-by-make-and-model
(`POST /api/hldilosses/getviewmodel`, verified 2026-09-14). One call returns
one (three-model-year span, class, size) table, so the ingest walks the spans
HLDI publishes (2004-06 ... 2022-24) x four-door / luxury / wagon / SUV x
mini..large: ~300 calls, a few minutes, refreshed every REFRESH_DAYS. HLDI
data lags 2-3 years, so the newest model years have nothing.

Matching a listing: HLDI names vehicles "Toyota Camry hybrid", "Honda Accord",
"BMW 3 series 4dr", "Kia Niro plug-in hybrid 4dr". A listing matches rows
whose name starts with its make + model first word (BMW "330e" -> "3 series"),
inside a span containing its model year; the powertrain picks the hybrid /
plug-in variant when HLDI splits it out; the newest span wins.
"""
from __future__ import annotations

import datetime
import json
import os
import re
import time
import urllib.request

URL = "https://www.iihs.org/api/hldilosses/getviewmodel"
SPANS = [f"{y}-{y+2}" for y in range(2022, 2003, -1)]          # "2022-2024" ... "2004-2006"
CLASSES = {2: "Four-door cars", 3: "Luxury cars", 11: "Station wagons", 8: "SUVs"}
SIZES = {1: "Mini", 2: "Small", 3: "Midsize", 4: "Large"}
COVERAGES = [("all", "AllCoverages"), ("collision", "Collision"), ("property_damage", "PropertyDamage"),
             ("comprehensive", "Comprehensive"), ("pip", "Pip"), ("med_pay", "MedPay"), ("bodily_injury", "BodilyInjury")]
REFRESH_DAYS = int(os.environ.get("CAR_SEARCH_HLDI_DAYS", "90"))


def _post(span: str, class_id: int, size_id: int) -> list[dict]:
    body = json.dumps({"ModelYears": span, "VehicleClassId": class_id, "VehicleSizeId": size_id,
                       "Coverage": "collision", "SortColumn": "Vehicle"}).encode()
    req = urllib.request.Request(URL, data=body, headers={
        "Content-Type": "application/json", "Accept": "application/json", "User-Agent": "car-search (personal)"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r).get("VehiclesByClass") or []


def refresh(conn, post=_post, log=print) -> dict:
    now = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    rows, calls, errors = [], 0, []
    for span in SPANS:
        y0, y1 = (int(x) for x in span.split("-"))
        for cid, cname in CLASSES.items():
            for sid, sname in SIZES.items():
                try:
                    vehicles = post(span, cid, sid)
                except Exception as e:
                    errors.append(f"{span} {cname} {sname}: {type(e).__name__}")
                    continue
                calls += 1
                for v in vehicles:
                    rec = {"year_from": y0, "year_to": y1, "class_id": cid, "class_name": cname,
                           "size_id": sid, "size_name": sname, "vehicle": v.get("Vehicle", "").strip(), "fetched_at": now}
                    grades = {}
                    for key, field in COVERAGES:
                        c = v.get(field) or {}
                        rec[key] = c.get("Percentage")
                        grades[key] = c.get("DisplayClass") or None
                    rec["grades"] = json.dumps(grades)
                    rows.append(rec)
                time.sleep(0.1)
        log(f"hldi: {span} done, {len(rows)} rows so far")
    conn.execute("DELETE FROM hldi_losses")
    conn.executemany("""INSERT OR REPLACE INTO hldi_losses (year_from, year_to, class_id, class_name, size_id, size_name,
        vehicle, all_pct, collision_pct, property_damage_pct, comprehensive_pct, pip_pct, med_pay_pct, bodily_injury_pct, grades, fetched_at)
        VALUES (:year_from,:year_to,:class_id,:class_name,:size_id,:size_name,:vehicle,:all,:collision,:property_damage,
                :comprehensive,:pip,:med_pay,:bodily_injury,:grades,:fetched_at)""", rows)
    conn.execute("INSERT OR REPLACE INTO meta VALUES ('hldi_fetched_at', ?)", (now,))
    conn.commit()
    return {"rows": len(rows), "calls": calls, "errors": errors}


def stale(conn) -> bool:
    row = conn.execute("SELECT value FROM meta WHERE key='hldi_fetched_at'").fetchone()
    if not row:
        return True
    then = datetime.datetime.fromisoformat(row[0])
    return (datetime.datetime.now(datetime.timezone.utc) - then).days >= REFRESH_DAYS


def _prefix(make: str, model: str) -> str:
    """'Toyota', 'Camry' -> 'toyota camry'; 'BMW', '330e' -> 'bmw 3 series'."""
    key = (model or "").strip().lower().split(" ")[0]
    m = re.match(r"^(\d)\d\d[a-z]*$", key)
    if m:
        key = f"{m.group(1)} series"
    return f"{make.strip().lower()} {key}"


def for_vehicle(conn, make: str, model: str, year: int | None, powertrain: str | None) -> dict | None:
    if not make or not model or not year:
        return None
    prefix = _prefix(make, model)
    rows = conn.execute("""SELECT * FROM hldi_losses WHERE LOWER(vehicle) LIKE ? AND year_from <= ? AND year_to >= ?
        ORDER BY year_from DESC""", (prefix + "%", year, year)).fetchall()
    # HLDI files the Volt as "Chevrolet Volt electric": drop electric variants
    # only when a non-electric row exists for the same name.
    non_ev = [r for r in rows if not re.search(r"\belectric\b", r["vehicle"], re.I)]
    rows = non_ev or rows
    if not rows:
        return None
    is_plug = lambda r: bool(re.search(r"plug-in|phev", r["vehicle"], re.I))
    is_hyb = lambda r: bool(re.search(r"hybrid", r["vehicle"], re.I)) and not is_plug(r)
    if powertrain == "PHEV":
        pick = [r for r in rows if is_plug(r)] or [r for r in rows if is_hyb(r)] or rows
    else:
        pick = [r for r in rows if is_hyb(r)] or [r for r in rows if not is_plug(r)] or rows
    newest = pick[0]["year_from"]
    pick = [r for r in pick if r["year_from"] == newest]
    # 2WD before 4WD, plain before trim-qualified: shortest name wins
    r = sorted(pick, key=lambda x: len(x["vehicle"]))[0]
    d = dict(r)
    d["grades"] = json.loads(d["grades"] or "{}")
    d["span"] = f"{d['year_from']}–{str(d['year_to'])[2:]}"
    return d


def for_listing(conn, vin: str) -> dict | None:
    l = conn.execute("SELECT make, model, year, powertrain FROM listings WHERE vin=?", (vin,)).fetchone()
    if not l:
        return None
    return for_vehicle(conn, l["make"], l["model"], l["year"], l["powertrain"])
