"""Entrypoint: `python -m car_search.cli refresh` — one fetch + enrich pass."""
from __future__ import annotations

import sys

from . import db, enrich, fetch


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else "refresh"
    db.init()
    with db.connect() as conn:
        if cmd == "refresh":
            try:
                stats = fetch.refresh(conn)
            except fetch.BudgetExceeded as e:
                print(f"SKIPPED: {e}")
                return
            enriched = enrich.enrich_missing(conn)
            spent = db.calls_this_month(conn)
            print(f"refresh done: {stats['seen']} active, {stats['new']} new, "
                  f"{stats['price_drops']} price drops, {stats['calls']} calls "
                  f"({spent} used this month), {enriched} model-years enriched")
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
