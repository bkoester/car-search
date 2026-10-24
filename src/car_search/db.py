"""SQLite schema and helpers for the car-search app.

One row per VIN in `listings`; a listing that disappears from the feed is
marked inactive rather than deleted, and every price change is appended to
`price_history`. Ratings are cached per (year, make, model) — NHTSA and EPA
data never changes for a model year, so those lookups happen once, ever.

`api_calls` is the Marketcheck budget ledger: the free tier is 500 calls per
month, so every request the fetcher makes is recorded and the web UI shows the
month's spend. The fetcher refuses to start a refresh that would blow past the
cap (see fetch.py MONTHLY_BUDGET).
"""
from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager

DB_PATH = os.environ.get("CAR_SEARCH_DB", "/data/car_search.db")

SCHEMA = """
CREATE TABLE IF NOT EXISTS listings (
    vin TEXT PRIMARY KEY,
    year INTEGER, make TEXT, model TEXT, trim TEXT,
    powertrain TEXT,               -- HEV | PHEV
    body_type TEXT,
    condition TEXT,                -- new | certified | used (Marketcheck
                                   -- inventory_type, certified via is_certified)
    price INTEGER, miles INTEGER,
    exterior_color TEXT,
    features TEXT,                 -- JSON array from build/options
    dealer_name TEXT, dealer_city TEXT, dealer_state TEXT,
    latitude REAL, longitude REAL,
    distance_mi REAL,              -- from home zip; NULL for national/online
    source TEXT,                   -- listing site domain (carvana.com, ...)
    listing_url TEXT, photo_url TEXT,
    seller_type TEXT,              -- dealer | online
    carfax_1_owner INTEGER,        -- dealer-advertised flags, as indexed by
    carfax_clean_title INTEGER,    -- Marketcheck; NULL = not stated
    dom INTEGER,                   -- days on market (dom_active)
    first_seen TEXT NOT NULL, last_seen TEXT NOT NULL,
    active INTEGER NOT NULL DEFAULT 1
);
CREATE INDEX IF NOT EXISTS idx_listings_model ON listings(make, model);
CREATE INDEX IF NOT EXISTS idx_listings_active ON listings(active);

CREATE TABLE IF NOT EXISTS price_history (
    vin TEXT NOT NULL,
    seen_at TEXT NOT NULL,
    price INTEGER,
    PRIMARY KEY (vin, seen_at)
);

CREATE TABLE IF NOT EXISTS ratings (
    year INTEGER NOT NULL, make TEXT NOT NULL, model TEXT NOT NULL,
    powertrain TEXT NOT NULL DEFAULT '',
    nhtsa_overall TEXT, nhtsa_front TEXT, nhtsa_side TEXT, nhtsa_rollover TEXT,
    complaints INTEGER, recalls INTEGER,
    epa_combined_mpg INTEGER, epa_type TEXT, epa_electric_range INTEGER,
    epa_charge240 REAL,            -- hours to full at 240 V (EPA); NULL when not a plug-in
    epa_charge120 REAL,            -- hours at 120 V; EPA leaves this blank for most cars
    fetched_at TEXT NOT NULL,
    PRIMARY KEY (year, make, model, powertrain)
);

CREATE TABLE IF NOT EXISTS vin_history (
    vin TEXT PRIMARY KEY,
    fetched_at TEXT NOT NULL,      -- last refetch
    payload TEXT NOT NULL,         -- MERGED JSON timeline (only ever grows)
    raw TEXT,                      -- most recent verbatim API response
    first_fetched_at TEXT          -- when we first saw this VIN
);

CREATE TABLE IF NOT EXISTS vinaudit_reports (
    vin TEXT PRIMARY KEY,
    fetched_at TEXT NOT NULL,
    payload TEXT NOT NULL,         -- normalized report, see vinaudit._normalize
    raw TEXT                       -- verbatim API response; the lossless archive.
                                   -- Each lookup costs real money, so keep what
                                   -- was bought even if _normalize drops a field.
);

CREATE TABLE IF NOT EXISTS api_calls (
    called_at TEXT NOT NULL,       -- UTC ISO timestamp
    endpoint TEXT NOT NULL,
    ok INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS bulletins (
    nhtsa_id INTEGER,              -- -> https://static.nhtsa.gov/odi/tsbs/<yr>/MC-<id>-9999.pdf
    tsb_id TEXT,                   -- manufacturer's own bulletin number
    comm_type TEXT,                -- Service Bulletin/Repair Instructions | Service Campaign |
                                   -- Warranty Program/Extension | Emissions | Over The Air | Other
    make TEXT NOT NULL, model TEXT NOT NULL,   -- NHTSA's spelling, upper-cased
    model_key TEXT NOT NULL,       -- first word of model; joins to listings (see bulletins.model_key)
    year INTEGER,                  -- NULL when NHTSA says 9999 / all years
    components TEXT,               -- JSON array of NHTSA component names
    summary TEXT,
    comm_date TEXT,                -- YYYYMMDD the manufacturer issued it
    pdf_url TEXT,
    coolant_loop INTEGER NOT NULL DEFAULT 0,   -- mentions inverter/PCU/battery coolant
    hv_battery INTEGER NOT NULL DEFAULT 0,     -- mentions the high-voltage battery / drive motor
    warranty INTEGER NOT NULL DEFAULT 0,       -- comm_type is a warranty program/extension
    fetched_at TEXT NOT NULL,
    PRIMARY KEY (nhtsa_id, make, model, year)
);
CREATE INDEX IF NOT EXISTS idx_bulletins_model ON bulletins(make, model_key, year);

CREATE TABLE IF NOT EXISTS complaints (      -- NHTSA consumer complaints, full narratives
    odi_number INTEGER PRIMARY KEY,
    year INTEGER NOT NULL, make TEXT NOT NULL, model_key TEXT NOT NULL,   -- joins to listings like bulletins
    nhtsa_model TEXT,              -- the NHTSA model it was filed under (CAMRY vs CAMRY HYBRID)
    components TEXT, summary TEXT,
    date_incident TEXT, date_filed TEXT,
    crash INTEGER, fire INTEGER, injuries INTEGER, deaths INTEGER,
    fetched_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_complaints_model ON complaints(year, make, model_key);

CREATE TABLE IF NOT EXISTS complaint_summaries (   -- Claude digest per model-year
    year INTEGER NOT NULL, make TEXT NOT NULL, model_key TEXT NOT NULL,
    n INTEGER NOT NULL,
    models TEXT,                   -- JSON: NHTSA model names pulled
    components TEXT,               -- JSON: top [component, count]
    safety TEXT,                   -- JSON: crash/fire/injuries/deaths totals
    summary_md TEXT,               -- the digest (NULL when n=0)
    model_id TEXT, input_tokens INTEGER, output_tokens INTEGER,
    fetched_at TEXT NOT NULL,
    PRIMARY KEY (year, make, model_key)
);

CREATE TABLE IF NOT EXISTS marks (           -- Ben's stars, notes and view history per VIN
    vin TEXT PRIMARY KEY,
    starred INTEGER NOT NULL DEFAULT 0,
    compare INTEGER NOT NULL DEFAULT 0,   -- in the shortlist to be ranked (see shortlist.py)
    ruled_out INTEGER NOT NULL DEFAULT 0, -- looked at and rejected (struck through in the list)
    rental INTEGER NOT NULL DEFAULT 0,    -- Ben's flag: ex-rental (checked by hand)
    note TEXT,
    view_count INTEGER NOT NULL DEFAULT 0,
    first_viewed TEXT, last_viewed TEXT,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS research_jobs (   -- queue for the host-side Claude Code worker
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    year INTEGER NOT NULL, make TEXT NOT NULL, model_key TEXT NOT NULL,
    status TEXT NOT NULL,          -- queued | running | done | failed
    requested_at TEXT NOT NULL, started_at TEXT, finished_at TEXT,
    error TEXT
);

CREATE TABLE IF NOT EXISTS dossiers (        -- Claude Code web-research dossier per model-year
    year INTEGER NOT NULL, make TEXT NOT NULL, model_key TEXT NOT NULL,
    markdown TEXT NOT NULL,
    sources TEXT,                  -- JSON list of cited URL lines
    model TEXT, cost_usd REAL, num_turns INTEGER, duration_ms INTEGER,
    job_id INTEGER,
    created_at TEXT NOT NULL,
    PRIMARY KEY (year, make, model_key)
);

CREATE TABLE IF NOT EXISTS hldi_losses (     -- IIHS-HLDI insurance losses, % vs all-vehicle average
    year_from INTEGER NOT NULL, year_to INTEGER NOT NULL,
    class_id INTEGER NOT NULL, class_name TEXT, size_id INTEGER NOT NULL, size_name TEXT,
    vehicle TEXT NOT NULL,         -- HLDI's name: "Honda Accord hybrid", "BMW 3 series 4dr"
    all_pct INTEGER, collision_pct INTEGER, property_damage_pct INTEGER, comprehensive_pct INTEGER,
    pip_pct INTEGER, med_pay_pct INTEGER, bodily_injury_pct INTEGER,
    grades TEXT,                   -- JSON: HLDI's display class per coverage (better/average/worse/...)
    fetched_at TEXT NOT NULL,
    PRIMARY KEY (year_from, class_id, size_id, vehicle)
);

CREATE TABLE IF NOT EXISTS shortlist_jobs (  -- rank the starred cars (see shortlist.py)
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    vins TEXT NOT NULL,            -- JSON list of VINs in the shortlist at request time
    prefs TEXT NOT NULL,           -- Ben's preference text used for this run
    status TEXT NOT NULL,          -- preparing | queued | running | done | failed
    requested_at TEXT NOT NULL, started_at TEXT, finished_at TEXT,
    error TEXT
);

CREATE TABLE IF NOT EXISTS shortlist_rankings (  -- Claude Code's ranked verdict per run
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id INTEGER NOT NULL,
    vins TEXT NOT NULL, prefs TEXT NOT NULL,
    markdown TEXT NOT NULL,
    model TEXT, cost_usd REAL, num_turns INTEGER, duration_ms INTEGER,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS meta (          -- small key/value store (bulletins_fetched_at, ...)
    key TEXT PRIMARY KEY, value TEXT
);

CREATE TABLE IF NOT EXISTS refreshes (
    started_at TEXT NOT NULL,
    finished_at TEXT,
    listings_seen INTEGER, listings_new INTEGER,
    price_drops INTEGER, calls_used INTEGER,
    note TEXT
);
"""


