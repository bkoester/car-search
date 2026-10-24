"""Web API + static host for the car-search explorer.

Serves the built SvelteKit frontend and a JSON API over the fetcher's SQLite
database. Mirrors the big-ten-jobs serve pattern (shared basic-auth password,
/healthz, static fallback) with one difference: this app owns writes too — a
POST /api/refresh runs the Marketcheck fetch in a background thread, guarded
by the monthly call budget. There is no timer: every refresh is manual.

Run locally:
    CAR_SEARCH_DB=./dev.db MARKETCHECK_API_KEY=... \
        PYTHONPATH=src uvicorn web.main:app --port 8012 --reload
"""
from __future__ import annotations

import datetime
import json
import os
import re
import secrets
import sqlite3
import threading
from pathlib import Path
from typing import Any, Optional

from fastapi import FastAPI, Query
from fastapi.responses import RedirectResponse
from pydantic import BaseModel
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles

from car_search import db as csdb
from car_search import bulletins, complaints, enrich, fetch, hldi, reference, research, shortlist, vinaudit

DB_PATH = os.environ.get("CAR_SEARCH_DB", "/data/car_search.db")
FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend" / "build"

app = FastAPI(title="Car Search")

# Migrate/create the schema up front: the listings table gains columns over
# time (carfax flags, dom) and the SELECT * + upsert paths both assume the
# current shape. init() is additive-only and cheap, so run it every boot.
csdb.init(DB_PATH)

# --- Access control ---------------------------------------------------------
# Page auth is Cloudflare Access, enforced at the edge on cars.benkoester.com
# (verified covering /, /api/* and /healthz). There is deliberately no in-app
# basic-auth gate: the origin isn't publicly reachable anyway — the container
# binds 127.0.0.1:8083 on the host and cloudflared reaches it over the docker
# network — so the only route in is through Access.
#
# APP_PASSWORD survives for ONE job: confirming a refresh. It no longer gates
# page access. Being past Access proves who you are, not that you meant to
# spend ~15 Marketcheck calls, so that action still asks for a typed password.
REFRESH_PASSWORD = os.environ.get("APP_PASSWORD", "")


@app.get("/healthz")
def healthz() -> dict:
    # The container HEALTHCHECK hits this on localhost inside the container, so
    # it never traverses Cloudflare — Access gating it externally is harmless.
    return {"ok": True}


# Marketcheck names one car several ways across model years ("Prius Prime" ->
# "Prius Plug-in Hybrid", "Camry Hybrid" -> "Camry", "ES 300h" / "ES Hybrid").
# The family is the model with the powertrain suffix dropped; family +
# powertrain is what the model filter, the stats table and the price
# comparison group on. Body variants ("Prius c", "Civic Hatchback") stay apart.
_VARIANT = re.compile(r"\s+(plug-in hybrid|plug-in|hybrid|prime|energi|\d+h)$", re.I)


def family(model: Optional[str]) -> Optional[str]:
    return _VARIANT.sub("", model.strip()) if model else model


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.create_function("family", 1, family, deterministic=True)
    conn.execute("PRAGMA busy_timeout = 5000")
    return conn


LISTING_SORTS = {
    "price": "price", "miles": "miles", "year": "year",
    "distance": "distance_mi", "first_seen": "first_seen",
    "mpg": "epa_combined_mpg", "model": "make, model", "dom": "dom",
}


def _model_filter(model: str, where: list, args: list) -> None:
    """'Toyota Prius|PHEV' (the dropdown's value) or a bare 'Toyota Prius'."""
    fam, _, pt = model.partition("|")
    where.append("UPPER(l.make || ' ' || family(l.model))=UPPER(?)"); args.append(fam)
    if pt in ("HEV", "PHEV"):
        where.append("l.powertrain=?"); args.append(pt)


