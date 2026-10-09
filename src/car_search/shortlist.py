"""Rank Ben's starred cars against his stated preferences, with Claude Code.

The shortlist is its own selection — marks.compare, toggled per car from the
list and gone tables — not the starred set: a star means "interested", the
shortlist means "rank this one now". A job runs in three stages:

  1. preparing — the web app (POST /api/shortlist/rank, password-gated) fills
     the gaps for every selected VIN: a complaint digest per model-year (Bedrock,
     ~2 ¢ each) and a research job for any model-year without a dossier
     (queued for the host worker, several minutes each). Runs in a background
     thread of the web app because the digests take ~15 s apiece.
  2. queued — all digests done. The host worker (ec2-apps:
     car-search-research.sh) asks `car-search shortlist-next` on every fire;
     it hands the job over only once every model-year's dossier exists or its
     research job has failed (then the ranking proceeds without it and says so).
  3. running → done — Claude Code reads one packet per car (listing, price
     history, features, NHTSA stars/recalls/complaint digest, flagged bulletins,
     EPA, HLDI, the dossier, Ben's note) plus the preference text and returns a
     ranked Markdown list; stored in `shortlist_rankings`.

Nothing is sent to the model beyond the cars' own data and Ben's preference
text. No web tools are needed for the ranking run.
"""
from __future__ import annotations

import datetime
import json

from . import complaints, research

DEFAULT_PREFS = """What I value, roughly in order:
- Low mileage.
- Low price.
- Reliability: model-years with few owner complaints, no open hybrid-system problems, and sensible ownership cost.
- Heated seats (front at least).
- Not too far from Ann Arbor, MI — closer is better; over about 60 miles needs a good reason.
Also worth weighing: a certified (CPO) warranty, a one-owner or clean-title flag when the listing reports one, and whether the asking price is fair for the model-year."""

PREFS_KEY = "shortlist_prefs"


def _now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


def get_prefs(conn) -> str:
    r = conn.execute("SELECT value FROM meta WHERE key=?", (PREFS_KEY,)).fetchone()
    return r["value"] if r and r["value"] else DEFAULT_PREFS


def set_prefs(conn, text: str) -> str:
    text = (text or "").strip() or DEFAULT_PREFS
    conn.execute("INSERT OR REPLACE INTO meta (key, value) VALUES (?, ?)", (PREFS_KEY, text))
    conn.commit()
    return text


def selected_vins(conn) -> list[str]:
    return [r["vin"] for r in conn.execute(
        "SELECT m.vin FROM marks m JOIN listings l ON l.vin=m.vin WHERE m.compare=1 ORDER BY l.active DESC, l.price")]


def select(conn, add_starred: bool = False, clear: bool = False, vins: list[str] | None = None, on: bool = True) -> list[str]:
    """Change the selection: clear it, add every starred car, or set `vins`
    on/off. Returns the selection afterwards."""
    now = _now()
    if clear:
        conn.execute("UPDATE marks SET compare=0, updated_at=? WHERE compare=1", (now,))
    if add_starred:
        conn.execute("UPDATE marks SET compare=1, updated_at=? WHERE starred=1 AND compare=0", (now,))
    for vin in vins or []:
        conn.execute("INSERT OR IGNORE INTO marks (vin, updated_at) VALUES (?, ?)", (vin, now))
        conn.execute("UPDATE marks SET compare=?, updated_at=? WHERE vin=?", (int(on), now, vin))
    conn.commit()
    return selected_vins(conn)


# --- readiness ---------------------------------------------------------------

def _my(conn, vin: str):
    l = conn.execute("SELECT year, make, model FROM listings WHERE vin=?", (vin,)).fetchone()
    if not l or l["year"] is None:
        return None
    return l["year"], (l["make"] or "").upper(), research.model_key(l["model"])


def readiness(conn, vins: list[str]) -> list[dict]:
    """Per VIN: does its model-year have a complaint digest and a dossier, and
    what is the latest research job doing. Drives the UI's status list."""
    out = []
    for vin in vins:
        my = _my(conn, vin)
        row = {"vin": vin, "digest": False, "dossier": False, "research": None}
        if my:
            y, mk, key = my
            row["digest"] = bool(conn.execute("SELECT 1 FROM complaint_summaries WHERE year=? AND make=? AND model_key=? AND summary_md IS NOT NULL",
                                              (y, mk, key)).fetchone())
            row["dossier"] = bool(conn.execute("SELECT 1 FROM dossiers WHERE year=? AND make=? AND model_key=?", (y, mk, key)).fetchone())
            j = conn.execute("SELECT status FROM research_jobs WHERE year=? AND make=? AND model_key=? ORDER BY id DESC LIMIT 1", (y, mk, key)).fetchone()
            row["research"] = j["status"] if j else None
        out.append(row)
    return out


