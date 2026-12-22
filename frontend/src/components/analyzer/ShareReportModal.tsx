import React, { useState } from 'react';
import { QRCodeSVG } from 'qrcode.react';
import { X, Share2, Copy, Check, ShieldAlert, Loader2, Trash2, ExternalLink } from 'lucide-react';
import { createShareableReport, revokeShareableReport } from '../../services/api';
import { ShareableReportMeta } from '../../types';

interface ShareReportModalProps {
  isOpen: boolean;
  onClose: () => void;
  analysisId: string;
  targetIdentifier: string;
}

const SECTION_OPTIONS: Array<{ key: string; label: string; warning?: boolean }> = [
  { key: 'overview', label: 'Executive Overview & Overall Score' },
  { key: 'scores', label: '8-Pillar Evaluation Breakdown' },
  { key: 'projects', label: 'Top Evaluated Projects & Summaries' },
  { key: 'tech_stack', label: 'Technology Stack & Languages' },
  { key: 'recommendations', label: 'Improvement Recommendations' },
  { key: 'findings', label: 'Static Analysis Findings (Redacted)' },
  { key: 'architecture', label: 'Architecture Summary' },
  { key: 'reviewer_comments', label: 'Confidential Reviewer Comments', warning: true },
];

export const ShareReportModal: React.FC<ShareReportModalProps> = ({
  isOpen,
  onClose,
  analysisId,
  targetIdentifier,
}) => {
  const [sections, setSections] = useState<Record<string, boolean>>({
    overview: true,
    scores: true,
    projects: true,
    tech_stack: true,
    recommendations: true,
    findings: false,
    architecture: false,
    reviewer_comments: false,
  });
  const [expiryDays, setExpiryDays] = useState<number>(30);
  const [creating, setCreating] = useState(false);
  const [revoking, setRevoking] = useState(false);
  const [copied, setCopied] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [createdReport, setCreatedReport] = useState<ShareableReportMeta | null>(null);

  if (!isOpen) return null;

  const toggleSection = (key: string) => {
    setSections((prev) => ({ ...prev, [key]: !prev[key] }));
  };

  const handleGenerate = async () => {
    setCreating(true);
    setError(null);
    try {
      const res = await createShareableReport({
        analysis_id: analysisId,
        title: `RepoScope Evaluation — ${targetIdentifier}`,
        visible_sections: sections,
        include_reviewer_comments: Boolean(sections.reviewer_comments),
        expiry_days: expiryDays,
      });
      setCreatedReport(res);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Failed to generate shareable link.');
    } finally {
      setCreating(false);
    }
  };

  const handleRevoke = async () => {
    if (!createdReport) return;
    setRevoking(true);
    setError(null);
    try {
      const res = await revokeShareableReport(createdReport.id);
      setCreatedReport(res);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Failed to revoke link.');
    } finally {
      setRevoking(false);
    }
  };

  const handleCopy = async () => {
    if (!createdReport?.share_url) return;
    try {
      await navigator.clipboard.writeText(createdReport.share_url);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      setError('Could not copy automatically. Please select and copy the URL manually.');
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 backdrop-blur-sm p-4">
      <div className="w-full max-w-xl rounded-3xl bg-[#101629] border border-white/10 shadow-2xl overflow-hidden">
        <div className="flex items-center justify-between px-6 py-4 border-b border-white/10 bg-[#151D33]">
          <div className="flex items-center gap-2.5">
            <Share2 className="w-5 h-5 text-cyan-400" />
            <div>
              <h3 className="text-base font-bold text-white">Share Public Evaluation Report</h3>
              <p className="text-[11px] text-slate-400 font-mono">
                Read-only tokenized link with local QR generation
              </p>
            </div>
          </div>
          <button
            onClick={onClose}
            aria-label="Close share modal"
            className="p-2 rounded-xl text-slate-400 hover:text-white hover:bg-white/10 transition-colors cursor-pointer"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="p-6 space-y-5 max-h-[80vh] overflow-y-auto">
          {error && (
            <div className="p-3 rounded-xl bg-rose-500/10 border border-rose-500/30 text-xs text-rose-300 flex items-center gap-2">
              <ShieldAlert className="w-4 h-4 shrink-0" />
              <span>{error}</span>
            </div>
          )}

          {!createdReport ? (
            <>
              <div className="space-y-2">
                <p className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                  Visible Report Sections
                </p>
                <div className="grid grid-cols-1 gap-2">
                  {SECTION_OPTIONS.map((opt) => (
                    <label
                      key={opt.key}
                      className={`flex items-center justify-between p-2.5 rounded-xl border text-xs cursor-pointer transition-colors ${
                        sections[opt.key]
                          ? 'bg-purple-500/10 border-purple-500/40 text-white'
                          : 'bg-[#080B16] border-white/5 text-slate-400'
                      }`}
                    >
                      <span className="flex items-center gap-2">
                        <input
                          type="checkbox"
                          checked={Boolean(sections[opt.key])}
                          onChange={() => toggleSection(opt.key)}
                          className="accent-purple-500 rounded"
                        />
                        <span>{opt.label}</span>
                      </span>
                      {opt.warning && (
                        <span className="text-[10px] px-2 py-0.5 rounded-full bg-amber-500/15 text-amber-300 border border-amber-500/30">
                          Hidden by default
                        </span>
                      )}
                    </label>
                  ))}
                </div>
              </div>

              <div className="flex items-center justify-between gap-4 p-3 rounded-xl bg-[#080B16] border border-white/10">
                <label htmlFor="share-expiry" className="text-xs text-slate-300 font-medium">
                  Link Expiration
                </label>
                <select
                  id="share-expiry"
                  value={expiryDays}
                  onChange={(e) => setExpiryDays(Number(e.target.value))}
                  className="bg-[#151D33] border border-white/10 rounded-lg px-3 py-1.5 text-xs text-white focus:outline-none focus:border-purple-500"
                >
                  <option value={7}>7 days</option>
                  <option value={30}>30 days</option>
                  <option value={90}>90 days</option>
                  <option value={365}>1 year</option>
                </select>
              </div>

              <button
                type="button"
                onClick={handleGenerate}
                disabled={creating}
                className="w-full py-3 rounded-xl text-sm font-bold text-white bg-gradient-to-r from-[#8B5CF6] to-[#3B82F6] hover:from-[#7C3AED] hover:to-[#2563EB] transition-all flex items-center justify-center gap-2 cursor-pointer disabled:opacity-50"
              >
                {creating ? <Loader2 className="w-4 h-4 animate-spin" /> : <Share2 className="w-4 h-4" />}
                <span>Generate Share Link & QR Code</span>
              </button>
            </>
          ) : (
            <div className="space-y-5">
              <div className="flex flex-col sm:flex-row items-center gap-5 p-4 rounded-2xl bg-[#080B16] border border-white/10">
                {createdReport.share_url && createdReport.status === 'ACTIVE' && (
                  <div className="p-3 bg-white rounded-xl shrink-0" aria-label="Share report QR code">
                    <QRCodeSVG value={createdReport.share_url} size={132} level="M" />
                  </div>
                )}
                <div className="space-y-2 flex-1 min-w-0 text-xs">
                  <div className="flex items-center gap-2">
                    <span
                      className={`px-2 py-0.5 rounded-full text-[10px] font-bold uppercase ${
                        createdReport.status === 'ACTIVE'
                          ? 'bg-emerald-500/15 text-emerald-300 border border-emerald-500/30'
                          : 'bg-rose-500/15 text-rose-300 border border-rose-500/30'
                      }`}
                    >
                      {createdReport.status}
                    </span>
                    <span className="text-slate-500 font-mono">v{createdReport.report_version}</span>
                  </div>
                  <p className="text-slate-300">
                    Token prefix: <code className="text-cyan-300">{createdReport.token_prefix}…</code> (raw token is hashed in DB and shown once).
                  </p>
                  {createdReport.share_url && createdReport.status === 'ACTIVE' && (
                    <div className="flex items-center gap-2 pt-1">
                      <input
                        type="text"
                        readOnly
                        value={createdReport.share_url}
                        className="flex-1 min-w-0 px-3 py-2 rounded-lg bg-[#151D33] border border-white/10 text-[11px] font-mono text-slate-200"
                      />
                      <button
                        type="button"
                        onClick={handleCopy}
                        className="px-3 py-2 rounded-lg bg-purple-600 hover:bg-purple-500 text-white text-xs font-semibold flex items-center gap-1 cursor-pointer shrink-0"
                      >
                        {copied ? <Check className="w-3.5 h-3.5" /> : <Copy className="w-3.5 h-3.5" />}
                        <span>{copied ? 'Copied' : 'Copy'}</span>
                      </button>
                    </div>
                  )}
                  {createdReport.expires_at && (
                    <p className="text-[11px] text-slate-500">
                      Expires: {new Date(createdReport.expires_at).toLocaleDateString()}
                    </p>
                  )}
                </div>
              </div>

              <div className="flex items-center justify-between gap-3">
                {createdReport.share_url && createdReport.status === 'ACTIVE' ? (
                  <a
                    href={createdReport.share_url}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex items-center gap-1.5 text-xs text-cyan-400 hover:text-cyan-300 font-semibold"
                  >
                    <ExternalLink className="w-3.5 h-3.5" />
                    <span>Open Public View</span>
                  </a>
                ) : (
                  <span className="text-xs text-slate-500">Link is inactive.</span>
                )}
                {createdReport.status === 'ACTIVE' && (
                  <button
                    type="button"
                    onClick={handleRevoke}
                    disabled={revoking}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-rose-500/15 hover:bg-rose-500/25 border border-rose-500/30 text-xs font-semibold text-rose-300 cursor-pointer disabled:opacity-50"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                    <span>{revoking ? 'Revoking...' : 'Revoke Link'}</span>
                  </button>
                )}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
