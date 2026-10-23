"""Marketcheck fetcher: hybrid/PHEV sedan-class listings.

Sweeps per refresh, all within RADIUS_MI of HOME_ZIP (the free tier caps radius
at 100 miles anyway), one per (car_type, powertrain):
  1. Used: everything HEV/PHEV in sedan-ish body types. Certified (CPO) cars
     are NOT a separate query — Marketcheck files them under car_type=used with
     is_certified=true, so they ride along for free and get condition=certified.
  2. New: same shape with car_type=new. Never automatic — only when a refresh
     is explicitly asked to include it (CLI --new, or the UI checkbox), because
     it is ~2x the cost of the used sweep and new inventory turns over slowly.
  3. Private sellers: Marketcheck's separate FSBO feed (API_FSBO) — owner ads
     scraped from kbb.com, autotrader.com and craigslist.org. That endpoint
     IGNORES powertrain_type, so it is queried by body type (~280 cars, ~6
     calls) plus the Niro, and HEV/PHEV are kept locally (~15 cars). Stored
     as seller_type=private. Runs with every refresh unless told not to.
  4. (dropped) A national online-retailer sweep was tried and doesn't work on
     the free tier: queries without zip+radius report num_found but return ZERO
     listing rows, and Carvana's inventory is geolocated at their national
     hubs, none within 100 miles of Ann Arbor. Verified 2026-09-02. Online
     retailers whose inventory IS local (driveway.com, rightway.com) already
     come through the local sweep and are tagged seller_type=online by domain.

MHEV (48-volt mild hybrids) is deliberately NOT requested: those are ordinary
combustion cars with a big starter motor, not what Ben means by "hybrid".

Budget: the free tier allows 500 calls/month, 100-mile radius, 50 rows/call,
and refuses to page past row 500 — any query matching more is split along
facets (make -> model -> year) by _sweep until each piece fits. Every request
is written to api_calls, and a refresh aborts up front if the month's spend
would exceed MONTHLY_BUDGET. Measured 2026-09-08: used ~13 calls, new ~26;
2026-09-28: private ~7; 2026-10: used grew past 500 rows and splits by make,
~28 calls for used + private. There is no timer: every refresh is manual
(UI button or CLI), and `scope="camry-prius"` refreshes only used Camry +
Prius hybrids and Toyota plug-ins (~7 calls).
(~300/month); new is manual.
"""
from __future__ import annotations

import datetime
import itertools
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request

from . import db

API_BASE = "https://mc-api.marketcheck.com/v2/search/car/active"
API_FSBO = "https://mc-api.marketcheck.com/v2/search/car/fsbo/active"   # private sellers
API_HISTORY = "https://mc-api.marketcheck.com/v2/history/car/{vin}"
HOME_ZIP = os.environ.get("CAR_SEARCH_ZIP", "48109")   # U-M central campus; set your own
RADIUS_MI = int(os.environ.get("CAR_SEARCH_RADIUS", "100"))
MONTHLY_BUDGET = int(os.environ.get("CAR_SEARCH_BUDGET", "450"))  # of 500
MAX_START = 500         # free tier 422s past row 500 — sweeps are split to fit
ROWS = 50               # free-tier max
# A query matching more than MAX_START rows is split along these facets, in
# this order, until every piece fits. make alone is not enough: Toyota new HEV
# is 534 locally, so it goes on to model (Camry 424, Corolla 59, ...).
SPLIT_DIMS = ("make", "model", "year")
FACET_LIMIT = 40        # facet buckets asked for per split; warned if they don't cover num_found
CAR_TYPES = ("used", "new")   # certified comes inside `used` (see module doc)

POWERTRAINS = "HEV,PHEV"
BODY_TYPES = "Sedan,Hatchback,Wagon"
# Kia Niro is the one sedan-size hybrid routinely classified as an SUV, so it
# gets its own small query rather than widening BODY_TYPES to all SUVs (which
# would drag in RAV4/CR-V/Escape and triple the call count).
EXTRA_MODELS = ["Niro"]
# The narrow refresh (scope="camry-prius"): used Camry/Prius hybrids by model
# name, plus every Toyota sedan/hatchback plug-in by powertrain, so the plug-in
# Prius is caught under any of its names (Plug-In, Prime, Plug-in Hybrid).
CAMRY_PRIUS_HEV_MODELS = ["Camry", "Camry Hybrid", "Prius", "Prius c"]
# Source domains that deliver/sell online rather than lot-only. Tags the
# listing seller_type so the UI can distinguish "drive there" from "delivered".
ONLINE_DOMAINS = {"carvana.com", "driveway.com", "vroom.com", "shift.com",
                  "carmax.com", "echopark.com"}
