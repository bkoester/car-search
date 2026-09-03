"""Marketcheck fetcher: hybrid/PHEV sedan-class listings.

Two sweeps per refresh:
  1. Local: everything HEV/PHEV in sedan-ish body types within RADIUS_MI of
     HOME_ZIP (the free tier caps radius at 100 miles anyway).
  2. (dropped) A national online-retailer sweep was tried and doesn't work on
     the free tier: queries without zip+radius report num_found but return ZERO
     listing rows, and Carvana's inventory is geolocated at their national
     hubs, none within 100 miles of Ann Arbor. Verified 2026-09-02. Online
     retailers whose inventory IS local (driveway.com, rightway.com) already
     come through the local sweep and are tagged seller_type=online by domain.

MHEV (48-volt mild hybrids) is deliberately NOT requested: those are ordinary
combustion cars with a big starter motor, not what Ben means by "hybrid".

Budget: the free tier allows 500 calls/month, 100-mile radius, 50 rows/call.
Every request is written to api_calls, and a refresh aborts up front if the
month's spend would exceed MONTHLY_BUDGET. At ~15 calls per refresh an
every-other-day timer uses ~230/month, leaving headroom for manual refreshes.
"""
from __future__ import annotations

import datetime
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request

from . import db

API_BASE = "https://mc-api.marketcheck.com/v2/search/car/active"
HOME_ZIP = os.environ.get("CAR_SEARCH_ZIP", "48109")   # U-M central campus; set your own
RADIUS_MI = int(os.environ.get("CAR_SEARCH_RADIUS", "100"))
MONTHLY_BUDGET = int(os.environ.get("CAR_SEARCH_BUDGET", "450"))  # of 500
MAX_START = 500         # free tier 422s past row 500 — sweeps are split to fit
ROWS = 50               # free-tier max

POWERTRAINS = "HEV,PHEV"
BODY_TYPES = "Sedan,Hatchback,Wagon"
# Kia Niro is the one sedan-size hybrid routinely classified as an SUV, so it
# gets its own small query rather than widening BODY_TYPES to all SUVs (which
# would drag in RAV4/CR-V/Escape and triple the call count).
EXTRA_MODELS = ["Niro"]
# Source domains that deliver/sell online rather than lot-only. Tags the
# listing seller_type so the UI can distinguish "drive there" from "delivered".
ONLINE_DOMAINS = {"carvana.com", "driveway.com", "vroom.com", "shift.com",
                  "carmax.com", "echopark.com"}


class BudgetExceeded(RuntimeError):
    pass


def _key() -> str:
    k = os.environ.get("MARKETCHECK_API_KEY", "")
    if not k:
        raise RuntimeError("MARKETCHECK_API_KEY not set")
    return k


def _get(conn, params: dict) -> dict:
    """One budget-tracked API call."""
    if db.calls_this_month(conn) >= MONTHLY_BUDGET:
        raise BudgetExceeded(
            f"monthly Marketcheck budget ({MONTHLY_BUDGET}) reached — refresh skipped")
    q = dict(params)
    q["api_key"] = _key()
    url = API_BASE + "?" + urllib.parse.urlencode(q)
    now = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    ok = 0
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "car-search (personal)"})
        with urllib.request.urlopen(req, timeout=30) as r:
            data = json.load(r)
        ok = 1
        return data
    finally:
        conn.execute("INSERT INTO api_calls VALUES (?,?,?)",
                     (now, params.get("_tag", "search"), ok))
        conn.commit()


def _paged(conn, base_params: dict, tag: str):
    """Yield listings across pages, stopping at num_found or the free-tier
    pagination ceiling (rows past MAX_START return HTTP 422)."""
    start = 0
    while start < MAX_START:
        p = dict(base_params, rows=ROWS, start=start, _tag=tag)
        try:
            data = _get(conn, p)
        except urllib.error.HTTPError as e:
            if e.code == 422:  # deep-pagination cap — treat as end of results
                return
            raise
        listings = data.get("listings", [])
        yield from listings
        start += len(listings)
        if start >= data.get("num_found", 0) or not listings:
            return
        time.sleep(0.3)  # free tier: 5 req/s — stay far under


