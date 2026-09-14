"""NHTSA consumer complaints per model-year, summarized by Claude on Bedrock.

The complaint COUNT already sits on every listing (enrich.py). This module pulls
the narratives behind it — every complaint the public has filed with NHTSA for
that make/model/year — and asks Claude Haiku 4.5 (Bedrock, instance role, same
grant the other apps use) for a short buyer-oriented digest: recurring problem
themes, safety-critical reports, hybrid-specific items, trims mentioned, and
what to ask a dealer. NHTSA is keyless and free; the Bedrock call is ~1-3 cents
per model-year, and a digest is refreshed only every REFRESH_DAYS.

NHTSA files hybrids under their own model names ("ACCORD HYBRID", "FUSION
ENERGI", "NIRO PHEV") next to the base model, and BMW under "3 SERIES PHEV", so
candidate models are looked up from NHTSA's own model list for the year/make
and matched on the listing model's first word (battery-electric variants
dropped). All matching variants are pulled and each complaint keeps the NHTSA
model it was filed under, so the digest can say when a theme is really about
the gas version.

Why the legacy `AnthropicBedrock` client: the Mantle client rejects the
cross-region inference-profile id (`us.anthropic...`) that the instance role's
IAM policy is written around (verified 2026-09-13); the legacy InvokeModel path
accepts it.
"""
from __future__ import annotations

import datetime
import json
import os
import re
import time
import urllib.parse
import urllib.request

NHTSA_MODELS = "https://api.nhtsa.gov/products/vehicle/models?modelYear={year}&make={make}&issueType=c"
NHTSA_COMPLAINTS = "https://api.nhtsa.gov/complaints/complaintsByVehicle?make={make}&model={model}&modelYear={year}"
MODEL_ID = os.environ.get("BEDROCK_COMPLAINTS_MODEL", "us.anthropic.claude-haiku-4-5-20251001-v1:0")
BEDROCK_REGION = os.environ.get("BEDROCK_REGION", "us-east-2")
REFRESH_DAYS = int(os.environ.get("CAR_SEARCH_COMPLAINTS_DAYS", "30"))
MAX_IN_PROMPT = 250          # most recent complaints sent to the model
MAX_CHARS_EACH = 420         # narrative truncation inside the prompt
EV_RE = re.compile(r"\b(EV|ELECTRIC|BEV)\b", re.I)

SYSTEM = """You summarize NHTSA consumer complaints for one make, model and model year, for a careful buyer of a used or new hybrid/plug-in sedan. You only know what is in the complaints given; do not add outside knowledge or speculate about causes. Be concrete: name the component, what fails, at roughly what mileage or age when stated, and how many complaints describe it. Count honestly — 3 reports out of 40 is "a few", not "widespread". If complaints are filed under a base model that also has non-hybrid versions, say when a theme may not apply to the hybrid. Write plain Markdown with exactly these headings and nothing else:

## Themes
Bulleted, most frequent first, each with an approximate count.
## Safety-critical
Reports involving crash, fire, injury, loss of power or brakes, or unintended motion. "None reported" if none.
## Hybrid-specific
Anything about the hybrid battery, inverter, coolant, 12V battery, charging (PHEV), regenerative braking or hybrid warnings. "None reported" if none.
## Trims and years mentioned
Trims or option packages named in complaints, if any.
## Ask the dealer
Three to five specific questions a buyer should ask, derived from the themes above.

At most six themes. Keep the whole thing under 350 words; one line per bullet."""


def model_key(model: str | None) -> str:
    return (model or "").strip().upper().split(" ")[0]