@app.get("/api/listings")
def listings(
    powertrain: Optional[str] = None,          # HEV | PHEV
    condition: Optional[str] = None,           # new | certified | used
    seller: Optional[str] = None,              # dealer | private | online
    model: Optional[str] = None,               # "Toyota Prius|PHEV" make+family|powertrain
    year_min: int = Query(0), year_max: int = Query(9999),
    price_min: int = Query(0), price_max: int = Query(10**7),
    miles_max: int = Query(10**7),
    distance_max: float = Query(1e6),
    include_inactive: bool = Query(False),
    mark: Optional[str] = None,                # starred | viewed | unviewed | ruled_out | not_ruled_out
    sort: str = Query("price"), order: str = Query("asc"),
) -> dict[str, Any]:
    sort_sql = LISTING_SORTS.get(sort, "price")
    order_sql = "DESC" if order == "desc" else "ASC"
    where, args = ["1=1"], []
    if mark == "starred":
        where.append("m.starred=1")            # starred cars stay visible after delisting
    elif not include_inactive:
        where.append("l.active=1")
    if mark == "viewed":
        where.append("COALESCE(m.view_count,0) > 0")
    elif mark == "unviewed":
        where.append("COALESCE(m.view_count,0) = 0")
    elif mark == "ruled_out":
        where.append("m.ruled_out=1")
    elif mark == "not_ruled_out":
        where.append("COALESCE(m.ruled_out,0) = 0")
    if powertrain in ("HEV", "PHEV"):
        where.append("l.powertrain=?"); args.append(powertrain)
    if condition in ("new", "certified", "used"):
        where.append("l.condition=?"); args.append(condition)
    if seller in ("dealer", "private", "online"):
        where.append("COALESCE(l.seller_type,'dealer')=?"); args.append(seller)
    if model:
        _model_filter(model, where, args)
    where.append("COALESCE(l.year,0) BETWEEN ? AND ?"); args += [year_min, year_max]
    where.append("COALESCE(l.price,0) BETWEEN ? AND ?"); args += [price_min, price_max]
    where.append("COALESCE(l.miles,0) <= ?"); args.append(miles_max)
    where.append("COALESCE(l.distance_mi,0) <= ?"); args.append(distance_max)
    sql = f"""
        SELECT l.*, family(l.model) AS family, r.nhtsa_overall, r.complaints, r.recalls,
               r.epa_combined_mpg, r.epa_type, r.epa_electric_range,
               -- charge times only make sense on a plug-in; the EPA match for an HEV
               -- can land on the PHEV sibling's record (Prius -> Prius Prime)
               CASE WHEN l.powertrain='PHEV' THEN r.epa_charge240 END AS epa_charge240,
               CASE WHEN l.powertrain='PHEV' THEN r.epa_charge120 END AS epa_charge120,
               (SELECT COUNT(DISTINCT b.nhtsa_id) FROM bulletins b WHERE b.make=UPPER(l.make)
                  AND b.model_key=UPPER(SUBSTR(l.model, 1, INSTR(l.model || ' ', ' ') - 1))
                  AND (b.year=l.year OR b.year IS NULL)) AS tsb_n,
               (SELECT COUNT(DISTINCT b.nhtsa_id) FROM bulletins b WHERE b.make=UPPER(l.make)
                  AND b.model_key=UPPER(SUBSTR(l.model, 1, INSTR(l.model || ' ', ' ') - 1))
                  AND (b.year=l.year OR b.year IS NULL)
                  AND (b.coolant_loop OR b.hv_battery OR b.warranty)) AS tsb_flagged,
               COALESCE(m.starred, 0) AS starred, COALESCE(m.compare, 0) AS compare, COALESCE(m.ruled_out, 0) AS ruled_out, COALESCE(m.rental, 0) AS rental, m.note, COALESCE(m.view_count, 0) AS view_count, m.last_viewed
        FROM listings l
        LEFT JOIN marks m ON m.vin = l.vin
        LEFT JOIN ratings r ON r.year=l.year AND r.make=l.make AND r.model=l.model
             AND r.powertrain = COALESCE(l.powertrain,'')
        WHERE {' AND '.join(where)}
        ORDER BY {sort_sql} {order_sql} NULLS LAST
        LIMIT 1500"""
    with _connect() as conn:
        rows = [dict(r) for r in conn.execute(sql, args)]
    for r in rows:
        r["features"] = json.loads(r["features"]) if r.get("features") else []
    return {"count": len(rows), "listings": rows}


@app.get("/api/bulletins/{vin}")
def listing_bulletins(vin: str) -> dict[str, Any]:
    """NHTSA manufacturer communications for this listing's make/model/year,
    flagged (coolant loop, HV battery, warranty extension) first."""
    with _connect() as conn:
        rows = bulletins.for_listing(conn, vin)
        meta = conn.execute("SELECT value FROM meta WHERE key='bulletins_fetched_at'").fetchone()
    return {"vin": vin, "count": len(rows), "fetched_at": meta[0] if meta else None,
            "bulletins": rows}


