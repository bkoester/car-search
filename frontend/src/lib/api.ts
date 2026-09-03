// Thin client for the car-search API. Auth is handled by the browser's basic
// auth prompt (shared app-suite password) — no tokens here.

const BASE = '/api';

export interface Listing {
	vin: string;
	year: number | null;
	make: string | null;
	model: string | null;
	trim: string | null;
	powertrain: 'HEV' | 'PHEV' | null;
	body_type: string | null;
	price: number | null;
	miles: number | null;
	exterior_color: string | null;
	features: string[];
	dealer_name: string | null;
	dealer_city: string | null;
	dealer_state: string | null;
	latitude: number | null;
	longitude: number | null;
	distance_mi: number | null;
	source: string | null;
	listing_url: string | null;
	photo_url: string | null;
	seller_type: string | null;
	first_seen: string;
	last_seen: string;
	active: number;
	nhtsa_overall: string | null;
	complaints: number | null;
	recalls: number | null;
	epa_combined_mpg: number | null;
	epa_type: string | null;
	epa_electric_range: number | null;
	carfax_1_owner: number | null;
	carfax_clean_title: number | null;
	dom: number | null;
}

export interface HistoryStint {
	first: string;
	last: string;
	price: number | null;
	miles: number | null;
	seller: string | null;
	city: string | null;
	state: string | null;
	type: string | null;
}

export interface ModelStat {
	model: string;
	powertrain: string;
	n: number;
	min_price: number;
	avg_price: number;
	max_price: number;
	avg_miles: number;
}

export interface Stats {
	active: number;
	hev: number;
	phev: number;
	new_7d: number;
	price_changes_7d: number;
	models: ModelStat[];
	last_refresh: Record<string, unknown> | null;
	api_calls_month: number;
	api_budget: number;
}

async function get<T>(path: string): Promise<T> {
	const r = await fetch(BASE + path);
	if (!r.ok) throw new Error(`${r.status} on ${path}`);
	return r.json();
}

export const api = {
	stats: () => get<Stats>('/stats'),
	listings: (qs: string) => get<{ count: number; listings: Listing[] }>(`/listings?${qs}`),
	vinHistory: (vin: string) =>
		get<{ vin: string; cached: boolean; stints: HistoryStint[] }>(`/vin-history/${vin}`),
	history: (vin: string) => get<{ history: { seen_at: string; price: number }[] }>(`/history/${vin}`),
	startRefresh: () => fetch(`${BASE}/refresh`, { method: 'POST' }).then((r) => r.json()),
	refreshStatus: () =>
		get<{ running: boolean; last_result: Record<string, unknown> | null; last_error: string | null }>('/refresh')
};
