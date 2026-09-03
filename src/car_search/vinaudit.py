"""VinAudit NMVTIS title-history integration — the federal-data layer that
Marketcheck's market history can't provide: state title records, brands
(salvage/flood/fire/lemon/theft-recovery), junk/salvage/insurance total-loss
records, theft records, and reported accidents.

Economics drive the shape of this module. The trial is 10 free queries and the
paid tier is $100/month + $1/query, so lookups are precious:
  - every successful pull is cached in vinaudit_reports FOREVER (a title
    history only ever gains records; delete the row by hand to force a refetch),
    and the verbatim API response is archived in the `raw` column so a
    normalization bug can never lose data that was paid for
  - a strict budget (VINAUDIT_BUDGET, default 10 = the trial cap) counts every
    billable call through the shared api_calls ledger, endpoint='vinaudit'
  - VINAUDIT_MODE=test adds mode=test for unbilled development calls, which are
    ledgered but NOT cached (test payloads are canned, not real history)

Auth is key + user + pass query params (that's their scheme, not ours), read
from the environment: VINAUDIT_KEY / VINAUDIT_USER / VINAUDIT_PASS.
"""
from __future__ import annotations

import datetime
import json
import os
import urllib.parse
import urllib.request

API = "https://api.vinaudit.com/v2/pullreport"


class BudgetExceeded(RuntimeError):
    pass


class NotConfigured(RuntimeError):
    pass


def _budget() -> int:
    return int(os.environ.get("VINAUDIT_BUDGET", "10"))


def _creds() -> dict:
    key = os.environ.get("VINAUDIT_KEY", "")
    user = os.environ.get("VINAUDIT_USER", "")
    pw = os.environ.get("VINAUDIT_PASS", "")
    if not (key and user and pw):
        raise NotConfigured("VINAUDIT_KEY/USER/PASS not set")
    return {"key": key, "user": user, "pass": pw}


def calls_used(conn) -> int:
    """Lifetime count, not monthly — the 10-query trial doesn't reset."""
    return conn.execute(
        "SELECT COUNT(*) FROM api_calls WHERE endpoint='vinaudit'").fetchone()[0]


def _listify(v) -> list:
    """The API's collection fields vary: list, single dict, empty string, or
    a dict of sub-categories. Flatten anything record-shaped into a list."""
    if not v:
        return []
    if isinstance(v, list):
        return [x for x in v if isinstance(x, dict)]
    if isinstance(v, dict):
        # either one record, or {category: records}
        if any(isinstance(x, (list, dict)) for x in v.values()):
            out = []
            for sub in v.values():
                out.extend(_listify(sub))
            return out
        return [v]
    return []


def _normalize(rep: dict) -> dict:
    titles = _listify(rep.get("titles"))
    checks = _listify(rep.get("checks"))
    jsi = _listify(rep.get("jsi"))
    thefts = _listify(rep.get("thefts"))
    accidents = _listify(rep.get("accidents"))
    salvage = _listify(rep.get("salvage"))
    flags = []
    for c in checks:
        code = c.get("brand_code") or c.get("record_type") or "brand"
        flags.append(f"title brand: {code} ({c.get('brander_name', '?')}, {c.get('date', '?')})")
    for j in jsi:
        flags.append(f"junk/salvage/insurance: {j.get('record_type', '?')} "
                     f"({j.get('brander_name', '?')}, {j.get('date', '?')})")
    for t in thefts:
        flags.append(f"theft: {t.get('theft_status', 'reported')} {t.get('date_of_theft', '')}")
    for a in accidents:
        flags.append(f"accident: {a.get('damage_severity') or a.get('manner_of_collision') or 'reported'} "
                     f"{a.get('date', '')}")
    for s in salvage:
        flags.append(f"salvage auction: {s.get('primary_damage', '?')} damage, "
                     f"{s.get('odometer', '?')} mi")
    return {
        "clean": not flags,
        "flags": flags,
        "titles": titles,          # [{date, state, meter, meter_unit, current}]
        "accidents": accidents,
        "thefts": thefts,
        "jsi": jsi,
        "salvage": salvage,
        "attributes": rep.get("attributes") or {},
        "report_id": rep.get("id"),
        "report_date": rep.get("date"),
    }


def title_check(conn, vin: str) -> dict:
    row = conn.execute(
        "SELECT payload, fetched_at FROM vinaudit_reports WHERE vin=?", (vin,)).fetchone()
    if row:
        return {"vin": vin, "cached": True, "fetched_at": row["fetched_at"],
                **json.loads(row["payload"])}

    used = calls_used(conn)
    if used >= _budget():
        raise BudgetExceeded(
            f"VinAudit budget exhausted ({used}/{_budget()} lookups used). "
            "Raise VINAUDIT_BUDGET only after moving off the trial.")

    params = {**_creds(), "vin": vin, "format": "json"}
    test_mode = os.environ.get("VINAUDIT_MODE", "") == "test"
    if test_mode:
        params["mode"] = "test"
    url = API + "?" + urllib.parse.urlencode(params)
    now = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    ok = 0
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "car-search (personal)"})
        with urllib.request.urlopen(req, timeout=45) as r:
            rep = json.load(r)
        ok = 1
    finally:
        conn.execute("INSERT INTO api_calls VALUES (?,?,?)", (now, "vinaudit", ok))
        conn.commit()

    if not rep.get("success"):
        raise RuntimeError(f"VinAudit error: {str(rep.get('error') or rep.get('errors'))[:200]}")
    norm = _normalize(rep)
    if not test_mode:  # canned test payloads must not poison the real cache
        conn.execute("INSERT OR REPLACE INTO vinaudit_reports (vin, fetched_at, payload, raw) "
                     "VALUES (?,?,?,?)", (vin, now, json.dumps(norm), json.dumps(rep)))
    return {"vin": vin, "cached": False, "fetched_at": now, "test_mode": test_mode, **norm}