@contextmanager
def connect(path: str | None = None):
    conn = sqlite3.connect(path or DB_PATH, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init(path: str | None = None):
    with connect(path) as conn:
        conn.executescript(SCHEMA)
        # Additive migration for DBs created before a column existed — same
        # pattern as the journal app. CREATE IF NOT EXISTS won't alter tables.
        have = {r[1] for r in conn.execute("PRAGMA table_info(listings)")}
        for col, typ in (("carfax_1_owner", "INTEGER"),
                         ("carfax_clean_title", "INTEGER"), ("dom", "INTEGER")):
            if col not in have:
                conn.execute(f"ALTER TABLE listings ADD COLUMN {col} {typ}")
        if "condition" not in have:
            conn.execute("ALTER TABLE listings ADD COLUMN condition TEXT")
            # Every row before this column existed came from a car_type=used
            # sweep; the next refresh promotes the certified ones.
            conn.execute("UPDATE listings SET condition='used'")
        r_have = {r[1] for r in conn.execute("PRAGMA table_info(ratings)")}
        for col in ("epa_charge240", "epa_charge120"):
            if col not in r_have:
                conn.execute(f"ALTER TABLE ratings ADD COLUMN {col} REAL")
        va_have = {r[1] for r in conn.execute("PRAGMA table_info(vinaudit_reports)")}
        if "raw" not in va_have:
            conn.execute("ALTER TABLE vinaudit_reports ADD COLUMN raw TEXT")
        m_have = {r[1] for r in conn.execute("PRAGMA table_info(marks)")}
        if "compare" not in m_have:   # the shortlist's selection, separate from stars
            conn.execute("ALTER TABLE marks ADD COLUMN compare INTEGER NOT NULL DEFAULT 0")
        if "ruled_out" not in m_have:
            conn.execute("ALTER TABLE marks ADD COLUMN ruled_out INTEGER NOT NULL DEFAULT 0")
        if "rental" not in m_have:
            conn.execute("ALTER TABLE marks ADD COLUMN rental INTEGER NOT NULL DEFAULT 0")
        vh_have = {r[1] for r in conn.execute("PRAGMA table_info(vin_history)")}
        for col in ("raw", "first_fetched_at"):
            if col not in vh_have:
                conn.execute(f"ALTER TABLE vin_history ADD COLUMN {col} TEXT")


def calls_this_month(conn) -> int:
    return conn.execute(
        "SELECT COUNT(*) FROM api_calls WHERE called_at >= strftime('%Y-%m-01', 'now')"
    ).fetchone()[0]