def _norm(l: dict) -> dict | None:
    """Marketcheck listing -> our row. None if it has no VIN (can't dedupe)."""
    vin = l.get("vin")
    if not vin:
        return None
    b = l.get("build", {}) or {}
    d = l.get("dealer", {}) or {}
    media = l.get("media", {}) or {}
    photos = media.get("photo_links") or []
    feats = []
    for grp in (l.get("extra", {}) or {}).get("features", []) or []:
        feats.append(grp)
    return {
        "vin": vin,
        "year": b.get("year"), "make": b.get("make"), "model": b.get("model"),
        "trim": b.get("trim"),
        "powertrain": b.get("powertrain_type"),
        "body_type": b.get("body_type"),
        "price": l.get("price"), "miles": l.get("miles"),
        "exterior_color": l.get("exterior_color"),
        "features": json.dumps(feats) if feats else None,
        "dealer_name": d.get("name"), "dealer_city": d.get("city"),
        "dealer_state": d.get("state"),
        "latitude": d.get("latitude"), "longitude": d.get("longitude"),
        "distance_mi": l.get("dist"),
        "source": l.get("source"),
        "listing_url": l.get("vdp_url"),
        "photo_url": photos[0] if photos else None,
    }


def _upsert(conn, row: dict, seller_type: str, now: str) -> tuple[bool, bool]:
    """Returns (is_new, price_dropped)."""
    old = conn.execute("SELECT price FROM listings WHERE vin=?", (row["vin"],)).fetchone()
    dropped = False
    if old is None:
        conn.execute("""INSERT INTO listings (vin,year,make,model,trim,powertrain,body_type,
            price,miles,exterior_color,features,dealer_name,dealer_city,dealer_state,
            latitude,longitude,distance_mi,source,listing_url,photo_url,seller_type,
            first_seen,last_seen,active)
            VALUES (:vin,:year,:make,:model,:trim,:powertrain,:body_type,:price,:miles,
            :exterior_color,:features,:dealer_name,:dealer_city,:dealer_state,:latitude,
            :longitude,:distance_mi,:source,:listing_url,:photo_url,:seller_type,:now,:now,1)""",
            dict(row, seller_type=seller_type, now=now))
        conn.execute("INSERT OR IGNORE INTO price_history VALUES (?,?,?)",
                     (row["vin"], now, row["price"]))
        return True, False
    if old["price"] != row["price"] and row["price"]:
        conn.execute("INSERT OR IGNORE INTO price_history VALUES (?,?,?)",
                     (row["vin"], now, row["price"]))
        dropped = bool(old["price"] and row["price"] < old["price"])
    conn.execute("""UPDATE listings SET price=:price, miles=:miles,
        dealer_name=:dealer_name, dealer_city=:dealer_city, dealer_state=:dealer_state,
        latitude=:latitude, longitude=:longitude, distance_mi=:distance_mi,
        source=:source, listing_url=:listing_url,
        photo_url=COALESCE(:photo_url, photo_url),
        seller_type=:seller_type, last_seen=:now, active=1 WHERE vin=:vin""",
        dict(row, seller_type=seller_type, now=now))
    return False, dropped


def refresh(conn) -> dict:
    now = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    calls_before = db.calls_this_month(conn)
    seen_vins, new_n, drop_n = set(), 0, 0

    # One sweep per powertrain so each stays under the 500-row pagination cap
    # (HEV alone is ~470 locally; combined they would blow past it).
    sweeps = [
        (f"local-{pt}", {"car_type": "used", "zip": HOME_ZIP, "radius": RADIUS_MI,
                         "powertrain_type": pt, "body_type": BODY_TYPES})
        for pt in POWERTRAINS.split(",")
    ] + [
        ("local-niro", {"car_type": "used", "zip": HOME_ZIP, "radius": RADIUS_MI,
                        "powertrain_type": POWERTRAINS, "model": ",".join(EXTRA_MODELS)}),
    ]
    errors = []
    for tag, params in sweeps:
        try:
            for raw in _paged(conn, params, tag):
                row = _norm(raw)
                if not row:
                    continue
                seller_type = "online" if (row["source"] or "") in ONLINE_DOMAINS else "dealer"
                seen_vins.add(row["vin"])
                is_new, dropped = _upsert(conn, row, seller_type, now)
                new_n += is_new
                drop_n += dropped
        except BudgetExceeded:
            raise
        except Exception as e:  # one bad sweep must not lose the others
            errors.append(f"{tag}: {type(e).__name__} {e}")

    # Anything we didn't see this pass is gone from the feed: sold or delisted.
    if seen_vins:
        qmarks = ",".join("?" * len(seen_vins))
        conn.execute(
            f"UPDATE listings SET active=0 WHERE active=1 AND vin NOT IN ({qmarks})",
            list(seen_vins))
    calls = db.calls_this_month(conn) - calls_before
    conn.execute("INSERT INTO refreshes VALUES (?,?,?,?,?,?,?)",
                 (now, datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
                  len(seen_vins), new_n, drop_n, calls, "; ".join(errors) or None))
    return {"seen": len(seen_vins), "new": new_n, "price_drops": drop_n,
            "calls": calls, "errors": errors}