@app.get("/api/bulletin-pdf/{nhtsa_id}")
def bulletin_pdf(nhtsa_id: int) -> Any:
    """Redirect to the bulletin's PDF on static.nhtsa.gov, resolving the
    inconsistent file name on first use (see bulletins.resolve_pdf)."""
    with _connect() as conn:
        url = bulletins.resolve_pdf(conn, nhtsa_id)
    if not url:
        return Response(status_code=404, content="NHTSA has not posted a PDF for this document")
    return RedirectResponse(url, status_code=302)


@app.get("/api/complaints/{vin}")
def listing_complaints(vin: str) -> Any:
    """NHTSA complaint digest for this listing's model-year (see complaints.py).
    404 until the CLI has digested that model-year."""
    with _connect() as conn:
        d = complaints.for_listing(conn, vin)
    if d is None:
        return Response(status_code=404, content="no complaint digest for this model-year yet")
    return d


class RefreshBody(BaseModel):
    password: str = ""
    include_new: bool = False   # also sweep new cars (~26 extra calls); opt-in only
    scope: Optional[str] = None # "camry-prius": used Camry/Prius + Toyota plug-ins only (~7 calls)


_digest_locks: dict[tuple, threading.Lock] = {}
_digest_locks_guard = threading.Lock()


@app.post("/api/complaints/{vin}/digest")
def make_complaint_digest(vin: str, body: RefreshBody) -> Any:
    """On demand: pull this listing's model-year complaints from NHTSA and digest
    them with Claude on Bedrock (~15 s, ~2 cents). Serialized per model-year so
    two clicks on sibling listings don't pay twice. Same typed-password gate as
    a refresh, and it fails closed the same way: no APP_PASSWORD -> 503."""
    if not REFRESH_PASSWORD:
        return Response(status_code=503, content="no password configured — digests disabled")
    if not secrets.compare_digest(body.password, REFRESH_PASSWORD):
        return Response(status_code=403, content="password required to digest")
    with _connect() as conn:
        l = conn.execute("SELECT year, make, model FROM listings WHERE vin=?", (vin,)).fetchone()
    if not l:
        return Response(status_code=404, content="unknown vin")
    key = (l["year"], (l["make"] or "").upper(), complaints.model_key(l["model"]))
    with _digest_locks_guard:
        lock = _digest_locks.setdefault(key, threading.Lock())
    with lock:
        with _connect() as conn:
            existing = complaints.for_listing(conn, vin)
            if existing and existing["fetched_at"] > (datetime.datetime.now(datetime.timezone.utc)
                    - datetime.timedelta(minutes=5)).isoformat(timespec="seconds"):
                return existing            # a sibling click just did it
            try:
                d = complaints.digest_for_listing(conn, vin)
            except Exception as e:
                return Response(status_code=502, content=f"digest failed: {type(e).__name__}: {e}")
    return d if d is not None else Response(status_code=404, content="unknown vin")


class MarkBody(BaseModel):
    starred: Optional[bool] = None
    compare: Optional[bool] = None   # in the shortlist to be ranked
    ruled_out: Optional[bool] = None # looked at and rejected
    rental: Optional[bool] = None    # ex-rental, flagged by hand
    note: Optional[str] = None


@app.post("/api/marks/{vin}")
def set_mark(vin: str, body: MarkBody) -> dict[str, Any]:
    """Star/unstar and/or set the note on a listing. No password: nothing is
    spent, and Access already gates the page."""
    now = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    with _connect() as conn:
        if not conn.execute("SELECT 1 FROM listings WHERE vin=?", (vin,)).fetchone():
            return Response(status_code=404, content="unknown vin")  # type: ignore[return-value]
        conn.execute("INSERT OR IGNORE INTO marks (vin, updated_at) VALUES (?, ?)", (vin, now))
        if body.starred is not None:
            conn.execute("UPDATE marks SET starred=?, updated_at=? WHERE vin=?", (int(body.starred), now, vin))
        if body.compare is not None:
            conn.execute("UPDATE marks SET compare=?, updated_at=? WHERE vin=?", (int(body.compare), now, vin))
        if body.ruled_out is not None:
            conn.execute("UPDATE marks SET ruled_out=?, updated_at=? WHERE vin=?", (int(body.ruled_out), now, vin))
        if body.rental is not None:
            conn.execute("UPDATE marks SET rental=?, updated_at=? WHERE vin=?", (int(body.rental), now, vin))
        if body.note is not None:
            conn.execute("UPDATE marks SET note=?, updated_at=? WHERE vin=?", (body.note.strip() or None, now, vin))
        conn.commit()
        return dict(conn.execute("SELECT * FROM marks WHERE vin=?", (vin,)).fetchone())


