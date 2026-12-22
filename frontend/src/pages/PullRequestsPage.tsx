import React, { useEffect, useState } from 'react';
import { Layout } from '../components/layout/Layout';
import { useAuth } from '../context/AuthContext';
import {
  listPullRequests,
  getPullRequestDetail,
  getQualityGatePolicy,
  updateQualityGatePolicy,
} from '../services/api';
import { PullRequestSummary, PullRequestDetail, QualityGatePolicy } from '../types';
import {
  GitPullRequest,
  ShieldCheck,
  AlertTriangle,
  XCircle,
  Loader2,
  Settings,
  CheckCircle2,
  GitCommit,
} from 'lucide-react';

const STATUS_BADGE: Record<string, { label: string; cls: string; icon: React.ReactNode }> = {
  PASS: {
    label: 'PASS',
    cls: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30',
    icon: <ShieldCheck className="w-3.5 h-3.5" />,
  },
  WARNING: {
    label: 'WARNING',
    cls: 'bg-amber-500/15 text-amber-300 border-amber-500/30',
    icon: <AlertTriangle className="w-3.5 h-3.5" />,
  },
  FAIL: {
    label: 'FAIL',
    cls: 'bg-rose-500/15 text-rose-300 border-rose-500/30',
    icon: <XCircle className="w-3.5 h-3.5" />,
  },
  ERROR: {
    label: 'ERROR',
    cls: 'bg-rose-500/15 text-rose-300 border-rose-500/30',
    icon: <AlertTriangle className="w-3.5 h-3.5" />,
  },
};

