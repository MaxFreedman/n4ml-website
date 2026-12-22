import { useCallback, useEffect, useMemo, useState } from "react";
import "./wrtc2030.css";

type WrtcEvent = {
  id: string;
  name: string;
  short_name?: string;
  date: string;
  max_points: number;
  source_3830_url?: string;
  source_sponsor_url?: string;
  score_counts?: Record<string, number>;
};

type QualificationArea = {
  code: string;
  name: string;
  slots: number;
};

type Rules = {
  title: string;
  cycle: string;
  standard_best_n: number;
  standard_max_multi_op: number;
  standard_max_out_of_area: number;
  youth_best_n: number;
  youth_max_out_of_area: number;
  youth_slots: number;
  youth_min_birth_year: number;
  events: WrtcEvent[];
  qualification_areas: QualificationArea[];
  notes?: string[];
};

type EventScore = {
  event_id: string;
  event_name: string;
  callsign: string;
  qa: string;
  source: string;
  category: string;
  raw_score: number;
  source_url: string;
  wrtc_points: number;
  weighting_factor: number;
  is_multi_op: boolean;
  is_out_of_area: boolean;
  is_void: boolean;
};

type OperatorStanding = {
  operator_call: string;
  home_qa: string;
  events_entered: number;
  events_counted: number;
  total_points: number;
  youth_events_counted: number;
  youth_total_points: number;
  is_youth: boolean;
  youth_reason: string;
  youth_name: string;
  birth_year: number | null;
  standard_qualifier: boolean;
  dxcc_limited: boolean;
  youth_qualifier: boolean;
  youth_rank?: number;
  youth_gap_to_cutoff?: number;
  qa_rank: number | null;
  qa_slots: number;
  gap_to_cutoff: number | null;
  counted_events: EventScore[];
  all_events: EventScore[];
};

type QaSummary = {
  code: string;
  name: string;
  slots: number;
  operator_count: number;
  cutoff_points: number | null;
  leader_call: string | null;
  leader_points: number | null;
};

type StandingsResponse = {
  page: number;
  pages: number;
  page_size: number;
  matching_operators: number;
  operators: OperatorStanding[];
  qa_summaries: QaSummary[];
  youth_qualifiers: OperatorStanding[];
  youth_candidates_count: number;
  youth_cutoff_points: number | null;
  total_operators: number;
  total_scores: number;
  source_mode: string;
};

type YouthEntry = {
  callsign: string;
  name: string;
  birth_year: number | null;
  home_qa: string;
  eligible: number;
  source: string;
  notes: string;
  updated_at?: string;
};

type ProjectedEvent = {
  event_id: string;
  qa: string;
  power: "HIGH" | "LOW" | "QRP";
  is_assisted: boolean;
  is_multi_op: boolean;
  mode: "percent" | "raw";
  percent_of_leader: number;
  raw_score: string;
};

type TimelinePoint = {
  event_id: string;
  event_name: string;
  date: string;
  event_points: number | null;
  cumulative_total: number;
  cumulative_youth_total: number;
  events_counted: number;
  simulated: boolean;
};

type SimulationResult = {
  operator_call: string;
  home_qa: string;
  baseline: OperatorStanding | null;
  simulated: OperatorStanding | null;
  delta_points: number;
  delta_rank: number | null;
  qa_peers: OperatorStanding[];
  timeline: TimelinePoint[];
  youth_cutoff_points: number | null;
};

type FetchRun = {
  id: number;
  event_id: string;
  source: string;
  status: string;
  records_count: number;
  url: string;
  message: string;
  fetched_at: string;
};

type StatusResponse = {
  refresh_running: boolean;
  score_counts: Record<string, Record<string, number>>;
  recent_runs: FetchRun[];
  youth_count: number;
};

type Tab = "standings" | "simulator" | "youth" | "sources";

const API_BASE = "/api/wrtc2030";

async function apiJson<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers ?? {}),
    },
  });
  const payload = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error((payload as { error?: string }).error || `Request failed (HTTP ${response.status})`);
  }
  return payload as T;
}

