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
API_HISTORY = "https://mc-api.marketcheck.com/v2/history/car/{vin}"
HOME_ZIP = os.environ.get("CAR_SEARCH_ZIP", "48109")   # U-M central campus; set your own
RADIUS_MI = int(os.environ.get("CAR_SEARCH_RADIUS", "100"))
MONTHLY_BUDGET = int(os.environ.get("CAR_SEARCH_BUDGET", "450"))  # of 500
MAX_START = 500         # free tier 422s past row 500 — sweeps are split to fit
ROWS = 50               # free-tier max
# A sweep whose num_found reaches MAX_START silently loses every listing past
# row 500 — no error, the count just plateaus. Warn while there is still room
# to act (split the sweep by price band or year range).
CEILING_WARN_MARGIN = 50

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


def _get(conn, params: dict, base: str = API_BASE) -> dict:
    """One budget-tracked API call."""
    if db.calls_this_month(conn) >= MONTHLY_BUDGET:
        raise BudgetExceeded(
            f"monthly Marketcheck budget ({MONTHLY_BUDGET}) reached — refresh skipped")
    q = dict(params)
    tag = q.pop("_tag", "search")
    q["api_key"] = _key()
    url = base + "?" + urllib.parse.urlencode(q)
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
                     (now, tag, ok))
        conn.commit()


def _paged(conn, base_params: dict, tag: str, report: dict | None = None):
    """Yield listings across pages, stopping at num_found or the free-tier
    pagination ceiling (rows past MAX_START return HTTP 422).

    `report`, if given, receives this sweep's num_found from the first page so
    the caller can tell how close it is to the ceiling.
    """
    start = 0
    while start < MAX_START:
        p = dict(base_params, rows=ROWS, start=start, _tag=tag)
        try:
            data = _get(conn, p)
        except urllib.error.HTTPError as e:
            if e.code == 422:  # deep-pagination cap — treat as end of results
                return
            raise
        if report is not None and "num_found" not in report:
            report["num_found"] = data.get("num_found", 0)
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
        "carfax_1_owner": _flag(l.get("carfax_1_owner")),
        "carfax_clean_title": _flag(l.get("carfax_clean_title")),
        "dom": l.get("dom_active") or l.get("dom"),
    }


def _flag(v):
    """True/False -> 1/0, anything else (absent, None) -> NULL."""
    return None if v is None else int(bool(v))