export const PullRequestsPage: React.FC = () => {
  const { user } = useAuth();
  const canEditPolicy = user?.role === 'ADMIN' || user?.role === 'FACULTY';

  const [prs, setPrs] = useState<PullRequestSummary[]>([]);
  const [selectedPr, setSelectedPr] = useState<PullRequestDetail | null>(null);
  const [policy, setPolicy] = useState<QualityGatePolicy | null>(null);
  const [loading, setLoading] = useState(true);
  const [savingPolicy, setSavingPolicy] = useState(false);
  const [savedMsg, setSavedMsg] = useState<string | null>(null);

  useEffect(() => {
    setLoading(true);
    Promise.all([listPullRequests(), getQualityGatePolicy()])
      .then(([prRes, pol]) => {
        setPrs(prRes.pull_requests);
        setPolicy(pol);
        if (prRes.pull_requests.length > 0) {
          getPullRequestDetail(prRes.pull_requests[0].id).then(setSelectedPr).catch(() => null);
        }
      })
      .finally(() => setLoading(false));
  }, []);

  const handleSelectPr = async (id: string) => {
    try {
      const detail = await getPullRequestDetail(id);
      setSelectedPr(detail);
    } catch {
      setSelectedPr(null);
    }
  };

  const handleSavePolicy = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!policy) return;
    setSavingPolicy(true);
    setSavedMsg(null);
    try {
      const updated = await updateQualityGatePolicy(policy);
      setPolicy(updated);
      setSavedMsg('Quality gate policy updated.');
    } catch {
      setSavedMsg('Failed to update policy. Ensure ADMIN or FACULTY role.');
    } finally {
      setSavingPolicy(false);
    }
  };

  return (
    <Layout>
      <div className="min-h-screen bg-transparent py-12 px-4 sm:px-6 lg:px-8">
        <div className="max-w-7xl mx-auto space-y-8">
          <div className="space-y-2">
            <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-[#151D33]/90 border border-white/15 text-xs font-mono text-cyan-200 shadow-lg backdrop-blur-md">
              <GitPullRequest className="w-3.5 h-3.5" />
              <span>GitHub PR Quality Gate</span>
            </div>
            <h1 className="text-3xl sm:text-4xl font-black text-[#1E1338]">Pull Request Intelligence</h1>
            <p className="text-sm text-[#3D2E5E] font-medium max-w-2xl">
              Review automated webhook and GitHub Actions quality gates, stale-run protection, policy snapshots, and base-vs-head finding regressions.
            </p>
          </div>

          {loading ? (
            <div className="py-16 flex justify-center">
              <Loader2 className="w-7 h-7 animate-spin text-cyan-400" />
            </div>
          ) : (
            <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
              {/* PR List */}
              <div className="lg:col-span-7 space-y-4">
                <h2 className="text-sm font-bold uppercase tracking-wider text-[#2D2148]">
                  Evaluated Pull Requests ({prs.length})
                </h2>
                {prs.length === 0 ? (
                  <div className="p-8 rounded-2xl bg-[#101629] border border-white/10 text-center space-y-2">
                    <GitPullRequest className="w-7 h-7 text-slate-500 mx-auto" />
                    <p className="text-sm font-semibold text-white">No PR webhook reports received yet</p>
                    <p className="text-xs text-slate-400">
                      Configure a GitHub webhook pointing to <code className="text-cyan-300">/api/v1/integrations/github/webhooks</code> or enable <code className="text-cyan-300">.github/workflows/reposcope-quality.yml</code>.
                    </p>
                  </div>
                ) : (
                  <div className="space-y-3">
                    {prs.map((pr) => {
                      const badge = STATUS_BADGE[pr.latest_gate_status] || STATUS_BADGE.WARNING;
                      return (
                        <button
                          key={pr.id}
                          type="button"
                          onClick={() => handleSelectPr(pr.id)}
                          className={`w-full text-left p-4 rounded-2xl border transition-all cursor-pointer space-y-2 ${
                            selectedPr?.id === pr.id
                              ? 'bg-[#151D33] border-cyan-500/50'
                              : 'bg-[#101629] border-white/10 hover:border-white/25'
                          }`}
                        >
                          <div className="flex items-center justify-between gap-2">
                            <span className="text-sm font-bold text-white truncate">
                              #{pr.pr_number} {pr.title || 'Untitled PR'}
                            </span>
                            <span
                              className={`inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[10px] font-bold font-mono border shrink-0 ${badge.cls}`}
                            >
                              {badge.icon}
                              {badge.label}
                            </span>
                          </div>
                          <div className="flex flex-wrap items-center gap-3 text-[11px] font-mono text-slate-400">
                            <span>{pr.repository_full_name}</span>
                            <span className="inline-flex items-center gap-1">
                              <GitCommit className="w-3 h-3 text-cyan-400" />
                              {pr.base_branch} ← {pr.head_branch} ({pr.head_sha.slice(0, 7)})
                            </span>
                            {pr.is_fork && (
                              <span className="px-2 py-0.5 rounded bg-amber-500/15 text-amber-300">FORK</span>
                            )}
                          </div>
                        </button>
                      );
                    })}
                  </div>
                )}

                {/* Selected PR Analyses */}
                {selectedPr && (
                  <div className="p-5 rounded-2xl bg-[#101629] border border-white/10 space-y-4">
                    <h3 className="text-sm font-bold text-white">
                      Run History — {selectedPr.repository_full_name} #{selectedPr.pr_number}
                    </h3>
                    <div className="space-y-2.5">
                      {selectedPr.analyses.map((a) => {
                        const badge = STATUS_BADGE[a.gate_outcome] || STATUS_BADGE.WARNING;
                        const reasons = (a.summary?.reasons as string[]) || [];
                        return (
                          <div key={a.id} className="p-3.5 rounded-xl bg-[#080B16] border border-white/10 space-y-2">
                            <div className="flex items-center justify-between gap-2 text-xs">
                              <span className="font-mono text-slate-300">
                                {a.base_sha.slice(0, 7)} → {a.head_sha.slice(0, 7)}
                                {a.is_stale && (
                                  <span className="ml-2 px-1.5 py-0.5 rounded bg-slate-700 text-slate-300 text-[10px]">
                                    STALE
                                  </span>
                                )}
                              </span>
                              <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold font-mono border ${badge.cls}`}>
                                {a.gate_outcome}
                              </span>
                            </div>
                            {reasons.length > 0 && (
                              <ul className="space-y-1 text-[11px] text-slate-400">
                                {reasons.map((r, i) => (
                                  <li key={i}>• {r}</li>
                                ))}
                              </ul>
                            )}
                          </div>
                        );
                      })}
                    </div>
                  </div>
                )}
              </div>

              {/* Policy Config */}
              <div className="lg:col-span-5">
                <form
                  onSubmit={handleSavePolicy}
                  className="p-6 rounded-3xl bg-[#101629] border border-white/10 space-y-4"
                >
                  <div className="flex items-center gap-2 border-b border-white/10 pb-3">
                    <Settings className="w-4 h-4 text-purple-400" />
                    <h2 className="text-sm font-bold text-white">Platform Quality Gate Policy</h2>
                  </div>
                  {policy && (
                    <div className="space-y-3 text-xs">
                      <label className="block space-y-1">
                        <span className="text-slate-300">Enforcement Mode</span>
                        <select
                          disabled={!canEditPolicy}
                          value={policy.mode}
                          onChange={(e) => setPolicy({ ...policy, mode: e.target.value })}
                          className="w-full px-3 py-2 rounded-xl bg-[#080B16] border border-white/10 text-white"
                        >
                          <option value="PASS">Advisory (PASS)</option>
                          <option value="WARNING">Warning (Neutral Check)</option>
                          <option value="BLOCKING">Blocking (Fail on Violation)</option>
                        </select>
                      </label>

                      <label className="block space-y-1">
                        <span className="text-slate-300">Minimum Overall Score (0–10)</span>
                        <input
                          type="number"
                          step="0.1"
                          min="0"
                          max="10"
                          disabled={!canEditPolicy}
                          value={policy.min_score}
                          onChange={(e) => setPolicy({ ...policy, min_score: Number(e.target.value) })}
                          className="w-full px-3 py-2 rounded-xl bg-[#080B16] border border-white/10 text-white font-mono"
                        />
                      </label>

                      <label className="block space-y-1">
                        <span className="text-slate-300">Max New HIGH Findings</span>
                        <input
                          type="number"
                          min="0"
                          disabled={!canEditPolicy}
                          value={policy.max_new_high_findings}
                          onChange={(e) => setPolicy({ ...policy, max_new_high_findings: Number(e.target.value) })}
                          className="w-full px-3 py-2 rounded-xl bg-[#080B16] border border-white/10 text-white font-mono"
                        />
                      </label>

                      <label className="flex items-center gap-2 text-slate-300 cursor-pointer pt-1">
                        <input
                          type="checkbox"
                          disabled={!canEditPolicy}
                          checked={policy.block_new_critical}
                          onChange={(e) => setPolicy({ ...policy, block_new_critical: e.target.checked })}
                          className="accent-purple-500"
                        />
                        <span>Block new CRITICAL findings</span>
                      </label>

                      {savedMsg && (
                        <div className="p-2.5 rounded-xl bg-emerald-500/10 border border-emerald-500/30 text-emerald-300 flex items-center gap-1.5">
                          <CheckCircle2 className="w-3.5 h-3.5" />
                          <span>{savedMsg}</span>
                        </div>
                      )}

                      {canEditPolicy ? (
                        <button
                          type="submit"
                          disabled={savingPolicy}
                          className="w-full py-2.5 rounded-xl bg-gradient-to-r from-[#8B5CF6] to-[#3B82F6] text-white font-bold cursor-pointer disabled:opacity-50"
                        >
                          {savingPolicy ? 'Saving...' : 'Save Policy'}
                        </button>
                      ) : (
                        <p className="text-[11px] text-slate-500">
                          Sign in as ADMIN or FACULTY to edit enforcement policies.
                        </p>
                      )}
                    </div>
                  )}
                </form>
              </div>
            </div>
          )}
        </div>
      </div>
    </Layout>
  );
};
