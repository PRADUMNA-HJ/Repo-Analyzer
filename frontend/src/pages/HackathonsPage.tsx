import React, { useEffect, useState } from 'react';
import { Layout } from '../components/layout/Layout';
import { useAuth } from '../context/AuthContext';
import {
  listHackathons,
  createHackathon,
  listHackathonSubmissions,
  createHackathonTeam,
  createHackathonSubmission,
  submitReviewerEvaluation,
  getHackathonLeaderboard,
  publishHackathonResults,
  downloadSubmissionPdf,
} from '../services/api';
import { HackathonSummary, HackathonSubmission, LeaderboardEntry } from '../types';
import {
  Trophy,
  Plus,
  Users,
  Send,
  ClipboardCheck,
  EyeOff,
  Loader2,
  Download,
  Award,
  AlertCircle,
  CheckCircle2,
  ExternalLink,
} from 'lucide-react';

export const HackathonsPage: React.FC = () => {
  const { user } = useAuth();
  const isOrganizer = user?.role === 'ADMIN' || user?.role === 'FACULTY';
  const canJudge = user?.role === 'ADMIN' || user?.role === 'FACULTY' || user?.role === 'REVIEWER';

  const [hackathons, setHackathons] = useState<HackathonSummary[]>([]);
  const [selectedId, setSelectedId] = useState<string>('');
  const [submissions, setSubmissions] = useState<HackathonSubmission[]>([]);
  const [blindMasked, setBlindMasked] = useState(false);
  const [leaderboard, setLeaderboard] = useState<LeaderboardEntry[]>([]);
  const [activeTab, setActiveTab] = useState<'submissions' | 'leaderboard' | 'submit'>('submissions');
  const [loading, setLoading] = useState(true);
  const [message, setMessage] = useState<{ type: 'success' | 'error'; text: string } | null>(null);

  // Create hackathon form
  const [showCreate, setShowCreate] = useState(false);
  const [newName, setNewName] = useState('');
  const [newTheme, setNewTheme] = useState('');
  const [newBlind, setNewBlind] = useState(false);

  // Team & Submission forms
  const [teamName, setTeamName] = useState('');
  const [createdTeamId, setCreatedTeamId] = useState('');
  const [subName, setSubName] = useState('');
  const [subGithubUrl, setSubGithubUrl] = useState('');
  const [subDesc, setSubDesc] = useState('');

  // Judging modal state
  const [judgingSub, setJudgingSub] = useState<HackathonSubmission | null>(null);
  const [criterionScores, setCriterionScores] = useState<Record<string, number>>({});
  const [judgeComment, setJudgeComment] = useState('');

  const selectedHackathon = hackathons.find((h) => h.id === selectedId) || null;

  const loadHackathons = async () => {
    setLoading(true);
    try {
      const res = await listHackathons();
      setHackathons(res.hackathons);
      if (res.hackathons.length > 0 && !selectedId) {
        setSelectedId(res.hackathons[0].id);
      }
    } catch {
      setMessage({ type: 'error', text: 'Unable to load hackathons.' });
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadHackathons();
  }, []);

  useEffect(() => {
    if (!selectedId) return;
    listHackathonSubmissions(selectedId)
      .then((res) => {
        setSubmissions(res.submissions);
        setBlindMasked(res.blind_judging);
      })
      .catch(() => setSubmissions([]));

    getHackathonLeaderboard(selectedId)
      .then((res) => setLeaderboard(res.rankings))
      .catch(() => setLeaderboard([]));
  }, [selectedId]);

  const handleCreateHackathon = async (e: React.FormEvent) => {
    e.preventDefault();
    setMessage(null);
    const now = new Date();
    const end = new Date(now.getTime() + 14 * 86400 * 1000);
    const deadline = new Date(now.getTime() + 10 * 86400 * 1000);
    try {
      const hk = await createHackathon({
        name: newName,
        theme: newTheme || 'Software Engineering',
        description: `RepoScope evaluated hackathon: ${newName}`,
        start_date: now.toISOString(),
        end_date: end.toISOString(),
        submission_deadline: deadline.toISOString(),
        blind_judging: newBlind,
        status: 'SUBMISSION_OPEN',
      });
      setHackathons((prev) => [hk, ...prev]);
      setSelectedId(hk.id);
      setShowCreate(false);
      setNewName('');
      setNewTheme('');
      setMessage({ type: 'success', text: `Hackathon "${hk.name}" created.` });
    } catch (err: unknown) {
      setMessage({ type: 'error', text: err instanceof Error ? err.message : 'Failed to create hackathon.' });
    }
  };

  const handleRegisterAndSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedId) return;
    setMessage(null);
    try {
      let teamId = createdTeamId;
      if (!teamId) {
        const team = await createHackathonTeam(selectedId, teamName.trim() || `${subName} Team`);
        teamId = team.id;
        setCreatedTeamId(teamId);
      }
      await createHackathonSubmission(selectedId, {
        team_id: teamId,
        project_name: subName,
        github_url: subGithubUrl,
        short_description: subDesc,
      });
      const updated = await listHackathonSubmissions(selectedId);
      setSubmissions(updated.submissions);
      setSubName('');
      setSubGithubUrl('');
      setSubDesc('');
      setActiveTab('submissions');
      setMessage({ type: 'success', text: 'Project submission recorded with immutable version snapshot.' });
    } catch (err: unknown) {
      setMessage({ type: 'error', text: err instanceof Error ? err.message : 'Submission failed.' });
    }
  };

  const openJudgePanel = (sub: HackathonSubmission) => {
    setJudgingSub(sub);
    const defaults: Record<string, number> = {};
    selectedHackathon?.rubric_json.forEach((c) => {
      defaults[c.criterion_id] = 7;
    });
    setCriterionScores(defaults);
    setJudgeComment('');
  };

  const handleSaveReview = async (finalize: boolean) => {
    if (!selectedId || !judgingSub) return;
    setMessage(null);
    try {
      await submitReviewerEvaluation(selectedId, judgingSub.id, {
        criterion_scores: criterionScores,
        comments: judgeComment,
        finalize,
      });
      const updated = await listHackathonSubmissions(selectedId);
      setSubmissions(updated.submissions);
      setJudgingSub(null);
      setMessage({
        type: 'success',
        text: finalize ? 'Judge evaluation finalized.' : 'Draft evaluation saved.',
      });
    } catch (err: unknown) {
      setMessage({ type: 'error', text: err instanceof Error ? err.message : 'Evaluation failed.' });
    }
  };

  const handlePublishResults = async () => {
    if (!selectedId) return;
    try {
      const res = await publishHackathonResults(selectedId, 'average');
      setLeaderboard(res.rankings);
      setActiveTab('leaderboard');
      setMessage({ type: 'success', text: `Results v${res.version_number} published.` });
      await loadHackathons();
    } catch (err: unknown) {
      setMessage({ type: 'error', text: err instanceof Error ? err.message : 'Failed to publish results.' });
    }
  };

  return (
    <Layout>
      <div className="min-h-screen bg-transparent py-12 px-4 sm:px-6 lg:px-8">
        <div className="max-w-7xl mx-auto space-y-8">
          {/* Header */}
          <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-4">
            <div className="space-y-2">
              <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-[#151D33]/90 border border-white/15 text-xs font-mono text-purple-200 shadow-lg backdrop-blur-md">
                <Trophy className="w-3.5 h-3.5 text-amber-400" />
                <span>Hackathon Evaluation Workspace</span>
              </div>
              <h1 className="text-3xl sm:text-4xl font-black text-[#1E1338]">Hackathons & Judging</h1>
              <p className="text-sm text-[#3D2E5E] font-medium max-w-2xl">
                Manage events, team submissions, blind peer review, versioned judging rubrics, and transparent rankings that keep automated RepoScope technical scores separate from human judge scores.
              </p>
            </div>
            {isOrganizer && (
              <button
                type="button"
                onClick={() => setShowCreate((v) => !v)}
                className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl text-xs font-bold text-white bg-gradient-to-r from-[#8B5CF6] to-[#3B82F6] shadow-lg shadow-purple-600/30 cursor-pointer"
              >
                <Plus className="w-4 h-4" />
                <span>New Hackathon</span>
              </button>
            )}
          </div>

          {message && (
            <div
              className={`p-3.5 rounded-xl border text-xs flex items-center gap-2 ${
                message.type === 'success'
                  ? 'bg-emerald-500/10 border-emerald-500/30 text-emerald-300'
                  : 'bg-rose-500/10 border-rose-500/30 text-rose-300'
              }`}
            >
              {message.type === 'success' ? <CheckCircle2 className="w-4 h-4" /> : <AlertCircle className="w-4 h-4" />}
              <span>{message.text}</span>
            </div>
          )}

          {/* Create Hackathon Drawer */}
          {showCreate && isOrganizer && (
            <form
              onSubmit={handleCreateHackathon}
              className="p-6 rounded-3xl bg-[#101629] border border-purple-500/30 space-y-4"
            >
              <h2 className="text-base font-bold text-white">Create Hackathon Event</h2>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <input
                  required
                  value={newName}
                  onChange={(e) => setNewName(e.target.value)}
                  placeholder="Hackathon Name (e.g. CSE Spring Buildathon 2026)"
                  className="px-4 py-2.5 rounded-xl bg-[#080B16] border border-white/10 text-sm text-white"
                />
                <input
                  value={newTheme}
                  onChange={(e) => setNewTheme(e.target.value)}
                  placeholder="Theme (e.g. AI Developer Tooling)"
                  className="px-4 py-2.5 rounded-xl bg-[#080B16] border border-white/10 text-sm text-white"
                />
              </div>
              <label className="inline-flex items-center gap-2 text-xs text-slate-300 cursor-pointer">
                <input
                  type="checkbox"
                  checked={newBlind}
                  onChange={(e) => setNewBlind(e.target.checked)}
                  className="accent-purple-500"
                />
                <span>Enable blind judging mode (hide team identity from judges until published)</span>
              </label>
              <div className="flex gap-3">
                <button
                  type="submit"
                  className="px-4 py-2 rounded-xl bg-purple-600 hover:bg-purple-500 text-xs font-bold text-white cursor-pointer"
                >
                  Create Event
                </button>
                <button
                  type="button"
                  onClick={() => setShowCreate(false)}
                  className="px-4 py-2 rounded-xl bg-white/5 text-xs font-semibold text-slate-300 cursor-pointer"
                >
                  Cancel
                </button>
              </div>
            </form>
          )}

          {loading ? (
            <div className="py-16 flex justify-center">
              <Loader2 className="w-7 h-7 animate-spin text-purple-400" />
            </div>
          ) : hackathons.length === 0 ? (
            <div className="p-12 rounded-3xl bg-[#101629] border border-white/10 text-center space-y-2">
              <Trophy className="w-8 h-8 text-slate-500 mx-auto" />
              <p className="text-sm font-semibold text-white">No hackathons yet</p>
              <p className="text-xs text-slate-400">
                Sign in as FACULTY or ADMIN to create the first hackathon evaluation workspace.
              </p>
            </div>
          ) : (
            <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
              {/* Event Selector Sidebar */}
              <div className="lg:col-span-4 space-y-3">
                {hackathons.map((h) => (
                  <button
                    key={h.id}
                    type="button"
                    onClick={() => setSelectedId(h.id)}
                    className={`w-full text-left p-4 rounded-2xl border transition-all cursor-pointer space-y-1.5 ${
                      selectedId === h.id
                        ? 'bg-[#151D33] border-purple-500/60 shadow-lg shadow-purple-500/10'
                        : 'bg-[#101629] border-white/10 hover:border-white/25'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-sm font-bold text-white truncate">{h.name}</span>
                      <span className="text-[10px] font-mono px-2 py-0.5 rounded-full bg-cyan-500/15 text-cyan-300 border border-cyan-500/30 shrink-0">
                        {h.status}
                      </span>
                    </div>
                    <p className="text-xs text-slate-400 truncate">{h.theme || 'General Engineering'}</p>
                    <div className="flex items-center gap-3 text-[11px] text-slate-500 font-mono">
                      <span>Rubric v{h.rubric_version}</span>
                      {h.blind_judging && (
                        <span className="inline-flex items-center gap-1 text-amber-300">
                          <EyeOff className="w-3 h-3" /> Blind
                        </span>
                      )}
                    </div>
                  </button>
                ))}
              </div>

              {/* Active Hackathon Detail Panel */}
              <div className="lg:col-span-8 space-y-5">
                {selectedHackathon && (
                  <>
                    <div className="flex flex-wrap items-center justify-between gap-3 p-4 rounded-2xl bg-[#101629] border border-white/10">
                      <div className="flex flex-wrap gap-2">
                        {[
                          { id: 'submissions', label: `Submissions (${submissions.length})`, icon: <ClipboardCheck className="w-3.5 h-3.5" /> },
                          { id: 'leaderboard', label: 'Leaderboard', icon: <Award className="w-3.5 h-3.5" /> },
                          { id: 'submit', label: 'Submit Project', icon: <Send className="w-3.5 h-3.5" /> },
                        ].map((t) => (
                          <button
                            key={t.id}
                            type="button"
                            onClick={() => setActiveTab(t.id as 'submissions' | 'leaderboard' | 'submit')}
                            className={`inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl text-xs font-semibold cursor-pointer ${
                              activeTab === t.id
                                ? 'bg-purple-600 text-white'
                                : 'bg-[#080B16] text-slate-400 hover:text-white'
                            }`}
                          >
                            {t.icon}
                            <span>{t.label}</span>
                          </button>
                        ))}
                      </div>
                      {isOrganizer && selectedHackathon.status !== 'RESULTS_PUBLISHED' && (
                        <button
                          type="button"
                          onClick={handlePublishResults}
                          className="px-3.5 py-2 rounded-xl text-xs font-bold bg-emerald-600 hover:bg-emerald-500 text-white cursor-pointer"
                        >
                          Publish Results
                        </button>
                      )}
                    </div>

                    {blindMasked && activeTab === 'submissions' && (
                      <div className="p-3 rounded-xl bg-amber-500/10 border border-amber-500/30 text-xs text-amber-200 flex items-center gap-2">
                        <EyeOff className="w-4 h-4 shrink-0" />
                        <span>Blind judging is active: team names are masked until results are published.</span>
                      </div>
                    )}

                    {activeTab === 'submissions' && (
                      <div className="space-y-4">
                        {submissions.length === 0 ? (
                          <div className="p-8 rounded-2xl bg-[#101629] border border-white/10 text-center text-xs text-slate-400">
                            No project submissions recorded yet.
                          </div>
                        ) : (
                          submissions.map((sub) => (
                            <div
                              key={sub.id}
                              className="p-5 rounded-2xl bg-[#101629] border border-white/10 space-y-4"
                            >
                              <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-3">
                                <div>
                                  <div className="flex items-center gap-2 flex-wrap">
                                    <h3 className="text-base font-bold text-white">{sub.project_name}</h3>
                                    <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-white/5 text-slate-300">
                                      v{sub.current_version}
                                    </span>
                                    <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-amber-500/15 text-amber-300">
                                      {sub.scores.status_label}
                                    </span>
                                  </div>
                                  <p className="text-xs text-slate-400 flex items-center gap-1.5 mt-0.5">
                                    <Users className="w-3.5 h-3.5" />
                                    <span>{sub.team_name}</span>
                                  </p>
                                  {sub.short_description && (
                                    <p className="text-xs text-slate-300 mt-2">{sub.short_description}</p>
                                  )}
                                </div>
                                <a
                                  href={sub.github_url}
                                  target="_blank"
                                  rel="noreferrer"
                                  className="inline-flex items-center gap-1 text-xs text-cyan-400 hover:text-cyan-300 font-semibold shrink-0"
                                >
                                  <span>GitHub</span>
                                  <ExternalLink className="w-3.5 h-3.5" />
                                </a>
                              </div>

                              {/* Separate Machine vs Human Score Display */}
                              <div className="grid grid-cols-2 sm:grid-cols-3 gap-3 text-xs">
                                <div className="p-3 rounded-xl bg-[#080B16] border border-cyan-500/20">
                                  <span className="block text-[10px] uppercase font-mono text-cyan-300">
                                    RepoScope Technical
                                  </span>
                                  <span className="text-lg font-black font-mono text-white">
                                    {sub.scores.technical_score != null ? `${sub.scores.technical_score.toFixed(1)}/10` : 'N/A'}
                                  </span>
                                </div>
                                <div className="p-3 rounded-xl bg-[#080B16] border border-purple-500/20">
                                  <span className="block text-[10px] uppercase font-mono text-purple-300">
                                    Human Judges Avg
                                  </span>
                                  <span className="text-lg font-black font-mono text-white">
                                    {sub.scores.human_score != null ? `${sub.scores.human_score.toFixed(1)}/10` : 'Pending'}
                                  </span>
                                </div>
                                <div className="p-3 rounded-xl bg-[#080B16] border border-white/10 col-span-2 sm:col-span-1">
                                  <span className="block text-[10px] uppercase font-mono text-slate-400">
                                    Reviews Completed
                                  </span>
                                  <span className="text-lg font-black font-mono text-white">
                                    {sub.scores.finalized_reviews} / {sub.scores.assigned_reviewers || sub.scores.finalized_reviews}
                                  </span>
                                </div>
                              </div>

                              <div className="flex flex-wrap gap-2">
                                {canJudge && (
                                  <button
                                    type="button"
                                    onClick={() => openJudgePanel(sub)}
                                    className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-purple-600 hover:bg-purple-500 text-xs font-bold text-white cursor-pointer"
                                  >
                                    <ClipboardCheck className="w-3.5 h-3.5" />
                                    <span>Evaluate Project</span>
                                  </button>
                                )}
                                <button
                                  type="button"
                                  onClick={() =>
                                    downloadSubmissionPdf(selectedId, sub.id, `reposcope-${sub.project_name}.pdf`)
                                  }
                                  className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-[#151D33] border border-white/10 hover:border-cyan-500/40 text-xs font-semibold text-slate-200 cursor-pointer"
                                >
                                  <Download className="w-3.5 h-3.5 text-cyan-400" />
                                  <span>PDF Dossier</span>
                                </button>
                              </div>
                            </div>
                          ))
                        )}
                      </div>
                    )}

                    {activeTab === 'leaderboard' && (
                      <div className="rounded-2xl bg-[#101629] border border-white/10 overflow-x-auto">
                        <table className="w-full text-xs text-left">
                          <thead className="bg-[#151D33] text-slate-400 uppercase font-mono text-[10px]">
                            <tr>
                              <th className="px-4 py-3">Rank</th>
                              <th className="px-4 py-3">Project</th>
                              <th className="px-4 py-3">Human Score</th>
                              <th className="px-4 py-3">Technical Score</th>
                              <th className="px-4 py-3">Status</th>
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-white/5">
                            {leaderboard.length === 0 ? (
                              <tr>
                                <td colSpan={5} className="px-4 py-8 text-center text-slate-500">
                                  Leaderboard is unavailable until results are published (or authorized organizer access).
                                </td>
                              </tr>
                            ) : (
                              leaderboard.map((row) => (
                                <tr key={row.submission_id} className="hover:bg-white/[0.02]">
                                  <td className="px-4 py-3 font-mono font-bold text-amber-300">
                                    #{row.rank}{row.is_tied ? ' (Tie)' : ''}
                                  </td>
                                  <td className="px-4 py-3">
                                    <span className="font-bold text-white block">{row.project_name}</span>
                                    <span className="text-[11px] text-slate-400">{row.team_name}</span>
                                  </td>
                                  <td className="px-4 py-3 font-mono font-bold text-purple-300">
                                    {row.human_score != null ? row.human_score.toFixed(2) : '—'}
                                  </td>
                                  <td className="px-4 py-3 font-mono font-bold text-cyan-300">
                                    {row.technical_score != null ? row.technical_score.toFixed(2) : '—'}
                                  </td>
                                  <td className="px-4 py-3">
                                    <span className="px-2 py-0.5 rounded-full bg-white/5 text-[10px] font-mono text-slate-300">
                                      {row.status_label}
                                    </span>
                                  </td>
                                </tr>
                              ))
                            )}
                          </tbody>
                        </table>
                      </div>
                    )}

                    {activeTab === 'submit' && (
                      <form
                        onSubmit={handleRegisterAndSubmit}
                        className="p-6 rounded-2xl bg-[#101629] border border-white/10 space-y-4"
                      >
                        <h3 className="text-sm font-bold text-white">Submit a Project</h3>
                        {!user ? (
                          <p className="text-xs text-amber-300">Sign in via the Faculty Portal button in the navbar to register a team and submit.</p>
                        ) : (
                          <>
                            <input
                              value={teamName}
                              onChange={(e) => setTeamName(e.target.value)}
                              placeholder="Team Name"
                              className="w-full px-4 py-2.5 rounded-xl bg-[#080B16] border border-white/10 text-sm text-white"
                            />
                            <input
                              required
                              value={subName}
                              onChange={(e) => setSubName(e.target.value)}
                              placeholder="Project Name"
                              className="w-full px-4 py-2.5 rounded-xl bg-[#080B16] border border-white/10 text-sm text-white"
                            />
                            <input
                              required
                              value={subGithubUrl}
                              onChange={(e) => setSubGithubUrl(e.target.value)}
                              placeholder="https://github.com/owner/repository"
                              className="w-full px-4 py-2.5 rounded-xl bg-[#080B16] border border-white/10 text-sm text-white font-mono"
                            />
                            <textarea
                              value={subDesc}
                              onChange={(e) => setSubDesc(e.target.value)}
                              rows={3}
                              placeholder="Short problem statement and solution overview"
                              className="w-full px-4 py-2.5 rounded-xl bg-[#080B16] border border-white/10 text-sm text-white"
                            />
                            <button
                              type="submit"
                              className="px-5 py-2.5 rounded-xl bg-gradient-to-r from-[#8B5CF6] to-[#3B82F6] text-xs font-bold text-white cursor-pointer"
                            >
                              Submit Project Version
                            </button>
                          </>
                        )}
                      </form>
                    )}
                  </>
                )}
              </div>
            </div>
          )}

          {/* Judging Rubric Modal */}
          {judgingSub && selectedHackathon && (
            <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4">
              <div className="w-full max-w-2xl rounded-3xl bg-[#101629] border border-white/10 p-6 space-y-4 max-h-[85vh] overflow-y-auto">
                <div className="flex items-center justify-between border-b border-white/10 pb-3">
                  <div>
                    <h3 className="text-base font-bold text-white">Evaluate: {judgingSub.project_name}</h3>
                    <p className="text-[11px] font-mono text-slate-400">
                      Rubric v{selectedHackathon.rubric_version} • Team: {judgingSub.team_name}
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={() => setJudgingSub(null)}
                    className="text-xs text-slate-400 hover:text-white cursor-pointer"
                  >
                    Close
                  </button>
                </div>

                <div className="space-y-3">
                  {selectedHackathon.rubric_json.map((c) => (
                    <div key={c.criterion_id} className="p-3 rounded-xl bg-[#080B16] border border-white/10 space-y-1.5">
                      <div className="flex items-center justify-between text-xs">
                        <span className="font-bold text-white">
                          {c.name} <span className="text-purple-400 font-mono">({c.weight}%)</span>
                        </span>
                        <span className="font-mono font-bold text-cyan-300">
                          {criterionScores[c.criterion_id] ?? 0} / {c.max_score}
                        </span>
                      </div>
                      <p className="text-[11px] text-slate-400">{c.description}</p>
                      <input
                        type="range"
                        min={0}
                        max={c.max_score}
                        step={0.5}
                        value={criterionScores[c.criterion_id] ?? 0}
                        onChange={(e) =>
                          setCriterionScores((prev) => ({
                            ...prev,
                            [c.criterion_id]: Number(e.target.value),
                          }))
                        }
                        className="w-full accent-purple-500"
                      />
                    </div>
                  ))}
                </div>

                <textarea
                  value={judgeComment}
                  onChange={(e) => setJudgeComment(e.target.value)}
                  rows={3}
                  placeholder="Evaluation comments, strengths, and recommendations..."
                  className="w-full px-4 py-2.5 rounded-xl bg-[#080B16] border border-white/10 text-xs text-white"
                />

                <div className="flex items-center justify-end gap-3">
                  <button
                    type="button"
                    onClick={() => handleSaveReview(false)}
                    className="px-4 py-2 rounded-xl bg-white/10 text-xs font-semibold text-white cursor-pointer"
                  >
                    Save Draft
                  </button>
                  <button
                    type="button"
                    onClick={() => handleSaveReview(true)}
                    className="px-4 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-xs font-bold text-white cursor-pointer"
                  >
                    Finalize Evaluation
                  </button>
                </div>
              </div>
            </div>
          )}
        </div>
      </div>
    </Layout>
  );
};
