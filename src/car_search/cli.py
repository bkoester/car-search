"""Entrypoint: `python -m car_search.cli refresh` — one fetch + enrich pass.

`refresh --new` also sweeps new cars (~26 extra Marketcheck calls); without
the flag only used/certified are refreshed. The host timer never passes it."""
from __future__ import annotations

import sys

from . import db, enrich, fetch


def main():
    args = sys.argv[1:]
    include_new = "--new" in args
    args = [a for a in args if not a.startswith("--")]
    cmd = args[0] if args else "refresh"
    db.init()
    with db.connect() as conn:
        if cmd == "refresh":
            try:
                stats = fetch.refresh(conn, include_new=include_new)
            except fetch.BudgetExceeded as e:
                print(f"SKIPPED: {e}")
                return
            enriched = enrich.enrich_missing(conn)
            spent = db.calls_this_month(conn)
            print(f"refresh done: {stats['seen']} active, {stats['new']} new, "
                  f"{stats['price_drops']} price drops, {stats['calls']} calls "
                  f"({spent} used this month), {enriched} model-years enriched, "
                  f"new-car sweep {'ran' if stats['new_swept'] else 'skipped'}")
            for sp in stats.get("splits", []):
                print(f"SPLIT: {sp}")
            for w in stats.get("warnings", []):
                print(f"WARN: {w}")
            for e in stats.get("errors", []):
                print(f"ERROR: {e}")
        elif cmd == "enrich":
            print(f"enriched {enrich.enrich_missing(conn)} model-years")
        else:
            raise SystemExit(f"unknown command: {cmd}")


if __name__ == "__main__":
    main()
