// Thin client for the car-search API. Auth is handled by the browser's basic
// auth prompt (shared app-suite password) — no tokens here.

const BASE = '/api';

export interface Listing {
	vin: string;
	year: number | null;
	make: string | null;
	model: string | null;
	family: string | null;         // model without the powertrain suffix (Prius Prime -> Prius)
	trim: string | null;
	powertrain: 'HEV' | 'PHEV' | null;
	body_type: string | null;
	condition: 'new' | 'certified' | 'used' | null;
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
	epa_charge240: number | null;   // hours to full at 240 V (EPA), plug-ins only
	epa_charge120: number | null;
	carfax_1_owner: number | null;
	carfax_clean_title: number | null;
	dom: number | null;
	tsb_n: number;          // NHTSA manufacturer communications for this make/model/year
	tsb_flagged: number;    // ...of which touch the coolant loop, HV battery, or a warranty extension
	starred: number;        // Ben's star (marks table)
	compare: number;        // in the shortlist to be ranked
	ruled_out: number;      // looked at and rejected (struck through)
	rental: number;         // ex-rental, flagged by hand
	note: string | null;
	view_count: number;
	last_viewed: string | null;
}

export interface Mark {
	vin: string; starred: number; compare: number; ruled_out: number; rental: number; note: string | null; view_count: number;
	first_viewed: string | null; last_viewed: string | null; updated_at: string;
}

/** Claude Code web-research dossier per model-year + latest job state. */
export interface Research {
	year: number; make: string; model_key: string;
	dossier: { markdown: string; sources: string[]; model: string | null; cost_usd: number | null; num_turns: number | null; duration_ms: number | null; created_at: string } | null;
	job: { id: number; status: 'queued' | 'running' | 'done' | 'failed' | 'fresh'; requested_at: string; started_at: string | null; finished_at: string | null; error: string | null } | null;
}

/** One NHTSA manufacturer communication (TSB / campaign / warranty extension). */
export interface Bulletin {
	nhtsa_id: number | null;
	tsb_id: string;
	comm_type: string;
	models: string[];           // NHTSA model variants this document covers (NIRO, NIRO PHEV, ...)
	year: number | null;
	components: string[];
	summary: string;
	comm_date: string | null;   // YYYYMMDD
	pdf_url: string;
	coolant_loop: number;
	hv_battery: number;
	warranty: number;
}

/** Shortlist ranking of the starred cars — see shortlist.py. */
export interface Shortlist {
	prefs: string;
	vins: string[];
	cars: { vin: string; year: number | null; make: string | null; model: string | null; trim: string | null; price: number | null; miles: number | null; active: number; distance_mi: number | null }[];
	readiness: { vin: string; digest: boolean; dossier: boolean; research: string | null }[];
	job: { id: number; status: 'preparing' | 'queued' | 'running' | 'done' | 'failed'; vins: string[]; requested_at: string; started_at: string | null; finished_at: string | null; error: string | null } | null;
	ranking: { id: number; job_id: number; vins: string[]; prefs: string; markdown: string; model: string | null; cost_usd: number | null; num_turns: number | null; duration_ms: number | null; created_at: string } | null;
}

/** NHTSA complaint digest for a model-year — see complaints.py. */
export interface ComplaintDigest {
	year: number; make: string; model_key: string;
	n: number;
	models: string[];
	components: [string, number][];
	safety: { crash: number; fire: number; injuries: number; deaths: number };
	summary_md: string | null;
	model_id: string | null;
	fetched_at: string;
	recent: { odi_number: number; nhtsa_model: string; components: string; summary: string; date_incident: string; crash: number; fire: number }[];
}

/** A car that dropped out of the feed — see /api/removed. */
export interface Removed {
	vin: string; year: number | null; make: string | null; model: string | null; trim: string | null;
	powertrain: 'HEV' | 'PHEV' | null; condition: string | null; price: number | null; miles: number | null;
	dealer_name: string | null; dealer_city: string | null; distance_mi: number | null; listing_url: string | null;
	seller_type: string | null; source: string | null;
	first_seen: string; last_seen: string; dom: number | null; days_tracked: number;
	first_price: number | null; price_points: number; starred: number; compare: number; ruled_out: number; rental: number; note: string | null; view_count: number;
}

/** IIHS-HLDI insurance losses for a model, % vs the all-vehicle average — see hldi.py. */
export interface Hldi {
	vehicle: string; span: string; class_name: string; size_name: string;
	all_pct: number | null; collision_pct: number | null; property_damage_pct: number | null; comprehensive_pct: number | null;
	pip_pct: number | null; med_pay_pct: number | null; bodily_injury_pct: number | null;
	grades: Record<string, string | null>; fetched_at: string;
}

/** Curated per-make reference: what to ask a dealer, and the warranty terms. */
export interface Reference {
	make: string;
	maintenance: { item: string; interval: string; ask: string; source?: string }[];
	warranty: Record<string, string>;
	sources: { label: string; url: string }[];
	notes: string[];
}

/** Compact row for the plots page — see /api/plot. */
export interface PlotRow {
	vin: string;
	year: number | null;
	make: string | null;
	model: string | null;
	trim: string | null;
	powertrain: 'HEV' | 'PHEV' | null;
	condition: 'new' | 'certified' | 'used' | null;
	price: number | null;
	miles: number | null;
	dom: number | null;
	dealer_city: string | null;
	listing_url: string | null;
}

