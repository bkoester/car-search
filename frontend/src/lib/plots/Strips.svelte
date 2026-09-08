<script lang="ts">
  import { niceTicks, summarize, jitter, OTHER, type Summary } from './plots';

  export interface Group { name: string; color: string; values: { v: number; key: string; title: string }[]; dim?: boolean }
  let { groups, label, fmt }: { groups: Group[]; label: string; fmt: (v: number) => string } = $props();

  let width = $state(400);
  const row = 30, m = { top: 8, right: 70, bottom: 28, left: 104 };
  const short = (s: string) => (s.length > 14 ? s.slice(0, 13) + '…' : s);
  let height = $derived(m.top + groups.length * row + m.bottom);
  let iw = $derived(Math.max(40, width - m.left - m.right));
  let all = $derived(groups.flatMap((g) => g.values.map((d) => d.v)));
  let xt = $derived(niceTicks(Math.min(...all), Math.max(...all), 4));
  let xd = $derived([xt[0] ?? 0, xt[xt.length - 1] ?? 1]);
  const sx = (v: number) => m.left + ((v - xd[0]) / (xd[1] - xd[0] || 1)) * iw;
  const cy = (i: number) => m.top + i * row + row / 2;
  let stats = $derived(groups.map((g) => summarize(g.values.map((d) => d.v))));

  let hoverRow = $state<number | null>(null);
  let hoverDot = $state<{ title: string; v: number; x: number; y: number } | null>(null);
  function move(ev: PointerEvent) {
    const r = (ev.currentTarget as SVGSVGElement).getBoundingClientRect();
    const px = ev.clientX - r.left, py = ev.clientY - r.top;
    const i = Math.floor((py - m.top) / row);
    hoverRow = i >= 0 && i < groups.length ? i : null;
    hoverDot = null;
    if (hoverRow == null) return;
    let bd = 12 * 12;
    for (const d of groups[hoverRow].values) {
      const x = sx(d.v), y = cy(hoverRow) + (jitter(d.key) - 0.5) * 16;
      const dd = (x - px) ** 2 + (y - py) ** 2;
      if (dd < bd) { bd = dd; hoverDot = { title: d.title, v: d.v, x, y }; }
    }
  }
  const fmtS = (s: Summary) => `n ${s.n} · median ${fmt(s.median)} · IQR ${fmt(s.q1)}–${fmt(s.q3)}`;
</script>

<div class="strips" bind:clientWidth={width}>
  <div class="title">{label}</div>
  {#if all.length === 0}
    <p class="empty">no values</p>
  {:else}
    <svg {width} {height} onpointermove={move} onpointerleave={() => { hoverRow = null; hoverDot = null; }} role="img" aria-label="{label} by group">
      {#each xt as t}
        <line x1={sx(t)} x2={sx(t)} y1={m.top} y2={m.top + groups.length * row} class="grid" />
        <text x={sx(t)} y={height - 8} class="tick" text-anchor="middle">{fmt(t)}</text>
      {/each}
      {#each groups as g, i (g.name)}
        {@const s = stats[i]}
        {@const c = g.dim ? OTHER : g.color}
        {#if hoverRow === i}<rect x={0} y={m.top + i * row} width={width} height={row} class="band" />{/if}
        {#each g.values as d (d.key)}
          <circle cx={sx(d.v)} cy={cy(i) + (jitter(d.key) - 0.5) * 16} r="3" fill={c} fill-opacity={g.dim ? 0.2 : 0.45} />
        {/each}
        {#if s.n > 1}
          <rect x={sx(s.q1)} y={cy(i) - 3} width={Math.max(1, sx(s.q3) - sx(s.q1))} height="6" fill={c} fill-opacity={g.dim ? 0.2 : 0.35} rx="1" />
          <line x1={sx(s.median)} x2={sx(s.median)} y1={cy(i) - 11} y2={cy(i) + 11} stroke={c} stroke-width="2" />
        {/if}
        <text x={m.left - 8} y={cy(i)} class="row-label" text-anchor="end" dominant-baseline="middle">{short(g.name)}</text>
        <text x={width - 4} y={cy(i)} class="median" text-anchor="end" dominant-baseline="middle">{s.n ? fmt(s.median) : '—'}</text>
      {/each}
    </svg>
    {#if hoverDot}
      <div class="tip" style="left:{Math.min(hoverDot.x + 10, width - 200)}px; top:{hoverDot.y - 34}px">
        <span class="v">{fmt(hoverDot.v)}</span> {hoverDot.title}
      </div>
    {:else if hoverRow != null}
      <div class="tip" style="left:{m.left}px; top:{m.top + hoverRow * row - 26}px">
        <span class="v">{groups[hoverRow].name}</span> {fmtS(stats[hoverRow])}
      </div>
    {/if}
  {/if}
</div>

<style>
  .strips { position: relative; width: 100%; }
  .title { color: var(--muted); font-size: 11px; margin-bottom: 2px; }
  svg { display: block; touch-action: none; }
  .grid { stroke: var(--border); stroke-width: 1; }
  .band { fill: var(--panel-2); }
  .tick, .row-label { fill: var(--muted); font-size: 10px; font-family: var(--font-mono); }
  .median { fill: var(--text); font-size: 10px; font-family: var(--font-mono); }
  .empty { color: var(--muted); font-size: 12px; padding: 20px 0; text-align: center; }
  .tip {
    position: absolute; pointer-events: none; background: var(--panel-2); border: 1px solid var(--border);
    border-radius: var(--radius-sm); padding: 4px 8px; font-size: 11px; color: var(--muted); white-space: nowrap; z-index: 2;
  }
  .tip .v { color: var(--text); font-weight: 500; }
</style>
