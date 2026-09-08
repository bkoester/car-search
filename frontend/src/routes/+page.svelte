<script lang="ts">
  import { onMount } from 'svelte';
  import { api, type HistoryStint, type Listing, type Stats, type TitleReport } from '$lib/api';
  import StatCard from '$lib/components/StatCard.svelte';

  let stats = $state<Stats | null>(null);
  let rows = $state<Listing[]>([]);
  let loading = $state(true);
  let error = $state<string | null>(null);

  // Filters (server-side)
  let powertrain = $state('');
  let condition = $state('');
  let model = $state('');
  let yearMin = $state('');
  let priceMax = $state('');
  let milesMax = $state('');
  let distMax = $state('');

  // Client-side sort — the filtered set is ≤1500 rows, so resorting locally is
  // instant and saves API round-trips.
  let sortKey = $state<keyof Listing | 'stars'>('price');
  let sortDir = $state(1);

  let view = $state<'table' | 'map'>('table');
  let expanded = $state<string | null>(null);
  let history = $state<Record<string, { seen_at: string; price: number }[]>>({});
  let vinHist = $state<Record<string, HistoryStint[] | 'loading' | 'error'>>({});
  let titleRep = $state<Record<string, TitleReport | 'loading' | 'error' | 'budget' | 'not-configured'>>({});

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
  let refreshNew = $state(false); // new-car sweep is opt-in: ~26 extra calls

  const fmt = (n: number | null | undefined) => (n == null ? '—' : n.toLocaleString());
  const money = (n: number | null | undefined) => (n == null || !n ? '—' : '$' + n.toLocaleString());

  function qs(): string {
    const p = new URLSearchParams();
    if (powertrain) p.set('powertrain', powertrain);
    if (condition) p.set('condition', condition);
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
    if (expanded && !history[vin]) {
      try { history[vin] = (await api.history(vin)).history; } catch { history[vin] = []; }
    }
  }

  async function runRefresh() {
    // The endpoint re-verifies the typed password: a refresh spends real
    // Marketcheck budget, so it should never fire from a stray click.
    askPw = false;
    refreshing = true;
    refreshNote = 'refreshing…';
    try {
      const res = await api.startRefresh(refreshPw, refreshNew);
      refreshPw = '';
      refreshNew = false;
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
    for (const l of sorted) {
      if (l.latitude == null || l.longitude == null) continue;
      const color = l.powertrain === 'PHEV' ? '#4FD6E8' : '#5BE37D';
      L.circleMarker([l.latitude, l.longitude], {
        radius: 6, color, weight: 1.5, fillColor: color, fillOpacity: 0.5
      })
        .bindPopup(
          `<b>${l.year} ${l.make} ${l.model}</b> ${l.trim ?? ''}<br>` +
          `${money(l.price)} · ${fmt(l.miles)} mi · ${l.powertrain} · ${l.condition ?? ''}<br>` +
          `${l.dealer_name ?? ''}, ${l.dealer_city ?? ''}<br>` +
          (l.listing_url ? `<a href="${l.listing_url}" target="_blank" rel="noopener">listing ↗</a>` : '')
        )
        .addTo(markerLayer);
    }
  }

  $effect(() => {
    if (view === 'map') { sorted; setTimeout(ensureMap, 0); }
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
        <label class="chk" title="also sweep new cars — about 26 extra marketcheck calls">
          <input type="checkbox" bind:checked={refreshNew} /> + new cars
        </label>
        <button class="btn" type="submit">go</button>
        <button class="btn" type="button" onclick={() => { askPw = false; refreshPw = ''; }}>cancel</button>
      </form>
    {:else}
      <button class="btn" onclick={() => (askPw = true)} disabled={refreshing}
        title="spends ~13 marketcheck calls (~40 with new cars); asks for the password again">
        {refreshing ? '⟳ refreshing…' : '⟳ refresh data'}
      </button>
    {/if}
  </div>
</header>
<p class="subtitle">new, certified &amp; used hybrid / plug-in sedans · 100 mi of Ann Arbor · marketcheck + NHTSA + EPA</p>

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
      sub={`new ${stats.new_cars} · cpo ${stats.certified} · used ${stats.used}`} />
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
  <select bind:value={model} onchange={load}>
    <option value="">all models</option>
    {#each stats?.models ?? [] as m}
      <option value={m.model}>{m.model} ({m.n})</option>
    {/each}
  </select>
  <input placeholder="min year" size="8" bind:value={yearMin} onchange={load} />
  <input placeholder="max $" size="9" bind:value={priceMax} onchange={load} />
  <input placeholder="max miles" size="9" bind:value={milesMax} onchange={load} />
  <input placeholder="max dist mi" size="9" bind:value={distMax} onchange={load} />
  <div class="view-toggle">
    <button class:active={view === 'table'} onclick={() => (view = 'table')}>list</button>
    <button class:active={view === 'map'} onclick={() => (view = 'map')}>map</button>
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
          <th onclick={() => sortBy('year')}>yr</th>
          <th onclick={() => sortBy('model')}>model</th>
          <th>trim</th>
          <th onclick={() => sortBy('price')}>price</th>
          <th onclick={() => sortBy('miles')}>miles</th>
          <th onclick={() => sortBy('powertrain')}>pt</th>
          <th onclick={() => sortBy('condition')}>cond</th>
          <th onclick={() => sortBy('epa_combined_mpg')}>mpg</th>
          <th>ev rng</th>
          <th onclick={() => sortBy('stars')}>nhtsa</th>
          <th>recalls</th>
          <th onclick={() => sortBy('dom')} title="days on market">dom</th>
          <th onclick={() => sortBy('distance_mi')}>dist</th>
          <th>dealer</th>
        </tr>
      </thead>
      <tbody>
        {#each sorted as l (l.vin)}
          <tr class="row" class:expanded={expanded === l.vin} onclick={() => toggle(l.vin)}>
            <td>{l.year}</td>
            <td class="model">{l.make} {l.model}</td>
            <td class="muted">{l.trim ?? '—'}</td>
            <td class="price">{money(l.price)}</td>
            <td>{fmt(l.miles)}</td>
            <td><span class="pt {l.powertrain}">{l.powertrain}</span></td>
            <td><span class="cond {l.condition}">{l.condition === 'certified' ? 'cpo' : (l.condition ?? '—')}</span></td>
            <td>{l.epa_combined_mpg ?? '—'}</td>
            <td>{l.epa_electric_range ? l.epa_electric_range + ' mi' : '—'}</td>
            <td class="stars">{l.nhtsa_overall ? '★'.repeat(Number(l.nhtsa_overall)) : '—'}</td>
            <td>{l.recalls ?? '—'}</td>
            <td>{l.dom ?? '—'}</td>
            <td>{l.distance_mi != null ? Math.round(l.distance_mi) + ' mi' : '—'}</td>
            <td class="muted dealer">{l.dealer_name} · {l.dealer_city}</td>
          </tr>
          {#if expanded === l.vin}
            <tr class="detail">
              <td colspan="14">
                <div class="detail-grid">
                  {#if l.photo_url}<img src={l.photo_url} alt="{l.year} {l.make} {l.model}" />{/if}
                  <div>
                    <p><b>{l.year} {l.make} {l.model} {l.trim ?? ''}</b> · {l.exterior_color ?? ''}</p>
                    <p class="muted">
                      VIN {l.vin} · listed on {l.source} · first seen {l.first_seen.slice(0, 10)}
                      {#if l.dom != null}· {l.dom} days on market{/if}
                    </p>
                    <p class="badges">
                      {#if l.carfax_1_owner}<span class="badge good">✓ 1-owner (dealer-reported)</span>{/if}
                      {#if l.carfax_clean_title}<span class="badge good">✓ clean title (dealer-reported)</span>{/if}
                      {#if l.carfax_1_owner === 0 && l.carfax_clean_title === 0}<span class="badge dim">no carfax claims advertised</span>{/if}
                    </p>
                    {#if history[l.vin]?.length > 1}
                      <p class="price-hist">price: {history[l.vin].map((h) => money(h.price)).join(' → ')}</p>
                    {/if}
                    {#if l.complaints != null}<p class="muted">NHTSA complaints (model yr): {l.complaints}</p>{/if}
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

<div class="map-el" bind:this={mapEl} style:display={view === 'map' ? 'block' : 'none'}></div>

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
  .subtitle { color: var(--muted); margin: 4px 0 18px; font-size: 12px; }
  .head-right { display: flex; gap: 10px; align-items: center; }
  .refresh-note { color: var(--amber); font-size: 12px; }
  .nav-link { color: var(--cyan); font-size: 12px; text-decoration: none; }
  .nav-link:hover { text-decoration: underline; }
  .pw-form { display: flex; gap: 6px; align-items: center; }
  .pw-form .chk { display: flex; gap: 4px; align-items: center; font-size: 11px; color: var(--muted); white-space: nowrap; cursor: pointer; }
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
  .cond.certified { color: var(--green); border-color: var(--green-dim); }
  .count-line { font-size: 11px; margin-bottom: 6px; }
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
  .map-el { height: 640px; border: 1px solid var(--border); border-radius: var(--radius); }
  :global(.osm-dark) { filter: invert(1) hue-rotate(180deg) brightness(0.85) contrast(0.9) saturate(0.4); }
  .section { font-size: 14px; margin: 22px 0 8px; color: var(--green); }
  .error { color: var(--red); }
</style>
