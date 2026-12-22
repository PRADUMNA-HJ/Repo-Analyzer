import React, { useState, useEffect, useCallback } from 'react';
import {
  DependencyItem,
  DependencyScanSummary,
} from '../../types';
import { getDependencies, scanDependencies } from '../../services/api';
import {
  ShieldAlert,
  Package,
  RefreshCw,
  Loader2,
  AlertTriangle,
  Scale,
  CheckCircle2,
  X,
  ExternalLink,
} from 'lucide-react';

interface DependencySecurityPanelProps {
  analysisId: string;
}

const SEV_COLOR: Record<string, string> = {
  CRITICAL: 'bg-rose-500/20 text-rose-300 border-rose-500/40',
  HIGH: 'bg-orange-500/20 text-orange-300 border-orange-500/40',
  MEDIUM: 'bg-amber-500/20 text-amber-300 border-amber-500/40',
  LOW: 'bg-cyan-500/20 text-cyan-300 border-cyan-500/40',
  UNKNOWN: 'bg-slate-500/20 text-slate-300 border-slate-500/30',
};

export const DependencySecurityPanel: React.FC<DependencySecurityPanelProps> = ({ analysisId }) => {
  const [summary, setSummary] = useState<DependencyScanSummary | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [scanning, setScanning] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);
  const [ecosystemFilter, setEcosystemFilter] = useState<string>('');
  const [severityFilter, setSeverityFilter] = useState<string>('');
  const [searchQuery, setSearchQuery] = useState<string>('');
  const [selectedDep, setSelectedDep] = useState<DependencyItem | null>(null);

  const loadDeps = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await getDependencies(analysisId, {
        ecosystem: ecosystemFilter || undefined,
        severity: severityFilter || undefined,
        q: searchQuery.trim() || undefined,
      });
      setSummary(data);
    } catch {
      setSummary(null);
    } finally {
      setLoading(false);
    }
  }, [analysisId, ecosystemFilter, severityFilter, searchQuery]);

  useEffect(() => {
    loadDeps();
  }, [loadDeps]);

  const handleScan = async () => {
    setScanning(true);
    setError(null);
    try {
      await scanDependencies(analysisId);
      await loadDeps();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Dependency scan failed.');
    } finally {
      setScanning(false);
    }
  };

  const ecosystems = Array.from(new Set((summary?.items || []).map((d) => d.ecosystem)));

  return (
    <div className="space-y-5">
      {/* Header Bar */}
      <div className="p-4 rounded-2xl bg-[#101629] border border-white/10 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <Package className="w-5 h-5 text-cyan-400" />
          <div>
            <h3 className="text-sm font-bold text-white">Dependency & Security Intelligence (SCA)</h3>
            <p className="text-[11px] text-slate-400">
              Static manifest & lockfile analysis queried against OSV.dev advisories. Never installs or executes packages.
            </p>
          </div>
        </div>
        <button
          type="button"
          disabled={scanning}
          onClick={handleScan}
          className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl text-xs font-bold text-white bg-gradient-to-r from-cyan-600 to-blue-600 hover:from-cyan-500 hover:to-blue-500 cursor-pointer disabled:opacity-50"
        >
          {scanning ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <RefreshCw className="w-3.5 h-3.5" />}
          <span>{summary ? 'Re-scan Dependencies' : 'Run Dependency Scan'}</span>
        </button>
      </div>

      {error && (
        <div className="p-3 rounded-xl bg-rose-500/10 border border-rose-500/30 text-rose-300 text-xs flex items-center gap-2">
          <AlertTriangle className="w-4 h-4" />
          <span>{error}</span>
        </div>
      )}

      {loading ? (
        <div className="p-12 rounded-2xl bg-[#101629] border border-white/10 flex flex-col items-center gap-2 text-slate-400">
          <Loader2 className="w-6 h-6 animate-spin text-cyan-400" />
          <span className="text-sm">Loading dependency snapshot...</span>
        </div>
      ) : !summary ? (
        <div className="p-12 rounded-2xl bg-[#101629] border border-white/10 text-center space-y-3">
          <Package className="w-10 h-10 text-cyan-400 mx-auto" />
          <h4 className="text-base font-bold text-white">No Dependency Scan Yet</h4>
          <p className="text-xs text-slate-400 max-w-md mx-auto">
            Click &ldquo;Run Dependency Scan&rdquo; to parse manifests/lockfiles, detect licenses, and check known advisories via OSV.dev.
          </p>
        </div>
      ) : (
        <div className="space-y-5">
          {/* Honest Scan Status Banner */}
          {summary.scan_status !== 'COMPLETED' && (
            <div className="p-3.5 rounded-xl bg-amber-500/10 border border-amber-500/30 text-amber-200 text-xs flex items-start gap-2">
              <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5 text-amber-400" />
              <span>
                Scan Status: <strong>{summary.scan_status}</strong>
                {summary.error_message ? ` — ${summary.error_message}` : ''}
                {summary.scan_status === 'UNAVAILABLE' && ' (Do not interpret as zero vulnerabilities.)'}
              </span>
            </div>
          )}

          {/* KPI Strip */}
          <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-6 gap-3">
            <div className="p-3.5 rounded-2xl bg-[#101629] border border-white/10">
              <div className="text-[10px] font-mono uppercase text-slate-400">Total Deps</div>
              <div className="text-2xl font-black text-white font-mono">{summary.total_count}</div>
            </div>
            <div className="p-3.5 rounded-2xl bg-[#101629] border border-cyan-500/20">
              <div className="text-[10px] font-mono uppercase text-cyan-300">Direct</div>
              <div className="text-2xl font-black text-cyan-400 font-mono">{summary.direct_count}</div>
            </div>
            <div className="p-3.5 rounded-2xl bg-[#101629] border border-purple-500/20">
              <div className="text-[10px] font-mono uppercase text-purple-300">Transitive</div>
              <div className="text-2xl font-black text-purple-400 font-mono">{summary.transitive_count}</div>
            </div>
            <div className="p-3.5 rounded-2xl bg-[#101629] border border-rose-500/25">
              <div className="text-[10px] font-mono uppercase text-rose-300">Crit / High</div>
              <div className="text-2xl font-black text-rose-400 font-mono">
                {(summary.vuln_counts?.CRITICAL ?? 0) + (summary.vuln_counts?.HIGH ?? 0)}
              </div>
            </div>
            <div className="p-3.5 rounded-2xl bg-[#101629] border border-amber-500/20">
              <div className="text-[10px] font-mono uppercase text-amber-300">Unresolved Ver</div>
              <div className="text-2xl font-black text-amber-400 font-mono">{summary.unknown_version_count}</div>
            </div>
            <div className="p-3.5 rounded-2xl bg-[#101629] border border-emerald-500/20">
              <div className="text-[10px] font-mono uppercase text-emerald-300">License Review</div>
              <div className="text-2xl font-black text-emerald-400 font-mono">
                {summary.license_summary?.by_risk?.REVIEW_REQUIRED ?? 0}
              </div>
            </div>
          </div>

          {/* Filters */}
          <div className="p-3 rounded-2xl bg-[#101629] border border-white/10 flex flex-wrap gap-2 items-center">
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search packages..."
              aria-label="Search dependencies"
              className="flex-1 min-w-[180px] px-3 py-1.5 rounded-xl bg-[#080B16] border border-white/10 text-xs text-white"
            />
            <select
              aria-label="Filter by ecosystem"
              value={ecosystemFilter}
              onChange={(e) => setEcosystemFilter(e.target.value)}
              className="px-3 py-1.5 rounded-xl bg-[#080B16] border border-white/10 text-xs text-slate-200"
            >
              <option value="">All Ecosystems</option>
              {ecosystems.map((e) => (
                <option key={e} value={e}>{e}</option>
              ))}
            </select>
            <select
              aria-label="Filter by advisory severity"
              value={severityFilter}
              onChange={(e) => setSeverityFilter(e.target.value)}
              className="px-3 py-1.5 rounded-xl bg-[#080B16] border border-white/10 text-xs text-slate-200"
            >
              <option value="">All Severities</option>
              <option value="CRITICAL">Critical</option>
              <option value="HIGH">High</option>
              <option value="MEDIUM">Medium</option>
              <option value="LOW">Low</option>
            </select>
            <span className="text-[10px] font-mono text-slate-400 ml-auto">
              Last checked: {new Date(summary.last_checked_at).toLocaleString()}
            </span>
          </div>

          {/* Dependency Table */}
          <div className="rounded-2xl bg-[#101629] border border-white/10 overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="bg-[#080B16] border-b border-white/10 text-[10px] font-mono uppercase text-slate-400">
                  <th className="p-3">Package</th>
                  <th className="p-3">Ecosystem</th>
                  <th className="p-3">Declared / Resolved</th>
                  <th className="p-3">Type</th>
                  <th className="p-3">License</th>
                  <th className="p-3">Advisories</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-white/5 text-slate-200">
                {(summary.items || []).map((dep) => (
                  <tr
                    key={dep.id}
                    onClick={() => setSelectedDep(dep)}
                    className="hover:bg-white/[0.03] cursor-pointer transition-colors"
                  >
                    <td className="p-3 font-mono font-bold text-white">{dep.package_name}</td>
                    <td className="p-3 text-slate-400">{dep.ecosystem}</td>
                    <td className="p-3 font-mono">
                      {dep.resolved_version ? (
                        <span className="text-emerald-300">{dep.resolved_version}</span>
                      ) : (
                        <span className="text-amber-300">{dep.declared_version || 'unresolved'}</span>
                      )}
                    </td>
                    <td className="p-3">{dep.is_direct ? 'Direct' : 'Transitive'}</td>
                    <td className="p-3 font-mono text-[11px]">
                      <span className={dep.license_risk === 'REVIEW_REQUIRED' ? 'text-amber-300' : 'text-slate-300'}>
                        {dep.license_spdx || 'Unknown'}
                      </span>
                    </td>
                    <td className="p-3">
                      {dep.vulnerabilities.length === 0 ? (
                        <span className="inline-flex items-center gap-1 text-emerald-400 text-[11px]">
                          <CheckCircle2 className="w-3.5 h-3.5" /> None found
                        </span>
                      ) : (
                        <span className={`px-2 py-0.5 rounded border text-[10px] font-mono font-bold ${SEV_COLOR[dep.vulnerabilities[0].severity] || SEV_COLOR.UNKNOWN}`}>
                          {dep.vulnerabilities.length} ({dep.vulnerabilities[0].severity})
                        </span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="p-3 rounded-xl bg-[#101629] border border-white/5 text-[11px] text-slate-400 flex items-center gap-2">
            <Scale className="w-4 h-4 text-slate-500 shrink-0" />
            <span>
              {summary.license_summary?.disclaimer || 'License classifications are informational engineering compliance metadata, not legal advice.'}
            </span>
          </div>
        </div>
      )}

      {/* Package Detail Modal */}
      {selectedDep && (
        <div className="fixed inset-0 z-50 bg-black/80 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="w-full max-w-xl max-h-[85vh] overflow-y-auto rounded-3xl bg-[#101629] border border-cyan-500/30 p-6 space-y-4">
            <div className="flex items-start justify-between">
              <div>
                <div className="text-[10px] font-mono uppercase text-cyan-400">{selectedDep.ecosystem}</div>
                <h3 className="text-lg font-black text-white font-mono">{selectedDep.package_name}</h3>
              </div>
              <button type="button" onClick={() => setSelectedDep(null)} aria-label="Close package details" className="p-1.5 text-slate-400 hover:text-white cursor-pointer">
                <X className="w-5 h-5" />
              </button>
            </div>
            <div className="p-3 rounded-xl bg-[#080B16] border border-white/10 text-xs font-mono space-y-1 text-slate-300">
              <div>Resolved: <span className="text-emerald-300">{selectedDep.resolved_version || 'Not resolved (no lockfile)'}</span></div>
              <div>Declared: {selectedDep.declared_version || 'n/a'}</div>
              <div>Type: {selectedDep.is_direct ? 'Direct' : 'Transitive'} • License: {selectedDep.license_spdx || 'Unknown'} ({selectedDep.license_risk})</div>
              {selectedDep.purl && <div className="text-slate-500 break-all">PURL: {selectedDep.purl}</div>}
            </div>
            <div className="space-y-2">
              <div className="text-xs font-bold text-white flex items-center gap-1.5">
                <ShieldAlert className="w-4 h-4 text-rose-400" />
                Known Advisories ({selectedDep.vulnerabilities.length})
              </div>
              {selectedDep.vulnerabilities.length === 0 ? (
                <p className="text-xs text-slate-400">No matching advisories returned for this package snapshot.</p>
              ) : (
                selectedDep.vulnerabilities.map((v) => (
                  <div key={v.id} className="p-3 rounded-xl bg-[#080B16] border border-rose-500/25 space-y-1 text-xs">
                    <div className="flex items-center justify-between gap-2 font-mono">
                      <span className="text-rose-300 font-bold">{v.cve_id || v.advisory_id}</span>
                      <span className={`px-2 py-0.5 rounded border text-[10px] ${SEV_COLOR[v.severity] || SEV_COLOR.UNKNOWN}`}>{v.severity}</span>
                    </div>
                    <p className="text-slate-200">{v.summary}</p>
                    <p className="text-[11px] text-emerald-300">
                      {v.fixed_version ? `Fixed in version: ${v.fixed_version}` : 'No fixed version listed in advisory.'}
                    </p>
                    <p className="text-[10px] text-slate-500 italic">{v.reachability_note}</p>
                    {v.references?.[0]?.url && (
                      <a href={v.references[0].url} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 text-cyan-300 text-[11px] hover:underline">
                        Advisory Reference <ExternalLink className="w-3 h-3" />
                      </a>
                    )}
                  </div>
                ))
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
