"""NHTSA Manufacturer Communications (technical service bulletins, service
campaigns, warranty extensions) for the models we track.

Every defect-related communication a manufacturer sends its dealers is filed
with NHTSA and republished as tab-separated flat files in five-year chunks at
https://static.nhtsa.gov/odi/ffdd/tsbs/TSBS_RECEIVED_<from>-<to>.zip (field
list in TSBS.txt alongside). The 2020-2024 file is ~32 MB zipped / 860 MB
plain / 2.4 M rows, so it is streamed straight out of the zip and only rows
whose make + model match something in `listings` are kept. Every row carries
an NHTSA ID that maps to the public PDF of the actual bulletin.

This is free and keyless — no Marketcheck budget involved — so it refreshes
itself from `refresh` whenever the table is older than REFRESH_DAYS.

Rows are flagged for the things Ben asks dealers about: the hybrid cooling
loop (inverter / power-control-unit / battery coolant), the high-voltage
battery, and warranty extensions.
"""
from __future__ import annotations

import csv
import datetime
import io
import json
import os
import re
import urllib.request
import zipfile

BASE = "https://static.nhtsa.gov/odi/ffdd/tsbs/TSBS_RECEIVED_{span}.zip"
# The bulletin PDFs live at static.nhtsa.gov/odi/tsbs/<year>/MC-<id>-<suffix>.pdf
# where <year> is the year NHTSA added the document and <suffix> is 0001 or
# 9999 with no rule we could find (verified 2026-09-08: both occur across
# 2019-2024). So the stored URL is a first guess and resolve_pdf() finds the
# real one with a couple of HEAD requests the first time someone clicks.
PDF = "https://static.nhtsa.gov/odi/tsbs/{year}/MC-{nhtsa_id}-{suffix}.pdf"
PDF_SUFFIXES = ("0001", "9999", "0002")
# Everything we track is HEV/PHEV, so NHTSA's battery-electric variants of the
# same nameplate (NIRO EV, IONIQ ELECTRIC, KONA ELECTRIC ...) are noise.
EV_RE = re.compile(r"\b(EV|ELECTRIC|BEV)\b", re.I)
# Which five-year files to read. Model years 2008+ are in the listings, but a
# bulletin is filed when it is written, not when the car was built, and files
# before 2015 are mostly noise for a hybrid buyer.
SPANS = os.environ.get("CAR_SEARCH_TSB_SPANS", "2015-2019,2020-2024,2025-2026").split(",")
REFRESH_DAYS = int(os.environ.get("CAR_SEARCH_TSB_DAYS", "7"))

# Field order, per TSBS.txt (tab-separated, no header).
F_ID, F_REPL, F_ADDED, F_TSB, F_DATE, F_CAMPAIGN, F_TYPE, F_MAKE, F_MODEL, F_YEAR, F_COMPONENTS = range(11)
# Fields 12-13 are mfr component system / subsystem; the summary is last.

COOLANT_RE = re.compile(
    r"inverter coolant|hybrid[^.]{0,30}coolant|batter(y|ies)[^.]{0,20}coolant|"
    r"power control unit|\bPCU\b|coolant[^.]{0,40}(inverter|hybrid|traction|electric motor|PCU)|"
    r"electric[^.]{0,10}coolant pump|coolant heater", re.I)
HV_RE = re.compile(
    r"high[- ]?voltage|\bHV\b|traction battery|hybrid battery|battery pack|"
    r"battery (energy )?control module|\bBECM\b|drive motor|\bMG[12]\b|transaxle", re.I)


def model_key(model: str | None) -> str:
    """First word, upper-cased: joins Marketcheck's 'Camry' / 'Prius Prime' /
    'ES 300h' with NHTSA's 'CAMRY HYBRID' / 'PRIUS PRIME' / 'ES HYBRID'.
    Over-inclusive on purpose (a Prius listing also sees Prius Prime
    bulletins) — the NHTSA model name is kept and shown, so the reader can
    tell."""
    return (model or "").strip().upper().split(" ")[0]


def _tracked(conn) -> set[tuple[str, str]]:
    return {(r[0].upper(), model_key(r[1])) for r in conn.execute(
        "SELECT DISTINCT make, model FROM listings WHERE make IS NOT NULL AND model IS NOT NULL")}


def _fetch_zip(span: str) -> bytes:
    req = urllib.request.Request(BASE.format(span=span),
                                 headers={"User-Agent": "car-search (personal)"})
    with urllib.request.urlopen(req, timeout=600) as r:
        return r.read()


def _rows(blob: bytes):
    """Yield parsed rows from every member of the zip, streaming."""
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        for name in z.namelist():
            with z.open(name) as raw:
                text = io.TextIOWrapper(raw, encoding="utf-8", errors="replace", newline="")
                for line in text:
                    parts = line.rstrip("\r\n").split("\t")
                    if len(parts) > F_COMPONENTS:
                        yield parts


def _pdf_year(row: list[str]) -> str:
    """The PDF lives under the year NHTSA added it to the file."""
    return (row[F_ADDED] or row[F_DATE] or "9999")[:4]