# Dealer-group websites that re-list every store's cars, nationwide, pinned to
# the group's Michigan address (a "Victory Automotive Group, Ann Arbor" Prius
# Prime was at Freeway Toyota of Hanford, CA). A car at one of the group's
# local stores is also listed under that store's own domain, so dropping these
# loses nothing near here.
GROUP_SITES = {"victoryautomotivegroup.com", "victoryautospecials.com"}
# A real VIN's positions 14-17 are digits (49 CFR 565.15). Toyota dealers list
# allocated / in-transit new cars under placeholder VINs ("4T1DAACK8TU40E128")
# whose links land on a generic new-Camry search page: not a car on the lot.
PLACEHOLDER_VIN_SQL = "substr(vin,14,4) GLOB '*[^0-9]*'"


def _placeholder_vin(vin: str) -> bool:
    return not (vin or "")[13:17].isdigit()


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


def _paged(conn, base_params: dict, tag: str, report: dict | None = None,
           base: str = API_BASE):
    """Yield listings across pages, stopping at num_found or the free-tier
    pagination ceiling (rows past MAX_START return HTTP 422).

    `report`, if given, receives this sweep's num_found from the first page so
    the caller can tell how close it is to the ceiling.
    """
    start = 0
    while start < MAX_START:
        p = dict(base_params, rows=ROWS, start=start, _tag=tag)
        try:
            data = _get(conn, p, base=base)
        except urllib.error.HTTPError as e:
            if e.code == 422:  # deep-pagination cap — treat as end of results
                return
            raise
        if report is not None and "num_found" not in report:
            report["num_found"] = data.get("num_found", 0)
            report["facets"] = data.get("facets") or {}
        listings = data.get("listings", [])
        yield from listings
        start += len(listings)
        if start >= data.get("num_found", 0) or not listings:
            return
        time.sleep(0.3)  # free tier: 5 req/s — stay far under


def _sweep(conn, params: dict, tag: str, report: dict, dims: tuple = SPLIT_DIMS,
           base: str = API_BASE):
    """Yield every listing matching `params`, however many there are.

    The free tier stops paging at MAX_START rows, so a query that matches more
    is split along the next facet in `dims` and each bucket swept recursively.
    The facet counts ride along on page 1 at no cost, so a split costs exactly
    one extra call — the oversized query's first page, whose rows are ingested
    anyway. Buckets that fit are simply paged through.

    `report` collects: num_found (top-level), splits (informational),
    truncated (dims exhausted and still > MAX_START: rows were LOST) and
    uncovered (facet cap hit: some bucket was never enumerated).
    """
    dim = dims[0] if dims else None
    p = dict(params, facets=f"{dim}|0|{FACET_LIMIT}") if dim else dict(params)
    page: dict = {}
    pages = _paged(conn, p, tag, page, base)
    first = list(itertools.islice(pages, ROWS))   # page 1 only; no 2nd call yet
    nf = page.get("num_found", 0)
    report.setdefault("num_found", nf)
    yield from first
    if nf <= MAX_START:
        yield from pages
        return
    if not dim:
        report.setdefault("truncated", []).append(f"{tag}: {nf} match")
        yield from pages                          # salvage what the cap allows
        return
    pages.close()
    buckets = (page.get("facets") or {}).get(dim) or []
    covered = sum(b.get("count", 0) for b in buckets)
    if covered < nf:
        report.setdefault("uncovered", []).append(
            f"{tag}: {dim} facets cover {covered} of {nf} — raise FACET_LIMIT")
    report.setdefault("splits", []).append(
        f"{tag}: {nf} > {MAX_START}, split by {dim} into {len(buckets)}")
    for b in buckets:
        yield from _sweep(conn, dict(params, **{dim: b["item"]}),
                          f"{tag}/{b['item']}", report, dims[1:], base)