# --- jobs --------------------------------------------------------------------

def create(conn, vins: list[str], prefs: str) -> dict:
    cur = conn.execute("INSERT INTO shortlist_jobs (vins, prefs, status, requested_at) VALUES (?,?,'preparing',?)",
                       (json.dumps(vins), prefs, _now()))
    conn.commit()
    return dict(conn.execute("SELECT * FROM shortlist_jobs WHERE id=?", (cur.lastrowid,)).fetchone())


def prepare(conn, job_id: int, log=lambda m: None) -> None:
    """Stage 1, run in a background thread: digest every model-year that lacks
    one, queue research for every model-year without a dossier, then mark the
    job queued for the host worker. Any digest failure fails the job: a
    ranking without complaint data would be quietly worse."""
    job = conn.execute("SELECT * FROM shortlist_jobs WHERE id=?", (job_id,)).fetchone()
    vins = json.loads(job["vins"])
    try:
        seen = set()
        for vin in vins:
            my = _my(conn, vin)
            if not my or my in seen:
                continue
            seen.add(my)
            y, mk, key = my
            has = conn.execute("SELECT 1 FROM complaint_summaries WHERE year=? AND make=? AND model_key=? AND summary_md IS NOT NULL",
                               (y, mk, key)).fetchone()
            if not has:
                log(f"digesting {y} {mk} {key}")
                complaints.digest_for_listing(conn, vin)
            r = research.enqueue(conn, vin)
            log(f"research {y} {mk} {key}: {r.get('status') if r else 'unknown vin'}")
        conn.execute("UPDATE shortlist_jobs SET status='queued' WHERE id=?", (job_id,))
        conn.commit()
    except Exception as e:  # noqa: BLE001
        fail(conn, job_id, f"prepare: {type(e).__name__} {e}")


def _ready(conn, vins: list[str]) -> bool:
    """Every model-year has a dossier, or its research gave up (failed / none
    queued) — then the ranking runs with what there is."""
    for vin in vins:
        my = _my(conn, vin)
        if not my:
            continue
        y, mk, key = my
        if conn.execute("SELECT 1 FROM dossiers WHERE year=? AND make=? AND model_key=?", (y, mk, key)).fetchone():
            continue
        j = conn.execute("SELECT status FROM research_jobs WHERE year=? AND make=? AND model_key=? ORDER BY id DESC LIMIT 1", (y, mk, key)).fetchone()
        if j and j["status"] in ("queued", "running"):
            return False
    return True


def claim_next(conn) -> dict | None:
    """Host worker: the oldest queued job whose dossiers are in, marked running,
    with its prompt. Jobs running over an hour are treated as dead."""
    stale = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=1)).isoformat(timespec="seconds")
    conn.execute("UPDATE shortlist_jobs SET status='failed', error='worker timed out', finished_at=? WHERE status='running' AND started_at < ?",
                 (_now(), stale))
    for job in conn.execute("SELECT * FROM shortlist_jobs WHERE status='queued' ORDER BY id").fetchall():
        vins = json.loads(job["vins"])
        if not _ready(conn, vins):
            continue
        conn.execute("UPDATE shortlist_jobs SET status='running', started_at=? WHERE id=?", (_now(), job["id"]))
        conn.commit()
        d = dict(job)
        d["vins"] = vins
        d["kind"] = "shortlist"
        d["prompt"] = build_prompt(conn, vins, job["prefs"])
        return d
    conn.commit()
    return None


def save_result(conn, job_id: int, payload: dict) -> dict:
    job = conn.execute("SELECT * FROM shortlist_jobs WHERE id=?", (job_id,)).fetchone()
    if not job:
        raise KeyError(f"no shortlist job {job_id}")
    text = (payload.get("result") or "").strip()
    if "\n## " in text and not text.startswith("## "):
        text = text[text.index("\n## ") + 1:]
    if payload.get("is_error") or not text:
        return fail(conn, job_id, payload.get("result") or "empty result")
    now = _now()
    conn.execute("""INSERT INTO shortlist_rankings (job_id, vins, prefs, markdown, model, cost_usd, num_turns, duration_ms, created_at)
        VALUES (?,?,?,?,?,?,?,?,?)""",
        (job_id, job["vins"], job["prefs"], text, payload.get("model"), payload.get("total_cost_usd"),
         payload.get("num_turns"), payload.get("duration_ms"), now))
    conn.execute("UPDATE shortlist_jobs SET status='done', finished_at=? WHERE id=?", (now, job_id))
    conn.commit()
    return {"status": "done", "words": len(text.split())}