def refresh(conn, fetch=_fetch_zip) -> dict:
    """Re-read every span, keep rows for tracked make/models, replace the
    table. One record per (nhtsa_id, make, model, year): NHTSA repeats a row
    per component, so components are folded into one list."""
    tracked = _tracked(conn)
    kept: dict[tuple, dict] = {}
    scanned = 0
    for span in SPANS:
        span = span.strip()
        if not span:
            continue
        blob = fetch(span)
        for r in _rows(blob):
            scanned += 1
            make, model = r[F_MAKE].strip().upper(), r[F_MODEL].strip()
            if (make, model_key(model)) not in tracked or EV_RE.search(model):
                continue
            year = r[F_YEAR].strip()
            key = (r[F_ID], make, model.upper(), year)
            rec = kept.get(key)
            if rec is None:
                summary = r[-1].strip()
                ctype = r[F_TYPE].strip()
                rec = kept[key] = {
                    "nhtsa_id": int(r[F_ID]) if r[F_ID].isdigit() else None,
                    "tsb_id": r[F_TSB].strip(), "comm_type": ctype,
                    "make": make, "model": model.upper(), "model_key": model_key(model),
                    "year": int(year) if year.isdigit() and year != "9999" else None,
                    "components": set(), "summary": summary,
                    "comm_date": r[F_DATE].strip() or None,
                    "pdf_url": PDF.format(year=_pdf_year(r), nhtsa_id=r[F_ID], suffix="0001"),
                    "coolant_loop": int(bool(COOLANT_RE.search(summary))),
                    "hv_battery": int(bool(HV_RE.search(summary))),
                    "warranty": int("warranty" in ctype.lower()),
                }
            comp = r[F_COMPONENTS].strip()
            if comp:
                rec["components"].add(comp)
    now = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    conn.execute("DELETE FROM bulletins")
    conn.executemany("""INSERT OR REPLACE INTO bulletins
        (nhtsa_id, tsb_id, comm_type, make, model, model_key, year, components, summary,
         comm_date, pdf_url, coolant_loop, hv_battery, warranty, fetched_at)
        VALUES (:nhtsa_id, :tsb_id, :comm_type, :make, :model, :model_key, :year, :components,
                :summary, :comm_date, :pdf_url, :coolant_loop, :hv_battery, :warranty, :now)""",
        [dict(v, components=json.dumps(sorted(v["components"])), now=now) for v in kept.values()])
    conn.execute("INSERT OR REPLACE INTO meta VALUES ('bulletins_fetched_at', ?)", (now,))
    conn.commit()
    flagged = sum(1 for v in kept.values() if v["coolant_loop"] or v["hv_battery"] or v["warranty"])
    return {"scanned": scanned, "kept": len(kept), "flagged": flagged, "spans": SPANS}


def resolve_pdf(conn, nhtsa_id: int) -> str | None:
    """Return a URL that actually serves this bulletin's PDF, trying the stored
    guess first, then the other suffixes and neighbouring years. The winner is
    written back for every row sharing the ID so later clicks are free.
    Returns None when nothing answers 200 (NHTSA has not posted every PDF)."""
    row = conn.execute(
        "SELECT pdf_url, fetched_at FROM bulletins WHERE nhtsa_id=? LIMIT 1", (nhtsa_id,)).fetchone()
    if not row:
        return None
    if row["pdf_url"] and row["pdf_url"].endswith("#ok"):
        return row["pdf_url"][:-3]
    m = re.search(r"/tsbs/(\d{4})/MC-", row["pdf_url"] or "")
    year = int(m.group(1)) if m else datetime.date.today().year
    candidates = [row["pdf_url"]] if row["pdf_url"] else []
    for y in (year, year + 1, year - 1):
        for suf in PDF_SUFFIXES:
            u = PDF.format(year=y, nhtsa_id=nhtsa_id, suffix=suf)
            if u not in candidates:
                candidates.append(u)
    for u in candidates:
        try:
            req = urllib.request.Request(u, method="HEAD", headers={"User-Agent": "car-search (personal)"})
            if urllib.request.urlopen(req, timeout=15).status == 200:
                conn.execute("UPDATE bulletins SET pdf_url=? WHERE nhtsa_id=?", (u + "#ok", nhtsa_id))
                conn.commit()
                return u
        except Exception:
            continue
    return None


def stale(conn) -> bool:
    row = conn.execute("SELECT value FROM meta WHERE key='bulletins_fetched_at'").fetchone()
    if not row:
        return True
    then = datetime.datetime.fromisoformat(row[0])
    return (datetime.datetime.now(datetime.timezone.utc) - then).days >= REFRESH_DAYS


def for_listing(conn, vin: str) -> list[dict]:
    """Bulletins matching a listing's make, model first-word and model year,
    flagged ones first, newest first. NHTSA files one row per model variant
    (NIRO / NIRO HYBRID / NIRO PHEV), so rows are collapsed to one per
    document with the variants listed in `models`."""
    l = conn.execute("SELECT make, model, year FROM listings WHERE vin=?", (vin,)).fetchone()
    if not l:
        return []
    rows = conn.execute("""
        SELECT nhtsa_id, tsb_id, comm_type, model, year, components, summary, comm_date, pdf_url,
               coolant_loop, hv_battery, warranty
        FROM bulletins WHERE make=? AND model_key=? AND (year=? OR year IS NULL)
        ORDER BY (coolant_loop + hv_battery + warranty) DESC, comm_date DESC""",
        ((l["make"] or "").upper(), model_key(l["model"]), l["year"])).fetchall()
    out: list[dict] = []
    by_id: dict = {}
    for r in rows:
        d = dict(r)
        prev = by_id.get(d["nhtsa_id"])
        if prev is not None:
            if d["model"] not in prev["models"]:
                prev["models"].append(d["model"])
            continue
        d["components"] = json.loads(d["components"] or "[]")
        d["models"] = [d.pop("model")]
        by_id[d["nhtsa_id"]] = d
        out.append(d)
    return out
