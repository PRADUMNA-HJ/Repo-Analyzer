import React, { useState, useEffect, useCallback } from 'react';
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  CartesianGrid,
  Legend,
} from 'recharts';
import {
  AnalysisComparisonResponse,
  FindingDiffItem,
  SnapshotMetadata,
} from '../../types';
import { compareSnapshots, getSnapshots } from '../../services/api';
import {
  ArrowLeftRight,
  AlertTriangle,
  TrendingUp,
  TrendingDown,
  Minus,
  GitBranch,
  Loader2,
  PlusCircle,
  CheckCircle2,
  FileDiff,
} from 'lucide-react';

interface ComparisonDashboardProps {
  initialFromId?: string;
  initialToId?: string;
}

export const ComparisonDashboard: React.FC<ComparisonDashboardProps> = ({
  initialFromId,
  initialToId,
}) => {
  const [snapshots, setSnapshots] = useState<SnapshotMetadata[]>([]);
  const [fromId, setFromId] = useState<string>(initialFromId || '');
  const [toId, setToId] = useState<string>(initialToId || '');
  const [comparison, setComparison] = useState<AnalysisComparisonResponse | null>(null);
  const [loading, setLoading] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);
  const [diffTab, setDiffTab] = useState<'new' | 'resolved' | 'persistent' | 'severity' | 'unverifiable'>('new');

  useEffect(() => {
    getSnapshots({ limit: 50 })
      .then((list) => {
        setSnapshots(list);
        if (!initialFromId && !initialToId && list.length >= 2) {
          setToId(list[0].analysis_id);
          setFromId(list[1].analysis_id);
        }
      })
      .catch(() => {});
  }, [initialFromId, initialToId]);

  const runCompare = useCallback(async (fId: string, tId: string) => {
    if (!fId || !tId) return;
    setLoading(true);
    setError(null);
    try {
      const res = await compareSnapshots(fId, tId);
      setComparison(res);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Unable to compare selected snapshots.');
      setComparison(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (fromId && toId) {
      runCompare(fromId, toId);
    }
  }, [fromId, toId, runCompare]);

  const swapSnapshots = () => {
    const tmp = fromId;
    setFromId(toId);
    setToId(tmp);
  };

  const chartData = (comparison?.pillar_deltas || []).map((p) => ({
    name: p.name.split('&')[0].trim(),
    Previous: p.previous_score ?? 0,
    Latest: p.latest_score ?? 0,
  }));

  const currentFindingsList: FindingDiffItem[] = !comparison
    ? []
    : diffTab === 'new'
    ? comparison.new_findings
    : diffTab === 'resolved'
    ? comparison.resolved_findings
    : diffTab === 'persistent'
    ? comparison.persistent_findings
    : diffTab === 'severity'
    ? comparison.severity_changed_findings
    : comparison.unverifiable_findings;

  const renderTrendIcon = (trend: string) => {
    if (trend === 'IMPROVED') return <TrendingUp className="w-4 h-4 text-emerald-400" />;
    if (trend === 'REGRESSED') return <TrendingDown className="w-4 h-4 text-rose-400" />;
    return <Minus className="w-4 h-4 text-slate-400" />;
  };

  return (
    <div className="space-y-6">
      {/* Selector Bar */}
      <div className="p-4 rounded-2xl bg-[#101629] border border-white/10 grid grid-cols-1 md:grid-cols-12 gap-3 items-end">
        <div className="md:col-span-5 space-y-1">
          <label className="text-[11px] font-mono uppercase text-slate-400">Previous Snapshot (Baseline)</label>
          <select
            aria-label="Previous snapshot"
            value={fromId}
            onChange={(e) => setFromId(e.target.value)}
            className="w-full px-3 py-2 rounded-xl bg-[#080B16] border border-white/10 text-xs text-white"
          >
            <option value="">Select baseline snapshot...</option>
            {snapshots.map((s) => (
              <option key={s.analysis_id} value={s.analysis_id}>
                {s.target_identifier} • {s.overall_score.toFixed(1)}/10 •{' '}
                {s.commit_sha ? s.commit_sha.slice(0, 7) : s.evaluation_date.slice(0, 10)}
                {s.is_demo ? ' [DEMO]' : ''}
              </option>
            ))}
          </select>
        </div>

        <div className="md:col-span-2 flex justify-center">
          <button
            type="button"
            onClick={swapSnapshots}
            aria-label="Swap snapshots"
            className="px-3 py-2 rounded-xl bg-[#080B16] hover:bg-white/5 border border-white/10 text-xs text-cyan-300 inline-flex items-center gap-1.5 cursor-pointer"
          >
            <ArrowLeftRight className="w-4 h-4" />
            Swap
          </button>
        </div>

        <div className="md:col-span-5 space-y-1">
          <label className="text-[11px] font-mono uppercase text-slate-400">Latest Snapshot (Target)</label>
          <select
            aria-label="Latest snapshot"
            value={toId}
            onChange={(e) => setToId(e.target.value)}
            className="w-full px-3 py-2 rounded-xl bg-[#080B16] border border-white/10 text-xs text-white"
          >
            <option value="">Select target snapshot...</option>
            {snapshots.map((s) => (
              <option key={s.analysis_id} value={s.analysis_id}>
                {s.target_identifier} • {s.overall_score.toFixed(1)}/10 •{' '}
                {s.commit_sha ? s.commit_sha.slice(0, 7) : s.evaluation_date.slice(0, 10)}
                {s.is_demo ? ' [DEMO]' : ''}
              </option>
            ))}
          </select>
        </div>
      </div>

      {loading && (
        <div className="p-12 rounded-2xl bg-[#101629] border border-white/10 flex flex-col items-center gap-3 text-slate-400">
          <Loader2 className="w-6 h-6 animate-spin text-purple-400" />
          <span className="text-sm">Computing snapshot diff...</span>
        </div>
      )}

      {error && (
        <div className="p-4 rounded-2xl bg-rose-500/10 border border-rose-500/30 text-rose-300 text-sm flex items-center gap-2">
          <AlertTriangle className="w-5 h-5 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {!loading && !comparison && !error && (
        <div className="p-10 rounded-2xl bg-[#101629] border border-white/10 text-center space-y-2 text-slate-400">
          <FileDiff className="w-8 h-8 mx-auto text-slate-500" />
          <p className="text-sm font-semibold text-white">Select two snapshots to compare</p>
          <p className="text-xs">Run at least two analyses to inspect score deltas, resolved issues, and architecture changes.</p>
        </div>
      )}

      {comparison && !loading && (
        <div className="space-y-6">
          {/* Compatibility Warnings */}
          {comparison.compatibility_warnings.length > 0 && (
            <div className="p-4 rounded-2xl bg-amber-500/10 border border-amber-500/30 space-y-1.5">
              <div className="text-xs font-bold text-amber-300 flex items-center gap-2">
                <AlertTriangle className="w-4 h-4" />
                Snapshot Compatibility Notice
              </div>
              {comparison.compatibility_warnings.map((w, i) => (
                <p key={i} className="text-xs text-amber-200/90">{w}</p>
              ))}
            </div>
          )}

          {/* Overview Strip */}
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            <div className="p-5 rounded-2xl bg-[#101629] border border-white/10 space-y-1">
              <div className="text-[11px] font-mono uppercase text-slate-400">Previous Scan</div>
              <div className="text-2xl font-black text-white font-mono">
                {comparison.overall_score_previous.toFixed(1)} <span className="text-sm text-slate-500">/ 10</span>
              </div>
              <div className="text-[11px] font-mono text-slate-400 flex items-center gap-1.5">
                <GitBranch className="w-3 h-3" />
                {comparison.from_snapshot.commit_sha ? comparison.from_snapshot.commit_sha.slice(0, 8) : 'no-sha'} • rubric v
                {comparison.from_snapshot.rubric_version}
              </div>
            </div>

            <div className="p-5 rounded-2xl bg-[#151D33] border border-purple-500/30 space-y-1 text-center">
              <div className="text-[11px] font-mono uppercase text-purple-300">Overall Score Change</div>
              <div className="flex items-center justify-center gap-2 text-3xl font-black font-mono">
                {renderTrendIcon(comparison.overall_trend)}
                <span
                  className={
                    comparison.overall_trend === 'IMPROVED'
                      ? 'text-emerald-400'
                      : comparison.overall_trend === 'REGRESSED'
                      ? 'text-rose-400'
                      : 'text-slate-300'
                  }
                >
                  {comparison.score_comparison_compatible && comparison.overall_score_delta !== undefined
                    ? `${comparison.overall_score_delta > 0 ? '+' : ''}${comparison.overall_score_delta.toFixed(2)}`
                    : 'N/A'}
                </span>
              </div>
              <div className="text-[11px] font-mono text-slate-400">{comparison.overall_trend}</div>
            </div>

            <div className="p-5 rounded-2xl bg-[#101629] border border-white/10 space-y-1">
              <div className="text-[11px] font-mono uppercase text-slate-400">Latest Scan</div>
              <div className="text-2xl font-black text-white font-mono">
                {comparison.overall_score_latest.toFixed(1)} <span className="text-sm text-slate-500">/ 10</span>
              </div>
              <div className="text-[11px] font-mono text-slate-400 flex items-center gap-1.5">
                <GitBranch className="w-3 h-3" />
                {comparison.to_snapshot.commit_sha ? comparison.to_snapshot.commit_sha.slice(0, 8) : 'no-sha'} • rubric v
                {comparison.to_snapshot.rubric_version}
              </div>
            </div>
          </div>

          {/* 8-Pillar Comparison Chart */}
          <div className="p-5 rounded-2xl bg-[#101629] border border-white/10 space-y-4">
            <h3 className="text-sm font-bold text-white">8-Pillar Score Comparison</h3>
            <div className="h-[280px] w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={chartData} margin={{ top: 10, right: 16, left: -12, bottom: 20 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                  <XAxis dataKey="name" tick={{ fill: '#94a3b8', fontSize: 10 }} angle={-15} textAnchor="end" />
                  <YAxis domain={[0, 10]} tick={{ fill: '#94a3b8', fontSize: 11 }} />
                  <Tooltip contentStyle={{ backgroundColor: '#080B16', borderColor: '#334155', fontSize: 12 }} />
                  <Legend wrapperStyle={{ fontSize: 12 }} />
                  <Bar dataKey="Previous" fill="#64748b" radius={[4, 4, 0, 0]} />
                  <Bar dataKey="Latest" fill="#8b5cf6" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>

          {/* Finding Changes */}
          <div className="p-5 rounded-2xl bg-[#101629] border border-white/10 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-sm font-bold text-white">Findings Diff</h3>
              <div className="flex flex-wrap gap-1.5 text-xs font-mono">
                {[
                  { id: 'new', label: `New (${comparison.findings_summary.new ?? 0})`, active: 'border-rose-400 text-rose-300 bg-rose-500/15' },
                  { id: 'resolved', label: `Resolved (${comparison.findings_summary.resolved ?? 0})`, active: 'border-emerald-400 text-emerald-300 bg-emerald-500/15' },
                  { id: 'persistent', label: `Persistent (${comparison.findings_summary.persistent ?? 0})`, active: 'border-amber-400 text-amber-300 bg-amber-500/15' },
                  { id: 'severity', label: `Severity Δ (${comparison.findings_summary.severity_changed ?? 0})`, active: 'border-purple-400 text-purple-300 bg-purple-500/15' },
                  { id: 'unverifiable', label: `Unverifiable (${comparison.findings_summary.unverifiable ?? 0})`, active: 'border-slate-400 text-slate-200 bg-slate-500/20' },
                ].map((t) => (
                  <button
                    key={t.id}
                    type="button"
                    onClick={() => setDiffTab(t.id as typeof diffTab)}
                    className={`px-3 py-1 rounded-lg border cursor-pointer transition-colors ${
                      diffTab === t.id ? t.active : 'bg-[#080B16] text-slate-400 border-white/10 hover:text-white'
                    }`}
                  >
                    {t.label}
                  </button>
                ))}
              </div>
            </div>

            {currentFindingsList.length === 0 ? (
              <div className="py-8 text-center text-xs text-slate-400">
                No findings in this category.
              </div>
            ) : (
              <div className="space-y-2">
                {currentFindingsList.map((f) => (
                  <div key={`${f.change_type}-${f.fingerprint}`} className="p-3 rounded-xl bg-[#080B16] border border-white/10 flex flex-wrap items-center justify-between gap-2">
                    <div className="space-y-0.5">
                      <div className="text-xs font-bold text-white flex items-center gap-2">
                        <span className="font-mono text-purple-300">{f.rule_id}</span>
                        <span>{f.title}</span>
                      </div>
                      <div className="text-[11px] font-mono text-slate-400">
                        {f.file_path || 'repository-level'}
                        {f.start_line ? `:${f.start_line}` : ''} • {f.evidence_summary}
                      </div>
                    </div>
                    <div className="text-[11px] font-mono">
                      {f.previous_severity && f.latest_severity && f.previous_severity !== f.latest_severity ? (
                        <span className="text-purple-300">
                          {f.previous_severity} → {f.latest_severity}
                        </span>
                      ) : (
                        <span className="text-slate-300">{f.latest_severity || f.previous_severity}</span>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* Architecture Changes */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div className="p-4 rounded-2xl bg-[#101629] border border-white/10 space-y-2">
              <div className="text-xs font-bold text-emerald-300 flex items-center gap-1.5">
                <PlusCircle className="w-4 h-4" />
                Added Files ({comparison.architecture_diff.summary.added_files ?? 0}) & Dependencies ({comparison.architecture_diff.summary.added_dependencies ?? 0})
              </div>
              {comparison.architecture_diff.added_files.length === 0 ? (
                <p className="text-xs text-slate-500">No newly added files detected.</p>
              ) : (
                <ul className="space-y-1 max-h-40 overflow-y-auto text-[11px] font-mono text-emerald-200">
                  {comparison.architecture_diff.added_files.map((fp) => (
                    <li key={fp}>+ {fp}</li>
                  ))}
                </ul>
              )}
            </div>

            <div className="p-4 rounded-2xl bg-[#101629] border border-white/10 space-y-2">
              <div className="text-xs font-bold text-rose-300 flex items-center gap-1.5">
                <CheckCircle2 className="w-4 h-4" />
                Removed Files ({comparison.architecture_diff.summary.removed_files ?? 0}) & Dependencies ({comparison.architecture_diff.summary.removed_dependencies ?? 0})
              </div>
              {comparison.architecture_diff.removed_files.length === 0 ? (
                <p className="text-xs text-slate-500">No removed files detected.</p>
              ) : (
                <ul className="space-y-1 max-h-40 overflow-y-auto text-[11px] font-mono text-rose-200">
                  {comparison.architecture_diff.removed_files.map((fp) => (
                    <li key={fp}>- {fp}</li>
                  ))}
                </ul>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