export interface TitleReport {
	vin: string;
	cached: boolean;
	fetched_at: string;
	clean: boolean;
	flags: string[];
	titles: Record<string, string | number | boolean>[];
	accidents: Record<string, string>[];
	thefts: Record<string, string>[];
	jsi: Record<string, string>[];
	salvage: Record<string, string>[];
	report_id: string | null;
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
	model: string;                 // make + model family (one row per family + powertrain)
	powertrain: string;
	n: number;
	min_price: number;
	avg_price: number;
	max_price: number;
	avg_miles: number;
}

export interface Stats {
	vinaudit_used: number;
	vinaudit_budget: number;
	vinaudit_configured: boolean;
	active: number;
	hev: number;
	phev: number;
	new_cars: number;
	certified: number;
	used: number;
	private: number;        // active private-seller (FSBO) ads
	new_7d: number;
	starred: number;
	compare: number;
	removed_30d: number;
	price_changes_7d: number;
	models: ModelStat[];
	last_refresh: { note?: string | null; started_at?: string; finished_at?: string | null; calls_used?: number | null; [k: string]: unknown } | null;
	last_full_refresh: { at: string; calls_used: number | null; listings_seen: number | null; new_active: number } | null;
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
	plot: () => get<{ count: number; listings: PlotRow[] }>('/plot'),
	removed: (qs: string) => get<{ count: number; total: number; days: number; listings: Removed[] }>(`/removed?${qs}`),
	bulletins: (vin: string) =>
		get<{ vin: string; count: number; fetched_at: string | null; bulletins: Bulletin[] }>(`/bulletins/${vin}`),
	reference: (vin: string) => get<Reference>(`/reference/${vin}`),
	hldi: async (vin: string) => {
		const r = await fetch(`${BASE}/hldi/${vin}`);
		if (r.status === 404) return null;
		if (!r.ok) throw new Error(`${r.status}`);
		return r.json() as Promise<Hldi>;
	},
	setMark: async (vin: string, body: { starred?: boolean; compare?: boolean; ruled_out?: boolean; rental?: boolean; note?: string }) => {
		const r = await fetch(`${BASE}/marks/${vin}`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
		if (!r.ok) throw new Error(`${r.status}`);
		return r.json() as Promise<Mark>;
	},
	markViewed: (vin: string) => fetch(`${BASE}/marks/${vin}/viewed`, { method: 'POST' }).then((r) => r.json() as Promise<Mark>),
	shortlist: () => get<Shortlist>('/shortlist'),
	selectShortlist: (body: { add_starred?: boolean; clear?: boolean; vins?: string[]; on?: boolean }) =>
		fetch(`${BASE}/shortlist/select`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }).then((r) => r.json() as Promise<Shortlist>),
	rankShortlist: async (password: string, prefs: string) => {
		const r = await fetch(`${BASE}/shortlist/rank`, {
			method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ password, prefs })
		});
		if (r.status === 403) throw new Error('wrong-password');
		if (r.status === 503) throw new Error('not-configured');
		if (!r.ok) throw new Error(await r.text());
		return r.json() as Promise<Shortlist>;
	},
	research: (vin: string) => get<Research>(`/research/${vin}`),
	requestResearch: async (vin: string, password: string, force = false) => {
		const r = await fetch(`${BASE}/research/${vin}${force ? '?force=true' : ''}`, {
			method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ password })
		});
		if (r.status === 403) throw new Error('wrong-password');
		if (r.status === 503) throw new Error('not-configured');
		if (!r.ok) throw new Error(await r.text());
		return r.json() as Promise<Research>;
	},
	digestComplaints: async (vin: string, password: string) => {
		const r = await fetch(`${BASE}/complaints/${vin}/digest`, {
			method: 'POST',
			headers: { 'Content-Type': 'application/json' },
			body: JSON.stringify({ password })
		});
		if (r.status === 403) throw new Error('wrong-password');
		if (r.status === 503) throw new Error('not-configured');
		if (!r.ok) throw new Error(await r.text());
		return r.json() as Promise<ComplaintDigest>;
	},
	complaints: async (vin: string) => {
		const r = await fetch(`${BASE}/complaints/${vin}`);
		if (r.status === 404) return null;
		if (!r.ok) throw new Error(`${r.status}`);
		return r.json() as Promise<ComplaintDigest>;
	},
	titleCheck: async (vin: string) => {
		const r = await fetch(`/api/title-check/${vin}`);
		if (r.status === 501) throw new Error('not-configured');
		if (r.status === 503) throw new Error('budget');
		if (!r.ok) throw new Error(`${r.status}`);
		return r.json() as Promise<TitleReport>;
	},
	vinHistory: (vin: string) =>
		get<{ vin: string; cached: boolean; stints: HistoryStint[] }>(`/vin-history/${vin}`),
	history: (vin: string) => get<{ history: { seen_at: string; price: number }[] }>(`/history/${vin}`),
	startRefresh: async (password: string, includeNew = false, scope: 'camry-prius' | null = null) => {
		const r = await fetch(`${BASE}/refresh`, {
			method: 'POST',
			headers: { 'Content-Type': 'application/json' },
			body: JSON.stringify({ password, include_new: includeNew, scope })
		});
		if (r.status === 403) throw new Error('wrong-password');
		return r.json();
	},
	refreshStatus: () =>
		get<{ running: boolean; last_result: Record<string, unknown> | null; last_error: string | null }>('/refresh')
};
