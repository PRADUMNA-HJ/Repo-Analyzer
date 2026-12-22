import React, { useState, useEffect, useCallback } from 'react';
import {
  AnalysisFinding,
  FindingSeverity,
  FindingStatus,
  FindingsSummary,
} from '../../types';
import { getAnalysisFindings, updateFindingStatus } from '../../services/api';
import { useAuth } from '../../context/AuthContext';
import {
  Search,
  ShieldAlert,
  AlertTriangle,
  Info,
  CheckCircle2,
  ExternalLink,
  X,
  ChevronLeft,
  ChevronRight,
  Loader2,
  FileCode,
  Filter,
  Fingerprint,
} from 'lucide-react';

interface FindingsExplorerProps {
  analysisId: string;
  initialFindingId?: string;
}

const SEVERITY_BADGE: Record<FindingSeverity, string> = {
  CRITICAL: 'bg-rose-500/20 text-rose-300 border-rose-500/40',
  HIGH: 'bg-orange-500/20 text-orange-300 border-orange-500/40',
  MEDIUM: 'bg-amber-500/20 text-amber-300 border-amber-500/40',
  LOW: 'bg-cyan-500/20 text-cyan-300 border-cyan-500/40',
  INFO: 'bg-slate-500/20 text-slate-300 border-slate-500/40',
};

const CONFIDENCE_BADGE: Record<string, string> = {
  HIGH: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30',
  MEDIUM: 'bg-indigo-500/15 text-indigo-300 border-indigo-500/30',
  LOW: 'bg-slate-600/20 text-slate-300 border-slate-500/30',
};

const STATUS_BADGE: Record<FindingStatus, string> = {
  OPEN: 'bg-rose-500/10 text-rose-300 border-rose-500/30',
  ACKNOWLEDGED: 'bg-amber-500/10 text-amber-300 border-amber-500/30',
  RESOLVED: 'bg-emerald-500/10 text-emerald-300 border-emerald-500/30',
  ACCEPTED_RISK: 'bg-purple-500/10 text-purple-300 border-purple-500/30',
};

const PILLARS = [
  { id: 'code-quality', label: 'Code Quality' },
  { id: 'architecture', label: 'Architecture' },
  { id: 'functionality', label: 'Functionality' },
  { id: 'technology', label: 'Technology' },
  { id: 'testing', label: 'Testing & Reliability' },
  { id: 'security', label: 'Security' },
  { id: 'documentation', label: 'Documentation' },
  { id: 'activity', label: 'Activity' },
];