@app.post("/api/marks/{vin}/viewed")
def mark_viewed(vin: str) -> dict[str, Any]:
    """Called when a row is expanded: bumps view_count and last_viewed."""
    now = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    with _connect() as conn:
        conn.execute("INSERT OR IGNORE INTO marks (vin, first_viewed, updated_at) VALUES (?, ?, ?)", (vin, now, now))
        conn.execute("UPDATE marks SET view_count=view_count+1, last_viewed=?, first_viewed=COALESCE(first_viewed, ?) WHERE vin=?", (now, now, vin))
        conn.commit()
        return dict(conn.execute("SELECT * FROM marks WHERE vin=?", (vin,)).fetchone())


@app.get("/api/marks")
def list_marks() -> dict[str, Any]:
    with _connect() as conn:
        rows = [dict(r) for r in conn.execute("SELECT * FROM marks ORDER BY starred DESC, last_viewed DESC")]
    return {"count": len(rows), "marks": rows}


@app.get("/api/research/{vin}")
def get_research(vin: str) -> Any:
    """The model-year's dossier (if any) and the latest job state."""
    with _connect() as conn:
        d = research.for_listing(conn, vin)
    return d if d is not None else Response(status_code=404, content="unknown vin")


@app.post("/api/research/{vin}")
def request_research(vin: str, body: RefreshBody, force: bool = Query(False)) -> Any:
    """Queue a Claude Code research run for the listing's model-year. The host
    worker picks it up within a couple of minutes; a run takes several minutes
    and draws on Ben's Claude subscription, so it takes the typed password and
    fails closed without one."""
    if not REFRESH_PASSWORD:
        return Response(status_code=503, content="no password configured — research disabled")
    if not secrets.compare_digest(body.password, REFRESH_PASSWORD):
        return Response(status_code=403, content="password required to research")
    with _connect() as conn:
        job = research.enqueue(conn, vin, force=force)
        if job is None:
            return Response(status_code=404, content="unknown vin")
        return research.for_listing(conn, vin)


# --- Shortlist: rank the starred cars -----------------------------------------
class ShortlistBody(BaseModel):
    password: str = ""
    prefs: Optional[str] = None   # replaces the stored preference text when given


class SelectBody(BaseModel):
    add_starred: bool = False
    clear: bool = False
    vins: list[str] = []
    on: bool = True


@app.post("/api/shortlist/select")
def select_shortlist(body: SelectBody) -> dict[str, Any]:
    """Change which cars the shortlist holds. No password: nothing is spent."""
    with _connect() as conn:
        shortlist.select(conn, add_starred=body.add_starred, clear=body.clear, vins=body.vins, on=body.on)
        return shortlist.state(conn)


@app.get("/api/shortlist")
def get_shortlist() -> dict[str, Any]:
    """Preference text, the selected cars with what data each has, the latest
    job and the latest ranking."""
    with _connect() as conn:
        return shortlist.state(conn)


def _prepare_shortlist(job_id: int):
    try:
        with csdb.connect(DB_PATH) as conn:
            shortlist.prepare(conn, job_id)
    except Exception as e:  # noqa: BLE001 — the job row carries the error
        with csdb.connect(DB_PATH) as conn:
            shortlist.fail(conn, job_id, f"{type(e).__name__}: {e}")


