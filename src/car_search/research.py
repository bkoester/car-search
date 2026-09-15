"""On-demand web research dossier per model-year, written by Claude Code.

Bedrock has no web search or fetch tools and the web app runs in a container,
so this is a two-part job:

  1. The web app (POST /api/research/{vin}, password-gated) enqueues a row in
     `research_jobs` for the listing's model-year.
  2. A host-side systemd timer (ec2-apps: car-search-research.timer) runs every
     couple of minutes: `car-search research-next` claims the oldest queued job
     and prints its prompt; the host runs `claude -p` as ec2-user on Ben's
     subscription with only WebSearch/WebFetch allowed; the JSON result is piped
     back into `car-search research-save <id>`, which stores the Markdown in
     `dossiers` (one per model-year, shared by every listing of it).

The prompt hands Claude what we already hold — trims on the lot, the NHTSA
complaint digest, flagged bulletins, curated maintenance items — so its
searches go to what we lack: owner-forum consensus, known problems by year,
hybrid-system longevity and cost, trim advice, what to inspect. Nothing
personal is sent: model-year facts only.
"""
from __future__ import annotations

import datetime
import json
import os

REFRESH_DAYS = int(os.environ.get("CAR_SEARCH_RESEARCH_DAYS", "60"))


def model_key(model: str | None) -> str:
    return (model or "").strip().upper().split(" ")[0]


def _now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


