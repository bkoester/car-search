"""Entrypoint: `python -m car_search.cli refresh` — one fetch + enrich pass.

`refresh --new` also sweeps new cars (~26 extra Marketcheck calls); without
the flag only used/certified are refreshed. There is no timer; refreshes are
manual. Private-seller ads (~7 calls) ride along with every refresh;
`--no-private` skips them. `refresh --camry-prius` sweeps only used Camry and
Prius hybrids plus Toyota plug-ins (~7 calls) and delists only those.
`refresh` also re-reads the NHTSA bulletin files when they are older than
CAR_SEARCH_TSB_DAYS (free, keyless); `bulletins` forces that alone. NHTSA
complaint digests are NOT part of refresh — they are made on demand from the
UI, one model-year at a time; `complaints [--force]` digests every model-year
in bulk if that is ever wanted (Haiku on Bedrock, ~2 ¢ each)."""
from __future__ import annotations

import sys

import json

from . import bulletins, complaints, db, enrich, fetch, hldi, research, shortlist


def main():
    args = sys.argv[1:]
    include_new = "--new" in args
    include_private = "--no-private" not in args
    scope = "camry-prius" if "--camry-prius" in args else None
    args = [a for a in args if not a.startswith("--")]
    cmd = args[0] if args else "refresh"
    db.init()
    with db.connect() as conn:
        if cmd == "refresh":
            try:
                stats = fetch.refresh(conn, include_new=include_new,
                                      include_private=include_private, scope=scope)
            except fetch.BudgetExceeded as e:
                print(f"SKIPPED: {e}")
                return
            enriched = enrich.enrich_missing(conn)
            spent = db.calls_this_month(conn)
            print(f"refresh done: {stats['seen']} active, {stats['new']} new, "
                  f"{stats['price_drops']} price drops, {stats['calls']} calls "
                  f"({spent} used this month), {enriched} model-years enriched, "
                  f"new-car sweep {'ran' if stats['new_swept'] else 'skipped'}, "
                  f"private sellers {stats['private'] if stats['private_swept'] else 'skipped'}"
                  f"{', Camry + Prius only' if stats['scope'] else ''}")
            for sp in stats.get("splits", []):
                print(f"SPLIT: {sp}")
            for w in stats.get("warnings", []):
                print(f"WARN: {w}")
            for e in stats.get("errors", []):
                print(f"ERROR: {e}")
            if hldi.stale(conn):
                try:
                    h = hldi.refresh(conn, log=lambda m: None)
                    print(f"hldi: {h['rows']} insurance-loss rows from {h['calls']} calls; errors: {len(h['errors'])}")
                except Exception as e:  # IIHS trouble must not fail the listings refresh
                    print(f"WARN: hldi refresh failed: {type(e).__name__} {e}")
            if bulletins.stale(conn):
                try:
                    b = bulletins.refresh(conn)
                    print(f"bulletins: {b['kept']} kept ({b['flagged']} flagged) from {b['scanned']} rows")
                except Exception as e:  # never let NHTSA take the listings refresh down
                    print(f"WARN: bulletins refresh failed: {type(e).__name__} {e}")
        elif cmd == "research-next":
            # Host worker: claim the oldest queued research job, print it as JSON
            # (id + prompt + model-year). Prints nothing when the queue is empty.
            job = research.claim_next(conn)
            if job:
                print(json.dumps(job))
        elif cmd == "research-save":
            # Host worker: stdin is `claude -p --output-format json` output.
            print(json.dumps(research.save_result(conn, int(args[1]), json.load(sys.stdin))))
        elif cmd == "research-fail":
            print(json.dumps(research.fail(conn, int(args[1]), " ".join(args[2:]) or "unknown error")))
        elif cmd == "shortlist-next":
            # Host worker: the oldest queued shortlist ranking whose dossiers are in.
            job = shortlist.claim_next(conn)
            if job:
                print(json.dumps(job))
        elif cmd == "shortlist-save":
            print(json.dumps(shortlist.save_result(conn, int(args[1]), json.load(sys.stdin))))
        elif cmd == "shortlist-fail":
            print(json.dumps(shortlist.fail(conn, int(args[1]), " ".join(args[2:]) or "unknown error")))
        elif cmd == "complaints":
            c = complaints.refresh(conn, force="--force" in sys.argv)
            print(f"complaints: {c['groups']} model-years digested ({c['complaints']} complaints, "
                  f"{c['input_tokens']}+{c['output_tokens']} tokens); errors: {c['errors'] or 'none'}")
        elif cmd == "hldi":
            h = hldi.refresh(conn)
            print(f"hldi: {h['rows']} rows from {h['calls']} calls; errors: {h['errors'] or 'none'}")
        elif cmd == "bulletins":
            b = bulletins.refresh(conn)
            print(f"bulletins: {b['kept']} kept ({b['flagged']} flagged) from {b['scanned']} rows in {b['spans']}")
        elif cmd == "enrich":
            print(f"enriched {enrich.enrich_missing(conn)} model-years")
        else:
            raise SystemExit(f"unknown command: {cmd}")


if __name__ == "__main__":
    main()