@app.post("/api/shortlist/rank")
def rank_shortlist(body: ShortlistBody) -> Any:
    """Queue a ranking of the selected cars. Spends Bedrock cents per undigested
    model-year and a Claude Code run per model-year without a dossier plus one
    for the ranking, so it takes the typed password and fails closed."""
    if not REFRESH_PASSWORD:
        return Response(status_code=503, content="no password configured — shortlist disabled")
    if not secrets.compare_digest(body.password, REFRESH_PASSWORD):
        return Response(status_code=403, content="password required to rank")
    with _connect() as conn:
        if body.prefs is not None:
            shortlist.set_prefs(conn, body.prefs)
        vins = shortlist.selected_vins(conn)
        if not vins:
            return Response(status_code=400, content="no cars selected")
        live = conn.execute("SELECT id FROM shortlist_jobs WHERE status IN ('preparing','queued','running')").fetchone()
        if live:
            return shortlist.state(conn)
        job = shortlist.create(conn, vins, shortlist.get_prefs(conn))
    threading.Thread(target=_prepare_shortlist, args=(job["id"],), daemon=True).start()
    with _connect() as conn:
        return shortlist.state(conn)


@app.get("/api/hldi/{vin}")
def listing_hldi(vin: str) -> Any:
    """IIHS-HLDI insurance-loss results for the listing's model (relative to the
    all-vehicle average), or 404 when HLDI has nothing for it yet."""
    with _connect() as conn:
        d = hldi.for_listing(conn, vin)
    return d if d else Response(status_code=404, content="no HLDI insurance-loss data for this model-year")


@app.get("/api/reference/{vin}")
def listing_reference(vin: str) -> Any:
    """Curated hybrid maintenance items + warranty terms for this listing's make."""
    with _connect() as conn:
        l = conn.execute("SELECT make, model FROM listings WHERE vin=?", (vin,)).fetchone()
    if not l:
        return Response(status_code=404, content="unknown vin")
    return reference.for_vehicle(l["make"], l["model"])


@app.get("/api/removed")
def removed(
    days: int = Query(30),
    powertrain: Optional[str] = None, condition: Optional[str] = None, model: Optional[str] = None,
    seller: Optional[str] = None,
) -> dict[str, Any]:
    """Cars that dropped out of the feed in the last `days`: final asking price,
    how long they were listed, and how the price moved — the nearest thing to
    sold-price data the free tier allows. Marketcheck never says why a car
    left (sold, pulled, relisted), so this is a signal, not a record."""
    where, args = ["l.active=0", "l.last_seen >= datetime('now', ?)"], [f"-{int(days)} days"]
    if powertrain in ("HEV", "PHEV"):
        where.append("l.powertrain=?"); args.append(powertrain)
    if condition in ("new", "certified", "used"):
        where.append("l.condition=?"); args.append(condition)
    if seller in ("dealer", "private", "online"):
        where.append("COALESCE(l.seller_type,'dealer')=?"); args.append(seller)
    if model:
        _model_filter(model, where, args)
    sql = f"""
        SELECT l.vin, l.year, l.make, l.model, l.trim, l.powertrain, l.condition, l.price, l.miles,
               l.dealer_name, l.dealer_city, l.seller_type, l.source, l.distance_mi, l.listing_url, l.first_seen, l.last_seen, l.dom,
               CAST(julianday(l.last_seen) - julianday(l.first_seen) AS INTEGER) AS days_tracked,
               (SELECT price FROM price_history p WHERE p.vin=l.vin ORDER BY seen_at LIMIT 1) AS first_price,
               (SELECT COUNT(*) FROM price_history p WHERE p.vin=l.vin) AS price_points,
               COALESCE(m.starred, 0) AS starred, COALESCE(m.compare, 0) AS compare, COALESCE(m.ruled_out, 0) AS ruled_out, COALESCE(m.rental, 0) AS rental, m.note, COALESCE(m.view_count, 0) AS view_count
        FROM listings l LEFT JOIN marks m ON m.vin = l.vin
        WHERE {' AND '.join(where)}
        ORDER BY l.last_seen DESC LIMIT 1000"""
    with _connect() as conn:
        rows = [dict(r) for r in conn.execute(sql, args)]
        total = conn.execute("SELECT COUNT(*) FROM listings WHERE active=0 AND last_seen >= datetime('now', ?)", (f"-{int(days)} days",)).fetchone()[0]
    return {"count": len(rows), "total": total, "days": days, "listings": rows}


@app.get("/api/plot")
def plot_rows() -> dict[str, Any]:
    """Every active listing, compact, for the client-side plots page. No LIMIT:
    the page filters in the browser so its numbers always agree with each
    other, and ~1500 rows x 12 fields is ~150 KB."""
    with _connect() as conn:
        rows = [dict(r) for r in conn.execute("""
            SELECT vin, year, make, model, trim, powertrain, condition,
                   price, miles, dom, dealer_city, listing_url
            FROM listings WHERE active=1""")]
    return {"count": len(rows), "listings": rows}