def build_prompt(conn, year: int, make: str, model_key_: str) -> str:
    mk = make.upper()
    rows = conn.execute("""SELECT model, trim, powertrain, condition, price, miles FROM listings
        WHERE year=? AND UPPER(make)=? AND UPPER(SUBSTR(model,1,INSTR(model||' ',' ')-1))=?""",
        (year, mk, model_key_)).fetchall()
    models = sorted({r["model"] for r in rows if r["model"]})
    trims = sorted({r["trim"] for r in rows if r["trim"]})
    pts = sorted({r["powertrain"] for r in rows if r["powertrain"]})
    prices = [r["price"] for r in rows if r["price"]]
    miles = [r["miles"] for r in rows if r["miles"] is not None]
    ctx = []
    ctx.append(f"Vehicle: {year} {mk} {', '.join(models) or model_key_} — powertrain(s) {', '.join(pts) or 'hybrid'}.")
    if trims:
        ctx.append(f"Trims currently for sale near Ann Arbor, MI: {', '.join(trims)}.")
    if prices:
        ctx.append(f"Asking prices on the lot: ${min(prices):,}–${max(prices):,}; mileage {min(miles):,}–{max(miles):,} mi." if miles
                   else f"Asking prices on the lot: ${min(prices):,}–${max(prices):,}.")
    s = conn.execute("SELECT n, summary_md FROM complaint_summaries WHERE year=? AND make=? AND model_key=?",
                     (year, mk, model_key_)).fetchone()
    if s and s["summary_md"]:
        ctx.append(f"\nWhat we already know from {s['n']} NHTSA complaints (do not repeat this; build on it):\n{s['summary_md']}")
    b = conn.execute("""SELECT comm_type, tsb_id, summary FROM bulletins WHERE make=? AND model_key=? AND (year=? OR year IS NULL)
        AND (coolant_loop OR hv_battery OR warranty) ORDER BY comm_date DESC LIMIT 8""", (mk, model_key_, year)).fetchall()
    if b:
        ctx.append("\nNHTSA-filed manufacturer bulletins we already have (flagged: coolant loop / HV battery / warranty):\n" +
                   "\n".join(f"- {r['comm_type']} {r['tsb_id']}: {(r['summary'] or '')[:160]}" for r in b))
    try:
        from . import hldi as _hldi
        pt = pts[0] if pts else None
        h = _hldi.for_vehicle(conn, make, model_key_, year, pt)
        if h:
            ctx.append(f"\nIIHS-HLDI insurance losses for '{h['vehicle']}' ({h['span']} model years), % vs the all-vehicle average: "
                       f"overall {h['all_pct']:+d}%, collision {h['collision_pct']:+d}%, property damage {h['property_damage_pct']:+d}%, "
                       f"comprehensive {h['comprehensive_pct']:+d}%, PIP {h['pip_pct']:+d}%, medical {h['med_pay_pct']:+d}%, bodily injury {h['bodily_injury_pct']:+d}%."
                       if all(h[k] is not None for k in ('all_pct','collision_pct','property_damage_pct','comprehensive_pct','pip_pct','med_pay_pct','bodily_injury_pct'))
                       else f"\nIIHS-HLDI insurance losses exist for '{h['vehicle']}' ({h['span']}): collision {h['collision_pct']}%, comprehensive {h['comprehensive_pct']}% vs average.")
    except Exception:
        pass
    try:
        from . import reference
        ref = reference.for_vehicle(make, model_key_)
        items = ref.get("maintenance", [])[:4]
        if items:
            ctx.append("\nMaintenance items we already list for this make: " + "; ".join(f"{i['item']} ({i['interval']})" for i in items))
    except Exception:
        pass
    brief = f"""You are researching one specific model-year for a careful buyer in Ann Arbor, Michigan who is choosing among used, certified and new hybrid/plug-in sedans. Use web search and web fetch. Prefer owner forums, Reddit model subreddits, Consumer Reports / Edmunds / KBB reliability and review pages, IIHS, RepairPal, and manufacturer sources; look at at least six distinct sources and read the pages, do not stop at search snippets. Do not fabricate: when evidence is thin or conflicting, say so.

{chr(10).join(ctx)}

Write the dossier in Markdown with exactly these sections, nothing before the first heading:

## Verdict
Three sentences: what this model-year is known for, the one thing most likely to bite a buyer, and whether a neighbouring year is a clearly better buy.
## Known problems by year
Problems reported for this generation, which model years are affected, and whether/when a fix or revision landed. Distinguish the hybrid from any gas version.
## Hybrid system
Traction battery, inverter/power electronics, coolant loops, 12V battery, charging (if PHEV): real-world longevity, failure reports, replacement cost ranges, and the warranty that applies to a second owner. For a plug-in, also give the manufacturer's stated charge times from empty at 120 V and at 240 V and the onboard charger rating in kW.
## Trims and what to pay for
Differences between the trims on the lot (features, drivetrain, wheel/tire and range differences) and which are worth the money.
## Check at purchase
A short checklist specific to this model-year: what to inspect, test-drive, and ask the dealer for, beyond generic used-car advice.
## Ownership cost
Maintenance intervals and typical costs, fuel/electric economy in practice, parts availability. For insurance: cite the IIHS-HLDI insurance-loss results for this model if given above or if you can find them, and one or two published average annual premium estimates for this model-year (e.g. Insurify, The Zebra, NerdWallet, CarEdge) with their sources — label them clearly as published estimates, not quotes, and say what they assume if the source says.
## Sources
Numbered list of the URLs you actually used, one per line. Cite them inline above as [n].

Keep it under 900 words. Plain Markdown: headings, bullets, bold; no tables, no HTML."""
    return brief


def enqueue(conn, vin: str, force: bool = False) -> dict | None:
    """Queue a research job for the listing's model-year. Returns the job row,
    or the existing queued/running one, or None when the VIN is unknown.
    A fresh dossier (younger than REFRESH_DAYS) is not re-queued unless forced."""
    l = conn.execute("SELECT year, make, model FROM listings WHERE vin=?", (vin,)).fetchone()
    if not l or l["year"] is None or not l["make"] or not l["model"]:
        return None
    y, mk, key = l["year"], l["make"].upper(), model_key(l["model"])
    live = conn.execute("""SELECT * FROM research_jobs WHERE year=? AND make=? AND model_key=? AND status IN ('queued','running')
        ORDER BY id DESC LIMIT 1""", (y, mk, key)).fetchone()
    if live:
        return dict(live)
    if not force:
        d = conn.execute("SELECT created_at FROM dossiers WHERE year=? AND make=? AND model_key=?", (y, mk, key)).fetchone()
        if d and (datetime.datetime.now(datetime.timezone.utc) - datetime.datetime.fromisoformat(d["created_at"])).days < REFRESH_DAYS:
            return {"status": "fresh", "year": y, "make": mk, "model_key": key}
    cur = conn.execute("INSERT INTO research_jobs (year, make, model_key, status, requested_at) VALUES (?,?,?,'queued',?)",
                       (y, mk, key, _now()))
    conn.commit()
    return dict(conn.execute("SELECT * FROM research_jobs WHERE id=?", (cur.lastrowid,)).fetchone())


