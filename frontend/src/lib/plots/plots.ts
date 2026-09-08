// Shared pieces for the plots page: the validated categorical palette, scales,
// tick generation, summary stats and marker shapes.
//
// Palette: the dataviz reference dark palette, re-validated against this app's
// panel surface (#11150F) on 2026-09-08 — all eight slots pass the lightness
// band, chroma floor, CVD separation and contrast checks; the first three pass
// with every pair compared, which is what a scatter needs. The app's own accent
// tokens (--green/--amber/--cyan) are too light for marks on this surface and
// fail the colorblind checks, so they stay on text and badges.
export const SERIES = [
	'#3987e5', '#d95926', '#199e70', '#c98500', '#d55181', '#008300', '#9085e9', '#e66767'
];
export const OTHER = '#5E6B5E'; // --muted: the "everything else" / de-emphasis gray
export const MAX_SLOTS = SERIES.length;

// Color follows the entity: these never change with filtering.
export const COND_COLOR: Record<string, string> = {
	new: SERIES[0], certified: SERIES[1], used: SERIES[2]
};
export const COND_ORDER = ['new', 'certified', 'used'];
export const PT_COLOR: Record<string, string> = { PHEV: SERIES[0], HEV: SERIES[2] };
export const PT_ORDER = ['PHEV', 'HEV'];

// Composite encoding for many-series scatters: hue × shape, so slots 5–8 are
// told apart by outline as well as color.
export const SHAPES = ['circle', 'square', 'triangle', 'diamond'] as const;
export type Shape = (typeof SHAPES)[number];
export const shapeFor = (slot: number): Shape => SHAPES[slot % SHAPES.length];

export function shapePath(shape: Shape, cx: number, cy: number, r: number): string {
	switch (shape) {
		case 'square':
			return `M${cx - r},${cy - r}h${2 * r}v${2 * r}h${-2 * r}Z`;
		case 'triangle':
			return `M${cx},${cy - r * 1.15}L${cx + r * 1.1},${cy + r * 0.85}L${cx - r * 1.1},${cy + r * 0.85}Z`;
		case 'diamond':
			return `M${cx},${cy - r * 1.25}L${cx + r * 1.25},${cy}L${cx},${cy + r * 1.25}L${cx - r * 1.25},${cy}Z`;
		default:
			return `M${cx - r},${cy}a${r},${r} 0 1,0 ${2 * r},0a${r},${r} 0 1,0 ${-2 * r},0Z`;
	}
}

export const money = (v: number) => '$' + Math.round(v).toLocaleString();
export const int = (v: number) => Math.round(v).toLocaleString();

export const METRICS = {
	price: { label: 'price', fmt: money },
	miles: { label: 'miles', fmt: int },
	dom: { label: 'days on market', fmt: int },
	year: { label: 'model year', fmt: (v: number) => String(Math.round(v)) }
} as const;
export type MetricKey = keyof typeof METRICS;

/** d3-style "nice" ticks: ~n evenly spaced round numbers covering [lo, hi]. */
export function niceTicks(lo: number, hi: number, n = 5): number[] {
	if (!isFinite(lo) || !isFinite(hi)) return [];
	if (lo === hi) { lo -= 1; hi += 1; }
	const span = hi - lo;
	const raw = span / Math.max(1, n);
	const mag = Math.pow(10, Math.floor(Math.log10(raw)));
	const norm = raw / mag;
	const step = (norm >= 5 ? 10 : norm >= 2 ? 5 : norm >= 1 ? 2 : 1) * mag;
	const start = Math.floor(lo / step) * step;
	const end = Math.ceil(hi / step) * step;
	const out: number[] = [];
	for (let v = start; v <= end + step / 2; v += step) out.push(+v.toFixed(10));
	return out;
}

export function quantile(sorted: number[], q: number): number {
	if (!sorted.length) return NaN;
	const pos = (sorted.length - 1) * q;
	const lo = Math.floor(pos), hi = Math.ceil(pos);
	return sorted[lo] + (sorted[hi] - sorted[lo]) * (pos - lo);
}

export interface Summary { n: number; median: number; q1: number; q3: number; min: number; max: number }
export function summarize(values: number[]): Summary {
	const s = [...values].sort((a, b) => a - b);
	return {
		n: s.length, median: quantile(s, 0.5), q1: quantile(s, 0.25), q3: quantile(s, 0.75),
		min: s[0] ?? NaN, max: s[s.length - 1] ?? NaN
	};
}

/** Deterministic 0..1 jitter from a string, so dots don't jump on re-render. */
export function jitter(key: string): number {
	let h = 2166136261;
	for (let i = 0; i < key.length; i++) { h ^= key.charCodeAt(i); h = Math.imul(h, 16777619); }
	return ((h >>> 0) % 10000) / 10000;
}
