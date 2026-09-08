<script lang="ts">
  import { onMount } from 'svelte';
  import { api, type PlotRow } from '$lib/api';
  import Scatter, { type Pt } from '$lib/plots/Scatter.svelte';
  import Strips, { type Group } from '$lib/plots/Strips.svelte';
  import {
    SERIES, OTHER, MAX_SLOTS, COND_COLOR, COND_ORDER, PT_COLOR, PT_ORDER, METRICS, shapeFor,
    summarize, money, int, type MetricKey, type Shape
  } from '$lib/plots/plots';

  let rows = $state<PlotRow[]>([]);
  let loading = $state(true);
  let error = $state<string | null>(null);

  // --- Filters (one row, scope everything below) -----------------------------
  let powertrain = $state('');
  let conds = $state<Set<string>>(new Set(COND_ORDER));
  let selected = $state<Set<string>>(new Set());     // model names; empty = all
  let modelQuery = $state('');
  let colorBy = $state<'condition' | 'model' | 'powertrain'>('condition');
  let xKey = $state<MetricKey>('miles');
  let yKey = $state<MetricKey>('price');
  let focus = $state<string | null>(null);           // legend click → emphasis

  const modelOf = (r: PlotRow) => `${r.make ?? '?'} ${r.model ?? '?'}`;
  const toggle = (set: Set<string>, v: string) => {
    const n = new Set(set); n.has(v) ? n.delete(v) : n.add(v); return n;
  };

  // Rows after powertrain + condition filters: the model list is drawn from
  // these so its counts reflect what the charts can show.
  let scoped = $derived(rows.filter((r) =>
    (!powertrain || r.powertrain === powertrain) && conds.has(r.condition ?? '')));
  let modelCounts = $derived.by(() => {
    const c = new Map<string, number>();
    for (const r of scoped) c.set(modelOf(r), (c.get(modelOf(r)) ?? 0) + 1);
    return [...c.entries()].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]));
  });
  let modelList = $derived(modelCounts.filter(([m]) => !modelQuery || m.toLowerCase().includes(modelQuery.toLowerCase())));
  let visible = $derived(selected.size ? scoped.filter((r) => selected.has(modelOf(r))) : scoped);

  // --- Grouping / color (color follows the entity) ----------------------------
  // Condition and powertrain have fixed hues. Models get the eight slots in
  // order of how common they are among the SELECTED models (or all visible
  // ones when nothing is selected); the rest fold into "Other". Selecting a
  // different set of models therefore re-slots — accepted, since there are ~50
  // models and only eight safe hues.
  let modelSlots = $derived.by(() => {
    const pool = selected.size ? modelCounts.filter(([m]) => selected.has(m)) : modelCounts;
    return new Map(pool.slice(0, MAX_SLOTS).map(([m], i) => [m, i]));
  });
  function groupOf(r: PlotRow): string {
    if (colorBy === 'condition') return r.condition ?? 'unknown';
    if (colorBy === 'powertrain') return r.powertrain ?? 'unknown';
    const m = modelOf(r);
    return modelSlots.has(m) ? m : 'Other';
  }
  function colorOf(g: string): string {
    if (colorBy === 'condition') return COND_COLOR[g] ?? OTHER;
    if (colorBy === 'powertrain') return PT_COLOR[g] ?? OTHER;
    const s = modelSlots.get(g); return s == null ? OTHER : SERIES[s];
  }
  function shapeOf(g: string): Shape {
    if (colorBy !== 'model') return 'circle';
    const s = modelSlots.get(g); return s == null ? 'circle' : shapeFor(s);
  }
  let groups = $derived.by(() => {
    const present = new Set(visible.map(groupOf));
    if (colorBy === 'condition') return COND_ORDER.filter((c) => present.has(c)).concat(present.has('unknown') ? ['unknown'] : []);
    if (colorBy === 'powertrain') return PT_ORDER.filter((c) => present.has(c));
    const slotted = [...modelSlots.keys()].filter((m) => present.has(m));
    return present.has('Other') ? [...slotted, 'Other'] : slotted;
  });
  // Reset emphasis when its group disappears.
  $effect(() => { if (focus && !groups.includes(focus)) focus = null; });

  const val = (r: PlotRow, k: MetricKey): number | null => {
    const v = r[k]; return v == null || (k === 'price' && v === 0) ? null : v;
  };
  let points = $derived<Pt[]>(visible.flatMap((r) => {
    const x = val(r, xKey), y = val(r, yKey);
    if (x == null || y == null) return [];
    const g = groupOf(r);
    return [{
      x, y, group: g, color: colorOf(g), shape: shapeOf(g), key: r.vin, dim: focus != null && g !== focus,
      title: `${r.year ?? ''} ${modelOf(r)} ${r.trim ?? ''}`.trim(),
      sub: [r.condition === 'certified' ? 'cpo' : r.condition, r.powertrain, r.dealer_city].filter(Boolean).join(' · ')
    }];
  }));
  let dropped = $derived(visible.length - points.length);

  function strips(k: MetricKey): Group[] {
    return groups.map((g) => ({
      name: g === 'certified' ? 'cpo' : g, color: colorOf(g), dim: focus != null && g !== focus,
      values: visible.filter((r) => groupOf(r) === g).flatMap((r) => {
        const v = val(r, k); return v == null ? [] : [{ v, key: r.vin, title: `${r.year ?? ''} ${modelOf(r)}` }];
      })
    }));
  }
  let table = $derived(groups.map((g) => {
    const rs = visible.filter((r) => groupOf(r) === g);
    const med = (k: MetricKey) => { const s = summarize(rs.flatMap((r) => { const v = val(r, k); return v == null ? [] : [v]; })); return s; };
    return { g, n: rs.length, price: med('price'), miles: med('miles'), dom: med('dom') };
  }));

  onMount(async () => {
    try { rows = (await api.plot()).listings; } catch (e) { error = String(e); } finally { loading = false; }
  });