def fail(conn, job_id: int, error: str) -> dict:
    conn.execute("UPDATE shortlist_jobs SET status='failed', error=?, finished_at=? WHERE id=?", (error[:500], _now(), job_id))
    conn.commit()
    return {"status": "failed", "error": error[:500]}


def state(conn) -> dict:
    """Everything the Shortlist view shows: prefs, the selected cars and their
    readiness, the latest job, the latest ranking."""
    vins = selected_vins(conn)
    job = conn.execute("SELECT * FROM shortlist_jobs ORDER BY id DESC LIMIT 1").fetchone()
    rk = conn.execute("SELECT * FROM shortlist_rankings ORDER BY id DESC LIMIT 1").fetchone()
    cars = {r["vin"]: dict(r) for r in conn.execute(f"""SELECT vin, year, make, model, trim, price, miles, active, distance_mi
        FROM listings WHERE vin IN ({','.join('?' * len(vins)) or "''"})""", vins)}
    out = {"prefs": get_prefs(conn), "vins": vins, "cars": [cars[v] for v in vins if v in cars], "readiness": readiness(conn, vins),
           "job": dict(job) if job else None, "ranking": dict(rk) if rk else None}
    for k in ("job", "ranking"):
        if out[k]:
            out[k]["vins"] = json.loads(out[k]["vins"] or "[]")
    return out


# --- the packet --------------------------------------------------------------

def _car_packet(conn, vin: str) -> str:
    l = conn.execute("""SELECT l.*, m.note, r.nhtsa_overall, r.complaints AS n_complaints, r.recalls, r.epa_combined_mpg,
            r.epa_electric_range, r.epa_charge240
        FROM listings l LEFT JOIN marks m ON m.vin=l.vin
        LEFT JOIN ratings r ON r.year=l.year AND r.make=l.make AND r.model=l.model AND r.powertrain=COALESCE(l.powertrain,'')
        WHERE l.vin=?""", (vin,)).fetchone()
    if not l:
        return f"### {vin}\nUnknown VIN."
    y, mk, key = l["year"], (l["make"] or "").upper(), research.model_key(l["model"])
    p = [f"### {y} {l['make']} {l['model']} {l['trim'] or ''} — VIN {vin}"]
    status = "still listed" if l["active"] else f"GONE from the feed since {(l['last_seen'] or '')[:10]} (probably sold; may be relisted)"
    p.append(f"- Status: {status}. Condition: {l['condition']}. Powertrain: {l['powertrain']}. Seller: {l['seller_type']} — {l['dealer_name']}, {l['dealer_city']}, {l['dealer_state']}, {round(l['distance_mi'] or 0)} miles from Ann Arbor.")
    p.append(f"- Asking price ${l['price']:,}; {l['miles']:,} miles; {l['dom']} days on market at last sighting; first seen by us {(l['first_seen'] or '')[:10]}.")
    hist = conn.execute("SELECT seen_at, price FROM price_history WHERE vin=? ORDER BY seen_at", (vin,)).fetchall()
    if len(hist) > 1:
        p.append("- Price history: " + " → ".join(f"${h['price']:,} ({h['seen_at'][:10]})" for h in hist))
    # Marketcheck's Carfax flags are only trustworthy when set: 0 is the value
    # for most listings (1,174 of 1,423 active on 2026-10-09), i.e. "not
    # reported", not "branded title" or "several owners".
    cf = [s for s, v in (("one owner", l["carfax_1_owner"]), ("clean title", l["carfax_clean_title"])) if v]
    p.append("- Carfax flags in the listing: " + (", ".join(cf) + "." if cf else
             "none reported (most listings report none; this is NOT evidence of a branded title or multiple owners)."))
    feats = json.loads(l["features"] or "[]")
    flat = []
    for f in feats:
        if isinstance(f, dict):
            flat += [str(x) for x in (f.get("features") or f.get("items") or [f.get("name")]) if x]
        else:
            flat.append(str(f))
    if flat:
        heated = [f for f in flat if "heat" in f.lower()]
        p.append(f"- Dealer-listed features ({len(flat)}): " + "; ".join(flat[:40]) + (" …" if len(flat) > 40 else ""))
        p.append("- Heating-related features listed: " + ("; ".join(heated) if heated else "NONE listed — infer from trim and say it is unconfirmed"))
    else:
        p.append("- No feature list in this listing — infer heated seats from the trim and say it is unconfirmed.")
    if l["note"]:
        p.append(f"- Ben's own note on this car: \"{l['note']}\"")
    rat = []
    if l["nhtsa_overall"]:
        rat.append(f"NHTSA overall {l['nhtsa_overall']} stars")
    if l["recalls"] is not None:
        rat.append(f"{l['recalls']} recalls")
    if l["n_complaints"] is not None:
        rat.append(f"{l['n_complaints']} NHTSA complaints on file for the model-year")
    if l["epa_electric_range"]:
        rat.append(f"EPA electric range {l['epa_electric_range']} mi" + (f", {l['epa_charge240']} h to full at 240 V" if l["epa_charge240"] else ""))
    if l["epa_combined_mpg"]:
        rat.append(f"EPA combined {l['epa_combined_mpg']} mpg")
    if rat:
        p.append("- Ratings: " + "; ".join(rat) + ".")
    b = conn.execute("""SELECT COUNT(DISTINCT nhtsa_id) n, SUM(coolant_loop OR hv_battery OR warranty) flagged FROM bulletins
        WHERE make=? AND model_key=? AND (year=? OR year IS NULL)""", (mk, key, y)).fetchone()
    if b and b["n"]:
        p.append(f"- NHTSA manufacturer bulletins for the model-year: {b['n']}, of which {b['flagged'] or 0} touch the coolant loop, HV battery or a warranty extension.")
    try:
        from . import hldi as _hldi
        h = _hldi.for_vehicle(conn, l["make"], key, y, l["powertrain"])
        if h and h.get("all_pct") is not None:
            p.append(f"- IIHS-HLDI insurance losses ('{h['vehicle']}', {h['span']}): overall {h['all_pct']:+d}% vs the all-vehicle average, collision {h['collision_pct']:+d}%, comprehensive {h['comprehensive_pct']:+d}%.")
    except Exception:
        pass
    p.append(f"- Model-year background: see \"{y} {mk} {key}\" below.")
    return "\n".join(p)