function TimelineChart({ timeline }: { timeline: TimelinePoint[] }) {
  const width = 760;
  const height = 240;
  const pad = { top: 20, right: 20, bottom: 34, left: 52 };
  const innerW = width - pad.left - pad.right;
  const innerH = height - pad.top - pad.bottom;

  const maxY = Math.max(
    1000,
    ...timeline.map((p) => Math.max(p.cumulative_total, p.cumulative_youth_total)),
  );
  const xFor = (i: number) =>
    pad.left + (timeline.length > 1 ? (i / (timeline.length - 1)) * innerW : innerW / 2);
  const yFor = (val: number) => pad.top + innerH - (val / maxY) * innerH;

  const stdPath = timeline
    .map((p, i) => `${i === 0 ? "M" : "L"} ${xFor(i).toFixed(1)} ${yFor(p.cumulative_total).toFixed(1)}`)
    .join(" ");
  const youthPath = timeline
    .map((p, i) => `${i === 0 ? "M" : "L"} ${xFor(i).toFixed(1)} ${yFor(p.cumulative_youth_total).toFixed(1)}`)
    .join(" ");

  const ticks = [0, 0.25, 0.5, 0.75, 1].map((f) => Math.round(maxY * f));

  return (
    <div>
      <svg className="wrtc-chart" viewBox={`0 0 ${width} ${height}`} role="img" aria-label="Cumulative WRTC 2030 score progression">
        {ticks.map((tick) => {
          const y = yFor(tick);
          return (
            <g key={tick}>
              <line x1={pad.left} y1={y} x2={width - pad.right} y2={y} stroke="#e7e4da" strokeWidth="1" />
              <text x={pad.left - 8} y={y + 4} textAnchor="end" fontSize="10" fill="var(--w-muted)">
                {tick.toLocaleString()}
              </text>
            </g>
          );
        })}
        <path d={stdPath} fill="none" stroke="var(--w-accent)" strokeWidth="2.5" />
        <path d={youthPath} fill="none" stroke="var(--w-teal)" strokeWidth="2" strokeDasharray="5 4" />
        {timeline.map((p, i) => {
          if (p.event_points === null && !p.simulated) return null;
          return (
            <circle
              key={p.event_id}
              cx={xFor(i)}
              cy={yFor(p.cumulative_total)}
              r={p.simulated ? 5 : 3.5}
              fill={p.simulated ? "var(--w-navy)" : "var(--w-accent)"}
              stroke="#fff"
              strokeWidth="1.2"
            >
              <title>
                {`${p.event_name} (${p.date}): ${p.event_points ?? 0} pts${p.simulated ? " [simulated]" : ""} · Total ${p.cumulative_total.toLocaleString()}`}
              </title>
            </circle>
          );
        })}
        {timeline.map((p, i) => {
          if (i !== 0 && i !== timeline.length - 1 && i % 4 !== 0) return null;
          return (
            <text
              key={`lbl-${p.event_id}`}
              x={xFor(i)}
              y={height - 10}
              textAnchor="middle"
              fontSize="9"
              fill="var(--w-muted)"
            >
              {p.date.slice(0, 7)}
            </text>
          );
        })}
      </svg>
      <div className="wrtc-chart-legend">
        <span><i style={{ background: "var(--w-accent)" }} />Standard cumulative (best 10)</span>
        <span><i style={{ background: "var(--w-teal)" }} />Youth cumulative (best 6)</span>
        <span><i style={{ background: "var(--w-navy)", width: 8, height: 8, borderRadius: "50%" }} />Simulated event</span>
      </div>
    </div>
  );
}