export const FindingsExplorer: React.FC<FindingsExplorerProps> = ({
  analysisId,
  initialFindingId,
}) => {
  const { isFaculty } = useAuth();
  const [items, setItems] = useState<AnalysisFinding[]>([]);
  const [summary, setSummary] = useState<FindingsSummary | null>(null);
  const [rulesetVersion, setRulesetVersion] = useState<string>('1.0.0');
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  const [query, setQuery] = useState<string>('');
  const [severityFilter, setSeverityFilter] = useState<string>('');
  const [pillarFilter, setPillarFilter] = useState<string>('');
  const [statusFilter, setStatusFilter] = useState<string>('');
  const [fileFilter, setFileFilter] = useState<string>('');
  const [sortBy, setSortBy] = useState<string>('severity');
  const [page, setPage] = useState<number>(1);
  const [totalPages, setTotalPages] = useState<number>(1);
  const [total, setTotal] = useState<number>(0);

  const [selected, setSelected] = useState<AnalysisFinding | null>(null);
  const [updatingStatus, setUpdatingStatus] = useState<boolean>(false);
  const [statusMessage, setStatusMessage] = useState<string | null>(null);

  const loadFindings = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await getAnalysisFindings(analysisId, {
        q: query.trim() || undefined,
        severity: severityFilter || undefined,
        pillar: pillarFilter || undefined,
        status: statusFilter || undefined,
        file_path: fileFilter.trim() || undefined,
        sort_by: sortBy,
        sort_order: 'desc',
        page,
        page_size: 15,
      });
      setItems(data.items);
      setSummary(data.summary);
      setTotalPages(data.total_pages);
      setTotal(data.total);
      if (data.ruleset_version) setRulesetVersion(data.ruleset_version);

      if (initialFindingId) {
        const match = data.items.find((f) => f.id === initialFindingId);
        if (match) setSelected(match);
      }
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Unable to load analysis findings.');
    } finally {
      setLoading(false);
    }
  }, [analysisId, query, severityFilter, pillarFilter, statusFilter, fileFilter, sortBy, page, initialFindingId]);

  useEffect(() => {
    loadFindings();
  }, [loadFindings]);

  const handleStatusChange = async (newStatus: FindingStatus) => {
    if (!selected) return;
    setUpdatingStatus(true);
    setStatusMessage(null);
    try {
      const updated = await updateFindingStatus(analysisId, selected.id, newStatus);
      setSelected(updated);
      setItems((prev) => prev.map((it) => (it.id === updated.id ? updated : it)));
      setStatusMessage(`Status updated to ${updated.status}`);
      loadFindings();
    } catch (err: unknown) {
      setStatusMessage(err instanceof Error ? err.message : 'Could not update status.');
    } finally {
      setUpdatingStatus(false);
    }
  };

  return (
    <div className="space-y-6">
      {/* Header & Summary KPI Strip */}
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
        {[
          { label: 'Total Findings', value: summary?.total ?? 0, color: 'text-white', border: 'border-white/10' },
          { label: 'Critical', value: summary?.by_severity?.CRITICAL ?? 0, color: 'text-rose-400', border: 'border-rose-500/25' },
          { label: 'High', value: summary?.by_severity?.HIGH ?? 0, color: 'text-orange-400', border: 'border-orange-500/25' },
          { label: 'Medium', value: summary?.by_severity?.MEDIUM ?? 0, color: 'text-amber-400', border: 'border-amber-500/25' },
          { label: 'Low', value: summary?.by_severity?.LOW ?? 0, color: 'text-cyan-400', border: 'border-cyan-500/25' },
          { label: 'Info', value: summary?.by_severity?.INFO ?? 0, color: 'text-slate-300', border: 'border-slate-600/30' },
        ].map((kpi) => (
          <div key={kpi.label} className={`p-4 rounded-2xl bg-[#101629] border ${kpi.border}`}>
            <div className="text-[11px] font-mono uppercase tracking-wider text-slate-400">{kpi.label}</div>
            <div className={`text-2xl font-black font-mono mt-1 ${kpi.color}`}>{kpi.value}</div>
          </div>
        ))}
      </div>

      {/* Filters Toolbar */}
      <div className="p-4 rounded-2xl bg-[#101629] border border-white/10 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-slate-400">
          <div className="flex items-center gap-2 font-mono">
            <Filter className="w-3.5 h-3.5 text-purple-400" />
            <span>Evidence-Backed Findings Explorer</span>
            <span className="px-2 py-0.5 rounded-full bg-purple-500/15 border border-purple-500/30 text-purple-300">
              Ruleset v{rulesetVersion}
            </span>
          </div>
          <span className="font-mono text-slate-400">{total} matching finding(s)</span>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
          <div className="relative lg:col-span-2">
            <Search className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
            <input
              type="text"
              value={query}
              onChange={(e) => {
                setQuery(e.target.value);
                setPage(1);
              }}
              placeholder="Search rule ID, title, evidence, or symbol..."
              aria-label="Search findings"
              className="w-full pl-9 pr-3 py-2 rounded-xl bg-[#080B16] border border-white/10 text-xs sm:text-sm text-white placeholder-slate-500 focus:outline-none focus:border-purple-500"
            />
          </div>

          <select
            aria-label="Filter by severity"
            value={severityFilter}
            onChange={(e) => {
              setSeverityFilter(e.target.value);
              setPage(1);
            }}
            className="px-3 py-2 rounded-xl bg-[#080B16] border border-white/10 text-xs text-slate-200 focus:outline-none focus:border-purple-500"
          >
            <option value="">All Severities</option>
            <option value="CRITICAL">Critical</option>
            <option value="HIGH">High</option>
            <option value="MEDIUM">Medium</option>
            <option value="LOW">Low</option>
            <option value="INFO">Info</option>
          </select>

          <select
            aria-label="Filter by pillar"
            value={pillarFilter}
            onChange={(e) => {
              setPillarFilter(e.target.value);
              setPage(1);
            }}
            className="px-3 py-2 rounded-xl bg-[#080B16] border border-white/10 text-xs text-slate-200 focus:outline-none focus:border-purple-500"
          >
            <option value="">All Pillars</option>
            {PILLARS.map((p) => (
              <option key={p.id} value={p.id}>
                {p.label}
              </option>
            ))}
          </select>

          <select
            aria-label="Filter by status"
            value={statusFilter}
            onChange={(e) => {
              setStatusFilter(e.target.value);
              setPage(1);
            }}
            className="px-3 py-2 rounded-xl bg-[#080B16] border border-white/10 text-xs text-slate-200 focus:outline-none focus:border-purple-500"
          >
            <option value="">All Statuses</option>
            <option value="OPEN">Open</option>
            <option value="ACKNOWLEDGED">Acknowledged</option>
            <option value="RESOLVED">Resolved</option>
            <option value="ACCEPTED_RISK">Accepted Risk</option>
          </select>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <input
            type="text"
            value={fileFilter}
            onChange={(e) => {
              setFileFilter(e.target.value);
              setPage(1);
            }}
            placeholder="Filter by file path (e.g., services/)"
            aria-label="Filter by file path"
            className="flex-1 min-w-[200px] px-3 py-1.5 rounded-xl bg-[#080B16] border border-white/10 text-xs text-slate-200 placeholder-slate-500 focus:outline-none focus:border-purple-500 font-mono"
          />
          <select
            aria-label="Sort findings"
            value={sortBy}
            onChange={(e) => setSortBy(e.target.value)}
            className="px-3 py-1.5 rounded-xl bg-[#080B16] border border-white/10 text-xs text-slate-200 focus:outline-none focus:border-purple-500"
          >
            <option value="severity">Sort: Severity</option>
            <option value="rule_id">Sort: Rule ID</option>
            <option value="file_path">Sort: File Path</option>
            <option value="created_at">Sort: Created Date</option>
          </select>
        </div>
      </div>

      {/* Main Split View: Findings List + Evidence Side Panel */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
        <div className={`${selected ? 'lg:col-span-7' : 'lg:col-span-12'} space-y-3`}>
          {loading ? (
            <div className="p-12 rounded-2xl bg-[#101629] border border-white/10 flex flex-col items-center gap-3 text-slate-400">
              <Loader2 className="w-6 h-6 animate-spin text-purple-400" />
              <span className="text-sm">Loading evidence-backed findings...</span>
            </div>
          ) : error ? (
            <div className="p-6 rounded-2xl bg-rose-500/10 border border-rose-500/30 text-rose-300 text-sm flex items-center gap-3">
              <AlertTriangle className="w-5 h-5 shrink-0" />
              <span>{error}</span>
            </div>
          ) : items.length === 0 ? (
            <div className="p-12 rounded-2xl bg-[#101629] border border-white/10 text-center space-y-2">
              <CheckCircle2 className="w-10 h-10 text-emerald-400 mx-auto" />
              <h3 className="text-base font-bold text-white">No findings match the current filters</h3>
              <p className="text-xs text-slate-400">
                Try clearing filters, or this repository produced zero issues for the selected rules.
              </p>
            </div>
          ) : (
            <div className="space-y-2.5">
              {items.map((f) => {
                const active = selected?.id === f.id;
                return (
                  <button
                    key={f.id}
                    type="button"
                    onClick={() => {
                      setSelected(f);
                      setStatusMessage(null);
                    }}
                    className={`w-full text-left p-4 rounded-2xl border transition-all cursor-pointer ${
                      active
                        ? 'bg-[#151D33] border-purple-500/60 shadow-lg shadow-purple-500/10'
                        : 'bg-[#101629] border-white/10 hover:border-purple-500/30 hover:bg-[#151D33]/70'
                    }`}
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2 mb-2">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className={`px-2 py-0.5 rounded-lg border text-[10px] font-mono font-bold ${SEVERITY_BADGE[f.severity] || SEVERITY_BADGE.INFO}`}>
                          {f.severity}
                        </span>
                        <span className={`px-2 py-0.5 rounded-lg border text-[10px] font-mono ${CONFIDENCE_BADGE[f.confidence] || CONFIDENCE_BADGE.MEDIUM}`}>
                          {f.confidence} conf
                        </span>
                        <span className="text-[11px] font-mono text-purple-300">{f.rule_id}</span>
                        <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-white/5 text-slate-300">
                          {f.pillar}
                        </span>
                      </div>
                      <span className={`px-2 py-0.5 rounded-full border text-[10px] font-mono ${STATUS_BADGE[f.status] || STATUS_BADGE.OPEN}`}>
                        {f.status}
                      </span>
                    </div>

                    <h4 className="text-sm font-bold text-white">{f.title}</h4>
                    <p className="text-xs text-slate-400 mt-1 line-clamp-2">{f.evidence_summary}</p>

                    <div className="flex flex-wrap items-center gap-3 mt-2.5 text-[11px] font-mono text-slate-400">
                      {f.file_path && (
                        <span className="inline-flex items-center gap-1 text-cyan-300">
                          <FileCode className="w-3.5 h-3.5" />
                          {f.file_path}
                          {f.start_line ? `:${f.start_line}` : ''}
                        </span>
                      )}
                      <span className="inline-flex items-center gap-1 text-slate-500">
                        <Fingerprint className="w-3 h-3" />
                        {f.fingerprint.slice(0, 10)}
                      </span>
                    </div>
                  </button>
                );
              })}

              {/* Pagination */}
              {totalPages > 1 && (
                <div className="flex items-center justify-between pt-2 text-xs text-slate-400">
                  <span className="font-mono">
                    Page {page} of {totalPages}
                  </span>
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      disabled={page <= 1}
                      onClick={() => setPage((p) => Math.max(1, p - 1))}
                      className="p-1.5 rounded-lg bg-[#101629] border border-white/10 disabled:opacity-40 cursor-pointer"
                    >
                      <ChevronLeft className="w-4 h-4" />
                    </button>
                    <button
                      type="button"
                      disabled={page >= totalPages}
                      onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                      className="p-1.5 rounded-lg bg-[#101629] border border-white/10 disabled:opacity-40 cursor-pointer"
                    >
                      <ChevronRight className="w-4 h-4" />
                    </button>
                  </div>
                </div>
              )}
            </div>
          )}
        </div>

        {/* Evidence Detail Side Panel */}
        {selected && (
          <div className="lg:col-span-5 p-5 rounded-2xl bg-[#101629] border border-purple-500/30 shadow-xl space-y-4 lg:sticky lg:top-24">
            <div className="flex items-start justify-between gap-3">
              <div>
                <div className="flex flex-wrap items-center gap-2 mb-1.5">
                  <span className={`px-2 py-0.5 rounded-lg border text-[10px] font-mono font-bold ${SEVERITY_BADGE[selected.severity]}`}>
                    {selected.severity}
                  </span>
                  <span className={`px-2 py-0.5 rounded-lg border text-[10px] font-mono ${CONFIDENCE_BADGE[selected.confidence]}`}>
                    Confidence: {selected.confidence}
                  </span>
                  <span className="text-xs font-mono text-purple-300">{selected.rule_id}</span>
                </div>
                <h3 className="text-base font-extrabold text-white">{selected.title}</h3>
              </div>
              <button
                type="button"
                onClick={() => setSelected(null)}
                aria-label="Close finding details"
                className="p-1.5 rounded-lg text-slate-400 hover:text-white hover:bg-white/10 cursor-pointer"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <div className="p-3 rounded-xl bg-[#080B16] border border-white/5 space-y-1 text-xs">
              <div className="text-slate-400 font-mono">
                Pillar: <span className="text-white">{selected.pillar}</span> • Category:{' '}
                <span className="text-white">{selected.category}</span>
              </div>
              {selected.file_path && (
                <div className="text-cyan-300 font-mono flex items-center justify-between gap-2">
                  <span className="truncate">
                    {selected.file_path}
                    {selected.start_line
                      ? `:${selected.start_line}${selected.end_line && selected.end_line > selected.start_line ? `–${selected.end_line}` : ''}`
                      : ''}
                  </span>
                  {selected.source_url && (
                    <a
                      href={selected.source_url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex items-center gap-1 text-purple-300 hover:text-cyan-300 shrink-0"
                    >
                      <span>GitHub</span>
                      <ExternalLink className="w-3 h-3" />
                    </a>
                  )}
                </div>
              )}
              <div className="text-[11px] font-mono text-slate-500 truncate">
                Fingerprint: {selected.fingerprint}
              </div>
            </div>

            <div className="space-y-1.5">
              <div className="text-xs font-mono uppercase tracking-wider text-slate-400 flex items-center gap-1.5">
                <ShieldAlert className="w-3.5 h-3.5 text-amber-400" />
                <span>Why It Matters</span>
              </div>
              <p className="text-xs text-slate-200 leading-relaxed">{selected.description}</p>
            </div>

            <div className="space-y-1.5">
              <div className="text-xs font-mono uppercase tracking-wider text-slate-400 flex items-center gap-1.5">
                <Info className="w-3.5 h-3.5 text-cyan-400" />
                <span>Evidence Summary</span>
              </div>
              <p className="text-xs text-slate-200 leading-relaxed">{selected.evidence_summary}</p>
            </div>

            {selected.redacted_excerpt && (
              <div className="space-y-1.5">
                <div className="text-xs font-mono uppercase tracking-wider text-slate-400">
                  Redacted Source Excerpt
                </div>
                <pre className="p-3 rounded-xl bg-[#080B16] border border-white/10 text-[11px] font-mono text-emerald-200 overflow-x-auto leading-relaxed">
                  {selected.redacted_excerpt}
                </pre>
              </div>
            )}

            <div className="p-3.5 rounded-xl bg-emerald-500/5 border border-emerald-500/20 space-y-1.5">
              <div className="text-xs font-mono font-bold text-emerald-300">Recommended Fix</div>
              <p className="text-xs text-slate-200 leading-relaxed">{selected.recommendation}</p>
              <p className="text-[11px] text-slate-400 leading-relaxed">{selected.remediation_guidance}</p>
            </div>

            {/* Faculty/Reviewer Status Update */}
            <div className="pt-3 border-t border-white/10 space-y-2">
              <div className="text-[11px] font-mono uppercase tracking-wider text-slate-400">
                Finding Status
              </div>
              {isFaculty ? (
                <div className="flex flex-wrap gap-2">
                  {(['OPEN', 'ACKNOWLEDGED', 'RESOLVED', 'ACCEPTED_RISK'] as FindingStatus[]).map((st) => (
                    <button
                      key={st}
                      type="button"
                      disabled={updatingStatus || selected.status === st}
                      onClick={() => handleStatusChange(st)}
                      className={`px-2.5 py-1 rounded-lg border text-[11px] font-mono transition-colors cursor-pointer disabled:opacity-50 ${
                        selected.status === st
                          ? 'bg-purple-600/30 text-white border-purple-400'
                          : 'bg-[#080B16] text-slate-300 border-white/10 hover:border-purple-500/40'
                      }`}
                    >
                      {st}
                    </button>
                  ))}
                </div>
              ) : (
                <span className={`inline-block px-2.5 py-1 rounded-lg border text-[11px] font-mono ${STATUS_BADGE[selected.status]}`}>
                  {selected.status} (Sign in as Faculty/Reviewer to change)
                </span>
              )}
              {statusMessage && <p className="text-[11px] text-cyan-300 font-mono">{statusMessage}</p>}
            </div>
          </div>
        )}
      </div>
    </div>
  );
};
