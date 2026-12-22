import React, { useEffect, useState } from 'react';
import { useParams, Link } from 'react-router-dom';
import { Layers, ShieldAlert, ExternalLink, Loader2, GitCommit, CheckCircle2, AlertTriangle, Code2, Sun, Moon } from 'lucide-react';
import { PageBackdrop } from '../components/layout/PageBackdrop';
import { useTheme } from '../context/ThemeContext';
import { getPublicSharedReport } from '../services/api';
import { PublicSharedReportData } from '../types';

export const SharedReportPage: React.FC = () => {
  const { token } = useParams<{ token: string }>();
  const { theme, toggleTheme } = useTheme();
  const isLight = theme === 'light';
  const [data, setData] = useState<PublicSharedReportData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!token) {
      setError('Invalid shared report link.');
      setLoading(false);
      return;
    }
    let mounted = true;
    setLoading(true);
    getPublicSharedReport(token)
      .then((res) => {
        if (mounted) {
          setData(res);
          setError(null);
        }
      })
      .catch((err: unknown) => {
        if (mounted) {
          setError(err instanceof Error ? err.message : 'This shared report link is unavailable.');
        }
      })
      .finally(() => {
        if (mounted) setLoading(false);
      });
    return () => {
      mounted = false;
    };
  }, [token]);

  return (
    <div
      className={`relative min-h-screen overflow-x-clip transition-colors duration-300 ${
        isLight
          ? 'workspace-light-theme bg-[#EED4CB] text-[#132C38]'
          : 'workspace-dark-theme bg-[#0B0D1C] text-slate-100'
      }`}
    >
      <PageBackdrop variant="workspace" />
      <div className="relative z-10">
      {/* Minimal public header — no private user nav or account controls */}
      <header
        className={`border-b backdrop-blur-xl ${
          isLight
            ? 'border-[#59B0B5]/55 bg-[#BFE5DF]/80'
            : 'border-white/10 bg-[#0B0D1C]/85'
        }`}
      >
        <div className="max-w-6xl mx-auto px-4 sm:px-6 h-16 flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-xl bg-gradient-to-tr from-[#8B5CF6] to-[#22D3EE] p-[1.5px]">
              <div className="w-full h-full rounded-[10px] bg-[#080B16] flex items-center justify-center">
                <Layers className="w-4 h-4 text-cyan-300" />
              </div>
            </div>
            <div>
              <span className="text-sm font-black text-white">RepoScope Public Report</span>
              <span className="block text-[10px] text-slate-400 font-mono">Read-Only Verified Snapshot</span>
            </div>
          </div>
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={toggleTheme}
              aria-label={isLight ? 'Switch to dark mode' : 'Switch to light mode'}
              className={`p-2 rounded-xl border cursor-pointer ${
                isLight
                  ? 'bg-[#D8F2EE]/85 border-[#57ACB2]/50 text-[#0F3542]'
                  : 'bg-[#101629] border-white/10 text-amber-300'
              }`}
            >
              {isLight ? <Moon className="w-4 h-4" /> : <Sun className="w-4 h-4" />}
            </button>
            <Link
              to="/"
              className="text-xs font-semibold text-purple-300 hover:text-cyan-300 transition-colors"
            >
              About RepoScope →
            </Link>
          </div>
        </div>
      </header>

      <main className="max-w-6xl mx-auto px-4 sm:px-6 py-10 space-y-8">
        {loading && (
          <div className="flex flex-col items-center justify-center py-24 space-y-3 text-slate-400">
            <Loader2 className="w-8 h-8 animate-spin text-purple-400" />
            <p className="text-sm font-mono">Loading shared evaluation report...</p>
          </div>
        )}

        {!loading && error && (
          <div className="max-w-lg mx-auto rounded-3xl bg-[#101629] border border-rose-500/30 p-8 text-center space-y-4">
            <div className="w-12 h-12 mx-auto rounded-2xl bg-rose-500/15 flex items-center justify-center">
              <ShieldAlert className="w-6 h-6 text-rose-400" />
            </div>
            <h1 className="text-xl font-black text-white">Report Unavailable</h1>
            <p className="text-sm text-slate-400">{error}</p>
            <Link
              to="/"
              className="inline-block px-5 py-2.5 rounded-xl text-xs font-bold text-white bg-gradient-to-r from-purple-600 to-blue-600"
            >
              Return Home
            </Link>
          </div>
        )}

        {!loading && data && (
          <>
            {/* Report Banner */}
            <div className="rounded-3xl bg-gradient-to-r from-[#151D33] via-[#1B2542] to-[#151D33] border border-white/10 p-6 sm:p-8 space-y-4">
              <div className="flex flex-wrap items-center gap-2 text-[11px] font-mono">
                <span className="px-2.5 py-1 rounded-full bg-emerald-500/15 text-emerald-300 border border-emerald-500/30 font-bold">
                  READ-ONLY SNAPSHOT
                </span>
                <span className="px-2.5 py-1 rounded-full bg-purple-500/15 text-purple-300 border border-purple-500/30">
                  Rubric v{data.rubric_version}
                </span>
                <span className="px-2.5 py-1 rounded-full bg-cyan-500/15 text-cyan-300 border border-cyan-500/30">
                  Analyzer v{data.analyzer_version}
                </span>
                <span className="px-2.5 py-1 rounded-full bg-white/5 text-slate-300 border border-white/10">
                  Report v{data.report_version}
                </span>
                {data.commit_sha && (
                  <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full bg-[#080B16] text-slate-300 border border-white/10">
                    <GitCommit className="w-3 h-3 text-cyan-400" />
                    {data.commit_sha.slice(0, 8)}
                  </span>
                )}
              </div>

              <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-4">
                <div className="space-y-1">
                  <h1 className="text-2xl sm:text-3xl font-black text-white">{data.title}</h1>
                  {data.overview && (
                    <p className="text-xs text-slate-400 font-mono">
                      Target: {data.overview.target_identifier} ({data.overview.target_type})
                      {data.evaluation_date ? ` • Evaluated ${new Date(data.evaluation_date).toLocaleDateString()}` : ''}
                    </p>
                  )}
                </div>
                {data.overview && (
                  <div className="text-left sm:text-right">
                    <div className="text-4xl font-black font-mono bg-gradient-to-r from-emerald-400 to-cyan-300 bg-clip-text text-transparent">
                      {data.overview.overall_score.toFixed(1)}
                      <span className="text-lg text-slate-400"> / 10</span>
                    </div>
                    <p className="text-[11px] text-slate-400">
                      {data.overview.total_repositories_found} repositories inspected
                    </p>
                  </div>
                )}
              </div>

              {data.is_demo && (
                <div className="p-3 rounded-xl bg-amber-500/10 border border-amber-500/30 text-xs text-amber-200 flex items-center gap-2">
                  <AlertTriangle className="w-4 h-4 shrink-0" />
                  <span>This snapshot was generated in Demo Mode for illustrative display.</span>
                </div>
              )}
            </div>

            {/* Projects */}
            {data.projects && data.projects.length > 0 && (
              <section className="space-y-4">
                <h2 className="text-xl font-black text-[#1E1338]">Evaluated Projects</h2>
                <div className="grid grid-cols-1 gap-6">
                  {data.projects.map((p, idx) => (
                    <div
                      key={`${p.name}-${idx}`}
                      className="rounded-3xl bg-[#101629] border border-white/10 p-6 space-y-5"
                    >
                      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-white/10 pb-4">
                        <div>
                          <div className="flex items-center gap-2">
                            <span className="text-xs font-mono font-bold px-2 py-0.5 rounded-md bg-purple-500/20 text-purple-300">
                              #{p.rank}
                            </span>
                            <h3 className="text-lg font-bold text-white">{p.name}</h3>
                          </div>
                          {p.description && <p className="text-xs text-slate-400 mt-1">{p.description}</p>}
                        </div>
                        <div className="flex items-center gap-4">
                          <span className="text-2xl font-black font-mono text-emerald-400">
                            {p.overall_score.toFixed(1)}/10
                          </span>
                          <a
                            href={p.repo_url}
                            target="_blank"
                            rel="noreferrer"
                            className="inline-flex items-center gap-1 text-xs text-cyan-400 hover:text-cyan-300 font-semibold"
                          >
                            <span>Repo</span>
                            <ExternalLink className="w-3.5 h-3.5" />
                          </a>
                        </div>
                      </div>

                      {p.criteria_breakdown && p.criteria_breakdown.length > 0 && (
                        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
                          {p.criteria_breakdown.map((c, ci) => (
                            <div key={ci} className="p-3 rounded-xl bg-[#080B16] border border-white/5 space-y-1.5">
                              <div className="flex items-center justify-between text-xs">
                                <span className="text-slate-300 truncate pr-2">{c.name}</span>
                                <span className="font-mono font-bold text-cyan-300">{c.score.toFixed(1)}</span>
                              </div>
                              <div className="w-full h-1.5 rounded-full bg-white/5 overflow-hidden">
                                <div
                                  className="h-full bg-gradient-to-r from-purple-500 to-cyan-400 rounded-full"
                                  style={{ width: `${Math.min(100, (c.score / 10) * 100)}%` }}
                                />
                              </div>
                            </div>
                          ))}
                        </div>
                      )}

                      {p.tech_stack && p.tech_stack.length > 0 && (
                        <div className="flex flex-wrap gap-2 items-center">
                          <Code2 className="w-3.5 h-3.5 text-purple-400" />
                          {p.tech_stack.map((t, ti) => (
                            <span
                              key={ti}
                              className="px-2.5 py-1 rounded-lg bg-[#151D33] border border-white/10 text-[11px] text-slate-200 font-mono"
                            >
                              {t.name}
                            </span>
                          ))}
                        </div>
                      )}

                      {p.recommendations && p.recommendations.length > 0 && (
                        <div className="space-y-1.5 pt-2 border-t border-white/5">
                          <p className="text-xs font-bold uppercase tracking-wider text-slate-400">
                            Recommendations
                          </p>
                          <ul className="space-y-1 text-xs text-slate-300">
                            {p.recommendations.map((rec, ri) => (
                              <li key={ri} className="flex items-start gap-2">
                                <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400 shrink-0 mt-0.5" />
                                <span>{rec}</span>
                              </li>
                            ))}
                          </ul>
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              </section>
            )}

            {/* Findings (only when explicitly permitted by share config) */}
            {data.findings && (
              <section className="space-y-3">
                <h2 className="text-xl font-black text-[#1E1338]">Selected Technical Findings ({data.findings.length})</h2>
                {data.findings.length === 0 ? (
                  <p className="text-sm text-slate-400">No findings included in this shared snapshot.</p>
                ) : (
                  <div className="space-y-2.5">
                    {data.findings.map((f, idx) => (
                      <div key={idx} className="p-4 rounded-2xl bg-[#101629] border border-white/10 space-y-1">
                        <div className="flex items-center justify-between gap-2 text-xs">
                          <span className="font-bold text-white">{f.title}</span>
                          <span className="px-2 py-0.5 rounded-md bg-amber-500/15 text-amber-300 font-mono text-[10px]">
                            {f.severity}
                          </span>
                        </div>
                        <p className="text-xs text-slate-400">{f.evidence_summary}</p>
                        {f.file_path && (
                          <p className="text-[11px] font-mono text-cyan-400">
                            {f.file_path}
                            {f.start_line ? `:${f.start_line}` : ''}
                          </p>
                        )}
                      </div>
                    ))}
                  </div>
                )}
              </section>
            )}

            {/* Reviewer comments (only when explicitly enabled) */}
            {data.reviewer_comments && data.reviewer_comments.length > 0 && (
              <section className="space-y-3">
                <h2 className="text-xl font-black text-[#1E1338]">Reviewer Notes</h2>
                <div className="space-y-2.5">
                  {data.reviewer_comments.map((rc, idx) => (
                    <div key={idx} className="p-4 rounded-2xl bg-[#101629] border border-purple-500/20 space-y-1">
                      <span className="text-[10px] font-bold uppercase text-purple-300 font-mono">{rc.verdict}</span>
                      <p className="text-xs text-slate-300">{rc.comment}</p>
                    </div>
                  ))}
                </div>
              </section>
            )}
          </>
        )}
      </main>
      </div>
    </div>
  );
};