def _condition(l: dict) -> str | None:
    """new | certified | used. Marketcheck files CPO cars as inventory_type
    'used' with is_certified=true, so certified is derived, never queried."""
    if l.get("is_certified"):
        return "certified"
    return (l.get("inventory_type") or "").lower() or None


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
        "condition": _condition(l),
        "price": l.get("price"), "miles": l.get("miles"),
        "exterior_color": l.get("exterior_color"),
        "features": json.dumps(feats) if feats else None,
        "dealer_name": d.get("name"), "dealer_city": d.get("city"),
        "dealer_state": d.get("state"),
        "latitude": _num(d.get("latitude")), "longitude": _num(d.get("longitude")),
        "distance_mi": l.get("dist"),
        "source": l.get("source"),
        "listing_url": l.get("vdp_url"),
        "photo_url": photos[0] if photos else None,
        "carfax_1_owner": _flag(l.get("carfax_1_owner")),
        "carfax_clean_title": _flag(l.get("carfax_clean_title")),
        "dom": l.get("dom_active") or l.get("dom"),
    }


def _num(v):
    """The FSBO feed sends coordinates as strings; the dealer feed as floats."""
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _flag(v):
    """True/False -> 1/0, anything else (absent, None) -> NULL."""
    return None if v is None else int(bool(v))