@app.get("/api/stats")
def stats() -> dict[str, Any]:
    with _connect() as conn:
        totals = conn.execute("""
            SELECT COUNT(*) n, SUM(powertrain='PHEV') phev, SUM(powertrain='HEV') hev,
                   SUM(condition='new') new_cars, SUM(condition='certified') certified,
                   SUM(condition='used') used, SUM(seller_type='private') private
            FROM listings WHERE active=1""").fetchone()
        models = [dict(r) for r in conn.execute("""
            SELECT make || ' ' || MAX(family(model)) AS model, powertrain, COUNT(*) n,
                   MIN(price) min_price, CAST(AVG(price) AS INT) avg_price,
                   MAX(price) max_price, CAST(AVG(miles) AS INT) avg_miles
            FROM listings WHERE active=1 AND price > 0
            GROUP BY make, UPPER(family(model)), powertrain ORDER BY n DESC""")]
        last = conn.execute(
            "SELECT * FROM refreshes ORDER BY started_at DESC LIMIT 1").fetchone()
        calls = csdb.calls_this_month(conn)
        new_7d = conn.execute("""
            SELECT COUNT(*) FROM listings WHERE active=1
              AND first_seen >= datetime('now', '-7 days')""").fetchone()[0]
        drops_7d = conn.execute("""
            SELECT COUNT(DISTINCT vin) FROM price_history
            WHERE seen_at >= datetime('now', '-7 days')
              AND vin IN (SELECT vin FROM price_history GROUP BY vin HAVING COUNT(*)>1)
        """).fetchone()[0]
        va_used = vinaudit.calls_used(conn)
        full_refresh = None
        last_new = conn.execute(
            "SELECT MAX(called_at), COUNT(*) FROM api_calls WHERE ok=1 AND endpoint LIKE 'new-%'").fetchone()
        if last_new and last_new[0]:
            run = conn.execute("""SELECT started_at, finished_at, listings_seen, calls_used FROM refreshes
                WHERE started_at <= ? ORDER BY started_at DESC LIMIT 1""", (last_new[0],)).fetchone()
            new_active = conn.execute("SELECT COUNT(*) FROM listings WHERE active=1 AND condition='new'").fetchone()[0]
            full_refresh = {"at": (run["finished_at"] if run and run["finished_at"] else last_new[0]),
                            "calls_used": run["calls_used"] if run else None,
                            "listings_seen": run["listings_seen"] if run else None, "new_active": new_active}
        starred = conn.execute("SELECT COUNT(*) FROM marks WHERE starred=1").fetchone()[0]
        compare = conn.execute("SELECT COUNT(*) FROM marks m JOIN listings l ON l.vin=m.vin WHERE m.compare=1").fetchone()[0]
        removed_30d = conn.execute("SELECT COUNT(*) FROM listings WHERE active=0 AND last_seen >= datetime('now', '-30 days')").fetchone()[0]
    return {
        "starred": starred, "compare": compare, "removed_30d": removed_30d,
        "active": totals["n"], "hev": totals["hev"], "phev": totals["phev"],
        "new_cars": totals["new_cars"] or 0, "certified": totals["certified"] or 0,
        "used": totals["used"] or 0, "private": totals["private"] or 0,
        "new_7d": new_7d, "price_changes_7d": drops_7d,
        "models": models,
        "last_refresh": dict(last) if last else None,
        # A "full" refresh is one that also swept new cars. The refreshes table
        # doesn't record that, but the call ledger does: new-car sweeps are
        # tagged new-*. last_full = the finish time of the refresh that contains
        # the most recent successful new-* call.
        "last_full_refresh": full_refresh,
        "api_calls_month": calls, "api_budget": fetch.MONTHLY_BUDGET,
        "vinaudit_used": va_used,
        "vinaudit_budget": int(os.environ.get("VINAUDIT_BUDGET", "10")),
        "vinaudit_configured": bool(os.environ.get("VINAUDIT_KEY")),
    }


