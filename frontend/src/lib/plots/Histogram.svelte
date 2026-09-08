<script lang="ts">
  import { niceTicks, OTHER } from './plots';

  export interface Group { name: string; color: string; values: number[]; dim?: boolean }
  let { groups, label, fmt, mode = 'stack', height = 250 }: {
    groups: Group[]; label: string; fmt: (v: number) => string;
    mode?: 'stack' | 'share'; height?: number;
  } = $props();

  let width = $state(800);
  const m = { top: 10, right: 16, bottom: 34, left: 48 };
  let iw = $derived(Math.max(50, width - m.left - m.right));
  let ih = $derived(height - m.top - m.bottom);

  // Bins: one shared set of nice edges across every group so bars line up.
  let all = $derived(groups.flatMap((g) => g.values));
  let edges = $derived(niceTicks(Math.min(...all), Math.max(...all), 28));
  let nb = $derived(Math.max(0, edges.length - 1));
  let counts = $derived(groups.map((g) => {
    const c = new Array<number>(nb).fill(0);
    const lo = edges[0], step = edges[1] - edges[0];
    for (const v of g.values) c[Math.min(nb - 1, Math.max(0, Math.floor((v - lo) / step)))]++;
    return c;
  }));
  // Bar heights: raw counts stacked, or each group's share of its own n so a
  // 60-car group is as readable as a 900-car one.
  let vals = $derived(mode === 'share'
    ? counts.map((c, gi) => c.map((n) => (groups[gi].values.length ? (100 * n) / groups[gi].values.length : 0)))
    : counts);
  let ymax = $derived(mode === 'share'
    ? Math.max(1, ...vals.flat())
    : Math.max(1, ...Array.from({ length: nb }, (_, i) => vals.reduce((s, c) => s + c[i], 0))));
  let yt = $derived(niceTicks(0, ymax, 4));
  let ytop = $derived(yt[yt.length - 1] || 1);
  const sx = (v: number) => m.left + ((v - edges[0]) / ((edges[nb] ?? 1) - edges[0] || 1)) * iw;
  const sy = (v: number) => m.top + ih - (v / ytop) * ih;
  let bw = $derived(nb ? iw / nb : 0);
  // Label every k-th edge so ~6 fit.
  let every = $derived(Math.max(1, Math.ceil(edges.length / 8)));

  let hover = $state<number | null>(null);
  function move(ev: PointerEvent) {
    const r = (ev.currentTarget as SVGSVGElement).getBoundingClientRect();
    const i = Math.floor((ev.clientX - r.left - m.left) / bw);
    hover = i >= 0 && i < nb ? i : null;
  }
  const yfmt = (v: number) => (mode === 'share' ? `${Math.round(v)}%` : String(Math.round(v)));
</script>

<div class="hist" bind:clientWidth={width}>
  {#if all.length === 0}
    <p class="empty">no values</p>
  {:else}
    <svg {width} {height} onpointermove={move} onpointerleave={() => (hover = null)} role="img" aria-label="{label} histogram">
      {#each yt as t}
        <line x1={m.left} x2={m.left + iw} y1={sy(t)} y2={sy(t)} class="grid" />
        <text x={m.left - 6} y={sy(t)} class="tick" text-anchor="end" dominant-baseline="middle">{yfmt(t)}</text>
      {/each}
      {#if hover != null}<rect x={sx(edges[hover])} y={m.top} width={bw} height={ih} class="band" />{/if}
      {#each Array.from({ length: nb }, (_, i) => i) as i}
        {#if mode === 'stack'}
          {@const x0 = sx(edges[i]) + 1}
          {@const w = Math.max(1, bw - 2)}
          {#each groups as g, gi (g.name)}
            {@const v = vals[gi][i]}
            {@const y0 = vals.slice(0, gi).reduce((s, c) => s + c[i], 0)}
            {#if v > 0}
              <rect x={x0} y={sy(y0 + v)} width={w} height={Math.max(0, sy(y0) - sy(y0 + v) - (gi ? 2 : 0))}
                fill={g.dim ? OTHER : g.color} fill-opacity={g.dim ? 0.25 : 0.9} rx={gi === groups.length - 1 ? 2 : 0} />
            {/if}
          {/each}
        {:else}
          {@const gw = Math.max(1, (bw - 2) / Math.max(1, groups.length) - 1)}
          {#each groups as g, gi (g.name)}
            {@const v = vals[gi][i]}
            {#if v > 0}
              <rect x={sx(edges[i]) + 1 + gi * (gw + 1)} y={sy(v)} width={gw} height={Math.max(0, sy(0) - sy(v))}
                fill={g.dim ? OTHER : g.color} fill-opacity={g.dim ? 0.25 : 0.9} rx="1.5" />
            {/if}
          {/each}
        {/if}
      {/each}
      <line x1={m.left} x2={m.left + iw} y1={sy(0)} y2={sy(0)} class="axis" />
      {#each edges as e, i}
        {#if i % every === 0}
          <text x={sx(e)} y={m.top + ih + 16} class="tick" text-anchor="middle">{fmt(e)}</text>
        {/if}
      {/each}
      <text x={m.left + iw / 2} y={height - 4} class="label" text-anchor="middle">{label}</text>
    </svg>
    {#if hover != null}
      {@const left = sx(edges[hover]) + bw / 2}
      <div class="tip" style="left:{Math.min(left, width - 230)}px; top:{m.top}px">
        <div class="range">{fmt(edges[hover])} – {fmt(edges[hover + 1])}</div>
        {#each groups as g, gi (g.name)}
          <div class="row">
            <span class="key" style="background:{g.dim ? OTHER : g.color}"></span>
            <span class="v">{mode === 'share' ? `${vals[gi][hover].toFixed(1)}%` : counts[gi][hover]}</span>
            <span class="n">{g.name}{mode === 'share' ? ` (${counts[gi][hover]})` : ''}</span>
          </div>
        {/each}
      </div>
    {/if}
  {/if}
</div>

<style>
  .hist { position: relative; width: 100%; }
  svg { display: block; touch-action: none; }
  .grid, .axis { stroke: var(--border); stroke-width: 1; }
  .band { fill: var(--panel-2); }
  .tick { fill: var(--muted); font-size: 10px; font-family: var(--font-mono); }
  .label { fill: var(--muted); font-size: 11px; font-family: var(--font-mono); }
  .empty { color: var(--muted); font-size: 12px; padding: 30px 0; text-align: center; }
  .tip {
    position: absolute; pointer-events: none; background: var(--panel-2); border: 1px solid var(--border);
    border-radius: var(--radius-sm); padding: 6px 9px; font-size: 11px; white-space: nowrap; z-index: 2;
  }
  .range { color: var(--muted); margin-bottom: 3px; }
  .row { display: flex; gap: 6px; align-items: center; }
  .key { display: inline-block; width: 10px; height: 2px; border-radius: 1px; }
  .v { color: var(--text); font-weight: 500; min-width: 3ch; text-align: right; }
  .n { color: var(--muted); }
</style>
