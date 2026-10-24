<script lang="ts">
  import { onMount } from 'svelte';
  import { api, type Bulletin, type ComplaintDigest, type Hldi, type HistoryStint, type Listing, type Reference, type Removed, type Research, type Shortlist, type Stats, type TitleReport } from '$lib/api';
  import StatCard from '$lib/components/StatCard.svelte';

  let stats = $state<Stats | null>(null);
  let rows = $state<Listing[]>([]);
  let loading = $state(true);
  let error = $state<string | null>(null);

  // Filters (server-side)
  let powertrain = $state('');
  let condition = $state('');
  let seller = $state('');          // '' | dealer | private | online
  // Owner ads linger long after the car is gone — nobody takes them down.
  const STALE_DOM = 90;
  const isPrivate = (l: { seller_type: string | null }) => l.seller_type === 'private';
  let mark = $state('');            // '' | starred | viewed | unviewed | ruled_out | not_ruled_out
  let model = $state('');
  let yearMin = $state('');
  let priceMax = $state('');
  let milesMax = $state('');
  let distMax = $state('');

  // Client-side sort — the filtered set is ≤1500 rows, so resorting locally is
  // instant and saves API round-trips.
  let sortKey = $state<keyof Listing | 'stars'>('price');
  let sortDir = $state(1);

  let view = $state<'table' | 'map' | 'removed' | 'shortlist'>('table');
  // Recently removed: cars that left the feed (sold, pulled, relisted — Marketcheck
  // never says which). Same filters as the list; its own days window.
  let removedDays = $state(30);
  let removed = $state<Removed[]>([]);
  let removedTotal = $state(0);
  async function loadRemoved() {
    const p = new URLSearchParams();
    if (powertrain) p.set('powertrain', powertrain);
    if (condition) p.set('condition', condition);
    if (seller) p.set('seller', seller);
    if (model) p.set('model', model);
    p.set('days', String(removedDays));
    try { const r = await api.removed(p.toString()); removed = r.listings; removedTotal = r.total; } catch (e) { error = String(e); }
  }
  $effect(() => { if (view === 'removed') { removedDays; loadRemoved(); } });

  // --- Shortlist: rank the starred cars (Claude Code on the host) ----------
  let shortlist = $state<Shortlist | null>(null);
  let shortlistPrefs = $state('');
  let shortlistPw = $state('');
  let askShortlistPw = $state(false);
  let shortlistErr = $state('');
  let shortlistTimer: ReturnType<typeof setTimeout> | null = null;
  async function loadShortlist() {
    try {
      const s = await api.shortlist();
      shortlist = s;
      if (!shortlistPrefs) shortlistPrefs = s.prefs;
      const st = s.job?.status;
      if (shortlistTimer) clearTimeout(shortlistTimer);
      if (st === 'preparing' || st === 'queued' || st === 'running') shortlistTimer = setTimeout(loadShortlist, 20000);
    } catch (e) { shortlistErr = String(e); }
  }
  async function rankShortlist() {
    const pw = shortlistPw; shortlistPw = ''; askShortlistPw = false; shortlistErr = '';
    try { shortlist = await api.rankShortlist(pw, shortlistPrefs); loadShortlist(); }
    catch (e) {
      const m = (e as Error).message;
      shortlistErr = m === 'wrong-password' ? 'wrong password — not queued' : m === 'not-configured' ? 'no password configured on the server' : m.slice(0, 160);
    }
  }
  $effect(() => { if (view === 'shortlist') loadShortlist(); });
  const carLabel = (vin: string) => { const c = shortlist?.cars.find((r) => r.vin === vin); return c ? `${c.year} ${c.make} ${c.model} ${c.trim ?? ''}` : vin; };
  async function changeSelection(body: { add_starred?: boolean; clear?: boolean; vins?: string[]; on?: boolean }) {
    try { shortlist = await api.selectShortlist(body); if (stats) stats.compare = shortlist.vins.length; for (const r of rows) r.compare = shortlist.vins.includes(r.vin) ? 1 : 0; for (const r of removed) r.compare = shortlist.vins.includes(r.vin) ? 1 : 0; }
    catch (e) { shortlistErr = String(e); }
  }
  const chargeStr = (l: { epa_charge240: number | null; epa_charge120: number | null }) =>
    l.epa_charge240 ? `${l.epa_charge240} h @ 240 V${l.epa_charge120 ? ` · ${l.epa_charge120} h @ 120 V` : ''}` : '';
  let expanded = $state<string | null>(null);
  let history = $state<Record<string, { seen_at: string; price: number }[]>>({});
  let vinHist = $state<Record<string, HistoryStint[] | 'loading' | 'error'>>({});
  let titleRep = $state<Record<string, TitleReport | 'loading' | 'error' | 'budget' | 'not-configured'>>({});
  let tsbs = $state<Record<string, { fetched_at: string | null; bulletins: Bulletin[] } | 'loading' | 'error'>>({});
  let tsbAll = $state<Record<string, boolean>>({});   // per-VIN "show all" toggle
  let tsbOpen = $state<Record<string, boolean>>({});  // per-VIN: bulletin list expanded (collapsed by default)
  let refs = $state<Record<string, Reference | 'loading' | 'error'>>({});
  let digests = $state<Record<string, ComplaintDigest | null | 'loading' | 'error'>>({});
  let hldis = $state<Record<string, Hldi | null | 'loading' | 'error'>>({});
  const HLDI_COVS: [keyof Hldi, string][] = [['collision_pct', 'collision'], ['property_damage_pct', 'property damage'], ['comprehensive_pct', 'comprehensive'], ['pip_pct', 'injury (PIP)'], ['med_pay_pct', 'medical'], ['bodily_injury_pct', 'bodily injury']];
  const pct = (v: number | null) => (v == null ? '—' : (v > 0 ? '+' : '') + v + '%');
  let showRecent = $state<Record<string, boolean>>({});
  let digestErr = $state<Record<string, string>>({});
  let askDigestPw = $state<string | null>(null);   // vin whose password prompt is open
  let digestPw = $state('');
  // Same typed-password gate as a refresh: a digest spends Bedrock money, so it
  // must never fire from a stray click even though Access already let us in.
  async function makeDigest(vin: string) {
    const pw = digestPw; digestPw = ''; askDigestPw = null;
    digests[vin] = 'loading'; digestErr[vin] = '';
    try { digests[vin] = await api.digestComplaints(vin, pw); }
    catch (e) {
      digests[vin] = null;
      const m = (e as Error).message;
      digestErr[vin] = m === 'wrong-password' ? 'wrong password — not digested' : m === 'not-configured' ? 'no password configured on the server' : m.slice(0, 160);
    }
  }
  const daysOld = (iso: string) => Math.floor((Date.now() - new Date(iso).getTime()) / 86400000);

  // --- Stars, notes, viewed ---------------------------------------------------
  // Shortlist membership: a checkbox in the list and gone tables, kept on the
  // server (marks.compare) so phone and laptop see the same set.
  async function toggleCompare(x: { vin: string; compare: number }, ev: Event) {
    ev.stopPropagation();
    const m = await api.setMark(x.vin, { compare: !x.compare });
    x.compare = m.compare;
    if (stats) stats.compare += x.compare ? 1 : -1;
  }
  // Ruled out: looked at and rejected. The row stays, struck through.
  async function toggleRuledOut(x: { vin: string; ruled_out: number }, ev: Event) {
    ev.stopPropagation();
    const m = await api.setMark(x.vin, { ruled_out: !x.ruled_out });
    x.ruled_out = m.ruled_out;
  }
  async function toggleRental(x: { vin: string; rental: number }, ev: Event) {
    ev.stopPropagation();
    const m = await api.setMark(x.vin, { rental: !x.rental });
    x.rental = m.rental;
  }
  async function toggleStar(l: Listing, ev: Event) {
    ev.stopPropagation();
    const m = await api.setMark(l.vin, { starred: !l.starred });
    l.starred = m.starred;
    if (stats) stats.starred += l.starred ? 1 : -1;
  }
  let noteDraft = $state<Record<string, string>>({});
  async function saveNote(l: Listing) {
    const text = noteDraft[l.vin] ?? '';
    if ((l.note ?? '') === text.trim()) return;
    const m = await api.setMark(l.vin, { note: text });
    l.note = m.note;
  }

  // --- Research dossier (Claude Code on the host) ----------------------------
  let research = $state<Record<string, Research | 'loading' | 'error'>>({});
  let askResearchPw = $state<string | null>(null);
  let researchPw = $state('');
  let researchErr = $state<Record<string, string>>({});
  let researchForce = $state(false);
  const pollers: Record<string, ReturnType<typeof setInterval>> = {};
  function watchResearch(vin: string) {
    if (pollers[vin]) return;
    let ticks = 0;   // give up after ~40 minutes: the worker is down or the job is dead
    pollers[vin] = setInterval(async () => {
      try {
        const r = await api.research(vin);
        research[vin] = r;
        if (!r.job || r.job.status === 'done' || r.job.status === 'failed' || ++ticks > 160) { clearInterval(pollers[vin]); delete pollers[vin]; }
      } catch { /* keep polling */ }
    }, 15000);
  }
  async function requestResearch(vin: string) {
    const pw = researchPw; researchPw = ''; askResearchPw = null;
    researchErr[vin] = '';
    try {
      research[vin] = await api.requestResearch(vin, pw, researchForce);
      researchForce = false;
      watchResearch(vin);
    } catch (e) {
      const m = (e as Error).message;
      researchErr[vin] = m === 'wrong-password' ? 'wrong password — not queued' : m === 'not-configured' ? 'no password configured on the server' : m.slice(0, 160);
    }
  }
  const mins = (ms: number | null) => (ms ? Math.round(ms / 60000) + ' min' : '');
  // Tiny Markdown renderer for the digest: escape first, then headings / bullets / bold only.
  function md(src: string): string {
    const esc = src.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
    const out: string[] = []; let inList = false;
    for (const raw of esc.split('\n')) {
      const line = raw.trim();
      const li = line.match(/^[-*]\s+(.*)$/);
      if (li) { if (!inList) { out.push('<ul>'); inList = true; } out.push(`<li>${li[1]}</li>`); continue; }
      if (inList) { out.push('</ul>'); inList = false; }
      const h = line.match(/^#{1,3}\s+(.*)$/);
      if (h) out.push(`<p class="md-h">${h[1]}</p>`);
      else if (line) out.push(`<p>${line}</p>`);
    }
    if (inList) out.push('</ul>');
    return out.join('').replace(/\*\*([^*]+)\*\*/g, '<b>$1</b>');
  }
  const tsbDate = (d: string | null) => (d && d.length === 8 ? `${d.slice(0, 4)}-${d.slice(4, 6)}-${d.slice(6)}` : '—');
  const tsbType = (t: string) =>
    /warranty/i.test(t) ? 'warranty' : /campaign/i.test(t) ? 'campaign' : /over the air/i.test(t) ? 'OTA' : /emission/i.test(t) ? 'emissions' : /other/i.test(t) ? 'other' : 'TSB';

  async function loadTitleCheck(vin: string, ev: Event) {
    ev.stopPropagation();
    titleRep[vin] = 'loading';
    try {
      titleRep[vin] = await api.titleCheck(vin);
    } catch (e) {
      const m = (e as Error).message;
      titleRep[vin] = m === 'not-configured' || m === 'budget' ? (m as 'budget') : 'error';
    }
  }

  async function loadVinHistory(vin: string, ev: Event) {
    ev.stopPropagation();
    vinHist[vin] = 'loading';
    try {
      vinHist[vin] = (await api.vinHistory(vin)).stints;
    } catch {
      vinHist[vin] = 'error';
    }
  }
  let refreshing = $state(false);
  let refreshNote = $state('');
  let askPw = $state(false);
  let refreshPw = $state('');
  // What a refresh sweeps (calls measured Oct 2026): 'used' = used + certified +
  // private (~28), 'new' adds new cars (~67), 'camry-prius' = used Camry/Prius
  // hybrids + Toyota plug-ins only (~7).
  let refreshKind = $state<'used' | 'new' | 'camry-prius'>('camry-prius');

  const fmt = (n: number | null | undefined) => (n == null ? '—' : n.toLocaleString());
  // "3 days ago" / "5 hours ago" / "just now", and a short local timestamp
  const ago = (iso: string) => {
    const h = (Date.now() - new Date(iso).getTime()) / 3600000;
    if (h < 1) return 'just now';
    if (h < 24) return `${Math.round(h)} hour${Math.round(h) === 1 ? '' : 's'} ago`;
    const d = Math.floor(h / 24); return `${d} day${d === 1 ? '' : 's'} ago`;
  };
  const when = (iso: string) => new Date(iso).toLocaleString(undefined, { weekday: 'short', month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' });
  const money = (n: number | null | undefined) => (n == null || !n ? '—' : '$' + n.toLocaleString());

  function qs(): string {
    const p = new URLSearchParams();
    if (powertrain) p.set('powertrain', powertrain);
    if (condition) p.set('condition', condition);
    if (seller) p.set('seller', seller);
    if (mark) p.set('mark', mark);
    if (model) p.set('model', model);
    if (yearMin) p.set('year_min', yearMin);
    if (priceMax) p.set('price_max', priceMax);
    if (milesMax) p.set('miles_max', milesMax);
    if (distMax) p.set('distance_max', distMax);
    p.set('sort', 'price');
    return p.toString();
  }

  async function load() {
    loading = true;
    error = null;
    try {
      const [s, l] = await Promise.all([api.stats(), api.listings(qs())]);
      stats = s;
      rows = l.listings;
      if (view === 'removed') await loadRemoved();
    } catch (e) {
      error = String(e);
    } finally {
      loading = false;
    }
  }

  const starsOf = (l: Listing) => (l.nhtsa_overall ? Number(l.nhtsa_overall) : -1);

  let sorted = $derived(
    [...rows].sort((a, b) => {
      const va = sortKey === 'stars' ? starsOf(a) : (a[sortKey] as number | string | null);
      const vb = sortKey === 'stars' ? starsOf(b) : (b[sortKey] as number | string | null);
      if (va == null && vb == null) return 0;
      if (va == null) return 1;
      if (vb == null) return -1;
      return (va < vb ? -1 : va > vb ? 1 : 0) * sortDir;
    })
  );

  function sortBy(k: typeof sortKey) {
    if (sortKey === k) sortDir = -sortDir;
    else { sortKey = k; sortDir = 1; }
  }

  async function toggle(vin: string) {
    expanded = expanded === vin ? null : vin;
    if (!expanded) return;
    // Remember that Ben looked at this one (view count + timestamps).
    const row = rows.find((r) => r.vin === vin);
    api.markViewed(vin).then((m) => { if (row) { row.view_count = m.view_count; row.last_viewed = m.last_viewed; } }).catch(() => {});
    if (row) noteDraft[vin] = row.note ?? '';
    if (!research[vin]) {
      research[vin] = 'loading';
      try { const r = await api.research(vin); research[vin] = r; if (r.job && (r.job.status === 'queued' || r.job.status === 'running')) watchResearch(vin); }
      catch { research[vin] = 'error'; }
    }
    if (!history[vin]) {
      try { history[vin] = (await api.history(vin)).history; } catch { history[vin] = []; }
    }
    // Free, local data: load bulletins + the dealer-question reference on expand.
    if (!tsbs[vin]) {
      tsbs[vin] = 'loading';
      try { const r = await api.bulletins(vin); tsbs[vin] = { fetched_at: r.fetched_at, bulletins: r.bulletins }; } catch { tsbs[vin] = 'error'; }
    }
    if (!refs[vin]) {
      refs[vin] = 'loading';
      try { refs[vin] = await api.reference(vin); } catch { refs[vin] = 'error'; }
    }
    if (hldis[vin] === undefined) {
      hldis[vin] = 'loading';
      try { hldis[vin] = await api.hldi(vin); } catch { hldis[vin] = 'error'; }
    }
    if (digests[vin] === undefined) {
      digests[vin] = 'loading';
      try { digests[vin] = await api.complaints(vin); } catch { digests[vin] = 'error'; }
    }
  }

  async function runRefresh() {
    // The endpoint re-verifies the typed password: a refresh spends real
    // Marketcheck budget, so it should never fire from a stray click.
    askPw = false;
    refreshing = true;
    refreshNote = 'refreshing…';
    try {
      const res = await api.startRefresh(refreshPw, refreshKind === 'new', refreshKind === 'camry-prius' ? 'camry-prius' : null);
      refreshPw = '';
      refreshKind = 'camry-prius';
      if (res.started === false) {
        refreshing = false;
        refreshNote = res.reason;
        setTimeout(() => (refreshNote = ''), 5000);
        return;
      }
    } catch (e) {
      refreshing = false;
      refreshPw = '';
      refreshNote = (e as Error).message === 'wrong-password' ? 'wrong password — not refreshed' : 'refresh failed';
      setTimeout(() => (refreshNote = ''), 5000);
      return;
    }
    const timer = setInterval(async () => {
      const st = await api.refreshStatus();
      if (!st.running) {
        clearInterval(timer);
        refreshing = false;
        refreshNote = st.last_error ? `failed: ${st.last_error}` : 'done';
        load();
        setTimeout(() => (refreshNote = ''), 8000);
      }
    }, 3000);
  }

  // --- Map (Leaflet, browser-only) ---
  let mapEl = $state<HTMLDivElement | null>(null);
  let map: any = null;
  let markerLayer: any = null;
  let L: any = null;

  // --- Map encoding: colour AND size follow price, so deals jump out ---------
  // 'rel' (default): price vs the median of the same make+model family+powertrain+condition AND
  // model year in the loaded set (widened to ±1 year, then any year, until
  // there are 3 comparables — a 2012 Prius must not look like a deal next to
  // 2024s) — a diverging scale (aqua = below median, gray = about the median,
  // orange = above). 'abs': percentile of raw price in the visible set,
  // a sequential one-hue ramp, light = cheap. Both: cheaper => bigger dot.
  // Hues are the dataviz reference palette (validated on this dark surface).
  let mapColor = $state<'rel' | 'abs'>('rel');
  const REL_STEPS: [number, string, string][] = [   // [upper bound of (price-med)/med, colour, label]
    [-0.15, '#199e70', '≥15% below'], [-0.05, '#7cc7a8', '5–15% below'], [0.05, '#8a938a', 'about median'],
    [0.15, '#e8a07a', '5–15% above'], [Infinity, '#d95926', '≥15% above']
  ];
  const ABS_STEPS = ['#cde2fb', '#9ec5f4', '#6da7ec', '#3987e5', '#1c5cab'];   // cheapest → priciest
  const NO_PRICE = '#5E6B5E';
  const median = (a: number[]) => { const s = [...a].sort((x, y) => x - y); const m = s.length >> 1; return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2; };
  type Comparable = { med: number; n: number; span: string };
  // Same car under any of the feed's names (Prius Prime / Prius Plug-in Hybrid): family + powertrain.
  const compKey = (l: Listing) => `${l.make}|${(l.family ?? l.model ?? '').toUpperCase()}|${l.powertrain}|${l.condition}`;
  function comparables(l: Listing, byKey: Map<string, { year: number | null; price: number }[]>): Comparable | null {
    const pool = byKey.get(compKey(l)) ?? [];
    const y = l.year ?? 0;
    for (const [tol, span] of [[0, `${y}`], [1, `${y - 1}–${y + 1}`], [Infinity, 'any year']] as [number, string][]) {
      const v = pool.filter((r) => Math.abs((r.year ?? 0) - y) <= tol).map((r) => r.price);
      if (v.length >= 3) return { med: median(v), n: v.length, span };
    }
    return null;
  }
  function priceEncoding(l: Listing, byKey: Map<string, { year: number | null; price: number }[]>, sortedPrices: number[]) {
    if (!l.price) return { color: NO_PRICE, radius: 3, note: 'no price', deal: 0 };
    if (mapColor === 'abs') {
      const pct = sortedPrices.findIndex((v) => v >= l.price!) / Math.max(1, sortedPrices.length - 1);
      const color = ABS_STEPS[Math.min(4, Math.floor(pct * 5))];
      return { color, radius: 4 + 5 * (1 - pct), note: `${Math.round(pct * 100)}th percentile of ${sortedPrices.length} priced`, deal: 1 - pct };
    }
    const g = comparables(l, byKey);
    if (!g) return { color: '#8a938a', radius: 5, note: 'fewer than 3 comparable listings', deal: 0 };
    const rel = (l.price - g.med) / g.med;
    const step = REL_STEPS.find(([hi]) => rel < hi) ?? REL_STEPS[REL_STEPS.length - 1];
    const deal = Math.max(0, Math.min(1, -rel / 0.25));   // 25% under median = biggest dot
    const pct = Math.abs(Math.round(rel * 100));
    return { color: step[1], radius: 4 + 5 * deal, deal,
      note: `${pct}% ${rel < 0 ? 'below' : 'above'} the ${money(Math.round(g.med))} median of ${g.n} ${isPrivate(l) ? 'dealer ' : ''}${l.condition ?? ''} ${l.make} ${l.family ?? l.model}${l.powertrain === 'PHEV' ? ' plug-in' : ''} (${g.span})` };
  }

  async function ensureMap() {
    if (!mapEl) return;
    if (!L) {
      L = (await import('leaflet')).default;
      await import('leaflet/dist/leaflet.css');
    }
    if (!map) {
      map = L.map(mapEl).setView([42.28, -83.74], 8);
      // Plain OSM tiles (no API key) darkened with a CSS invert — CARTO's
      // dark basemap watermarks without a key now.
      L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
        attribution: '&copy; OpenStreetMap contributors', maxZoom: 18,
        className: 'osm-dark'
      }).addTo(map);
      markerLayer = L.layerGroup().addTo(map);
    }
    markerLayer.clearLayers();
    // Comparables per make+family+powertrain+condition over the whole loaded set (the
    // filters already scope `rows`), and the sorted price list for percentiles.
    const byKey = new Map<string, { year: number | null; price: number }[]>();
    // Private ads are left out of the pool, so an owner's price is measured
    // against what dealers ask for the same car, not against other owners.
    for (const r of rows) if (r.price && !isPrivate(r)) { const k = compKey(r); (byKey.get(k) ?? byKey.set(k, []).get(k)!).push({ year: r.year, price: r.price }); }
    const sortedPrices = rows.filter((r) => r.price).map((r) => r.price!).sort((a, b) => a - b);
    // Draw the best deals last so they sit on top of the pile.
    const drawn = sorted.filter((l) => l.latitude != null && l.longitude != null)
      .map((l) => ({ l, e: priceEncoding(l, byKey, sortedPrices) }))
      .sort((a, b) => a.e.deal - b.e.deal);
    for (const { l, e } of drawn) {
      L.circleMarker([l.latitude, l.longitude], {
        radius: e.radius, color: '#11150F', weight: 1.5, fillColor: e.color, fillOpacity: 0.85
      })
        .bindPopup(
          `<b>${l.year} ${l.make} ${l.model}</b> ${l.trim ?? ''}<br>` +
          `<b>${money(l.price)}</b> · ${e.note}<br>` +
          `${fmt(l.miles)} mi · ${l.powertrain} · ${l.condition ?? ''} · ${l.dom != null ? l.dom + ' days listed' : ''}<br>` +
          (isPrivate(l) ? `private seller · ${l.source ?? ''} · ${l.dealer_city ?? ''} (zip-level location)` : `${l.dealer_name ?? ''}, ${l.dealer_city ?? ''}`) + `<br>` +
          (l.listing_url ? `<a href="${l.listing_url}" target="_blank" rel="noopener">listing ↗</a>` : '')
        )
        .addTo(markerLayer);
    }
  }

  $effect(() => {
    if (view === 'map') { sorted; mapColor; setTimeout(ensureMap, 0); }
  });

  onMount(load);
</script>

<svelte:head><title>Car Search</title></svelte:head>

<header class="page-head">
  <h1>▸ car-search</h1>
  <div class="head-right">
    <a class="nav-link" href="/plots">plots →</a>
    {#if refreshNote}<span class="refresh-note">{refreshNote}</span>{/if}
    {#if askPw}
      <form class="pw-form" onsubmit={(e) => { e.preventDefault(); runRefresh(); }}>
        <!-- svelte-ignore a11y_autofocus -->
        <input type="password" placeholder="password to confirm" bind:value={refreshPw} autofocus />
        <select bind:value={refreshKind} title="what to sweep — each option's marketcheck call cost">
          <option value="camry-prius">used Camry + Prius only (~7 calls)</option>
          <option value="used">all used + certified + private (~28)</option>
          <option value="new">all used + new cars (~67)</option>
        </select>
        <button class="btn" type="submit">go</button>
        <button class="btn" type="button" onclick={() => { askPw = false; refreshPw = ''; }}>cancel</button>
      </form>
    {:else}
      <button class="btn" onclick={() => (askPw = true)} disabled={refreshing}
        title="pick what to sweep (~7 to ~67 marketcheck calls); asks for the password again">
        {refreshing ? '⟳ refreshing…' : '⟳ refresh data'}
      </button>
    {/if}
  </div>
</header>
<p class="subtitle">new, certified &amp; used hybrid / plug-in sedans · 100 mi of Ann Arbor · marketcheck + NHTSA + EPA</p>
{#if stats}
  <p class="refreshed">
    <span title="the last refresh of any kind (there is no timer; refreshes are manual)">
      last refresh <b>{stats.last_refresh?.finished_at ? ago(String(stats.last_refresh.finished_at)) : 'never'}</b>{stats.last_refresh?.finished_at ? ` (${when(String(stats.last_refresh.finished_at))})` : ''}
    </span>
    ·
    <span class:stale={!stats.last_full_refresh || daysOld(stats.last_full_refresh.at) >= 7}
      title="a full refresh also sweeps new cars (the '+ new cars' checkbox or refresh --new); it never runs on its own">
      last full refresh incl. new cars <b>{stats.last_full_refresh ? ago(stats.last_full_refresh.at) : 'never'}</b>{stats.last_full_refresh ? ` (${when(stats.last_full_refresh.at)} · ${stats.last_full_refresh.calls_used ?? '?'} calls · ${fmt(stats.last_full_refresh.new_active)} new cars listed now)` : ''}
    </span>
  </p>
{/if}

{#if stats?.last_refresh?.note}
  <div class="sweep-note" class:err={String(stats.last_refresh.note).includes('TRUNCATED')}>
    {String(stats.last_refresh.note).includes('TRUNCATED') ? '⛔' : '⚠'}
    {stats.last_refresh.note}
  </div>
{/if}

{#if stats}
  <div class="stat-row">
    <StatCard label="active listings" value={fmt(stats.active)} />
    <StatCard label="hybrid / plug-in" value={`${stats.hev} / ${stats.phev}`}
      sub={`new ${stats.new_cars} · cpo ${stats.certified} · used ${stats.used} · private ${stats.private}`} />
    <StatCard label="new this week" value={fmt(stats.new_7d)} />
    <StatCard label="api budget" value={`${stats.api_calls_month}/${stats.api_budget}`} />
  </div>
{/if}

<div class="filters">
  <select bind:value={powertrain} onchange={load}>
    <option value="">all powertrains</option>
    <option value="HEV">hybrid (HEV)</option>
    <option value="PHEV">plug-in (PHEV)</option>
  </select>
  <select bind:value={condition} onchange={load}>
    <option value="">any condition</option>
    <option value="new">new</option>
    <option value="certified">certified (CPO)</option>
    <option value="used">used</option>
  </select>
  <select bind:value={seller} onchange={() => { load(); if (view === 'removed') loadRemoved(); }}>
    <option value="">any seller</option>
    <option value="dealer">dealers</option>
    <option value="private">private sellers{stats?.private ? ` (${stats.private})` : ''}</option>
    <option value="online">online retailers</option>
  </select>
  <select bind:value={mark} onchange={load}>
    <option value="">all cars</option>
    <option value="starred">★ starred{stats?.starred ? ` (${stats.starred})` : ''}</option>
    <option value="viewed">viewed</option>
    <option value="unviewed">not yet viewed</option>
    <option value="not_ruled_out">hide ruled out</option>
    <option value="ruled_out">⛔ ruled out</option>
  </select>
  <select bind:value={model} onchange={load}>
    <option value="">all models</option>
    {#each [...(stats?.models ?? [])].sort((a, b) => a.model.localeCompare(b.model) || a.powertrain.localeCompare(b.powertrain)) as m}
      <option value={`${m.model}|${m.powertrain}`}>{m.model}{m.powertrain === 'PHEV' ? ' plug-in' : ''} ({m.n})</option>
    {/each}
  </select>
  <input placeholder="min year" size="8" bind:value={yearMin} onchange={load} />
  <input placeholder="max $" size="9" bind:value={priceMax} onchange={load} />
  <input placeholder="max miles" size="9" bind:value={milesMax} onchange={load} />
  <input placeholder="max dist mi" size="9" bind:value={distMax} onchange={load} />
  <div class="view-toggle">
    <button class:active={view === 'table'} onclick={() => (view = 'table')}>list</button>
    <button class:active={view === 'map'} onclick={() => (view = 'map')}>map</button>
    <button class:active={view === 'removed'} onclick={() => (view = 'removed')} title="cars that left the feed recently">gone{stats?.removed_30d ? ` (${stats.removed_30d})` : ''}</button>
    <button class:active={view === 'shortlist'} onclick={() => (view = 'shortlist')} title="rank the selected cars against your preferences">shortlist{stats?.compare ? ` (${stats.compare})` : ''}</button>
  </div>
</div>

{#if error}<p class="error">{error}</p>{/if}
{#if loading}<p class="muted">loading…</p>{/if}

{#if view === 'table' && !loading}
  <p class="muted count-line">{sorted.length} listings</p>
  <div class="table-wrap">
    <table>
      <thead>
        <tr>
          <th onclick={() => sortBy('starred')} title="starred">★</th>
          <th onclick={() => sortBy('compare')} title="in the shortlist to be ranked">cmp</th>
          <th onclick={() => sortBy('ruled_out')} title="ruled out">⛔</th>
          <th onclick={() => sortBy('year')}>yr</th>
          <th onclick={() => sortBy('model')}>model</th>
          <th>trim</th>
          <th onclick={() => sortBy('price')}>price</th>
          <th onclick={() => sortBy('miles')}>miles</th>
          <th onclick={() => sortBy('powertrain')}>pt</th>
          <th onclick={() => sortBy('condition')}>cond</th>
          <th onclick={() => sortBy('rental')} title="ex-rental (checked by hand)">rent</th>
          <th onclick={() => sortBy('epa_combined_mpg')}>mpg</th>
          <th>ev rng</th>
          <th onclick={() => sortBy('stars')}>nhtsa</th>
          <th>recalls</th>
          <th onclick={() => sortBy('dom')} title="days on market">dom</th>
          <th onclick={() => sortBy('tsb_flagged')} title="NHTSA bulletins for this model-year · flagged = coolant loop / HV battery / warranty extension">tsb</th>
          <th onclick={() => sortBy('distance_mi')}>dist</th>
          <th>dealer</th>
        </tr>
      </thead>
      <tbody>
        {#each sorted as l (l.vin)}
          <tr class="row" class:expanded={expanded === l.vin} class:viewed={l.view_count > 0} class:starred={!!l.starred} class:ruled-out={!!l.ruled_out} onclick={() => toggle(l.vin)}>
            <td class="star" onclick={(e) => toggleStar(l, e)} title={l.starred ? 'unstar' : 'star this car'}>{l.starred ? '★' : '☆'}</td>
            <td class="cmp" onclick={(e) => toggleCompare(l, e)} title={l.compare ? 'remove from the shortlist' : 'add to the shortlist to be ranked'}>{l.compare ? '☑' : '☐'}</td>
            <td class="rule" onclick={(e) => toggleRuledOut(l, e)} title={l.ruled_out ? 'ruled out — click to restore' : 'rule this car out'}>⛔</td>
            <td>{l.year}{#if !l.active}<span class="badge bad gone">gone</span>{/if}</td>
            <td class="model">{l.make} {l.model}</td>
            <td class="muted">{l.trim ?? '—'}</td>
            <td class="price">{money(l.price)}</td>
            <td>{fmt(l.miles)}</td>
            <td><span class="pt {l.powertrain}">{l.powertrain}</span></td>
            <td><span class="cond {l.condition}">{l.condition === 'certified' ? 'cpo' : (l.condition ?? '—')}</span></td>
            <td class="rent" onclick={(e) => toggleRental(l, e)} title={l.rental ? 'ex-rental — click to clear' : 'mark as an ex-rental'}><span class="rentbox" class:on={!!l.rental}></span></td>
            <td>{l.epa_combined_mpg ?? '—'}</td>
            <td title={chargeStr(l)}>{l.epa_electric_range ? l.epa_electric_range + ' mi' : '—'}{#if l.epa_charge240}<span class="muted charge">&nbsp;· {l.epa_charge240} h</span>{/if}</td>
            <td class="stars">{l.nhtsa_overall ? '★'.repeat(Number(l.nhtsa_overall)) : '—'}</td>
            <td>{l.recalls ?? '—'}</td>
            <td class:stale={isPrivate(l) && (l.dom ?? 0) > STALE_DOM} title={isPrivate(l) && (l.dom ?? 0) > STALE_DOM ? `ad is ${l.dom} days old — may well be sold; confirm before driving out` : ''}>{l.dom ?? '—'}</td>
            <td class="tsb-cell">{#if l.tsb_n}<span class:flag={l.tsb_flagged > 0}>{l.tsb_n}</span>{#if l.tsb_flagged}<span class="flag-n">{l.tsb_flagged}⚑</span>{/if}{:else}—{/if}</td>
            <td>{l.distance_mi != null ? Math.round(l.distance_mi) + ' mi' : '—'}</td>
            <td class="muted dealer">{#if isPrivate(l)}<span class="cond private">private</span> {l.dealer_city} · {l.source}{:else}{l.dealer_name} · {l.dealer_city}{/if}</td>
          </tr>
          {#if expanded === l.vin}
            <tr class="detail">
              <td colspan="18">
                <div class="detail-grid">
                  {#if l.photo_url}<img src={l.photo_url} alt="{l.year} {l.make} {l.model}" />{/if}
                  <div>
                    <p><b>{l.year} {l.make} {l.model} {l.trim ?? ''}</b> · {l.exterior_color ?? ''}</p>
                    <p class="muted">
                      VIN {l.vin} · listed on {l.source} · first seen {l.first_seen.slice(0, 10)}
                      {#if l.dom != null}· {l.dom} days on market{/if}
                      {#if isPrivate(l)}<br>private seller — no dealer, no CPO warranty; location is the seller's zip code, not an address.
                        {#if (l.dom ?? 0) > STALE_DOM}<span class="stale">Ad is {l.dom} days old and may be stale.</span>{/if}{/if}
                    </p>
                    <p class="muted">
                      {#if l.view_count}viewed {l.view_count}× · last {l.last_viewed?.slice(0, 10)}{/if}
                    </p>
                    <!-- svelte-ignore a11y_no_static_element_interactions, a11y_click_events_have_key_events -->
                    <div class="note" onclick={(e) => e.stopPropagation()}>
                      <textarea rows="2" placeholder="your note on this car (saved when you click away)" bind:value={noteDraft[l.vin]} onblur={() => saveNote(l)}></textarea>
                    </div>
                    <p class="badges">
                      {#if l.carfax_1_owner}<span class="badge good">✓ 1-owner (dealer-reported)</span>{/if}
                      {#if l.carfax_clean_title}<span class="badge good">✓ clean title (dealer-reported)</span>{/if}
                      {#if l.carfax_1_owner === 0 && l.carfax_clean_title === 0}<span class="badge dim">no carfax claims advertised</span>{/if}
                    </p>
                    {#if history[l.vin]?.length > 1}
                      <p class="price-hist">price: {history[l.vin].map((h) => money(h.price)).join(' → ')}</p>
                    {/if}
                    {#if l.epa_charge240}<p class="muted">charging (EPA): {chargeStr(l)}{#if !l.epa_charge120} · 120 V not published by the EPA; roughly 2.5–3× the 240 V time on a standard outlet{/if}</p>{/if}
                    {#if l.complaints != null}<p class="muted">NHTSA complaints (model yr): {l.complaints}</p>{/if}

                    <!-- IIHS-HLDI insurance losses: the vehicle half of a premium, relative to all cars -->
                    {#if hldis[l.vin] && hldis[l.vin] !== 'loading' && hldis[l.vin] !== 'error'}
                      {@const h = hldis[l.vin] as Hldi}
                      <p class="hldi">
                        <b>insurance losses</b> <span class="muted">(IIHS-HLDI, {h.vehicle}, {h.span} model years, vs. all vehicles)</span>
                        {#if h.all_pct != null}· <span class="g {h.grades.all ?? ''}">overall {pct(h.all_pct)}</span>{/if}
                        {#each HLDI_COVS as [k, label]}
                          {' · '}<span class="g {h.grades[k.replace('_pct', '')] ?? ''}">{label} {pct(h[k] as number | null)}</span>
                        {/each}
                      </p>
                    {:else if hldis[l.vin] === null}
                      <p class="muted">insurance losses (IIHS-HLDI): no results yet for this model-year — HLDI lags two to three years</p>
                    {/if}

                    <!-- NHTSA manufacturer communications: bulletins, campaigns, warranty extensions -->
                    {#if tsbs[l.vin] === 'loading'}
                      <p class="muted">loading bulletins…</p>
                    {:else if tsbs[l.vin] === 'error'}
                      <p class="error">bulletins unavailable</p>
                    {:else if tsbs[l.vin]}
                      {@const tb = tsbs[l.vin] as { fetched_at: string | null; bulletins: Bulletin[] }}
                      {@const flagged = tb.bulletins.filter((b) => b.coolant_loop || b.hv_battery || b.warranty)}
                      {@const shown = tsbAll[l.vin] ? tb.bulletins : flagged}
                      <div class="bul">
                        <!-- One line, collapsed by default: the list is long and repetitive. -->
                        <p class="bul-head">
                          <button class="fold" onclick={(e) => { e.stopPropagation(); tsbOpen[l.vin] = !tsbOpen[l.vin]; }}
                            aria-expanded={!!tsbOpen[l.vin]}>
                            <span class="caret">{tsbOpen[l.vin] ? '▾' : '▸'}</span>
                            <b>NHTSA bulletins for {l.year} {l.make} {l.model?.split(' ')[0]}</b>
                            <span class="muted"> · {tb.bulletins.length} filed{#if flagged.length} · <span class="flag-n">{flagged.length} flagged</span> (coolant loop / HV battery / warranty){/if}{#if !tsbOpen[l.vin] && tb.bulletins.length} · click to expand{/if}</span>
                          </button>
                          {#if tsbOpen[l.vin] && tb.bulletins.length > flagged.length}
                            <button class="link" onclick={(e) => { e.stopPropagation(); tsbAll[l.vin] = !tsbAll[l.vin]; }}>
                              {tsbAll[l.vin] ? 'show flagged only' : `show all ${tb.bulletins.length}`}
                            </button>
                          {/if}
                        </p>
                        {#if tsbOpen[l.vin]}
                        {#if tb.bulletins.length === 0}
                          <p class="muted">none filed with NHTSA for this model-year (data since 2015).</p>
                        {:else if shown.length === 0}
                          <p class="muted">nothing flagged; {tb.bulletins.length} routine bulletins filed.</p>
                        {/if}
                        {#each shown as b (b.nhtsa_id)}
                          <p class="bul-row">
                            <span class="badge type {tsbType(b.comm_type)}">{tsbType(b.comm_type)}</span>
                            {#if b.coolant_loop}<span class="badge flag">coolant loop</span>{/if}
                            {#if b.hv_battery}<span class="badge flag">HV battery</span>{/if}
                            <span class="muted">{tsbDate(b.comm_date)} · {b.tsb_id} · {b.models.join(', ')}</span>
                            <span class="bul-sum">{b.summary.length > 260 ? b.summary.slice(0, 260) + '…' : b.summary}</span>
                            {#if b.nhtsa_id}<a href="/api/bulletin-pdf/{b.nhtsa_id}" target="_blank" rel="noopener" onclick={(e) => e.stopPropagation()}>pdf ↗</a>{/if}
                          </p>
                        {/each}
                        {#if tb.fetched_at}<p class="muted src">source: NHTSA manufacturer communications · updated {tb.fetched_at.slice(0, 10)}</p>{/if}
                        {/if}
                      </div>
                    {/if}

                    <!-- NHTSA complaint narratives, digested by Claude per model-year -->
                    {#if digests[l.vin] === 'loading'}
                      <p class="muted">reading NHTSA complaints and digesting them… (about 15 s)</p>
                    {:else if digests[l.vin] === 'error'}
                      <p class="error">complaint digest unavailable</p>
                    {:else if digests[l.vin] === null}
                      <div class="bul">
                        <p class="bul-head"><b>owner complaints (NHTSA)</b> <span class="muted">· {l.complaints ?? '?'} on file for this model-year, not digested yet</span></p>
                        {#if askDigestPw === l.vin}
                          <!-- svelte-ignore a11y_no_noninteractive_element_interactions, a11y_click_events_have_key_events -->
                          <form class="pw-form" onsubmit={(e) => { e.preventDefault(); makeDigest(l.vin); }} onclick={(e) => e.stopPropagation()}>
                            <!-- svelte-ignore a11y_autofocus -->
                            <input type="password" placeholder="password to confirm (≈2¢)" bind:value={digestPw} autofocus />
                            <button class="btn" type="submit">digest</button>
                            <button class="btn" type="button" onclick={() => { askDigestPw = null; digestPw = ''; }}>cancel</button>
                          </form>
                        {:else}
                          <button class="btn hist-btn" onclick={(e) => { e.stopPropagation(); askDigestPw = l.vin; }}>▸ digest owner complaints (≈2¢, ~15 s, covers every {l.year} {l.make} {l.model?.split(' ')[0]})</button>
                        {/if}
                        {#if digestErr[l.vin]}<p class="error">{digestErr[l.vin]}</p>{/if}
                      </div>
                    {:else if digests[l.vin]}
                      {@const dg = digests[l.vin] as ComplaintDigest}
                      <div class="bul digest">
                        <p class="bul-head">
                          <b>owner complaints (NHTSA) for {dg.year} {l.make} {l.model?.split(' ')[0]}</b>
                          <span class="muted"> · {dg.n} filed under {dg.models.join(', ')}
                            {#if dg.safety.crash || dg.safety.fire}· ⚠ {dg.safety.crash} crash, {dg.safety.fire} fire{/if}</span>
                        </p>
                        {#if dg.components.length}
                          <p class="chips">{#each dg.components as [c, n]}<span class="badge dim">{c.toLowerCase()} {n}</span> {/each}</p>
                        {/if}
                        {#if dg.summary_md}
                          <div class="md">{@html md(dg.summary_md)}</div>
                          <p class="muted src">digest by {dg.model_id?.replace(/^us\.anthropic\./, '')} from the complaint narratives · {dg.fetched_at.slice(0, 10)}
                            {#if daysOld(dg.fetched_at) >= 30}· <button class="link" onclick={(e) => { e.stopPropagation(); askDigestPw = l.vin; }}>re-digest ({daysOld(dg.fetched_at)} days old)</button>{/if}
                            {#if dg.recent.length}
                              · <button class="link" onclick={(e) => { e.stopPropagation(); showRecent[l.vin] = !showRecent[l.vin]; }}>{showRecent[l.vin] ? 'hide' : 'show'} the {dg.recent.length} most recent complaints</button>
                            {/if}
                          </p>
                          {#if askDigestPw === l.vin}
                            <!-- svelte-ignore a11y_no_noninteractive_element_interactions, a11y_click_events_have_key_events -->
                            <form class="pw-form" onsubmit={(e) => { e.preventDefault(); makeDigest(l.vin); }} onclick={(e) => e.stopPropagation()}>
                              <!-- svelte-ignore a11y_autofocus -->
                              <input type="password" placeholder="password to confirm (≈2¢)" bind:value={digestPw} autofocus />
                              <button class="btn" type="submit">re-digest</button>
                              <button class="btn" type="button" onclick={() => { askDigestPw = null; digestPw = ''; }}>cancel</button>
                            </form>
                          {/if}
                          {#if showRecent[l.vin]}
                            {#each dg.recent as c (c.odi_number)}
                              <p class="bul-row"><span class="muted">{(c.date_incident ?? '').slice(0, 10)} · {c.nhtsa_model} · {c.components?.toLowerCase()}{c.crash ? ' · crash' : ''}{c.fire ? ' · fire' : ''}</span>
                                <span class="bul-sum">{c.summary.length > 400 ? c.summary.slice(0, 400) + '…' : c.summary}</span></p>
                            {/each}
                          {/if}
                        {:else}
                          <p class="muted">no complaints filed with NHTSA for this model-year.</p>
                        {/if}
                      </div>
                    {/if}

                    <!-- Claude Code research dossier per model-year (host worker) -->
                    {#if research[l.vin] && research[l.vin] !== 'loading' && research[l.vin] !== 'error'}
                      {@const rs = research[l.vin] as Research}
                      <div class="bul research">
                        <p class="bul-head"><b>research dossier for {rs.year} {l.make} {l.model?.split(' ')[0]}</b>
                          {#if rs.dossier}<span class="muted"> · Claude Code web research · {rs.dossier.created_at.slice(0, 10)}{rs.dossier.num_turns ? ` · ${rs.dossier.num_turns} turns` : ''}{rs.dossier.duration_ms ? ` · ${mins(rs.dossier.duration_ms)}` : ''}</span>{/if}
                        </p>
                        {#if rs.job && (rs.job.status === 'queued' || rs.job.status === 'running')}
                          <p class="muted">{rs.job.status === 'queued' ? 'queued — the host worker picks it up within a couple of minutes' : 'running — Claude Code is searching and reading; usually 3–8 minutes'} · this panel refreshes itself</p>
                        {:else if rs.job && rs.job.status === 'failed' && !rs.dossier}
                          <p class="error">last run failed: {rs.job.error}</p>
                        {/if}
                        {#if rs.dossier}
                          <div class="md">{@html md(rs.dossier.markdown)}</div>
                        {/if}
                        {#if !(rs.job && (rs.job.status === 'queued' || rs.job.status === 'running'))}
                          {#if askResearchPw === l.vin}
                            <!-- svelte-ignore a11y_no_noninteractive_element_interactions, a11y_click_events_have_key_events -->
                            <form class="pw-form" onsubmit={(e) => { e.preventDefault(); requestResearch(l.vin); }} onclick={(e) => e.stopPropagation()}>
                              <!-- svelte-ignore a11y_autofocus -->
                              <input type="password" placeholder="password to confirm" bind:value={researchPw} autofocus />
                              <button class="btn" type="submit">{rs.dossier ? 're-research' : 'research'}</button>
                              <button class="btn" type="button" onclick={() => { askResearchPw = null; researchPw = ''; }}>cancel</button>
                            </form>
                          {:else}
                            <button class="btn hist-btn" onclick={(e) => { e.stopPropagation(); researchForce = !!rs.dossier; askResearchPw = l.vin; }}>
                              ▸ {rs.dossier ? 're-run the research' : `research this model-year with Claude Code (a few minutes; covers every ${l.year} ${l.make} ${l.model?.split(' ')[0]})`}
                            </button>
                          {/if}
                          {#if researchErr[l.vin]}<p class="error">{researchErr[l.vin]}</p>{/if}
                        {/if}
                      </div>
                    {/if}

                    <!-- Curated: what to ask the dealer + warranty terms -->
                    {#if refs[l.vin] && refs[l.vin] !== 'loading' && refs[l.vin] !== 'error'}
                      {@const ref = refs[l.vin] as Reference}
                      <div class="ref">
                        <p class="bul-head"><b>ask the dealer</b> <span class="muted">· hybrid-specific service items for {ref.make}{l.miles ? ` at ${fmt(l.miles)} mi` : ''}</span></p>
                        {#each ref.maintenance as m}
                          <p class="ref-row">
                            <span class="ref-item">{m.item}</span>
                            <span class="muted">{m.interval}</span>
                            <span class="ref-ask">→ {m.ask}</span>
                            <span class="badge dim" title={m.source ?? ''}>{'confidence' in m && (m as {confidence?: string}).confidence === 'official' ? 'official guide' : 'verify in manual'}</span>
                          </p>
                        {/each}
                        <p class="bul-head"><b>warranty</b> <span class="muted">· from the original in-service date</span></p>
                        <p class="ref-wty">
                          {#each Object.entries(ref.warranty) as [k, v]}
                            <span><span class="muted">{k}:</span> {v}</span>
                          {/each}
                        </p>
                        {#each ref.notes as n}<p class="muted">{n}</p>{/each}
                        {#if ref.sources.length}
                          <p class="muted src">sources:
                            {#each ref.sources as srcs}<a href={srcs.url} target="_blank" rel="noopener" onclick={(e) => e.stopPropagation()}>{srcs.label} ↗</a> {/each}
                          </p>
                        {/if}
                      </div>
                    {/if}
                    {#if l.features.length}<p class="muted feats">{l.features.slice(0, 12).join(' · ')}</p>{/if}
                    {#if l.listing_url}<a href={l.listing_url} target="_blank" rel="noopener">open listing ↗</a>{/if}
                    {#if stats?.vinaudit_configured}
                      {#if !titleRep[l.vin]}
                        <button class="btn hist-btn" onclick={(e) => loadTitleCheck(l.vin, e)}>
                          ▸ nmvtis title check ({(stats?.vinaudit_budget ?? 10) - (stats?.vinaudit_used ?? 0)} lookups left)
                        </button>
                      {:else if titleRep[l.vin] === 'loading'}
                        <p class="muted">pulling federal title history…</p>
                      {:else if titleRep[l.vin] === 'budget'}
                        <p class="error">vinaudit lookup budget exhausted</p>
                      {:else if titleRep[l.vin] === 'not-configured' || titleRep[l.vin] === 'error'}
                        <p class="error">title check unavailable</p>
                      {:else}
                        {@const rep = titleRep[l.vin] as TitleReport}
                        <div class="title-rep">
                          {#if rep.clean}
                            <p class="badge good">✓ NMVTIS: no brands, junk/salvage, theft or accident records</p>
                          {:else}
                            <p class="badge bad">⚠ NMVTIS records found</p>
                            {#each rep.flags as f}<p class="flag">· {f}</p>{/each}
                          {/if}
                          {#if rep.titles.length}
                            <p class="muted">title records:
                              {#each rep.titles as t}
                                <span class="stint">{t.state} {String(t.date).slice(0, 10)} @ {t.meter?.toLocaleString?.() ?? t.meter} mi{t.current ? ' (current)' : ''} · </span>
                              {/each}
                            </p>
                          {/if}
                          <p class="muted">source: NMVTIS via VinAudit · {rep.cached ? 'cached' : 'fresh'} {rep.fetched_at.slice(0, 10)}</p>
                        </div>
                      {/if}
                    {/if}
                    {#if !vinHist[l.vin]}
                      <button class="btn hist-btn" onclick={(e) => loadVinHistory(l.vin, e)}>▸ market history (1 api call)</button>
                    {:else if vinHist[l.vin] === 'loading'}
                      <p class="muted">loading history…</p>
                    {:else if vinHist[l.vin] === 'error'}
                      <p class="error">history unavailable (budget cap or api error)</p>
                    {:else}
                      {@const stints = vinHist[l.vin] as HistoryStint[]}
                      <div class="stints">
                        <p class="muted">every prior listing of this VIN that marketcheck has indexed:</p>
                        {#each stints as st}
                          <p class="stint">
                            <span class="muted">{st.first}{st.last !== st.first ? ' → ' + st.last : ''}</span>
                            <span class="price">{money(st.price)}</span> ·
                            {fmt(st.miles)} mi · {st.seller ?? '?'} ({st.city ?? ''} {st.state ?? ''})
                          </p>
                        {/each}
                      </div>
                    {/if}
                  </div>
                </div>
              </td>
            </tr>
          {/if}
        {/each}
      </tbody>
    </table>
  </div>
{/if}

{#if view === 'removed' && !loading}
  <p class="muted count-line">
    {removed.length} cars left the feed in the last
    <select class="inline" bind:value={removedDays}>
      <option value={7}>7</option><option value={14}>14</option><option value={30}>30</option><option value={60}>60</option><option value={90}>90</option>
    </select> days{removedTotal !== removed.length ? ` (${removedTotal} across all models)` : ''}
    · final asking price and the seller's days on market at our last sighting — Marketcheck does not say whether a car sold, was pulled, or was relisted
  </p>
  <div class="table-wrap">
    <table>
      <thead>
        <tr>
          <th>★</th><th title="in the shortlist to be ranked">cmp</th><th title="ruled out">⛔</th><th>gone</th><th title="the seller's days-on-market figure at our last sighting">dom</th><th title="days between first and last sighting by this app">tracked</th><th>yr</th><th>model</th><th>trim</th><th>final price</th><th>first price</th><th>miles</th><th>pt</th><th>cond</th><th title="ex-rental (checked by hand)">rent</th><th>dist</th><th>dealer</th>
        </tr>
      </thead>
      <tbody>
        {#each removed as r (r.vin)}
          <tr class:starred={!!r.starred} class:ruled-out={!!r.ruled_out}>
            <td class="star">{r.starred ? '★' : ''}</td>
            <td class="cmp" onclick={(e) => toggleCompare(r, e)} title={r.compare ? 'remove from the shortlist' : 'add to the shortlist to be ranked'}>{r.compare ? '☑' : '☐'}</td>
            <td class="rule" onclick={(e) => toggleRuledOut(r, e)} title={r.ruled_out ? 'ruled out — click to restore' : 'rule this car out'}>⛔</td>
            <td>{r.last_seen.slice(0, 10)}</td>
            <td title="days on market reported by the feed when we last saw it">{r.dom ?? '—'}</td>
            <td class="muted" title="days between first and last sighting by this app">{r.days_tracked} d</td>
            <td>{r.year}</td>
            <td class="model">{r.make} {r.model}</td>
            <td class="muted">{r.trim ?? '—'}</td>
            <td class="price">{money(r.price)}</td>
            <td class="muted">{#if r.first_price && r.first_price !== r.price}{money(r.first_price)} <span class:drop={r.price != null && r.first_price > r.price}>({r.price != null && r.first_price > r.price ? '−' : '+'}{money(Math.abs((r.price ?? 0) - r.first_price))})</span>{:else}—{/if}</td>
            <td>{fmt(r.miles)}</td>
            <td><span class="pt {r.powertrain}">{r.powertrain}</span></td>
            <td><span class="cond {r.condition}">{r.condition === 'certified' ? 'cpo' : (r.condition ?? '—')}</span></td>
            <td class="rent" onclick={(e) => toggleRental(r, e)} title={r.rental ? 'ex-rental — click to clear' : 'mark as an ex-rental'}><span class="rentbox" class:on={!!r.rental}></span></td>
            <td>{r.distance_mi != null ? Math.round(r.distance_mi) + ' mi' : '—'}</td>
            <td class="muted dealer">{#if isPrivate(r)}<span class="cond private">private</span> {r.dealer_city} · {r.source}{:else}{r.dealer_name} · {r.dealer_city}{/if}{#if r.note} · <span title={r.note}>📝</span>{/if}{#if r.listing_url} · <a href={r.listing_url} target="_blank" rel="noopener">↗</a>{/if}</td>
          </tr>
        {/each}
      </tbody>
    </table>
  </div>
{/if}

{#if view === 'shortlist'}
  <div class="shortlist">
    {#if shortlistErr}<p class="error">{shortlistErr}</p>{/if}
    {#if !shortlist}
      <p class="muted">loading…</p>
    {:else}
      {@const job = shortlist.job}
      {@const busy = job && (job.status === 'preparing' || job.status === 'queued' || job.status === 'running')}
      <p class="muted count-line">
        {shortlist.vins.length} cars selected with the ☐ box in the list and gone tables. A ranking pulls a complaint digest and a research dossier for every model-year that lacks one, then Claude Code ranks the cars against the preferences below.
      </p>
      <div class="sl-grid">
        <div>
          <p class="bul-head"><b>my preferences</b> <span class="muted">· saved with the next ranking</span></p>
          <textarea class="sl-prefs" rows="9" bind:value={shortlistPrefs}></textarea>
          {#if busy}
            <p class="muted">
              {#if job?.status === 'preparing'}preparing: digesting complaints and queueing research…{/if}
              {#if job?.status === 'queued'}queued: waiting for the research dossiers below, then the host worker (checks every 2 min)…{/if}
              {#if job?.status === 'running'}ranking in progress (a few minutes)…{/if}
              · started {job?.requested_at.slice(11, 16)} UTC
            </p>
          {:else if askShortlistPw}
            <form class="pw-form" onsubmit={(e) => { e.preventDefault(); rankShortlist(); }}>
              <!-- svelte-ignore a11y_autofocus -->
              <input type="password" placeholder="password to confirm" bind:value={shortlistPw} autofocus />
              <button class="btn" type="submit">rank</button>
              <button class="btn" type="button" onclick={() => { askShortlistPw = false; shortlistPw = ''; }}>cancel</button>
            </form>
          {:else}
            <button class="btn" onclick={() => (askShortlistPw = true)} disabled={!shortlist.vins.length}>▸ {shortlist.ranking ? 're-rank' : 'rank'} the {shortlist.vins.length} selected cars</button>
          {/if}
          {#if job?.status === 'failed'}<p class="error">last run failed: {job.error}</p>{/if}
        </div>
        <div>
          <p class="bul-head"><b>selected cars</b>
            <span class="muted"> · </span><button class="link-btn" onclick={() => changeSelection({ add_starred: true })} disabled={!!busy}>add all starred{stats?.starred ? ` (${stats.starred})` : ''}</button>
            <span class="muted"> · </span><button class="link-btn" onclick={() => changeSelection({ clear: true })} disabled={!!busy || !shortlist.vins.length}>clear</button>
          </p>
          {#if !shortlist.vins.length}<p class="muted">nothing selected yet — tick ☐ next to a car in the list or gone view, or add all starred.</p>{/if}
          <ul class="sl-ready">
            {#each shortlist.readiness as r (r.vin)}
              {@const c = shortlist.cars.find((x) => x.vin === r.vin)}
              <li>
                <button class="link-btn x" onclick={() => changeSelection({ vins: [r.vin], on: false })} disabled={!!busy} title="remove">✕</button>
                <span class="sl-car">{carLabel(r.vin)}</span>
                {#if c}<span class="muted"> · {money(c.price)} · {fmt(c.miles)} mi · {c.distance_mi != null ? Math.round(c.distance_mi) + ' mi' : ''}{c.active ? '' : ' · gone'}</span>{/if}
                <span class="muted"> · digest {r.digest ? '✓' : '—'} · dossier {r.dossier ? '✓' : r.research === 'queued' || r.research === 'running' ? r.research + '…' : r.research === 'failed' ? 'failed' : '—'}</span>
              </li>
            {/each}
          </ul>
        </div>
      </div>
      {#if shortlist.ranking}
        <p class="bul-head"><b>ranking</b> <span class="muted">· {shortlist.ranking.created_at.slice(0, 16).replace('T', ' ')} UTC · {shortlist.ranking.vins.length} cars{shortlist.ranking.duration_ms ? ` · ${mins(shortlist.ranking.duration_ms)}` : ''}{JSON.stringify([...shortlist.ranking.vins].sort()) !== JSON.stringify([...shortlist.vins].sort()) ? ' · the selection has changed since' : ''}</span></p>
        <div class="md sl-md">{@html md(shortlist.ranking.markdown)}</div>
        <details class="muted sl-prefs-used"><summary>preferences used for this ranking</summary><pre>{shortlist.ranking.prefs}</pre></details>
      {/if}
    {/if}
  </div>
{/if}

<div class="map-wrap" style:display={view === 'map' ? 'block' : 'none'}>
  <div class="map-el" bind:this={mapEl}></div>
  <div class="map-legend">
    <select bind:value={mapColor}>
      <option value="rel">price vs. same model</option>
      <option value="abs">price, absolute</option>
    </select>
    {#if mapColor === 'rel'}
      {#each REL_STEPS as [, c, label]}<span class="lg"><span class="dot" style="background:{c}"></span>{label}</span>{/each}
    {:else}
      {#each ABS_STEPS as c, i}<span class="lg"><span class="dot" style="background:{c}"></span>{['cheapest 20%', '20–40%', '40–60%', '60–80%', 'priciest 20%'][i]}</span>{/each}
    {/if}
    <span class="lg muted">bigger dot = better deal</span>
  </div>
</div>

{#if stats && view === 'table'}
  <h2 class="section">price ranges by model</h2>
  <div class="table-wrap">
    <table>
      <thead><tr><th>model</th><th>pt</th><th>n</th><th>min</th><th>avg</th><th>max</th><th>avg miles</th></tr></thead>
      <tbody>
        {#each stats.models as m}
          <tr><td>{m.model}</td><td><span class="pt {m.powertrain}">{m.powertrain}</span></td>
            <td>{m.n}</td><td class="price">{money(m.min_price)}</td>
            <td class="price">{money(m.avg_price)}</td><td class="price">{money(m.max_price)}</td>
            <td>{fmt(m.avg_miles)}</td></tr>
        {/each}
      </tbody>
    </table>
  </div>
{/if}

<style>
  .page-head { display: flex; justify-content: space-between; align-items: baseline; }
  h1 { font-size: 20px; letter-spacing: 0.5px; }
  .subtitle { color: var(--muted); margin: 4px 0 6px; font-size: 12px; }
  .refreshed { color: var(--muted); margin: 0 0 16px; font-size: 12px; }
  .refreshed b { color: var(--text); font-weight: 500; }
  .refreshed .stale b { color: var(--amber); }
  .head-right { display: flex; gap: 10px; align-items: center; }
  .refresh-note { color: var(--amber); font-size: 12px; }
  .nav-link { color: var(--cyan); font-size: 12px; text-decoration: none; }
  .nav-link:hover { text-decoration: underline; }
  .shortlist { margin: 8px 0; }
  .sl-grid { display: grid; grid-template-columns: minmax(280px, 640px) minmax(260px, 1fr); gap: 24px; margin-bottom: 12px; }
  @media (max-width: 760px) { .sl-grid { grid-template-columns: 1fr; } }
  .sl-prefs { width: 100%; background: var(--panel-2); color: var(--text); border: 1px solid var(--border); border-radius: var(--radius-sm); padding: 6px 8px; font-family: var(--font-mono); font-size: 12px; margin: 4px 0 8px; resize: vertical; }
  .sl-prefs:focus { outline: none; border-color: var(--green-dim); }
  .sl-ready { list-style: none; margin: 4px 0; padding: 0; font-size: 12px; }
  .sl-ready li { margin: 3px 0; }
  .sl-car { color: var(--text); }
  .sl-md { max-width: 820px; }
  .sl-prefs-used pre { white-space: pre-wrap; font-size: 11px; }
  .pw-form { display: flex; gap: 6px; align-items: center; }
  .pw-form input {
    background: var(--panel); border: 1px solid var(--amber); color: var(--text);
    border-radius: var(--radius-sm); padding: 6px 8px; font-size: 12px; width: 170px;
  }
  .btn {
    background: var(--panel); color: var(--green); border: 1px solid var(--green-dim);
    border-radius: var(--radius-sm); padding: 6px 12px; cursor: pointer; font-family: inherit;
  }
  .btn:hover:not(:disabled) { border-color: var(--green); }
  .btn:disabled { opacity: 0.6; cursor: wait; }
  .sweep-note {
    border: 1px solid var(--amber); color: var(--amber); background: var(--panel);
    border-radius: var(--radius-sm); padding: 8px 12px; font-size: 12px;
    margin-bottom: 12px; line-height: 1.5;
  }
  .sweep-note.err { border-color: var(--red); color: var(--red); }
  .stat-row { display: grid; grid-template-columns: repeat(4, 1fr); gap: 10px; margin-bottom: 16px; }
  .filters { display: flex; gap: 8px; flex-wrap: wrap; margin-bottom: 14px; align-items: center; }
  .filters input, .filters select {
    background: var(--panel); border: 1px solid var(--border); color: var(--text);
    border-radius: var(--radius-sm); padding: 6px 8px; font-size: 12px;
  }
  .view-toggle { margin-left: auto; display: flex; border: 1px solid var(--border); border-radius: var(--radius-sm); overflow: hidden; }
  .view-toggle button {
    background: var(--panel); color: var(--muted); border: 0; padding: 6px 14px; cursor: pointer; font-family: inherit;
  }
  .view-toggle button.active { background: var(--panel-2); color: var(--green); }
  .table-wrap { overflow-x: auto; border: 1px solid var(--border); border-radius: var(--radius); }
  table { width: 100%; border-collapse: collapse; font-size: 12px; }
  th {
    text-align: left; padding: 8px; color: var(--muted); border-bottom: 1px solid var(--border);
    cursor: pointer; user-select: none; white-space: nowrap; position: sticky; top: 0; background: var(--panel);
  }
  td { padding: 7px 8px; border-bottom: 1px solid var(--border); white-space: nowrap; }
  tr.row { cursor: pointer; }
  tr.row:hover td { background: var(--panel-2); }
  tr.expanded td { background: var(--panel-2); }
  .model { color: var(--text); font-weight: 500; }
  .price { color: var(--amber); }
  .stars { color: var(--amber); letter-spacing: 1px; }
  .muted { color: var(--muted); }
  .dealer { max-width: 220px; overflow: hidden; text-overflow: ellipsis; }
  .pt { padding: 1px 6px; border-radius: 3px; font-size: 11px; }
  .pt.HEV { color: var(--green); border: 1px solid var(--green-dim); }
  .pt.PHEV { color: var(--cyan); border: 1px solid var(--cyan); }
  .cond { padding: 1px 6px; border-radius: 3px; font-size: 11px; color: var(--muted); border: 1px solid var(--border); }
  .cond.new { color: var(--amber); border-color: var(--amber); }
  .cond.private { color: #9085e9; border-color: #9085e9; }
  .stale { color: var(--amber); }
  .cond.certified { color: var(--green); border-color: var(--green-dim); }
  .count-line { font-size: 11px; margin-bottom: 6px; }
  .tsb-cell .flag { color: var(--amber); }
  .tsb-cell .flag-n { color: var(--amber); font-size: 10px; margin-left: 3px; }
  .bul, .ref { margin-top: 10px; padding-top: 8px; border-top: 1px solid var(--border); max-width: 900px; }
  .bul-head { margin: 0 0 6px !important; }
  .bul-head .link { background: none; border: 0; color: var(--cyan); font-family: var(--font-mono); font-size: 11px; cursor: pointer; margin-left: 8px; padding: 0; }
  .bul-row { margin: 4px 0 !important; line-height: 1.5; }
  .bul-sum { display: block; color: var(--text); }
  .badge.type { color: var(--muted); border: 1px solid var(--border); }
  .badge.type.warranty { color: var(--amber); border-color: var(--amber); }
  .badge.type.campaign { color: var(--cyan); border-color: var(--cyan); }
  .badge.flag { color: var(--amber); border: 1px solid var(--amber); }
  .ref-row { margin: 5px 0 !important; line-height: 1.5; }
  .ref-item { color: var(--text); font-weight: 500; margin-right: 8px; }
  .ref-ask { display: block; color: var(--green); }
  .ref-wty span { display: inline-block; margin-right: 14px; }
  .src { font-size: 11px; }
  .charge { font-size: 10px; }
  select.inline { background: var(--panel); color: var(--text); border: 1px solid var(--border); border-radius: var(--radius-sm); padding: 1px 4px; font-family: var(--font-mono); font-size: 11px; }
  .drop { color: var(--green); }
  .hldi { margin: 6px 0 !important; line-height: 1.6; }
  .hldi .g { white-space: nowrap; }
  .hldi .g.better, .hldi .g.substantially-better { color: var(--green); }
  .hldi .g.worse { color: var(--amber); }
  .hldi .g.substantially-worse { color: var(--red); }
  .fold { background: none; border: 0; padding: 0; color: var(--text); font-family: var(--font-mono); font-size: 12px; cursor: pointer; text-align: left; }
  .fold:hover b { color: var(--green); }
  .fold .caret { color: var(--muted); margin-right: 4px; }
  .fold .flag-n { color: var(--amber); }
  td.star { cursor: pointer; color: var(--muted); font-size: 14px; padding-left: 4px; padding-right: 2px; }
  tr.starred td.star { color: var(--amber); }
  td.cmp { cursor: pointer; color: var(--muted); font-size: 14px; padding-left: 2px; padding-right: 2px; }
  td.cmp:hover { color: var(--text); }
  /* rent: an empty box, filled solid yellow when flagged as an ex-rental */
  td.rent { cursor: pointer; text-align: center; }
  .rentbox { display: inline-block; width: 11px; height: 11px; border: 1.5px solid var(--muted); border-radius: 2px; vertical-align: middle; }
  td.rent:hover .rentbox { border-color: var(--text); }
  .rentbox.on { background: var(--amber); border-color: var(--amber); }
  /* ⛔ is faint until used; a ruled-out row is struck through and dimmed */
  td.rule { cursor: pointer; font-size: 12px; padding-left: 2px; padding-right: 2px; opacity: 0.18; filter: grayscale(1); }
  td.rule:hover { opacity: 0.6; }
  tr.ruled-out td.rule { opacity: 1; filter: none; }
  tr.ruled-out td:not(.star):not(.cmp):not(.rule):not(.rent) { text-decoration: line-through; text-decoration-color: var(--red, #d95926); opacity: 0.45; }
  .link-btn { background: none; border: 0; color: var(--cyan); font-family: inherit; font-size: 12px; cursor: pointer; padding: 0; }
  .link-btn:disabled { opacity: 0.5; cursor: default; }
  .link-btn.x { color: var(--muted); margin-right: 4px; }
  .link-btn.x:hover { color: var(--red, #d95926); }
  tr.viewed td { color: var(--muted); }
  tr.viewed td.model { color: var(--text); opacity: 0.85; }
  .badge.gone { margin-left: 6px; }
  .note textarea { width: 100%; max-width: 640px; background: var(--panel-2); color: var(--text); border: 1px solid var(--border); border-radius: var(--radius-sm); padding: 5px 8px; font-family: var(--font-mono); font-size: 12px; margin: 4px 0 6px; resize: vertical; }
  .note textarea:focus { outline: none; border-color: var(--green-dim); }
  .src .link { background: none; border: 0; color: var(--cyan); font-family: var(--font-mono); font-size: 11px; cursor: pointer; padding: 0; }
  .chips { margin: 2px 0 6px !important; }
  .md :global(p) { margin: 3px 0; }
  .md :global(.md-h) { color: var(--green); margin-top: 8px; font-weight: 500; }
  .md :global(ul) { margin: 2px 0 4px 16px; padding: 0; }
  .md :global(li) { margin: 2px 0; }
  .md :global(b) { color: var(--text); }
  .src a { color: var(--cyan); margin-right: 8px; }
  tr.detail td { background: var(--panel); white-space: normal; }
  .detail-grid { display: flex; gap: 14px; padding: 6px 2px; }
  .detail-grid img { width: 180px; border-radius: var(--radius-sm); object-fit: cover; }
  .detail-grid p { margin: 2px 0; font-size: 12px; }
  .feats { max-width: 720px; }
  .price-hist { color: var(--amber); font-size: 12px; }
  .badges { display: flex; gap: 8px; margin: 3px 0; }
  .badge { font-size: 11px; padding: 1px 7px; border-radius: 3px; }
  .badge.good { color: var(--green); border: 1px solid var(--green-dim); }
  .badge.dim { color: var(--muted); border: 1px solid var(--border); }
  .hist-btn { margin-top: 6px; font-size: 11px; padding: 3px 9px; }
  .stints { margin-top: 6px; }
  .stint { font-size: 12px; margin: 1px 0; }
  .title-rep { margin-top: 8px; border-top: 1px solid var(--border); padding-top: 6px; }
  .badge.bad { color: var(--red); border: 1px solid var(--red); }
  .flag { color: var(--red); font-size: 12px; margin: 2px 0 2px 8px; }
  .map-wrap { position: relative; }
  .map-el { height: 640px; border: 1px solid var(--border); border-radius: var(--radius); }
  .map-legend {
    position: absolute; right: 10px; top: 10px; z-index: 1000; background: var(--panel); border: 1px solid var(--border);
    border-radius: var(--radius-sm); padding: 8px 10px; display: flex; flex-direction: column; gap: 4px; font-size: 11px;
  }
  .map-legend select { background: var(--panel-2); color: var(--text); border: 1px solid var(--border); border-radius: var(--radius-sm); padding: 3px 6px; font-family: var(--font-mono); font-size: 11px; margin-bottom: 4px; }
  .map-legend .lg { display: flex; align-items: center; gap: 6px; color: var(--text); }
  .map-legend .dot { display: inline-block; width: 10px; height: 10px; border-radius: 50%; border: 1.5px solid var(--bg); }
  :global(.osm-dark) { filter: invert(1) hue-rotate(180deg) brightness(0.85) contrast(0.9) saturate(0.4); }
  .section { font-size: 14px; margin: 22px 0 8px; color: var(--green); }
  .error { color: var(--red); }
</style>