def _upsert(conn, row: dict, seller_type: str, now: str) -> tuple[bool, bool]:
    """Returns (is_new, price_dropped)."""
    old = conn.execute("SELECT price FROM listings WHERE vin=?", (row["vin"],)).fetchone()
    dropped = False
    if old is None:
        conn.execute("""INSERT INTO listings (vin,year,make,model,trim,powertrain,body_type,
            price,miles,exterior_color,features,dealer_name,dealer_city,dealer_state,
            latitude,longitude,distance_mi,source,listing_url,photo_url,seller_type,
            carfax_1_owner,carfax_clean_title,dom,first_seen,last_seen,active)
            VALUES (:vin,:year,:make,:model,:trim,:powertrain,:body_type,:price,:miles,
            :exterior_color,:features,:dealer_name,:dealer_city,:dealer_state,:latitude,
            :longitude,:distance_mi,:source,:listing_url,:photo_url,:seller_type,
            :carfax_1_owner,:carfax_clean_title,:dom,:now,:now,1)""",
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
        carfax_1_owner=COALESCE(:carfax_1_owner, carfax_1_owner),
        carfax_clean_title=COALESCE(:carfax_clean_title, carfax_clean_title),
        dom=COALESCE(:dom, dom),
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
    errors, warnings = [], []
    for tag, params in sweeps:
        report: dict = {}
        try:
            for raw in _paged(conn, params, tag, report):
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
        nf = report.get("num_found", 0)
        if nf > MAX_START:
            errors.append(
                f"TRUNCATED {tag}: {nf} listings match but the API ceiling is "
                f"{MAX_START} — {nf - MAX_START} were NOT fetched. Split this sweep.")
        elif nf > MAX_START - CEILING_WARN_MARGIN:
            warnings.append(
                f"{tag}: {nf} of {MAX_START} rows — {MAX_START - nf} from the API "
                f"ceiling. Split this sweep before it truncates.")

    # Anything we didn't see this pass is gone from the feed: sold or delisted.
    if seen_vins:
        qmarks = ",".join("?" * len(seen_vins))
        conn.execute(
            f"UPDATE listings SET active=0 WHERE active=1 AND vin NOT IN ({qmarks})",
            list(seen_vins))
    calls = db.calls_this_month(conn) - calls_before
    note = "; ".join(errors + warnings) or None
    conn.execute("INSERT INTO refreshes VALUES (?,?,?,?,?,?,?)",
                 (now, datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
                  len(seen_vins), new_n, drop_n, calls, note))
    return {"seen": len(seen_vins), "new": new_n, "price_drops": drop_n,
            "calls": calls, "errors": errors, "warnings": warnings}


HISTORY_CACHE_DAYS = 7


def _merge_stints(old: list, new: list) -> list:
    """Union of two stint lists, keyed by the identity of a stint (start date,
    price, miles, seller). A refetch must never SUBTRACT: Marketcheck returns
    whatever is in their index today, and records age out of it over time —
    these histories reach back years, so a plain overwrite would silently drop
    the oldest and most interesting records. Overlapping stints keep the widest
    date range seen.
    """
    by_key: dict = {}
    for st in list(old) + list(new):
        key = (st.get("first"), st.get("price"), st.get("miles"),
               (st.get("seller") or "").lower())
        prev = by_key.get(key)
        if prev is None:
            by_key[key] = dict(st)
        else:
            # keep the widest window; a later refetch may extend `last`
            prev["last"] = max(prev.get("last") or "", st.get("last") or "")
            for f in ("city", "state", "type"):
                prev[f] = prev.get(f) or st.get(f)
    return sorted(by_key.values(), key=lambda s: (s.get("first") or "", s.get("price") or 0))


def vin_history(conn, vin: str) -> dict:
    """Marketcheck listing history for one VIN — the closest legitimate thing
    to a market-side Carfax: every time this car was listed anywhere Marketcheck
    indexes, with price, miles, dealer and dates. Costs 1 budget call on a
    cache miss; refetched after HISTORY_CACHE_DAYS so new records arrive.

    Stored history only ever GROWS: a refetch is merged into what we already
    hold (see _merge_stints), never substituted for it, and the verbatim
    response is archived in `raw`. The active listing's own price moves are
    tracked separately and append-only in price_history.

    The raw feed repeats near-identical records every scrape, so consecutive
    records with the same (price, miles, seller) are collapsed into one stint
    with a first/last date.
    """
    row = conn.execute(
        "SELECT payload, fetched_at, first_fetched_at FROM vin_history WHERE vin=?",
        (vin,)).fetchone()
    known = json.loads(row["payload"]) if row else []
    if row:
        age = (datetime.datetime.now(datetime.timezone.utc)
               - datetime.datetime.fromisoformat(row["fetched_at"])).days
        if age < HISTORY_CACHE_DAYS:
            return {"vin": vin, "cached": True, "stints": known}

    raw = _get(conn, {"_tag": "history"}, base=API_HISTORY.format(vin=vin))
    records = raw if isinstance(raw, list) else raw.get("listings", []) or []
    records.sort(key=lambda r: r.get("last_seen_at") or 0)
    stints, prev_key = [], None
    for r in records:
        key = (r.get("price"), r.get("miles"),
               (r.get("seller_name") or "").lower())
        date = (r.get("last_seen_at_date") or "")[:10]
        if key == prev_key and stints:
            stints[-1]["last"] = date or stints[-1]["last"]
            continue
        prev_key = key
        stints.append({
            "first": date, "last": date,
            "price": r.get("price"), "miles": r.get("miles"),
            "seller": r.get("seller_name"),
            "city": r.get("city"), "state": r.get("state"),
            "type": r.get("inventory_type"),
        })
    now = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    merged = _merge_stints(known, stints)
    first_seen = (row["first_fetched_at"] if row and row["first_fetched_at"] else now)
    conn.execute(
        "INSERT OR REPLACE INTO vin_history (vin, fetched_at, payload, raw, first_fetched_at) "
        "VALUES (?,?,?,?,?)",
        (vin, now, json.dumps(merged), json.dumps(raw), first_seen))
    return {"vin": vin, "cached": False, "stints": merged,
            "gained": len(merged) - len(known)}
