# car-search

> **Archived 2026-11-07** — off the host and off cars.benkoester.com. See [ARCHIVED.md](ARCHIVED.md) for what was kept and how to bring it back.

Tracker for new, certified and used hybrid (HEV) and plug-in hybrid (PHEV)
sedan-class cars within 100 miles of Ann Arbor. Pulls listings from the Marketcheck API, enriches each
model-year with NHTSA safety ratings / complaint & recall counts and EPA fuel
economy (MPG, electric range), and serves a sortable table + map in the shared
terminal-data design.

## Data sources

| what | source | cost |
|---|---|---|
| Listings (price, miles, trim, dealer, photos, VIN) | Marketcheck `/v2/search/car/active` | free tier: 500 calls/mo, 100 mi radius |
| Private-seller ads (kbb.com, autotrader.com, craigslist.org) | Marketcheck `/v2/search/car/fsbo/active` | same key and budget, ~7 calls per refresh |
| Safety stars + complaints | NHTSA SafetyRatings API | free, keyless |
| Recall counts | NHTSA recallsByVehicle | free, keyless |
| MPG, hybrid type, EV range | fueleconomy.gov (EPA) | free, keyless |

**Known gap:** Carvana's inventory is geolocated at their national hubs, and the
Marketcheck free tier returns listing rows only for geo-constrained queries
within 100 miles — so Carvana matches are countable but not retrievable without
the $299/mo tier. Online-delivery retailers whose inventory *is* local
(driveway.com, rightway.com, …) come through the normal sweep and are tagged
`seller_type=online`. MHEV (48-volt mild hybrids) is deliberately excluded.
Dealer-group sites that re-list every store nationwide at the group's Michigan
address (`GROUP_SITES` in `fetch.py`: Victory Automotive Group's two sites) are
skipped at ingest and their stored rows deleted on each refresh; the group's
local stores list under their own domains and are kept. So are new cars under
placeholder VINs (positions 14-17 not all digits): Toyota dealers list
allocated / in-transit units that way, and the link lands on a generic search.

## Map: where the deals are

The map colours and sizes every dot by price. Default mode compares each
listing with the median of the same make + model family + powertrain +
condition **and model year** in the loaded set (widened to ±1 year, then any
year, until there are three comparables; the family is the model name without
its powertrain suffix, so `Prius Prime` and `Prius Plug-in Hybrid` are one car
— the model dropdown and the price-range table group the same way), on a
diverging scale — aqua below the median, gray near
it, orange above — and the popup says e.g. "12% below the $24,900 median of
9 used Toyota Prius (2021–2023)". "Price, absolute" switches to a one-hue
ramp by price percentile. In both modes a cheaper car is a bigger dot and the
best deals are drawn last so they sit on top.

## Plots page

`/plots` compares the active inventory as histograms, entirely client-side
from `/api/plot` (every active listing, compact, no row cap). One filter row
scopes everything: powertrain, condition chips (new / cpo / used), colour-by
(condition, model, powertrain) and bar mode; a model chip list narrows to any
set of models. Below it, one histogram each for price, miles and days on
market with shared nice bins, bars stacked by group (or, in "% of each group"
mode, side-by-side bars scaled to each group's own count so a 60-car group is
as readable as a 900-car one), a hover readout per bin, and a median table.
Clicking a legend entry highlights that group. Colours are the dataviz
reference dark palette (validated colourblind-safe on this surface); with
colour-by-model the eight most common of the chosen models get a hue and the
rest fold into "Other".

## Bulletins, warranty extensions and "ask the dealer" (free)

Every defect-related communication a manufacturer sends its dealers —
technical service bulletins, service campaigns, warranty extensions — is filed
with NHTSA and republished as tab-separated flat files
(`static.nhtsa.gov/odi/ffdd/tsbs/TSBS_RECEIVED_<span>.zip`, five-year spans,
daily). `bulletins.py` streams the spans in `CAR_SEARCH_TSB_SPANS` (default
2015→today) straight out of the zip, keeps rows whose make + model first word
match something in `listings` (battery-electric variants like NIRO EV
dropped), folds NHTSA's one-row-per-component into one row per document ×
model-year, and flags summaries that mention the **hybrid coolant loop**
(inverter / PCU / battery coolant), the **high-voltage battery**, or are a
**Warranty Program/Extension**. Keyless and free, so `refresh` re-reads it
whenever it is older than `CAR_SEARCH_TSB_DAYS` (7); `python -m car_search.cli
bulletins` forces it. The listings table shows a per-row count with the flagged
number highlighted; the expanded row lists flagged bulletins first (toggle to
all) with a `pdf ↗` link that goes through `/api/bulletin-pdf/{id}`, which finds
the real file name on static.nhtsa.gov (the suffix varies) and caches it.

`data/reference.json` is the hand-curated companion: per make, the hybrid-
specific service items to ask a dealer about (inverter coolant interval,
battery cooling intake, DCT/eCVT fluid…) with the exact question to ask and
whether the figure came from the manufacturer's own guide (`official`) or
dealer/owner sources (`reported` → verify in the model-year manual), plus the
warranty terms and their sources. Served by `/api/reference/{vin}`; shown under
the bulletins in the expanded row.

## Owner complaints, digested (NHTSA + Claude on Bedrock)

The complaint *count* has always been on each listing; `complaints.py` pulls the
narratives behind it. For every model-year among active listings it looks up
NHTSA's own model list for that year/make, takes every model sharing the
listing model's first word (so `Camry` gets CAMRY and CAMRY HYBRID; `Niro`
gets NIRO and NIRO PHEV; BMW `330e` gets 3 SERIES PHEV; battery-electric
variants dropped), stores every complaint in `complaints` with the NHTSA model
it was filed under, and asks Claude Haiku 4.5 on Bedrock (instance role — the
same grant the other apps use; legacy `AnthropicBedrock` client because the
Mantle client rejects the cross-region profile id) for a fixed-format digest:
themes with counts, safety-critical reports, hybrid-specific items, trims
mentioned, and questions to ask the dealer. The 250 most recent complaints go
into the prompt; the model is told to count honestly and not to add outside
knowledge. Zero-complaint model-years get a row and no model call.

