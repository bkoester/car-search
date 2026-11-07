# car-search — working notes for Claude

**Archived 2026-11-07.** Nothing below is live: the host no longer runs it and cars.benkoester.com is gone. `ARCHIVED.md` has the restore runbook; `deploy/` holds the ec2-apps glue verbatim.

Hybrid/PHEV used-car tracker (FastAPI + SQLite in `web/` and `src/car_search/`, SvelteKit 5 front end in `frontend/`, adapter-static). Live at cars.benkoester.com behind Cloudflare Access; the README documents every feature — read the section you're touching.

## Run and test locally
- Backend: `PYTHONPATH=src CAR_SEARCH_DB=./dev.db APP_PASSWORD=pw uvicorn web.main:app --port 8012` (a scratch venv with `pip install -e . fastapi uvicorn`; `../.claude/launch.json` has a `car-search-web` preview).
- Frontend: `cd frontend && npm ci && npx svelte-check && npm run build` — **run both before committing**; the Docker build fails on type errors.
- Marketcheck calls are metered (450/month, `api_calls` table): never run `refresh` locally against the real key without a reason; probe the live data through the container instead (below).

## Test and deploy on the host
- Deploy after pushing: `../ec2-apps/scripts/deploy.sh car-search` (pulls, rebuilds the compose service, checks `/healthz`, tails logs).
- Query the live database or API: write a small Python file and run `../ec2-apps/scripts/host.sh --file probe.py --python car-search` — it executes inside the container with `/data/car_search.db` mounted. Use `fetch._get(conn, params, base=...)` for metered Marketcheck calls so they land in the ledger.
- Logs: `../ec2-apps/scripts/host.sh 'cd /data/apps/config && docker compose logs --tail 50 car-search'`.
- No refresh timer (removed Oct 2026, Ben's call: it wasted Marketcheck calls) — refreshes are manual only; don't add one back. Timers in ec2-apps: `car-search-backup`, `car-search-research` (Claude Code worker every 2 min: dossiers and shortlist rankings).

## Don't
- Don't add scheduled new-car sweeps (manual only, Ben's rule) or change `MONTHLY_BUDGET`.
- Don't rewrite files wholesale; surgical patches with unique anchors (see ../CLAUDE.md).