def _upsert(conn, row: dict, seller_type: str, now: str) -> tuple[bool, bool]:
    """Returns (is_new, price_dropped)."""
    old = conn.execute("SELECT price FROM listings WHERE vin=?", (row["vin"],)).fetchone()
    dropped = False
    if old is None:
        conn.execute("""INSERT INTO listings (vin,year,make,model,trim,powertrain,body_type,
            condition,price,miles,exterior_color,features,dealer_name,dealer_city,dealer_state,
            latitude,longitude,distance_mi,source,listing_url,photo_url,seller_type,
            carfax_1_owner,carfax_clean_title,dom,first_seen,last_seen,active)
            VALUES (:vin,:year,:make,:model,:trim,:powertrain,:body_type,:condition,:price,:miles,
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
        condition=COALESCE(:condition, condition),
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


def refresh(conn, include_new: bool = False, include_private: bool = True,
            scope: str | None = None) -> dict:
    """One pass over the feed. The used sweep (which carries certified) always
    runs; the new-car sweep (~26 extra calls) only when include_new is True.
    There is deliberately no schedule for it — Ben triggers it by hand.
    The private-seller sweep (~7 calls) runs unless include_private is False.
    scope="camry-prius" replaces all of that with two used sweeps (Camry/Prius
    hybrids, Toyota plug-ins) and delists only cars those sweeps cover."""
    if scope not in (None, "camry-prius"):
        raise ValueError(f"unknown refresh scope {scope!r}")
    if scope:
        include_new, include_private = False, False
    now = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    calls_before = db.calls_this_month(conn)
    seen_vins, new_n, drop_n = set(), 0, 0
    private_vins: set = set()
    car_types = [ct for ct in CAR_TYPES if ct != "new" or include_new]

    # One sweep per (car_type, powertrain). _sweep splits any that exceed the
    # 500-row pagination cap (new HEV is ~850 locally, used HEV ~480).
    sweeps = []
    for ct in car_types:
        sweeps += [
            (f"{ct}-{pt}", {"car_type": ct, "zip": HOME_ZIP, "radius": RADIUS_MI,
                            "powertrain_type": pt, "body_type": BODY_TYPES})
            for pt in POWERTRAINS.split(",")
        ] + [
            (f"{ct}-niro", {"car_type": ct, "zip": HOME_ZIP, "radius": RADIUS_MI,
                            "powertrain_type": POWERTRAINS, "model": ",".join(EXTRA_MODELS)}),
        ]
    if scope == "camry-prius":
        base = {"car_type": "used", "zip": HOME_ZIP, "radius": RADIUS_MI,
                "make": "Toyota", "body_type": BODY_TYPES}
        sweeps = [
            ("used-camry-prius", dict(base, powertrain_type="HEV", model=",".join(CAMRY_PRIUS_HEV_MODELS))),
            ("used-toyota-phev", dict(base, powertrain_type="PHEV")),
        ]
    # Private sellers go LAST so a VIN a dealer also lists stays the dealer's.
    # No powertrain_type here: the FSBO endpoint ignores it (filtered below).
    if include_private:
        sweeps += [
            ("private-body", {"zip": HOME_ZIP, "radius": RADIUS_MI, "body_type": BODY_TYPES}),
            ("private-niro", {"zip": HOME_ZIP, "radius": RADIUS_MI,
                              "model": ",".join(EXTRA_MODELS)}),
        ]
    errors, warnings, splits, failed_types = [], [], [], set()
    for tag, params in sweeps:
        report: dict = {}
        private = tag.startswith("private")
        try:
            for raw in _sweep(conn, params, tag, report,
                              base=API_FSBO if private else API_BASE):
                row = _norm(raw)
                if not row:
                    continue
                if private:
                    if (row["powertrain"] not in POWERTRAINS.split(",")
                            or row["vin"] in seen_vins):
                        continue
                    row["condition"] = "used"      # an owner's car is never new or CPO
                    private_vins.add(row["vin"])
                    is_new, dropped = _upsert(conn, row, "private", now)
                    new_n += is_new
                    drop_n += dropped
                    continue
                if (row["source"] or "") in GROUP_SITES or _placeholder_vin(row["vin"]):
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
            failed_types.add(params.get("car_type", "private"))
        splits += report.get("splits", [])
        for t in report.get("truncated", []):
            errors.append(f"TRUNCATED {t} but the API ceiling is {MAX_START} and every "
                          f"split dim is used up — rows past it were NOT fetched.")
        warnings += report.get("uncovered", [])

    # Anything we didn't see this pass is gone from the feed: sold or delisted.
    # Judge only the conditions actually swept: a skipped new-car sweep, or a
    # sweep that errored out, says nothing about its listings.
    swept = set()
    if "used" in car_types and "used" not in failed_types:
        swept |= {"used", "certified"}
    if "new" in car_types and "new" not in failed_types:
        swept.add("new")
    if seen_vins and swept:
        qmarks = ",".join("?" * len(seen_vins))
        cmarks = ",".join("?" * len(swept))
        # A narrow refresh judges only the cars its sweeps could have returned.
        only, only_args = "", []
        if scope == "camry-prius":
            only = (f" AND make='Toyota' AND (powertrain='PHEV' OR (powertrain='HEV' AND model IN "
                    f"({','.join('?' * len(CAMRY_PRIUS_HEV_MODELS))})))")
            only_args = CAMRY_PRIUS_HEV_MODELS
        conn.execute(
            f"UPDATE listings SET active=0 WHERE active=1 AND condition IN ({cmarks}) "
            f"AND COALESCE(seller_type,'dealer') != 'private'{only} AND vin NOT IN ({qmarks})",
            list(swept) + only_args + list(seen_vins))
    drop_phantoms(conn)
    # Private ads are judged only by the private sweep, and only if it ran clean.
    if private_vins and "private" not in failed_types:
        conn.execute(
            f"UPDATE listings SET active=0 WHERE active=1 AND seller_type='private' "
            f"AND vin NOT IN ({','.join('?' * len(private_vins))})", list(private_vins))
    calls = db.calls_this_month(conn) - calls_before
    note = "; ".join((["Camry + Prius only"] if scope else []) + errors + warnings) or None
    conn.execute("INSERT INTO refreshes VALUES (?,?,?,?,?,?,?)",
                 (now, datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
                  len(seen_vins) + len(private_vins), new_n, drop_n, calls, note))
    return {"seen": len(seen_vins) + len(private_vins), "private": len(private_vins),
            "private_swept": include_private, "new": new_n, "price_drops": drop_n,
            "calls": calls, "errors": errors, "warnings": warnings,
            "splits": splits, "new_swept": include_new, "scope": scope}


def drop_phantoms(conn) -> int:
    """Delete stored GROUP_SITES and placeholder-VIN listings (and their price
    history) so they don't linger as 'gone'. Marks (notes, views) are kept; a
    starred or shortlisted car is kept whole."""
    q = ",".join("?" * len(GROUP_SITES))
    keep = "SELECT vin FROM marks WHERE starred=1 OR compare=1"
    vins = [r[0] for r in conn.execute(
        f"SELECT vin FROM listings WHERE (source IN ({q}) OR {PLACEHOLDER_VIN_SQL}) "
        f"AND vin NOT IN ({keep})", list(GROUP_SITES))]
    for v in vins:
        conn.execute("DELETE FROM price_history WHERE vin=?", (v,))
        conn.execute("DELETE FROM listings WHERE vin=?", (v,))
    return len(vins)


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