def claim_next(conn) -> dict | None:
    """Mark the oldest queued job running and return it with its prompt.
    Jobs 'running' for more than an hour are treated as dead and re-claimed."""
    stale = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=1)).isoformat(timespec="seconds")
    conn.execute("UPDATE research_jobs SET status='failed', error='worker timed out', finished_at=? WHERE status='running' AND started_at < ?",
                 (_now(), stale))
    job = conn.execute("SELECT * FROM research_jobs WHERE status='queued' ORDER BY id LIMIT 1").fetchone()
    if not job:
        conn.commit()
        return None
    conn.execute("UPDATE research_jobs SET status='running', started_at=? WHERE id=?", (_now(), job["id"]))
    conn.commit()
    d = dict(job)
    d["prompt"] = build_prompt(conn, job["year"], job["make"], job["model_key"])
    return d


def save_result(conn, job_id: int, payload: dict) -> dict:
    """Store `claude -p --output-format json` output for a job. The Markdown is
    payload['result']; cost/turn metadata is kept alongside for the ledger."""
    job = conn.execute("SELECT * FROM research_jobs WHERE id=?", (job_id,)).fetchone()
    if not job:
        raise KeyError(f"no research job {job_id}")
    text = (payload.get("result") or "").strip()
    # Models sometimes narrate ("Writing the dossier now.") before the first
    # heading even when told not to; keep only the dossier.
    if "\n## " in text and not text.startswith("## "):
        text = text[text.index("\n## ") + 1:]
    if payload.get("is_error") or not text:
        return fail(conn, job_id, payload.get("result") or "empty result")
    sources = [ln.strip() for ln in text.split("\n") if "http" in ln and ln.strip()[:1].isdigit()]
    now = _now()
    conn.execute("""INSERT OR REPLACE INTO dossiers (year, make, model_key, markdown, sources, model, cost_usd, num_turns,
        duration_ms, job_id, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
        (job["year"], job["make"], job["model_key"], text, json.dumps(sources), payload.get("model") or payload.get("modelUsage") and json.dumps(list(payload["modelUsage"])) or None,
         payload.get("total_cost_usd"), payload.get("num_turns"), payload.get("duration_ms"), job_id, now))
    conn.execute("UPDATE research_jobs SET status='done', finished_at=? WHERE id=?", (now, job_id))
    conn.commit()
    return {"status": "done", "words": len(text.split()), "sources": len(sources)}


def fail(conn, job_id: int, error: str) -> dict:
    conn.execute("UPDATE research_jobs SET status='failed', error=?, finished_at=? WHERE id=?", (error[:500], _now(), job_id))
    conn.commit()
    return {"status": "failed", "error": error[:500]}


def for_listing(conn, vin: str) -> dict | None:
    l = conn.execute("SELECT year, make, model FROM listings WHERE vin=?", (vin,)).fetchone()
    if not l or l["year"] is None:
        return None
    y, mk, key = l["year"], (l["make"] or "").upper(), model_key(l["model"])
    d = conn.execute("SELECT * FROM dossiers WHERE year=? AND make=? AND model_key=?", (y, mk, key)).fetchone()
    j = conn.execute("SELECT * FROM research_jobs WHERE year=? AND make=? AND model_key=? ORDER BY id DESC LIMIT 1", (y, mk, key)).fetchone()
    out = {"year": y, "make": mk, "model_key": key, "dossier": dict(d) if d else None, "job": dict(j) if j else None}
    if out["dossier"]:
        out["dossier"]["sources"] = json.loads(out["dossier"]["sources"] or "[]")
    return out
