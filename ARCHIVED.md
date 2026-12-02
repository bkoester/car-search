# Archived 2026-11-07

car-search was taken off the EC2 host and off cars.benkoester.com on
2026-11-07: Ben was done shopping. The code is frozen at the commit tagged
`archived-2026-11-07` (feature-complete, deployed and working the day it was
retired). This file is the way back.

## What was kept, where

`<journal-bucket>` is the S3 bucket the journal app backs up to; its name is
kept out of this repo.

| what | where |
|---|---|
| Final SQLite snapshot (152 MB, quiescent online-backup copy; sha256 `683ee3d6…6fe`) | `s3://<journal-bucket>/car-search-archive/car_search_final_2026-11-07.db` |
| Research worker log | `s3://<journal-bucket>/car-search-archive/research_final_2026-11-07.log` |
| Last 7 nightly copies (rotate by weekday, frozen now) | `s3://<journal-bucket>/car-search-backups/car_search_<Dow>.db` |
| Laptop copy of the snapshot | Ben's laptop, beside the ec2 checkouts (not a repo) |
| Host glue removed from ec2-apps | `deploy/` in this repo (see below) |
| Dealer-website inventory (2026-10-04) | `docs/car-search-dealer-websites.{md,csv}` |
| Marketcheck API key | SSM `/docker-host/car-search-marketcheck-key` (kept; free tier) |
| Deploy key | SSM `/docker-host/deploy-keys/car-search` (kept; public half still on the GitHub repo) |

The data that cannot be refetched is in the snapshot: `marks` (192 — stars,
notes, rental flags, rule-outs), `dossiers` (18), `shortlist_rankings` (3),
`complaint_summaries` (19). Listings, ratings, bulletins and complaints are
free to re-pull. `vinaudit_reports` is empty: VinAudit was never configured.

What was deleted: the `cars` Cloudflare tunnel, its token in SSM
(`/docker-host/cars-cloudflared-token`), the `cars` DNS record, the Cloudflare
Access application, the host clone and `/data/apps/car-search-data`, and
every car-search line in ec2-apps (`apps.conf`, `docker-compose.yml`,
`setup.sh`, `systemd/`, `scripts/`, `deploy.sh`).

## `deploy/` — the host glue, verbatim

| file | goes back to |
|---|---|
| `apps.conf.line` | a line in `ec2-apps/apps.conf` |
| `docker-compose.services.yml` | two services in `ec2-apps/docker-compose.yml` (`car-search`, `car-search-tunnel`) |
| `setup.sh.snippets` | four blocks in `ec2-apps/setup.sh`; each is labelled with where it sat |
| `systemd/*` | `ec2-apps/systemd/` (backup timer 02:30 UTC; research worker every 2 min); put the journal bucket's name in place of `<journal-bucket>` in `car-search-backup.service` |
| `scripts/*` | `ec2-apps/scripts/` |
| `deploy.sh.note` | the `port_for` case in `ec2-apps/scripts/deploy.sh` (port 8083) |

## Bringing it back (about 30 minutes)

1. **GitHub**: Settings → Unarchive this repo. The deploy key survived
   archiving; only run `ec2-infra/scripts/add-app-key.sh car-search` if the
   SSM deploy key was deleted in the meantime.
2. **ec2-apps**: copy the `deploy/` pieces back where the table above says.
   Commit, push, `scripts/deploy.sh ec2-apps` (clones the repo, writes the
   env files, installs the units).
3. **Cloudflare** (dashboard, no API token exists):
   - Zero Trust → Networks → Tunnels → create a tunnel named `cars`. A
     remotely-managed tunnel is simpler than the old CLI-created one: give it a
     public hostname `cars.benkoester.com` → `http://car-search:8080` and then
     drop the `--url` flag from the compose command. Keep `--url` if you
     create it with the CLI instead.
   - Put the token in SSM: `ec2-infra/scripts/store-secret.sh
     /docker-host/cars-cloudflared-token` (never paste the value in chat).
     `setup.sh` writes `.cloudflared.env` from it on the next run.
   - Zero Trust → Access → Applications → add `cars.benkoester.com` with the
     same policy as journal (Ben's Google login).
4. **Data**: `aws s3 cp s3://<journal-bucket>/car-search-archive/car_search_final_2026-11-07.db /data/apps/car-search-data/car_search.db`
   on the host (as ec2-user, via `host.sh`), or start empty and run a refresh
   from the UI — the budget ledger (`api_calls`) is in the snapshot too.
5. `scripts/deploy.sh car-search`, then open cars.benkoester.com.

## Rot to expect

The Dockerfile and `frontend/package-lock.json` pin versions, so a rebuild
should work for a year or two. Marketcheck's free tier, the NHTSA flat-file
URLs and fueleconomy.gov are the external dependencies most likely to drift;
`fetch.py`, `bulletins.py` and `enrich.py` are where they live. The research
worker shells out to `claude -p` with `--disallowedTools`; check that flag
still exists in whatever Claude Code version the host has.
