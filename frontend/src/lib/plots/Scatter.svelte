<script lang="ts">
  import { niceTicks, shapePath, OTHER, type Shape } from './plots';

  export interface Pt {
    x: number; y: number; color: string; shape: Shape; group: string;
    title: string; sub: string; key: string; dim?: boolean;
  }
  let { points, xLabel, yLabel, xFmt, yFmt, height = 380 }: {
    points: Pt[]; xLabel: string; yLabel: string;
    xFmt: (v: number) => string; yFmt: (v: number) => string; height?: number;
  } = $props();

  let width = $state(800);
  const m = { top: 12, right: 18, bottom: 40, left: 68 };
  let iw = $derived(Math.max(50, width - m.left - m.right));
  let ih = $derived(height - m.top - m.bottom);

  let xt = $derived(niceTicks(Math.min(...points.map((p) => p.x)), Math.max(...points.map((p) => p.x)), 6));
  let yt = $derived(niceTicks(Math.min(...points.map((p) => p.y)), Math.max(...points.map((p) => p.y)), 5));
  let xd = $derived([xt[0] ?? 0, xt[xt.length - 1] ?? 1]);
  let yd = $derived([yt[0] ?? 0, yt[yt.length - 1] ?? 1]);
  const sx = (v: number) => m.left + ((v - xd[0]) / (xd[1] - xd[0] || 1)) * iw;
  const sy = (v: number) => m.top + ih - ((v - yd[0]) / (yd[1] - yd[0] || 1)) * ih;

  // Nearest-point hover: the pointer only has to be closest, within 24px.
  let hover = $state<Pt | null>(null);
  let tip = $state({ x: 0, y: 0 });
  function move(ev: PointerEvent) {
    const el = ev.currentTarget as SVGSVGElement;
    const r = el.getBoundingClientRect();
    const px = ev.clientX - r.left, py = ev.clientY - r.top;
    let best: Pt | null = null, bd = 24 * 24;
    for (const p of points) {
      const dx = sx(p.x) - px, dy = sy(p.y) - py, d = dx * dx + dy * dy;
      if (d < bd) { bd = d; best = p; }
    }
    hover = best;
    if (best) tip = { x: sx(best.x), y: sy(best.y) };
  }
  let tipLeft = $derived(tip.x > width - 220);
</script>

<div class="chart" bind:clientWidth={width}>
  {#if points.length === 0}
    <p class="empty">no listings match</p>
  {:else}
    <svg {width} {height} onpointermove={move} onpointerleave={() => (hover = null)} role="img" aria-label="{yLabel} vs {xLabel}">
      {#each yt as t}
        <line x1={m.left} x2={m.left + iw} y1={sy(t)} y2={sy(t)} class="grid" />
        <text x={m.left - 8} y={sy(t)} class="tick" text-anchor="end" dominant-baseline="middle">{yFmt(t)}</text>
      {/each}
      {#each xt as t}
        <text x={sx(t)} y={m.top + ih + 16} class="tick" text-anchor="middle">{xFmt(t)}</text>
      {/each}
      <line x1={m.left} x2={m.left + iw} y1={m.top + ih} y2={m.top + ih} class="axis" />
      <line x1={m.left} x2={m.left} y1={m.top} y2={m.top + ih} class="axis" />
      <text x={m.left + iw / 2} y={height - 6} class="label" text-anchor="middle">{xLabel}</text>
      <text transform="rotate(-90)" x={-(m.top + ih / 2)} y={14} class="label" text-anchor="middle">{yLabel}</text>
      {#each points as p (p.key)}
        {#if p.dim}
          <path d={shapePath(p.shape, sx(p.x), sy(p.y), 3.5)} fill={OTHER} fill-opacity="0.25" />
        {/if}
      {/each}
      {#each points as p (p.key)}
        {#if !p.dim}
          <path d={shapePath(p.shape, sx(p.x), sy(p.y), hover === p ? 6 : 4)}
            fill={p.color} fill-opacity={hover === p ? 1 : 0.78} stroke="var(--panel)" stroke-width="1.5" />
        {/if}
      {/each}
    </svg>
    {#if hover}
      <div class="tip" style="left:{tipLeft ? tip.x - 12 : tip.x + 12}px; top:{tip.y - 10}px; transform:{tipLeft ? 'translateX(-100%)' : 'none'}">
        <div class="tip-val"><span class="key" style="background:{hover.color}"></span>{yFmt(hover.y)} · {xFmt(hover.x)}</div>
        <div class="tip-title">{hover.title}</div>
        <div class="tip-sub">{hover.sub}</div>
      </div>
    {/if}
  {/if}
</div>

<style>
  .chart { position: relative; width: 100%; }
  svg { display: block; touch-action: none; }
  .grid { stroke: var(--border); stroke-width: 1; }
  .axis { stroke: var(--border); stroke-width: 1; }
  .tick { fill: var(--muted); font-size: 10px; font-family: var(--font-mono); }
  .label { fill: var(--muted); font-size: 11px; font-family: var(--font-mono); }
  .empty { color: var(--muted); font-size: 12px; padding: 40px 0; text-align: center; }
  .tip {
    position: absolute; pointer-events: none; background: var(--panel-2); border: 1px solid var(--border);
    border-radius: var(--radius-sm); padding: 6px 9px; font-size: 11px; white-space: nowrap; z-index: 2;
  }
  .tip-val { color: var(--text); font-weight: 500; display: flex; align-items: center; gap: 6px; }
  .tip-title { color: var(--text); margin-top: 2px; }
  .tip-sub { color: var(--muted); }
  .key { display: inline-block; width: 10px; height: 2px; border-radius: 1px; }
</style>