export default function Wrtc2030Page() {
  const [tab, setTab] = useState<Tab>("standings");
  const [rules, setRules] = useState<Rules | null>(null);
  const [standings, setStandings] = useState<StandingsResponse | null>(null);
  const [youthRoster, setYouthRoster] = useState<YouthEntry[]>([]);
  const [status, setStatus] = useState<StatusResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);

  // Standings filters
  const [qaFilter, setQaFilter] = useState("ALL");
  const [sourceFilter, setSourceFilter] = useState("best");
  const [eventFilter, setEventFilter] = useState("");
  const [youthOnly, setYouthOnly] = useState(false);

  // Simulator state
  const [simCall, setSimCall] = useState("");
  const [simQa, setSimQa] = useState("");
  const [projections, setProjections] = useState<ProjectedEvent[]>([]);
  const [simResult, setSimResult] = useState<SimulationResult | null>(null);
  const [simulating, setSimulating] = useState(false);

  // Youth roster editor
  const [youthCall, setYouthCall] = useState("");
  const [youthName, setYouthName] = useState("");
  const [youthBirthYear, setYouthBirthYear] = useState("");
  const [youthHomeQa, setYouthHomeQa] = useState("");
  const [youthEligible, setYouthEligible] = useState(true);
  const [youthNotes, setYouthNotes] = useState("");
  const [youthImportText, setYouthImportText] = useState("");

  // Manual score import fallback
  const [importEventId, setImportEventId] = useState("");
  const [importSource, setImportSource] = useState("manual");
  const [importScoreText, setImportScoreText] = useState("");

  const [page, setPage] = useState(1);
  const [reload, setReload] = useState(0);
  const [revision, setRevision] = useState(0);
  const globalYouth = tab === "youth";

  useEffect(() => {
    let cancelled = false;
    Promise.all([apiJson<Rules>("/rules"), apiJson<{ youth: YouthEntry[] }>("/youth"), apiJson<StatusResponse>("/status")])
      .then(([data, roster, state]) => {
        if (cancelled) return;
        setRules(data);
        setYouthRoster(roster.youth);
        setStatus(state);
        setImportEventId((prev) => prev || data.events[0]?.id || "");
      })
      .catch((err) => {
        if (!cancelled) setError(err instanceof Error ? err.message : "Failed to load contest data");
      });
    return () => { cancelled = true; };
  }, [reload]);

  useEffect(() => {
    const controller = new AbortController();
    const params = new URLSearchParams({
      qa: globalYouth ? "ALL" : qaFilter,
      source: sourceFilter,
      youthOnly: globalYouth || youthOnly ? "1" : "0",
      page: String(page),
      pageSize: "50",
    });
    if (eventFilter && !globalYouth) params.set("event", eventFilter);
    // Defer to avoid a duplicate request when StrictMode replays the effect.
    void Promise.resolve().then(async () => {
      if (controller.signal.aborted) return;
      setLoading(true);
      try {
        const data = await apiJson<StandingsResponse>(`/standings?${params}`, { signal: controller.signal });
        if (controller.signal.aborted) return;
        setStandings(data);
        if (data.operators.length) {
          setSimCall((prev) => prev || data.operators[0].operator_call);
        }
      } catch (err) {
        if (!controller.signal.aborted) setError(err instanceof Error ? err.message : "Failed to load standings");
      } finally {
        if (!controller.signal.aborted) setLoading(false);
      }
    });
    return () => controller.abort();
  }, [qaFilter, sourceFilter, eventFilter, youthOnly, globalYouth, page, revision, reload]);

  const pagination = standings && standings.pages > 1 && (
    <nav className="wrtc-controls" aria-label="Standings pages">
      <button className="wrtc-btn" disabled={loading || standings.page <= 1}
        onClick={() => setPage(standings.page - 1)}>Previous</button>
      <span aria-live="polite">Page {standings.page} of {standings.pages} · {standings.matching_operators.toLocaleString()} operators</span>
      <button className="wrtc-btn" disabled={loading || standings.page >= standings.pages}
        onClick={() => setPage(standings.page + 1)}>Next</button>
    </nav>
  );

  const eventsById = useMemo(() => {
    const map = new Map<string, WrtcEvent>();
    for (const ev of rules?.events ?? []) map.set(ev.id, ev);
    return map;
  }, [rules]);

  const runSimulation = useCallback(async () => {
    if (!simCall.trim()) return;
    setSimulating(true);
    setError(null);
    try {
      const payload = {
        operator_call: simCall.trim().toUpperCase(),
        home_qa: simQa || undefined,
        source: sourceFilter,
        projected_events: projections.map((p) => ({
          event_id: p.event_id,
          qa: p.qa || simQa || undefined,
          power: p.power,
          is_assisted: p.is_assisted,
          is_multi_op: p.is_multi_op,
          ...(p.mode === "raw" && p.raw_score.trim()
            ? { raw_score: Number(p.raw_score) }
            : { percent_of_leader: Number(p.percent_of_leader) }),
        })),
      };
      const result = await apiJson<SimulationResult>("/simulate", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      setSimResult(result);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Simulation failed");
    } finally {
      setSimulating(false);
    }
  }, [projections, simCall, simQa, sourceFilter]);

  const addProjection = () => {
    if (!rules || rules.events.length === 0) return;
    const used = new Set(projections.map((p) => p.event_id));
    const nextEvent = rules.events.find((e) => !used.has(e.id)) ?? rules.events[0];
    setProjections((prev) => [
      ...prev,
      {
        event_id: nextEvent.id,
        qa: "",
        power: "HIGH",
        is_assisted: false,
        is_multi_op: false,
        mode: "percent",
        percent_of_leader: 92,
        raw_score: "",
      },
    ]);
  };

  const triggerRefresh = async (eventId?: string, source: "both" | "raw_3830" | "final_sponsor" = "both") => {
    setRefreshing(true);
    setNotice(null);
    setError(null);
    try {
      const res = await apiJson<{ status: string; results?: Array<{ status: string; count: number; event_id: string; source: string; message: string }> }>("/refresh", {
        method: "POST",
        body: JSON.stringify({ event_id: eventId || undefined, source }),
      });
      if (res.status === "busy") {
        setNotice("A refresh is already running.");
        return;
      }
      const okCount = res.results?.filter((r) => r.status === "ok").length ?? 0;
      const errCount = res.results?.filter((r) => r.status === "error").length ?? 0;
      const rowsTotal = res.results?.reduce((acc, r) => acc + r.count, 0) ?? 0;
      setNotice(`Refresh finished: ${okCount} succeeded (${rowsTotal} rows), ${errCount} errors.`);
      setRevision((v) => v + 1);
      setStatus(await apiJson<StatusResponse>("/status"));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Refresh failed");
    } finally {
      setRefreshing(false);
    }
  };

  const saveYouthEntry = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!youthCall.trim()) return;
    setError(null);
    setNotice(null);
    try {
      const data = await apiJson<{ youth: YouthEntry[] }>("/youth", {
        method: "POST",
        body: JSON.stringify({
          callsign: youthCall.trim().toUpperCase(),
          name: youthName.trim(),
          birth_year: youthBirthYear ? Number(youthBirthYear) : null,
          home_qa: youthHomeQa.trim().toUpperCase(),
          eligible: youthEligible,
          source: "manual",
          notes: youthNotes.trim(),
        }),
      });
      setYouthRoster(data.youth);
      setYouthCall("");
      setYouthName("");
      setYouthBirthYear("");
      setYouthNotes("");
      setNotice("Youth roster updated.");
      setRevision((v) => v + 1);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save youth entry");
    }
  };

  const deleteYouthEntry = async (callsign: string) => {
    setError(null);
    try {
      await apiJson(`/youth/${encodeURIComponent(callsign)}`, { method: "DELETE" });
      setYouthRoster((prev) => prev.filter((y) => y.callsign !== callsign));
      setNotice(`Removed ${callsign} from youth roster.`);
      setRevision((v) => v + 1);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not delete youth entry");
    }
  };

  const importYouthBulk = async () => {
    if (!youthImportText.trim()) return;
    setError(null);
    setNotice(null);
    try {
      const res = await apiJson<{ imported: number; youth: YouthEntry[] }>("/youth/import", {
        method: "POST",
        body: JSON.stringify({ content: youthImportText }),
      });
      setYouthRoster(res.youth);
      setYouthImportText("");
      setNotice(`Imported ${res.imported} youth roster entries.`);
      setRevision((v) => v + 1);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Youth import failed");
    }
  };

  const importScoresBulk = async () => {
    if (!importScoreText.trim() || !importEventId) return;
    setError(null);
    setNotice(null);
    try {
      const res = await apiJson<{ imported: number }>("/scores/import", {
        method: "POST",
        body: JSON.stringify({
          event_id: importEventId,
          source: importSource,
          content: importScoreText,
        }),
      });
      setImportScoreText("");
      setNotice(`Imported ${res.imported} score rows into ${importEventId} (${importSource}).`);
      setRevision((v) => v + 1);
      setStatus(await apiJson<StatusResponse>("/status"));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Score import failed");
    }
  };

  const totalQaSlots = useMemo(
    () => (rules?.qualification_areas ?? []).reduce((sum, a) => sum + a.slots, 0),
    [rules],
  );

  return (
    <div className="wrtc-app">
      <header className="wrtc-header">
        <div className="wrtc-brand">
          <div className="wrtc-mark">WRTC<span>30</span></div>
          <div>
            <a className="wrtc-return" href="/">← Max Freedman / N4ML</a>
            <h1>WRTC 2030 Analysis</h1>
          </div>
        </div>
        <div className="wrtc-header-actions">
          <button
            className="wrtc-btn wrtc-btn-ghost"
            onClick={() => { setError(null); setReload((v) => v + 1); }}
            disabled={loading}
          >
            Reload Data
          </button>
          <button
            className="wrtc-btn wrtc-btn-primary"
            onClick={() => void triggerRefresh(undefined, "both")}
            disabled={refreshing}
          >
            {refreshing ? "Pulling scores…" : "Pull 3830 & Sponsor Scores"}
          </button>
        </div>
      </header>

      <nav className="wrtc-tabs" aria-label="WRTC 2030 sections">
        {(
          [
            ["standings", "Standings"],
            ["simulator", "Simulator"],
            ["youth", `Youth Qualifiers (${standings?.youth_qualifiers.length ?? 0})`],
            ["sources", "Sources & Refresh"],
          ] as Array<[Tab, string]>
        ).map(([id, label]) => (
          <button
            key={id}
            className={`wrtc-tab ${tab === id ? "active" : ""}`}
            onClick={() => { if ((id === "youth") !== globalYouth) setPage(1); setTab(id); }}
          >
            {label}
          </button>
        ))}
      </nav>

      <main className="wrtc-main">
        {error && (
          <div className="wrtc-banner error" role="alert">
            <span>{error}</span>
            <button className="wrtc-btn" onClick={() => setError(null)}>Dismiss</button>
          </div>
        )}
        {notice && (
          <div className="wrtc-banner" role="status">
            <span>{notice}</span>
            <button className="wrtc-btn" onClick={() => setNotice(null)}>Dismiss</button>
          </div>
        )}

        {loading && !standings ? (
          <div className="wrtc-card">Loading WRTC 2030 standings…</div>
        ) : null}

        {standings && rules && tab === "standings" && (
          <>
            <div className="wrtc-kpis">
              <div className="wrtc-kpi">
                <small>Qualification Cycle</small>
                <strong>24</strong>
                <span>{rules.cycle}</span>
              </div>
              <div className="wrtc-kpi">
                <small>Tracked Operators</small>
                <strong>{standings.total_operators.toLocaleString()}</strong>
                <span>{standings.total_scores.toLocaleString()} score entries</span>
              </div>
              <div className="wrtc-kpi">
                <small>Standard Slots</small>
                <strong>{totalQaSlots}</strong>
                <span>Best {rules.standard_best_n} events · {rules.qualification_areas.length} QAs</span>
              </div>
              <div className="wrtc-kpi">
                <small>Youth Cutoff</small>
                <strong>{standings.youth_cutoff_points !== null ? standings.youth_cutoff_points.toLocaleString() : "—"}</strong>
                <span>{standings.youth_qualifiers.length}/{rules.youth_slots} slots · best {rules.youth_best_n}</span>
              </div>
            </div>

            <div className="wrtc-card">
              <h2>Qualification Area Standings</h2>
              <p className="wrtc-sub">
                Normalized scores prefer sponsor final results over manual imports and 3830 raw claimed scores when &ldquo;Best available&rdquo; is selected.
              </p>
              {rules.notes && (
                <details className="wrtc-sub">
                  <summary>How these standings follow the selection rules</summary>
                  <ul>{rules.notes.map((note) => <li key={note}>{note}</li>)}</ul>
                </details>
              )}
              <div className="wrtc-controls wrtc-filters">
                <label>
                  Qualification Area
                  <select value={qaFilter} onChange={(e) => { setPage(1); setQaFilter(e.target.value); }}>
                    <option value="ALL">All Areas</option>
                    {rules.qualification_areas.map((a) => (
                      <option key={a.code} value={a.code}>
                        {a.code} — {a.name} ({a.slots} slot{a.slots === 1 ? "" : "s"})
                      </option>
                    ))}
                    <option value="UNKNOWN">Location not reported</option>
                  </select>
                </label>
                <label>
                  Score Source
                  <select value={sourceFilter} onChange={(e) => { setPage(1); setSourceFilter(e.target.value); }}>
                    <option value="best">Best available (Final → Manual → 3830)</option>
                    <option value="final_sponsor">Sponsor final scores only</option>
                    <option value="raw_3830">3830 raw scores only</option>
                    <option value="manual">Manual imports only</option>
                  </select>
                </label>
                <label>
                  Event Filter
                  <select value={eventFilter} onChange={(e) => { setPage(1); setEventFilter(e.target.value); }}>
                    <option value="">All 24 events</option>
                    {rules.events.map((ev) => (
                      <option key={ev.id} value={ev.id}>{ev.date.slice(0, 7)} · {ev.name}</option>
                    ))}
                  </select>
                </label>
                <label className="wrtc-checkbox">
                  <input
                    type="checkbox"
                    checked={youthOnly}
                    onChange={(e) => { setPage(1); setYouthOnly(e.target.checked); }}
                  />
                  Youth only
                </label>
              </div>

              <div className="wrtc-table-wrap">
                <table className="wrtc-table">
                  <thead>
                    <tr>
                      <th>QA</th>
                      <th>Rank</th>
                      <th>Callsign</th>
                      <th className="wrtc-right">Counted</th>
                      <th className="wrtc-right">Total (Best {rules.standard_best_n})</th>
                      <th className="wrtc-right">Gap to Cutoff</th>
                      <th className="wrtc-right">Youth (Best {rules.youth_best_n})</th>
                      <th>Status</th>
                      <th />
                    </tr>
                  </thead>
                  <tbody>
                    {standings.operators.map((op) => (
                      <tr key={op.operator_call}>
                        <td className="wrtc-mono">{op.home_qa}</td>
                        <td className="wrtc-mono">{op.qa_rank ? `#${op.qa_rank}` : "—"}</td>
                        <td className="wrtc-mono">
                          <strong>{op.operator_call}</strong>
                          {op.all_events.filter((entry) => entry.source === "raw_3830" &&
                            entry.source_url?.startsWith("https://www.3830scores.com/showrumor.php?")).map((entry) => (
                            <div key={entry.event_id}>
                              <a href={entry.source_url} target="_blank" rel="noreferrer" title={entry.event_name}>
                                {entry.callsign} · {entry.raw_score.toLocaleString()}
                              </a>
                              {entry.is_void && " (void: listed in more than one entry)"}
                              {entry.qa === "UNKNOWN" && " (location not reported)"}
                            </div>
                          ))}
                        </td>
                        <td className="wrtc-right wrtc-mono">{op.events_counted}/{op.events_entered}</td>
                        <td className="wrtc-right wrtc-mono"><strong>{op.total_points.toLocaleString(undefined, { minimumFractionDigits: 1, maximumFractionDigits: 1 })}</strong></td>
                        <td className={`wrtc-right wrtc-mono ${op.gap_to_cutoff !== null && op.gap_to_cutoff >= 0 ? "wrtc-pos" : "wrtc-neg"}`}>
                          {op.gap_to_cutoff !== null
                            ? `${op.gap_to_cutoff >= 0 ? "+" : ""}${op.gap_to_cutoff.toFixed(1)}`
                            : "—"}
                        </td>
                        <td className="wrtc-right wrtc-mono">{op.is_youth ? op.youth_total_points.toFixed(1) : "—"}</td>
                        <td>
                          {op.standard_qualifier && <span className="wrtc-badge wrtc-badge-std">QA Qualifier</span>}{" "}
                          {op.dxcc_limited && (
                            <span className="wrtc-badge wrtc-badge-youth-cand" title="Two higher-scoring operators from the same DXCC entity already hold places">DXCC limit</span>
                          )}{" "}
                          {op.youth_qualifier && <span className="wrtc-badge wrtc-badge-youth">Youth Qualifier</span>}{" "}
                          {op.is_youth && !op.standard_qualifier && !op.youth_qualifier && (
                            <span className="wrtc-badge wrtc-badge-youth-cand">Youth #{op.youth_rank}</span>
                          )}
                        </td>
                        <td className="wrtc-right">
                          <button
                            className="wrtc-btn"
                            onClick={() => {
                              setSimCall(op.operator_call);
                              setSimQa(op.home_qa === "UNKNOWN" ? "" : op.home_qa);
                              setTab("simulator");
                            }}
                          >
                            Simulate
                          </button>
                        </td>
                      </tr>
                    ))}
                    {standings.operators.length === 0 && (
                      <tr>
                        <td colSpan={9}>No matching operators for the current filters.</td>
                      </tr>
                    )}
                  </tbody>
                </table>
              </div>
              {pagination}
            </div>
          </>
        )}

        {rules && tab === "simulator" && (
          <div className="wrtc-sim-grid">
            <div className="wrtc-card">
              <h2>Performance Over Time Simulator</h2>
              <p className="wrtc-sub">
                Model what-if scores for any callsign across remaining qualifying events in their Qualification Area (or out-of-area) and see how rank, cutoff gap, and youth standing change.
              </p>
              <div className="wrtc-controls">
                <label>
                  Operator Callsign
                  <input
                    value={simCall}
                    onChange={(e) => setSimCall(e.target.value.toUpperCase())}
                    placeholder="e.g. N4ML"
                  />
                </label>
                <label>
                  Home QA
                  <select value={simQa} onChange={(e) => setSimQa(e.target.value)}>
                    <option value="">Auto (from scores or callsign)</option>
                    {rules.qualification_areas.map((a) => (
                      <option key={a.code} value={a.code}>{a.code} — {a.name}</option>
                    ))}
                  </select>
                </label>
                <button className="wrtc-btn" onClick={addProjection} style={{ marginTop: 16 }}>
                  + Add Event Projection
                </button>
                <button
                  className="wrtc-btn wrtc-btn-primary"
                  onClick={() => void runSimulation()}
                  disabled={simulating || !simCall.trim()}
                  style={{ marginTop: 16 }}
                >
                  {simulating ? "Simulating…" : "Run Simulation"}
                </button>
              </div>

              <div className="wrtc-proj-list">
                {projections.map((proj, idx) => (
                  <div className="wrtc-proj-row" key={`${proj.event_id}-${idx}`}>
                    <select
                      value={proj.event_id}
                      onChange={(e) =>
                        setProjections((prev) =>
                          prev.map((p, i) => (i === idx ? { ...p, event_id: e.target.value } : p)),
                        )
                      }
                    >
                      {rules.events.map((ev) => (
                        <option key={ev.id} value={ev.id}>{ev.date.slice(0, 7)} · {ev.name}</option>
                      ))}
                    </select>
                    <select
                      value={proj.power}
                      onChange={(e) =>
                        setProjections((prev) =>
                          prev.map((p, i) => (i === idx ? { ...p, power: e.target.value as ProjectedEvent["power"] } : p)),
                        )
                      }
                    >
                      <option value="HIGH">HP</option>
                      <option value="LOW">LP</option>
                      <option value="QRP">QRP</option>
                    </select>
                    <select
                      value={proj.mode}
                      onChange={(e) =>
                        setProjections((prev) =>
                          prev.map((p, i) => (i === idx ? { ...p, mode: e.target.value as ProjectedEvent["mode"] } : p)),
                        )
                      }
                    >
                      <option value="percent">% of leader</option>
                      <option value="raw">Raw score</option>
                    </select>
                    {proj.mode === "percent" ? (
                      <input
                        type="number"
                        min={0}
                        max={130}
                        value={proj.percent_of_leader}
                        onChange={(e) =>
                          setProjections((prev) =>
                            prev.map((p, i) => (i === idx ? { ...p, percent_of_leader: Number(e.target.value) } : p)),
                          )
                        }
                        aria-label="Percent of area leader"
                      />
                    ) : (
                      <input
                        type="number"
                        min={0}
                        value={proj.raw_score}
                        placeholder="Raw score"
                        onChange={(e) =>
                          setProjections((prev) =>
                            prev.map((p, i) => (i === idx ? { ...p, raw_score: e.target.value } : p)),
                          )
                        }
                        aria-label="Projected raw score"
                      />
                    )}
                    <label className="wrtc-checkbox" style={{ marginTop: 0 }}>
                      <input
                        type="checkbox"
                        checked={proj.is_multi_op}
                        onChange={(e) =>
                          setProjections((prev) =>
                            prev.map((p, i) => (i === idx ? { ...p, is_multi_op: e.target.checked } : p)),
                          )
                        }
                      />
                      M/O
                    </label>
                    <button
                      className="wrtc-btn"
                      onClick={() => setProjections((prev) => prev.filter((_, i) => i !== idx))}
                      aria-label="Remove projection"
                    >
                      ×
                    </button>
                  </div>
                ))}
                {projections.length === 0 && (
                  <p className="wrtc-sub" style={{ margin: 0 }}>
                    No projected events added yet. Click &ldquo;+ Add Event Projection&rdquo; or run with zero projections to view the operator&apos;s current timeline.
                  </p>
                )}
              </div>

              {simResult && (
                <div style={{ marginTop: 20 }}>
                  <TimelineChart timeline={simResult.timeline} />
                </div>
              )}
            </div>

            <div className="wrtc-card">
              <h2>Simulation Summary</h2>
              {!simResult ? (
                <p className="wrtc-sub">Run a simulation to compare baseline vs. projected standing in the selected QA.</p>
              ) : (
                <>
                  <div className="wrtc-kpis" style={{ gridTemplateColumns: "1fr 1fr" }}>
                    <div className="wrtc-kpi">
                      <small>Simulated Total</small>
                      <strong>{simResult.simulated?.total_points.toFixed(1) ?? "0.0"}</strong>
                      <span className={simResult.delta_points >= 0 ? "wrtc-pos" : "wrtc-neg"}>
                        {simResult.delta_points >= 0 ? "+" : ""}{simResult.delta_points.toFixed(1)} vs baseline
                      </span>
                    </div>
                    <div className="wrtc-kpi">
                      <small>{simResult.home_qa} Rank</small>
                      <strong>#{simResult.simulated?.qa_rank ?? "—"}</strong>
                      <span>
                        {simResult.delta_rank !== null
                          ? `${simResult.delta_rank >= 0 ? "+" : ""}${simResult.delta_rank} places`
                          : "New entry"}
                      </span>
                    </div>
                  </div>
                  <h3>{simResult.home_qa} Leaderboard</h3>
                  <div className="wrtc-table-wrap">
                    <table className="wrtc-table">
                      <thead>
                        <tr>
                          <th>Rank</th>
                          <th>Callsign</th>
                          <th className="wrtc-right">Points</th>
                          <th className="wrtc-right">Status</th>
                        </tr>
                      </thead>
                      <tbody>
                        {simResult.qa_peers.map((peer) => (
                          <tr
                            key={peer.operator_call}
                            style={peer.operator_call === simResult.operator_call ? { background: "#fff1e4" } : undefined}
                          >
                            <td className="wrtc-mono">#{peer.qa_rank}</td>
                            <td className="wrtc-mono"><strong>{peer.operator_call}</strong></td>
                            <td className="wrtc-right wrtc-mono">{peer.total_points.toFixed(1)}</td>
                            <td className="wrtc-right">
                              {peer.standard_qualifier ? (
                                <span className="wrtc-badge wrtc-badge-std">Qualifies</span>
                              ) : peer.youth_qualifier ? (
                                <span className="wrtc-badge wrtc-badge-youth">Youth</span>
                              ) : (
                                <span className="wrtc-mono">
                                  {peer.gap_to_cutoff !== null ? peer.gap_to_cutoff.toFixed(1) : "—"}
                                </span>
                              )}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </>
              )}
            </div>
          </div>
        )}

        {rules && standings && tab === "youth" && (
          <div className="wrtc-split">
            <div className="wrtc-card">
              <h2>Global Youth Qualifiers</h2>
              <p className="wrtc-sub">
                Best {rules.youth_best_n} events (up to {rules.youth_max_out_of_area} out-of-area). Eligible youth who already hold a standard QA slot are excluded before awarding the {rules.youth_slots} youth slots.
              </p>
              <div className="wrtc-table-wrap">
                <table className="wrtc-table">
                  <thead>
                    <tr>
                      <th>Youth Rank</th>
                      <th>Callsign</th>
                      <th>QA</th>
                      <th className="wrtc-right">Best {rules.youth_best_n}</th>
                      <th>Reason</th>
                      <th>Status</th>
                    </tr>
                  </thead>
                  <tbody>
                    {standings.operators
                      .filter((o) => o.is_youth)
                      .sort((a, b) => (a.youth_rank ?? 999) - (b.youth_rank ?? 999) || b.youth_total_points - a.youth_total_points)
                      .map((op) => (
                        <tr key={op.operator_call}>
                          <td className="wrtc-mono">{op.standard_qualifier ? "Std" : `#${op.youth_rank ?? "—"}`}</td>
                          <td className="wrtc-mono"><strong>{op.operator_call}</strong></td>
                          <td className="wrtc-mono">{op.home_qa}</td>
                          <td className="wrtc-right wrtc-mono">{op.youth_total_points.toFixed(1)}</td>
                          <td>{op.youth_reason}</td>
                          <td>
                            {op.standard_qualifier ? (
                              <span className="wrtc-badge wrtc-badge-std">Qualified via QA</span>
                            ) : op.youth_qualifier ? (
                              <span className="wrtc-badge wrtc-badge-youth">Youth Qualifier</span>
                            ) : (
                              <span className="wrtc-badge wrtc-badge-youth-cand">Candidate</span>
                            )}
                          </td>
                        </tr>
                      ))}
                  </tbody>
                </table>
              </div>
              {pagination}
            </div>

            <div className="wrtc-card">
              <h2>Curated Youth Roster</h2>
              <p className="wrtc-sub">
                Add or override callsigns (birth year ≥ {rules.youth_min_birth_year}). Sponsor/3830 youth flags are matched automatically when present.
              </p>
              <form className="wrtc-controls" onSubmit={(e) => void saveYouthEntry(e)}>
                <label>
                  Callsign
                  <input value={youthCall} onChange={(e) => setYouthCall(e.target.value.toUpperCase())} placeholder="K1ABC" required />
                </label>
                <label>
                  Name
                  <input value={youthName} onChange={(e) => setYouthName(e.target.value)} placeholder="Optional" />
                </label>
                <label>
                  Birth Year
                  <input type="number" min={1990} max={2025} value={youthBirthYear} onChange={(e) => setYouthBirthYear(e.target.value)} placeholder="2008" />
                </label>
                <label>
                  Home QA
                  <select value={youthHomeQa} onChange={(e) => setYouthHomeQa(e.target.value)}>
                    <option value="">Auto</option>
                    {rules.qualification_areas.map((a) => (
                      <option key={a.code} value={a.code}>{a.code}</option>
                    ))}
                  </select>
                </label>
                <label className="wrtc-checkbox">
                  <input type="checkbox" checked={youthEligible} onChange={(e) => setYouthEligible(e.target.checked)} />
                  Eligible
                </label>
                <label style={{ flex: "1 1 200px" }}>
                  Notes
                  <input value={youthNotes} onChange={(e) => setYouthNotes(e.target.value)} placeholder="e.g. YOTA 2026" />
                </label>
                <button className="wrtc-btn wrtc-btn-primary" type="submit" style={{ marginTop: 16 }}>
                  Save Callsign
                </button>
              </form>

              <div className="wrtc-controls">
                <a className="wrtc-btn" href={`${API_BASE}/youth/export?format=json`}>Export JSON</a>
                <a className="wrtc-btn" href={`${API_BASE}/youth/export?format=csv`}>Export CSV</a>
              </div>

              <div className="wrtc-table-wrap" style={{ maxHeight: 260, overflowY: "auto" }}>
                <table className="wrtc-table">
                  <thead>
                    <tr>
                      <th>Call</th>
                      <th>Birth</th>
                      <th>QA</th>
                      <th>Source</th>
                      <th>Eligible</th>
                      <th />
                    </tr>
                  </thead>
                  <tbody>
                    {youthRoster.map((y) => (
                      <tr key={y.callsign}>
                        <td className="wrtc-mono"><strong>{y.callsign}</strong></td>
                        <td className="wrtc-mono">{y.birth_year ?? "—"}</td>
                        <td className="wrtc-mono">{y.home_qa || "Auto"}</td>
                        <td>{y.source}</td>
                        <td>{y.eligible ? "Yes" : "Excluded"}</td>
                        <td className="wrtc-right">
                          <button className="wrtc-btn" onClick={() => void deleteYouthEntry(y.callsign)}>Remove</button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              <div style={{ marginTop: 16 }}>
                <label htmlFor="wrtc-youth-import" style={{ display: "block", fontSize: 11, fontWeight: 700, textTransform: "uppercase", color: "var(--w-muted)", marginBottom: 6 }}>
                  Bulk Import Youth Roster (CSV or JSON)
                </label>
                <textarea
                  id="wrtc-youth-import"
                  className="wrtc-textarea"
                  value={youthImportText}
                  onChange={(e) => setYouthImportText(e.target.value)}
                  placeholder={"callsign,name,birth_year,home_qa,eligible,notes\nK1YTH,Alex,2008,NA1,true,YOTA"}
                />
                <button className="wrtc-btn" style={{ marginTop: 8 }} onClick={() => void importYouthBulk()}>
                  Import Roster
                </button>
              </div>
            </div>
          </div>
        )}

        {rules && status && tab === "sources" && (
          <>
            <div className="wrtc-card">
              <h2>3830 Raw &amp; Sponsor Final Score Sources</h2>
              <p className="wrtc-sub">
                The site finds 3830 editions automatically and checks claims every 15 minutes for 30 days. It checks sponsors daily until results appear, then weekly for corrections. Final sponsor scores automatically supersede 3830 raw claimed scores when available.
              </p>
              <div className="wrtc-table-wrap">
                <table className="wrtc-table">
                  <thead>
                    <tr>
                      <th>Date</th>
                      <th>Event</th>
                      <th className="wrtc-right">3830 Raw</th>
                      <th className="wrtc-right">Final</th>
                      <th className="wrtc-right">Manual</th>
                      <th className="wrtc-right">Action</th>
                    </tr>
                  </thead>
                  <tbody>
                    {rules.events.map((ev) => {
                      const counts = status.score_counts[ev.id] ?? {};
                      return (
                        <tr key={ev.id}>
                          <td className="wrtc-mono">{ev.date}</td>
                          <td>
                            <strong>{ev.name}</strong>
                            <div style={{ fontSize: 11, color: "var(--w-muted)" }}>
                              {ev.source_3830_url || counts.raw_3830 ? "3830 linked" : "3830 auto-discovery"} ·{" "}
                              {counts.final_sponsor ? "Final results imported" : "Awaiting sponsor results"}
                            </div>
                          </td>
                          <td className="wrtc-right wrtc-mono">{counts.raw_3830 ?? 0}</td>
                          <td className="wrtc-right wrtc-mono">{counts.final_sponsor ?? 0}</td>
                          <td className="wrtc-right wrtc-mono">{counts.manual ?? 0}</td>
                          <td className="wrtc-right">
                            <button
                              className="wrtc-btn"
                              disabled={refreshing || ev.date > new Date().toISOString().slice(0, 10)}
                              onClick={() => void triggerRefresh(ev.id, "both")}
                            >
                              Pull
                            </button>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </div>

            <div className="wrtc-split">
              <div className="wrtc-card">
                <h2>Manual Score Import (Fallback)</h2>
                <p className="wrtc-sub">Paste CSV or JSON rows for any event if a sponsor blocks automated fetching or posts offline results.</p>
                <div className="wrtc-controls">
                  <label>
                    Event
                    <select value={importEventId} onChange={(e) => setImportEventId(e.target.value)}>
                      {rules.events.map((ev) => (
                        <option key={ev.id} value={ev.id}>{ev.date} · {ev.name}</option>
                      ))}
                    </select>
                  </label>
                  <label>
                    Source Type
                    <select value={importSource} onChange={(e) => setImportSource(e.target.value)}>
                      <option value="manual">Manual</option>
                      <option value="raw_3830">3830 raw</option>
                      <option value="final_sponsor">Final sponsor</option>
                    </select>
                  </label>
                </div>
                <textarea
                  className="wrtc-textarea"
                  value={importScoreText}
                  onChange={(e) => setImportScoreText(e.target.value)}
                  placeholder={"callsign,qa,category,raw_score,qsos,mults,youth\nN4ML,NA4,SOABHP,3250000,2400,450,false"}
                />
                <button className="wrtc-btn wrtc-btn-primary" style={{ marginTop: 8 }} onClick={() => void importScoresBulk()}>
                  Import Scores
                </button>
              </div>

              <div className="wrtc-card">
                <h2>Recent Fetch Runs</h2>
                <div className="wrtc-table-wrap" style={{ maxHeight: 320, overflowY: "auto" }}>
                  <table className="wrtc-table">
                    <thead>
                      <tr>
                        <th>Time</th>
                        <th>Event</th>
                        <th>Source</th>
                        <th>Status</th>
                        <th>Rows</th>
                      </tr>
                    </thead>
                    <tbody>
                      {status.recent_runs.map((run) => (
                        <tr key={run.id} title={run.message}>
                          <td className="wrtc-mono">{run.fetched_at.slice(11, 19)}Z</td>
                          <td>{eventsById.get(run.event_id)?.short_name ?? run.event_id}</td>
                          <td>{run.source}</td>
                          <td>{run.status}</td>
                          <td className="wrtc-mono">{run.records_count}</td>
                        </tr>
                      ))}
                      {status.recent_runs.length === 0 && (
                        <tr>
                          <td colSpan={5}>No automated fetch runs recorded yet.</td>
                        </tr>
                      )}
                    </tbody>
                  </table>
                </div>
              </div>
            </div>
          </>
        )}
      </main>

      <footer className="wrtc-footer">
        <span>WRTC 2030 Analysis · N4ML</span>
        <span>3830 claims are provisional. Areas are estimated from reported locations and callsigns.</span>
      </footer>
    </div>
  );
}