@app.get("/api/vin-history/{vin}")
def vin_history(vin: str) -> dict[str, Any]:
    """Marketcheck listing history for one VIN (market-side Carfax). Costs one
    budget call on cache miss; the ledger and the 450/mo cap apply, so a
    budget-exhausted month returns 503 rather than silently overspending."""
    if not vin.isalnum() or len(vin) > 20:
        return {"error": "bad vin"}
    csdb.init(DB_PATH)
    try:
        with csdb.connect(DB_PATH) as conn:
            return fetch.vin_history(conn, vin)
    except fetch.BudgetExceeded as e:
        return Response(status_code=503, content=str(e))  # type: ignore[return-value]


@app.get("/api/title-check/{vin}")
def title_check(vin: str) -> Any:
    """NMVTIS title history via VinAudit. Cached forever after one billable
    lookup; 503 on budget exhaustion, 501 when credentials aren't provisioned."""
    if not vin.isalnum() or len(vin) > 20:
        return {"error": "bad vin"}
    try:
        with csdb.connect(DB_PATH) as conn:
            return vinaudit.title_check(conn, vin)
    except vinaudit.NotConfigured as e:
        return Response(status_code=501, content=str(e))
    except vinaudit.BudgetExceeded as e:
        return Response(status_code=503, content=str(e))


@app.get("/api/history/{vin}")
def history(vin: str) -> dict[str, Any]:
    with _connect() as conn:
        rows = [dict(r) for r in conn.execute(
            "SELECT seen_at, price FROM price_history WHERE vin=? ORDER BY seen_at", (vin,))]
    return {"vin": vin, "history": rows}


# --- Manual refresh -------------------------------------------------------
# One at a time; state is in-process (single container, single worker).
_refresh_state = {"running": False, "last_result": None, "last_error": None}


def _run_refresh(include_new: bool = False, scope: Optional[str] = None):
    try:
        csdb.init(DB_PATH)
        with csdb.connect(DB_PATH) as conn:
            stats = fetch.refresh(conn, include_new=include_new, scope=scope)
            enrich.enrich_missing(conn)
        _refresh_state["last_result"] = {
            **stats, "at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")}
        _refresh_state["last_error"] = None
    except Exception as e:
        _refresh_state["last_error"] = f"{type(e).__name__}: {e}"
    finally:
        _refresh_state["running"] = False


@app.post("/api/refresh")
def start_refresh(body: RefreshBody) -> Any:
    # Deliberate friction: a refresh spends ~28 of the month's Marketcheck
    # calls, so it asks Ben to TYPE the password even though Access already let
    # him through. Fails CLOSED — if no password is configured the endpoint
    # refuses rather than becoming a one-click spend, so clearing APP_PASSWORD
    # from SSM can't silently remove the guard. (The CLI, run by hand in the
    # container, bypasses it.)
    if not REFRESH_PASSWORD:
        return Response(status_code=503,
                        content="no refresh password configured — refresh disabled")
    if not secrets.compare_digest(body.password, REFRESH_PASSWORD):
        return Response(status_code=403, content="password required to refresh")
    if body.scope not in (None, "camry-prius"):
        return Response(status_code=422, content="unknown refresh scope")
    if _refresh_state["running"]:
        return {"started": False, "reason": "already running"}
    _refresh_state["running"] = True
    threading.Thread(target=_run_refresh, args=(body.include_new, body.scope), daemon=True).start()
    return {"started": True}


@app.get("/api/refresh")
def refresh_status() -> dict[str, Any]:
    return _refresh_state


# --- Static frontend (built SvelteKit app) --------------------------------
if FRONTEND_DIR.exists():
    app.mount("/_app", StaticFiles(directory=FRONTEND_DIR / "_app"), name="assets")

    # index.html must never be cached: it's the un-hashed entry point that names
    # the current build's hashed bundles. Without this, browsers heuristically
    # cache it and keep running the previous deploy's app — which is how a
    # pre-password-gate refresh button survived in Ben's browser and performed
    # a convincing fake refresh (the server 422'd it; the old UI said "done").
    # The /_app bundles themselves are content-hashed, so they may cache freely.
    _NO_CACHE = {"Cache-Control": "no-cache"}

    @app.get("/{path:path}")
    def spa(path: str):
        target = FRONTEND_DIR / path
        if path and target.is_file():
            return FileResponse(target, headers=_NO_CACHE)
        return FileResponse(FRONTEND_DIR / "index.html", headers=_NO_CACHE)