def _background(conn, vins: list[str]) -> str:
    """The complaint digest and research dossier once per model-year — several
    shortlisted cars usually share one, and a dossier is ~900 words."""
    seen, out = [], []
    for vin in vins:
        my = _my(conn, vin)
        if not my or my in seen:
            continue
        seen.append(my)
        y, mk, key = my
        sec = [f"### {y} {mk} {key}"]
        s = conn.execute("SELECT n, summary_md FROM complaint_summaries WHERE year=? AND make=? AND model_key=?", (y, mk, key)).fetchone()
        if s and s["summary_md"]:
            sec.append(f"Complaint digest ({s['n']} NHTSA complaints):\n" + _indent(s["summary_md"]))
        else:
            sec.append("No complaint digest (no NHTSA complaints on file, or not digested).")
        d = conn.execute("SELECT markdown FROM dossiers WHERE year=? AND make=? AND model_key=?", (y, mk, key)).fetchone()
        if d:
            sec.append("Research dossier:\n" + _indent(d["markdown"]))
        else:
            sec.append("No research dossier (research failed or was not run): judge reliability from the complaint data and your own knowledge, and say so.")
        out.append("\n".join(sec))
    return "\n\n".join(out)


def _indent(text: str) -> str:
    return "\n".join("    " + ln for ln in text.strip().split("\n"))


def build_prompt(conn, vins: list[str], prefs: str) -> str:
    # One packet per car, then the model-year background once each: a 13-car
    # shortlist over 9 model-years comes to ~10k words.
    packets = "\n\n".join(_car_packet(conn, v) for v in vins)
    background = _background(conn, vins)
    return f"""You are helping one buyer in Ann Arbor, Michigan choose among the hybrid and plug-in cars on their shortlist. Rank the cars for THIS buyer, using only the data below and general knowledge of these models. Do not search the web. Do not invent facts about a specific car: where the listing does not say (heated seats, accident history), infer from the trim or model-year and label it unconfirmed.

The buyer's preferences, in their words:
{prefs}

Cars marked GONE have left the listings feed, usually because they sold; rank them too (the buyer may call to check, or the car may be relisted) but put the still-listed cars first within any tie and say which are gone.

## The cars

{packets}

## Model-year background

{background}

Write the result in Markdown with exactly these sections, nothing before the first heading:

## Ranking
A numbered list, best first. For each car, on its own lines:
- **Year Make Model Trim — $price, miles, distance, status** (status = listed or gone; the list number is the rank)
- Verdict: two or three sentences on why it sits here for this buyer.
- Scores: one line like `mileage 4/5 · price 3/5 · reliability 5/5 · heated seats yes/likely/unknown/no · distance 2/5`, scored against the other cars on this list, not the whole market.
- Watch out: the one or two things to check or ask before a test drive, specific to this car or model-year.
## How these were weighed
Four to six sentences: how you traded the preferences off against each other, and anything in the preferences you could not assess from the data.
## Cars to drop
The cars not worth more of the buyer's time and the one-line reason each.
## Questions to ask dealers
Up to eight questions, each naming the car it applies to.

Keep it under 1500 words. Plain Markdown: headings, numbered and bulleted lists, bold; no tables, no HTML."""