Digests are made **on demand**: the expanded row has a "digest owner
complaints" button (~15 s, 1–3 ¢) that covers every listing of that model-year,
and a "re-digest" link once one is older than `CAR_SEARCH_COMPLAINTS_DAYS`
(30). Both ask for the same typed `APP_PASSWORD` a refresh does and fail closed
without one (503) — cents, but never from a stray click. Nothing runs automatically, so Porsches and Bentleys you never open are
never paid for. `python -m car_search.cli complaints [--force]` still exists to
digest everything in bulk if that is ever wanted (~180 model-years, ~40 min, a
couple of dollars). The expanded listing
row shows the digest, component chips, crash/fire totals and the eight most
recent narratives; `/api/complaints/{vin}` serves it (404 until digested).

## Charge times (plug-ins)

The EPA record already pulled for MPG and range carries `charge240` (hours to
full at 240 V) — populated for every plug-in — and `charge120`, which the EPA
leaves blank for most cars. Both are stored on `ratings` and shown for PHEV
listings only (an HEV's EPA match can land on its plug-in sibling's record, so
the SELECT masks them for HEVs). `backfill_charge` re-reads the EPA for
plug-in rows cached before the columns existed; it runs inside `enrich_missing`.
BMW/Mercedes names ("5 Series" vs the EPA's "530e xDrive Sedan") are matched by
series digit. The research dossier brief also asks for the manufacturer's 120 V
and 240 V times.

## Recently removed ("gone" view)

Cars that vanish from the feed are never deleted: `active=0`, `last_seen` is
the removal date, and price history, marks, digests and bulletins survive. The
"gone" view (`/api/removed?days=`) lists cars that left in the last 7–90 days
with final asking price, first price and the drop, days tracked by this app
(and the dealer's own days-on-market when larger), miles, condition and dealer
— the nearest thing to sold-price data the free tier allows. Marketcheck does
not say whether a car sold, was pulled or was relisted; the per-car market
history (1 API call) shows a VIN that reappears elsewhere.

## Insurance losses (IIHS-HLDI)

There is no free source of insurance *quotes*, but HLDI publishes how much
insurers paid out per model relative to the all-vehicle average (100) for six
coverages plus an overall index. `hldi.py` reads the JSON behind
iihs.org's "insurance losses by make and model" page (`POST
/api/hldilosses/getviewmodel`): one call per three-model-year span x class x
size, ~300 calls, a few minutes, refreshed every `CAR_SEARCH_HLDI_DAYS` (90)
from `refresh`, or on demand with `python -m car_search.cli hldi`. A listing
matches rows whose HLDI name starts with its make + model first word (BMW
"330e" -> "3 series") inside a span containing its year; the powertrain picks
the hybrid / plug-in variant when HLDI splits it out; the newest span wins.
Shown as one line in the expanded row, coloured by HLDI's own grade, and
handed to the research dossier, whose ownership-cost section now asks for
these figures plus one or two published average-premium estimates with
sources, labelled as estimates. HLDI lags 2-3 years, so the newest model years
have nothing.

## Stars, notes and viewed history

Every row has a star; starred cars stay in the "★ starred" filter even after
they are delisted (marked *gone*). Expanding a row records a view (count + last
time, shown in the row and dimming it in the table) and exposes a free-text
note saved on blur. The `marks` table holds all of it per VIN; the "viewed" and
"not yet viewed" filters use it. No password — nothing is spent. The ⛔
column rules a car out (`marks.ruled_out`): the row stays, struck through, in
the list and gone tables; "hide ruled out" and "⛔ ruled out" filter on it.
The "rent" box (between cond and mpg) flags an ex-rental by hand (`marks.rental`).

## Research dossier (Claude Code on the host)

The one feature that needs the web: an on-demand dossier per model-year —
known problems by year, hybrid-system longevity and cost, trims worth paying
for, what to check at purchase, ownership cost, with cited sources. Bedrock has
no web tools and the app runs in a container, so it is a two-part job
(`research.py`): the expanded row's "research this model-year" button
(password-gated like a refresh, fails closed) queues a `research_jobs` row; on
the host, `car-search-research.timer` (ec2-apps) runs every 2 minutes, claims
the oldest job through `car-search research-next`, runs `claude -p` as ec2-user
on Ben's subscription with only WebSearch/WebFetch allowed (model
`CAR_SEARCH_RESEARCH_MODEL`, default sonnet), and pipes the JSON result into
`car-search research-save <id>`, which stores the Markdown in `dossiers`. The
panel polls itself while a job is queued or running; a dossier younger than
`CAR_SEARCH_RESEARCH_DAYS` (60) is not re-run unless "re-run" is pressed. The
prompt includes only model-year facts — trims on the lot, the complaint digest,
flagged bulletins, curated maintenance items — never a VIN or dealer.

## Shortlist ranking (Claude Code on the host)

The **shortlist** view ranks a selection of cars — ticked with the ☐ box in
the list and gone tables (`marks.compare`, separate from stars; "add all
starred" and "clear" on the view) — against a preference text you can edit on
the page (seeded with: low mileage, low price,
reliability, heated seats, not too far from Ann Arbor). "Rank" is
password-gated like a refresh. It runs in three stages, visible on the page:

1. *preparing* — the web app digests NHTSA complaints for any model-year that
   lacks a digest (Bedrock, ~2 ¢ each) and queues a research dossier for any
   model-year without one (host worker, several minutes each).
2. *queued* — the host worker (`car-search-research.sh`, every 2 minutes)
   takes the job once every model-year's dossier exists or its research has
   failed.
3. *running → done* — one Claude Code run, no tools, reads a packet per car
   (listing, price history, dealer features, Carfax flags, your note, NHTSA
   stars/recalls/complaint digest, flagged bulletins, EPA, HLDI, the dossier)
   and writes: a ranking with a verdict, per-criterion scores and a "watch
   out" per car; how the preferences were weighed; cars to drop; questions to
   ask dealers. Stored in `shortlist_rankings`; the latest is shown.

Heated seats come from the dealer's feature list when Marketcheck supplies one
(the free tier mostly doesn't), otherwise the ranking infers from the trim and
says so. Nothing beyond the cars' own data and the preference text is sent.
`car-search shortlist-next | shortlist-save <id> | shortlist-fail <id>` are
the worker commands.

## Title history (NMVTIS via VinAudit) — optional

`/api/title-check/{vin}` pulls federal NMVTIS title data through VinAudit:
state title records, brands (salvage/flood/fire/lemon/theft-recovery),
junk/salvage/insurance total-loss, theft and accident records. Trial = 10 free
lookups, then $100/mo + $1/query — so lookups are cached forever, capped by
`VINAUDIT_BUDGET` (default 10, lifetime not monthly), and the UI shows the
remaining count on the button. Without credentials the endpoint answers 501
and the button is hidden. `VINAUDIT_MODE=test` makes unbilled dev calls that
are never cached.

## What's retained

| table | contents | durability |
|---|---|---|
| `listings` | current + delisted cars (`active=0` when they leave the feed) | kept |
| `price_history` | the app's own price observations, one row per change | append-only |
| `vin_history` | Marketcheck market history per VIN | **merge-only** — refetched after 7 days, merged into what's held, never replaced; verbatim response in `raw` |
| `vinaudit_reports` | paid NMVTIS reports | cached forever, verbatim response in `raw` |
| `ratings` | NHTSA + EPA per model-year | cached forever (never changes) |
| `bulletins` | NHTSA manufacturer communications for tracked make/models | replaced on each re-read (weekly) |
| `complaints`, `complaint_summaries` | NHTSA complaint narratives per model-year and their Claude digest | re-pulled and re-digested every 30 days |
| `marks` | stars, notes, view counts per VIN | kept |
| `hldi_losses` | IIHS-HLDI insurance-loss indices per model and span | replaced every 90 days |
| `research_jobs`, `dossiers` | Claude Code research queue and the dossier per model-year | kept; re-run on request |

`vin_history` merges rather than overwrites because Marketcheck returns
whatever is in their index *today*, and records age out over time — these
histories reach back years, so a plain overwrite would silently drop the
oldest and most interesting records. The whole DB goes to S3 nightly.

## Sweeps and the 500-row ceiling

Listings are pulled one query per (`car_type`, powertrain): `used` on every
refresh, `new` **only on request** — `refresh --new` on the CLI or the
"+ new cars" checkbox on the UI's refresh button. It is never scheduled: new
inventory moves slowly and that sweep is ~2× the used one. Certified (CPO) cars are **not** a third query: Marketcheck files them
under `car_type=used` with `is_certified=true`, so they arrive free and are
labelled `condition=certified`. Each listing carries `condition` =
new | certified | used, filterable in the UI and via `/api/listings?condition=`.

The free tier refuses to page past row 500, and new HEVs alone match ~850
locally (Toyota 534, Camry 424). Any query that exceeds the cap is split along
facets — make, then model, then year — using the counts Marketcheck returns
on the first page, so a split costs exactly one extra call. Delisting
(`active=0`) is judged only for the conditions actually swept in that pass.
There is no timer: every refresh is manual (the UI button or the CLI).
`refresh --camry-prius` (the UI's "used Camry + Prius only", ~7 calls) runs
two used sweeps instead — Camry/Prius hybrids by model name, and every Toyota
sedan/hatchback plug-in by powertrain, so the plug-in Prius is caught under any
of its names — and delists only cars those two sweeps cover.

## Private sellers

Every refresh also sweeps Marketcheck's for-sale-by-owner feed (`refresh
--no-private` skips it). That endpoint ignores `powertrain_type`, so it is
queried by body type (~280 cars locally) plus the Niro and the HEV/PHEV cars
(~15) are kept locally. They are stored as `seller_type=private`,
`condition=used`, filterable with the seller dropdown or
`/api/listings?seller=private`. Things to know:

- The location is the seller's **zip code**, not an address.
- Owner ads are rarely taken down: many are months old. Ads older than 90 days
  are flagged in the `dom` column.
- On the map a private car is coloured against the **dealer** median for the
  same model and year, so the private-sale discount shows.
- A VIN that a dealer also lists stays the dealer's. Private ads are delisted
  only by a private sweep that ran cleanly, never by the dealer sweeps.
- Facebook Marketplace is not included: it has no API and is not in this feed.

## Budget

Every Marketcheck call is recorded in the `api_calls` table; a used refresh
(used + certified + private) is ~28 calls since used hybrids passed 500 rows
and split by make (Oct 2026), one that includes new is ~67, a Camry + Prius
refresh ~7, and a refresh refuses to start past `CAR_SEARCH_BUDGET` (default
450/mo of the 500-call cap). The every-2-day timer that used to run cost
~400/mo on its own and was removed; refreshes are manual. The UI shows the
month's spend.

## Run locally

```bash
pip install -e ".[web]"
cd frontend && npm ci && npm run build && cd ..
MARKETCHECK_API_KEY=... CAR_SEARCH_DB=./dev.db PYTHONPATH=src \
    uvicorn web.main:app --port 8012
```

First data: `MARKETCHECK_API_KEY=... CAR_SEARCH_DB=./dev.db PYTHONPATH=src python -m car_search.cli refresh`

Production is one container (`Dockerfile.web`); refreshes are manual, from the
UI or `docker compose exec car-search car-search refresh`. Deployed as
`cars.benkoester.com` (see ec2-apps).

## Auth

Page access is **Cloudflare Access** at the edge — there is no in-app login.
The origin is not publicly reachable on its own (the container binds
`127.0.0.1:8083`; cloudflared reaches it over the docker network), so Access is
the only way in.

`APP_PASSWORD` is still provisioned, but now guards exactly one thing:
confirming a refresh. Being past Access proves identity, not intent to spend
~15 Marketcheck calls. That check **fails closed** — with no password
configured the endpoint returns 503 rather than becoming one-click. The CLI,
run by hand in the container, bypasses it.