def _json(url: str):
    req = urllib.request.Request(url, headers={"User-Agent": "car-search (personal)", "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def candidate_models(year: int, make: str, model: str) -> list[str]:
    """NHTSA model names for this year/make that belong to the listing's model:
    same first word (CAMRY -> CAMRY, CAMRY HYBRID), or for BMW-style numeric
    names the series ('330e' -> '3 SERIES PHEV'). Battery-electric variants dropped."""
    try:
        names = sorted({r["model"].strip().upper() for r in _json(
            NHTSA_MODELS.format(year=year, make=urllib.parse.quote(make.lower()))).get("results", [])})
    except Exception:
        return [model.upper()]
    key = model_key(model)
    out = [n for n in names if n.split(" ")[0] == key and not EV_RE.search(n)]
    m = re.match(r"^(\d)\d\d[A-Z]*$", key)     # 330E, 530E, 745E -> "3 SERIES ..."
    if m:
        out += [n for n in names if n.startswith(f"{m.group(1)} SERIES") and not EV_RE.search(n)]
    return out or [model.upper()]


def fetch_complaints(conn, year: int, make: str, model: str, now: str) -> tuple[int, list[str]]:
    """Pull every complaint for the matching NHTSA models into `complaints`.
    Returns (count, nhtsa models used)."""
    mk = make.upper()
    key = model_key(model)
    models = candidate_models(year, make, model)
    rows = []
    for nm in models:
        try:
            data = _json(NHTSA_COMPLAINTS.format(make=urllib.parse.quote(make.lower()),
                                                 model=urllib.parse.quote(nm.lower()), year=year))
        except Exception:
            continue
        for c in data.get("results", []) or []:
            rows.append((c.get("odiNumber"), year, mk, key, nm, c.get("components"), (c.get("summary") or "").strip(),
                         c.get("dateOfIncident"), c.get("dateComplaintFiled"), int(bool(c.get("crash"))),
                         int(bool(c.get("fire"))), c.get("numberOfInjuries") or 0, c.get("numberOfDeaths") or 0, now))
        time.sleep(0.2)
    conn.execute("DELETE FROM complaints WHERE year=? AND make=? AND model_key=?", (year, mk, key))
    conn.executemany("""INSERT OR REPLACE INTO complaints (odi_number, year, make, model_key, nhtsa_model, components,
        summary, date_incident, date_filed, crash, fire, injuries, deaths, fetched_at)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", rows)
    return len({r[0] for r in rows}), models


def _client():
    from anthropic import AnthropicBedrock   # imported lazily: the fetcher never needs it
    return AnthropicBedrock(aws_region=BEDROCK_REGION)


def _mmdd(d: str | None) -> str:
    return (d or "")[:10]


def summarize(conn, year: int, make: str, model: str, now: str, client=None) -> dict:
    """Digest one model-year's stored complaints. Zero complaints -> no model call."""
    mk, key = make.upper(), model_key(model)
    rows = conn.execute("""SELECT nhtsa_model, components, summary, date_incident, crash, fire, injuries, deaths
        FROM complaints WHERE year=? AND make=? AND model_key=? ORDER BY date_incident DESC""", (year, mk, key)).fetchall()
    n = len(rows)
    comp = {}
    for r in rows:
        for c in (r["components"] or "").split(","):
            c = c.strip()
            if c:
                comp[c] = comp.get(c, 0) + 1
    top = sorted(comp.items(), key=lambda kv: -kv[1])[:8]
    models = sorted({r["nhtsa_model"] for r in rows})
    safety = {"crash": sum(r["crash"] for r in rows), "fire": sum(r["fire"] for r in rows),
              "injuries": sum(r["injuries"] or 0 for r in rows), "deaths": sum(r["deaths"] or 0 for r in rows)}
    rec = {"year": year, "make": mk, "model_key": key, "n": n, "models": json.dumps(models),
           "components": json.dumps(top), "safety": json.dumps(safety), "summary_md": None,
           "model_id": None, "input_tokens": 0, "output_tokens": 0, "fetched_at": now}
    if n:
        lines = []
        for r in rows[:MAX_IN_PROMPT]:
            lines.append(f"- [{r['nhtsa_model']}] {_mmdd(r['date_incident'])} | {r['components'] or '?'}"
                         f"{' | CRASH' if r['crash'] else ''}{' | FIRE' if r['fire'] else ''}: "
                         f"{(r['summary'] or '')[:MAX_CHARS_EACH]}")
        user = (f"Vehicle: {year} {mk} {model.upper()} (NHTSA models: {', '.join(models)}). "
                f"{n} complaints on file; the {len(lines)} most recent follow, newest first.\n\n" + "\n".join(lines))
        c = client or _client()
        resp = c.messages.create(model=MODEL_ID, max_tokens=1600, system=SYSTEM,
                                 messages=[{"role": "user", "content": user}])
        rec["summary_md"] = "".join(b.text for b in resp.content if getattr(b, "type", "") == "text").strip()
        rec["model_id"] = MODEL_ID
        rec["input_tokens"], rec["output_tokens"] = resp.usage.input_tokens, resp.usage.output_tokens
    conn.execute("""INSERT OR REPLACE INTO complaint_summaries (year, make, model_key, n, models, components, safety,
        summary_md, model_id, input_tokens, output_tokens, fetched_at)
        VALUES (:year,:make,:model_key,:n,:models,:components,:safety,:summary_md,:model_id,:input_tokens,:output_tokens,:fetched_at)""", rec)
    conn.commit()
    return rec


def pending(conn, force: bool = False) -> list:
    """(year, make, model) groups among active listings with no digest, or one
    older than REFRESH_DAYS."""
    cutoff = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=REFRESH_DAYS)).isoformat(timespec="seconds")
    rows = conn.execute("""
        SELECT l.year, l.make, MIN(l.model) AS model, s.fetched_at
        FROM listings l
        LEFT JOIN complaint_summaries s ON s.year=l.year AND s.make=UPPER(l.make)
             AND s.model_key=UPPER(SUBSTR(l.model, 1, INSTR(l.model || ' ', ' ') - 1))
        WHERE l.active=1 AND l.year IS NOT NULL AND l.make IS NOT NULL AND l.model IS NOT NULL
        GROUP BY l.year, UPPER(l.make), UPPER(SUBSTR(l.model, 1, INSTR(l.model || ' ', ' ') - 1))
        ORDER BY COUNT(*) DESC""").fetchall()
    return [r for r in rows if force or r["fetched_at"] is None or r["fetched_at"] < cutoff]


def refresh(conn, limit: int | None = None, force: bool = False, log=print) -> dict:
    """Fetch + digest every pending model-year (up to `limit`)."""
    now = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    todo = pending(conn, force)
    if limit:
        todo = todo[:limit]
    client = _client() if todo else None
    done, complaints_n, tok_in, tok_out, errors = 0, 0, 0, 0, []
    for r in todo:
        try:
            n, models = fetch_complaints(conn, r["year"], r["make"], r["model"], now)
            rec = summarize(conn, r["year"], r["make"], r["model"], now, client)
            done += 1; complaints_n += n; tok_in += rec["input_tokens"]; tok_out += rec["output_tokens"]
            log(f"complaints: {r['year']} {r['make']} {r['model']} -> {n} complaints via {models}"
                f"{' (digested)' if rec['summary_md'] else ''}")
        except Exception as e:  # one bad group must not stop the rest
            errors.append(f"{r['year']} {r['make']} {r['model']}: {type(e).__name__} {e}")
    return {"groups": done, "pending_after": len(pending(conn)) if not force else 0, "complaints": complaints_n,
            "input_tokens": tok_in, "output_tokens": tok_out, "errors": errors}


def digest_for_listing(conn, vin: str) -> dict | None:
    """On-demand: pull + digest the model-year behind one listing (~15 s, ~2 ¢),
    then return what for_listing() returns. None if the VIN is unknown."""
    l = conn.execute("SELECT year, make, model FROM listings WHERE vin=?", (vin,)).fetchone()
    if not l or l["year"] is None or not l["make"] or not l["model"]:
        return None
    now = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    fetch_complaints(conn, l["year"], l["make"], l["model"], now)
    summarize(conn, l["year"], l["make"], l["model"], now)
    return for_listing(conn, vin)


def for_listing(conn, vin: str) -> dict | None:
    l = conn.execute("SELECT year, make, model FROM listings WHERE vin=?", (vin,)).fetchone()
    if not l or l["year"] is None:
        return None
    mk, key = (l["make"] or "").upper(), model_key(l["model"])
    s = conn.execute("SELECT * FROM complaint_summaries WHERE year=? AND make=? AND model_key=?",
                     (l["year"], mk, key)).fetchone()
    if not s:
        return None
    recent = [dict(r) for r in conn.execute("""SELECT odi_number, nhtsa_model, components, summary, date_incident, crash, fire
        FROM complaints WHERE year=? AND make=? AND model_key=? ORDER BY date_incident DESC LIMIT 8""", (l["year"], mk, key))]
    d = dict(s)
    for k in ("models", "components", "safety"):
        d[k] = json.loads(d[k] or "null")
    d["recent"] = recent
    return d