</script>

<svelte:head><title>Car Search · plots</title></svelte:head>

<header class="page-head">
  <h1>▸ car-search / plots</h1>
  <a class="nav-link" href="/">← listings</a>
</header>
<p class="subtitle">compare new / cpo / used, or models within a powertrain · {visible.length} of {rows.length} active listings</p>

{#if error}<p class="error">{error}</p>{/if}
{#if loading}<p class="muted">loading…</p>{/if}

<div class="filters">
  <select bind:value={powertrain}>
    <option value="">all powertrains</option>
    <option value="HEV">hybrid (HEV)</option>
    <option value="PHEV">plug-in (PHEV)</option>
  </select>
  <div class="chips" role="group" aria-label="condition">
    {#each COND_ORDER as c}
      <button class="chip" class:on={conds.has(c)} onclick={() => (conds = toggle(conds, c))}>
        <span class="sw" style="background:{COND_COLOR[c]}"></span>{c === 'certified' ? 'cpo' : c}
      </button>
    {/each}
  </div>
  <label>color by
    <select bind:value={colorBy}>
      <option value="condition">condition</option>
      <option value="model">model</option>
      <option value="powertrain">powertrain</option>
    </select>
  </label>
  <label>x
    <select bind:value={xKey}>{#each Object.entries(METRICS) as [k, mt]}<option value={k}>{mt.label}</option>{/each}</select>
  </label>
  <label>y
    <select bind:value={yKey}>{#each Object.entries(METRICS) as [k, mt]}<option value={k}>{mt.label}</option>{/each}</select>
  </label>
</div>

<div class="models card">
  <div class="models-head">
    <span class="muted">models {selected.size ? `· ${selected.size} selected` : '· all'}</span>
    <input placeholder="find model" bind:value={modelQuery} size="14" />
    {#if selected.size}<button class="btn small" onclick={() => (selected = new Set())}>clear</button>{/if}
  </div>
  <div class="model-list">
    {#each modelList as [m, n] (m)}
      <button class="chip" class:on={selected.has(m)} onclick={() => (selected = toggle(selected, m))}>
        {#if colorBy === 'model' && modelSlots.has(m) && (selected.size === 0 || selected.has(m))}
          <span class="sw" style="background:{SERIES[modelSlots.get(m) ?? 0]}"></span>
        {/if}{m} <span class="n">{n}</span>
      </button>
    {/each}
  </div>
</div>

{#if !loading && rows.length}
  {#if groups.length >= 2}
    <div class="legend">
      {#each groups as g (g)}
        <button class="leg" class:dim={focus != null && focus !== g} onclick={() => (focus = focus === g ? null : g)}
          title="click to highlight">
          <svg width="14" height="14" viewBox="-7 -7 14 14"><path d={
            (() => { const s = shapeOf(g); return s === 'circle' ? 'M-4,0a4,4 0 1,0 8,0a4,4 0 1,0 -8,0Z' : s === 'square' ? 'M-4,-4h8v8h-8Z' : s === 'triangle' ? 'M0,-4.6L4.4,3.4L-4.4,3.4Z' : 'M0,-5L5,0L0,5L-5,0Z'; })()
          } fill={colorOf(g)} /></svg>
          {g === 'certified' ? 'cpo' : g}
        </button>
      {/each}
      {#if focus}<span class="muted">· highlighting {focus === 'certified' ? 'cpo' : focus}</span>{/if}
    </div>
  {/if}

  <section class="card">
    <div class="card-head">
      <span>{METRICS[yKey].label} vs {METRICS[xKey].label}</span>
      <span class="muted">{points.length} points{dropped ? ` · ${dropped} without ${METRICS[xKey].label}/${METRICS[yKey].label}` : ''}</span>
    </div>
    <Scatter {points} xLabel={METRICS[xKey].label} yLabel={METRICS[yKey].label} xFmt={METRICS[xKey].fmt} yFmt={METRICS[yKey].fmt} />
  </section>

  <section class="card">
    <div class="card-head"><span>distribution by {colorBy}</span><span class="muted">dots · IQR bar · median tick</span></div>
    <div class="strip-row">
      <Strips groups={strips('price')} label="price" fmt={money} />
      <Strips groups={strips('miles')} label="miles" fmt={int} />
      <Strips groups={strips('dom')} label="days on market" fmt={int} />
    </div>
  </section>

  <section class="card">
    <div class="card-head"><span>summary</span><span class="muted">medians</span></div>
    <div class="table-wrap">
      <table>
        <thead><tr><th>{colorBy}</th><th>n</th><th>price</th><th>miles</th><th>days on market</th></tr></thead>
        <tbody>
          {#each table as t (t.g)}
            <tr>
              <td><span class="sw" style="background:{colorOf(t.g)}"></span>{t.g === 'certified' ? 'cpo' : t.g}</td>
              <td>{t.n}</td>
              <td class="num">{t.price.n ? money(t.price.median) : '—'} <span class="muted">({t.price.n ? money(t.price.q1) + '–' + money(t.price.q3) : ''})</span></td>
              <td class="num">{t.miles.n ? int(t.miles.median) : '—'} <span class="muted">({t.miles.n ? int(t.miles.q1) + '–' + int(t.miles.q3) : ''})</span></td>
              <td class="num">{t.dom.n ? int(t.dom.median) : '—'} <span class="muted">({t.dom.n ? int(t.dom.q1) + '–' + int(t.dom.q3) : ''})</span></td>
            </tr>
          {/each}
        </tbody>
      </table>
    </div>
  </section>
{/if}

<style>
  .page-head { display: flex; justify-content: space-between; align-items: baseline; }
  h1 { font-size: 20px; letter-spacing: 0.5px; }
  .subtitle { color: var(--muted); margin: 4px 0 18px; font-size: 12px; }
  .nav-link { color: var(--cyan); font-size: 12px; text-decoration: none; }
  .nav-link:hover { text-decoration: underline; }
  .muted { color: var(--muted); }
  .error { color: var(--red); }
  .filters { display: flex; gap: 10px; flex-wrap: wrap; margin-bottom: 10px; align-items: center; font-size: 12px; color: var(--muted); }
  .filters label { display: flex; gap: 6px; align-items: center; }
  .filters select, .models input {
    background: var(--panel); color: var(--text); border: 1px solid var(--border); border-radius: var(--radius-sm);
    padding: 5px 8px; font-family: var(--font-mono); font-size: 12px;
  }
  .chips { display: flex; gap: 4px; }
  .chip {
    background: var(--panel); color: var(--muted); border: 1px solid var(--border); border-radius: var(--radius-sm);
    padding: 4px 8px; font-family: var(--font-mono); font-size: 11px; cursor: pointer; display: inline-flex; gap: 6px; align-items: center;
  }
  .chip:hover { border-color: var(--green-dim); }
  .chip.on { color: var(--text); border-color: var(--green-dim); background: var(--panel-2); }
  .chip .n { color: var(--muted); }
  .sw { display: inline-block; width: 8px; height: 8px; border-radius: 2px; margin-right: 6px; vertical-align: middle; }
  .chip .sw { margin-right: 0; }
  .card { background: var(--panel); border: 1px solid var(--border); border-radius: var(--radius); padding: 12px 14px; margin-bottom: 12px; }
  .card-head { display: flex; justify-content: space-between; font-size: 12px; margin-bottom: 8px; color: var(--text); }
  .models-head { display: flex; gap: 10px; align-items: center; font-size: 12px; margin-bottom: 8px; }
  .btn.small { padding: 3px 8px; font-size: 11px; }
  .model-list { display: flex; flex-wrap: wrap; gap: 4px; max-height: 96px; overflow-y: auto; }
  .legend { display: flex; flex-wrap: wrap; gap: 6px 14px; align-items: center; font-size: 12px; margin: 4px 0 10px; }
  .leg { background: none; border: 0; color: var(--text); font-family: var(--font-mono); font-size: 12px; cursor: pointer; display: inline-flex; gap: 6px; align-items: center; padding: 2px 4px; border-radius: var(--radius-sm); }
  .leg:hover { background: var(--panel-2); }
  .leg.dim { color: var(--muted); opacity: 0.6; }
  .strip-row { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 18px; }
  @media (max-width: 900px) { .strip-row { grid-template-columns: 1fr; } }
  .table-wrap { overflow-x: auto; }
  table { width: 100%; border-collapse: collapse; font-size: 12px; }
  th { text-align: left; padding: 6px 8px; color: var(--muted); border-bottom: 1px solid var(--border); font-weight: 400; }
  td { padding: 6px 8px; border-bottom: 1px solid var(--border); white-space: nowrap; }
  td.num { color: var(--amber); }
  td.num .muted { color: var(--muted); font-size: 11px; }
</style>
