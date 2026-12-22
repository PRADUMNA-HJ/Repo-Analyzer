import React, { useState, useEffect, useCallback } from 'react';
import {
  ImprovementPlan,
  ImprovementTaskItem,
  SnapshotMetadata,
  TaskPriority,
  TaskStatus,
} from '../../types';
import {
  addCustomImprovementTask,
  createImprovementPlan,
  getSnapshots,
  listImprovementPlans,
  updateImprovementTask,
  verifyImprovementTask,
} from '../../services/api';
import {
  ListChecks,
  Plus,
  Loader2,
  CheckCircle2,
  AlertTriangle,
  ShieldCheck,
  X,
  FileCode,
  Sparkles,
} from 'lucide-react';

interface ImprovementPlannerProps {
  analysisId: string;
}

const KANBAN_COLUMNS: { id: TaskStatus; label: string; color: string }[] = [
  { id: 'TODO', label: 'To Do', color: 'border-slate-500/40' },
  { id: 'IN_PROGRESS', label: 'In Progress', color: 'border-blue-500/40' },
  { id: 'BLOCKED', label: 'Blocked', color: 'border-amber-500/40' },
  { id: 'COMPLETED', label: 'Completed', color: 'border-purple-500/40' },
  { id: 'VERIFIED', label: 'Verified', color: 'border-emerald-500/40' },
];

const PRIO_BADGE: Record<TaskPriority, string> = {
  CRITICAL: 'bg-rose-500/20 text-rose-300 border-rose-500/40',
  HIGH: 'bg-orange-500/20 text-orange-300 border-orange-500/40',
  MEDIUM: 'bg-amber-500/20 text-amber-300 border-amber-500/40',
  LOW: 'bg-cyan-500/20 text-cyan-300 border-cyan-500/40',
};

export const ImprovementPlanner: React.FC<ImprovementPlannerProps> = ({ analysisId }) => {
  const [plans, setPlans] = useState<ImprovementPlan[]>([]);
  const [activePlan, setActivePlan] = useState<ImprovementPlan | null>(null);
  const [snapshots, setSnapshots] = useState<SnapshotMetadata[]>([]);
  const [loading, setLoading] = useState<boolean>(true);
  const [generating, setGenerating] = useState<boolean>(false);
  const [strategy, setStrategy] = useState<string>('FULL');
  const [priorityFilter, setPriorityFilter] = useState<string>('');
  const [error, setError] = useState<string | null>(null);

  const [selectedTask, setSelectedTask] = useState<ImprovementTaskItem | null>(null);
  const [draggedTaskId, setDraggedTaskId] = useState<string | null>(null);
  const [noteDraft, setNoteDraft] = useState<string>('');
  const [verifyTargetId, setVerifyTargetId] = useState<string>('');
  const [verifyMessage, setVerifyMessage] = useState<string | null>(null);

  // Custom task inline creation
  const [showCustomForm, setShowCustomForm] = useState<boolean>(false);
  const [customTitle, setCustomTitle] = useState<string>('');
  const [customDesc, setCustomDesc] = useState<string>('');

  const loadPlans = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [list, snaps] = await Promise.all([
        listImprovementPlans(analysisId),
        getSnapshots({ limit: 30 }).catch(() => []),
      ]);
      setPlans(list);
      setActivePlan((prev) => (prev ? list.find((p) => p.id === prev.id) || list[0] || null : list[0] || null));
      setSnapshots(snaps.filter((s) => s.analysis_id !== analysisId));
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Unable to load improvement plans.');
    } finally {
      setLoading(false);
    }
  }, [analysisId]);

  useEffect(() => {
    loadPlans();
  }, [loadPlans]);

  const handleGenerate = async () => {
    setGenerating(true);
    setError(null);
    try {
      const plan = await createImprovementPlan(analysisId, strategy);
      setPlans((prev) => [plan, ...prev]);
      setActivePlan(plan);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Failed to generate improvement plan.');
    } finally {
      setGenerating(false);
    }
  };

  const handleStatusUpdate = async (taskId: string, newStatus: TaskStatus) => {
    try {
      const updated = await updateImprovementTask(taskId, { status: newStatus });
      if (activePlan) {
        const nextTasks = activePlan.tasks.map((t) => (t.id === taskId ? updated : t));
        setActivePlan({ ...activePlan, tasks: nextTasks });
      }
      if (selectedTask?.id === taskId) setSelectedTask(updated);
      await loadPlans();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Failed to update task.');
    }
  };

  const handleSaveNotes = async () => {
    if (!selectedTask) return;
    try {
      const updated = await updateImprovementTask(selectedTask.id, { user_notes: noteDraft });
      setSelectedTask(updated);
      await loadPlans();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Failed to save notes.');
    }
  };

  const handleVerifyTask = async () => {
    if (!selectedTask || !verifyTargetId) return;
    setVerifyMessage(null);
    try {
      const res = await verifyImprovementTask(selectedTask.id, verifyTargetId);
      setVerifyMessage(`Verification outcome: ${res.outcome}`);
      await loadPlans();
    } catch (err: unknown) {
      setVerifyMessage(err instanceof Error ? err.message : 'Verification failed.');
    }
  };

  const handleAddCustom = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activePlan || customTitle.trim().length < 3) return;
    try {
      await addCustomImprovementTask(activePlan.id, {
        title: customTitle.trim(),
        description: customDesc.trim(),
        priority: 'MEDIUM',
        complexity: 'MEDIUM',
        category: 'custom',
      });
      setCustomTitle('');
      setCustomDesc('');
      setShowCustomForm(false);
      await loadPlans();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Could not create custom task.');
    }
  };

  const filteredTasks = (activePlan?.tasks || []).filter(
    (t) => !priorityFilter || t.priority === priorityFilter
  );

  return (
    <div className="space-y-6">
      {/* Generation Bar */}
      <div className="p-4 rounded-2xl bg-[#101629] border border-white/10 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <ListChecks className="w-5 h-5 text-purple-400" />
          <div>
            <h3 className="text-sm font-bold text-white">Intelligent Improvement Planner</h3>
            <p className="text-[11px] text-slate-400">
              Deterministic prioritized action items grouped from real findings — no AI key required.
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            aria-label="Plan strategy"
            value={strategy}
            onChange={(e) => setStrategy(e.target.value)}
            className="px-3 py-2 rounded-xl bg-[#080B16] border border-white/10 text-xs text-slate-200"
          >
            <option value="FULL">Full Plan</option>
            <option value="TOP_PRIORITY">Top 5 Priorities</option>
            <option value="SECURITY_FIRST">Security First</option>
            <option value="MAINTAINABILITY">Maintainability</option>
            <option value="TESTING">Testing</option>
            <option value="DOCUMENTATION">Documentation</option>
          </select>
          <button
            type="button"
            disabled={generating}
            onClick={handleGenerate}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl text-xs font-bold text-white bg-gradient-to-r from-purple-600 to-blue-600 hover:from-purple-500 hover:to-blue-500 cursor-pointer disabled:opacity-50"
          >
            {generating ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Sparkles className="w-3.5 h-3.5" />}
            <span>Generate Plan</span>
          </button>
        </div>
      </div>

      {error && (
        <div className="p-3 rounded-xl bg-rose-500/10 border border-rose-500/30 text-rose-300 text-xs flex items-center gap-2">
          <AlertTriangle className="w-4 h-4" />
          <span>{error}</span>
        </div>
      )}

      {loading ? (
        <div className="p-12 rounded-2xl bg-[#101629] border border-white/10 flex flex-col items-center gap-2 text-slate-400">
          <Loader2 className="w-6 h-6 animate-spin text-purple-400" />
          <span className="text-sm">Loading improvement plans...</span>
        </div>
      ) : !activePlan ? (
        <div className="p-12 rounded-2xl bg-[#101629] border border-white/10 text-center space-y-3">
          <ListChecks className="w-10 h-10 text-purple-400 mx-auto" />
          <h4 className="text-base font-bold text-white">No Improvement Plan Yet</h4>
          <p className="text-xs text-slate-400 max-w-md mx-auto">
            Click &ldquo;Generate Plan&rdquo; above to turn detected findings into grouped, prioritized, verifiable development tasks.
          </p>
        </div>
      ) : (
        <div className="space-y-5">
          {/* Progress KPIs */}
          <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-6 gap-3">
            <div className="p-3.5 rounded-2xl bg-[#101629] border border-white/10">
              <div className="text-[10px] font-mono uppercase text-slate-400">Total Tasks</div>
              <div className="text-2xl font-black text-white font-mono">{activePlan.progress.total_tasks}</div>
            </div>
            <div className="p-3.5 rounded-2xl bg-[#101629] border border-rose-500/20">
              <div className="text-[10px] font-mono uppercase text-rose-300">Crit / High</div>
              <div className="text-2xl font-black text-rose-400 font-mono">{activePlan.progress.critical_and_high_count}</div>
            </div>
            <div className="p-3.5 rounded-2xl bg-[#101629] border border-blue-500/20">
              <div className="text-[10px] font-mono uppercase text-blue-300">In Progress</div>
              <div className="text-2xl font-black text-blue-400 font-mono">{activePlan.progress.by_status.IN_PROGRESS ?? 0}</div>
            </div>
            <div className="p-3.5 rounded-2xl bg-[#101629] border border-purple-500/20">
              <div className="text-[10px] font-mono uppercase text-purple-300">Completed</div>
              <div className="text-2xl font-black text-purple-400 font-mono">{activePlan.progress.by_status.COMPLETED ?? 0}</div>
            </div>
            <div className="p-3.5 rounded-2xl bg-[#101629] border border-emerald-500/20">
              <div className="text-[10px] font-mono uppercase text-emerald-300">Verified</div>
              <div className="text-2xl font-black text-emerald-400 font-mono">{activePlan.progress.by_status.VERIFIED ?? 0}</div>
            </div>
            <div className="p-3.5 rounded-2xl bg-[#101629] border border-cyan-500/20">
              <div className="text-[10px] font-mono uppercase text-cyan-300">Progress</div>
              <div className="text-2xl font-black text-cyan-400 font-mono">{activePlan.progress.completion_percent}%</div>
            </div>
          </div>

          {/* Plan Controls */}
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex flex-wrap items-center gap-2">
              {plans.length > 1 && (
                <select
                  aria-label="Select improvement plan"
                  value={activePlan.id}
                  onChange={(e) => setActivePlan(plans.find((p) => p.id === e.target.value) || activePlan)}
                  className="px-3 py-1.5 rounded-xl bg-[#080B16] border border-white/10 text-xs text-white"
                >
                  {plans.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.title} ({p.strategy})
                    </option>
                  ))}
                </select>
              )}
              <select
                aria-label="Filter tasks by priority"
                value={priorityFilter}
                onChange={(e) => setPriorityFilter(e.target.value)}
                className="px-3 py-1.5 rounded-xl bg-[#080B16] border border-white/10 text-xs text-slate-200"
              >
                <option value="">All Priorities</option>
                <option value="CRITICAL">Critical</option>
                <option value="HIGH">High</option>
                <option value="MEDIUM">Medium</option>
                <option value="LOW">Low</option>
              </select>
            </div>
            <button
              type="button"
              onClick={() => setShowCustomForm(!showCustomForm)}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-[#101629] border border-white/10 hover:border-purple-400/50 text-xs text-slate-200 cursor-pointer"
            >
              <Plus className="w-3.5 h-3.5" />
              Add Custom Task
            </button>
          </div>

          {showCustomForm && (
            <form onSubmit={handleAddCustom} className="p-4 rounded-2xl bg-[#101629] border border-purple-500/30 space-y-3">
              <input
                type="text"
                required
                value={customTitle}
                onChange={(e) => setCustomTitle(e.target.value)}
                placeholder="Task title (e.g., Add integration tests for auth routes)"
                className="w-full px-3 py-2 rounded-xl bg-[#080B16] border border-white/10 text-xs text-white"
              />
              <textarea
                value={customDesc}
                onChange={(e) => setCustomDesc(e.target.value)}
                placeholder="Description or acceptance criteria..."
                rows={2}
                className="w-full px-3 py-2 rounded-xl bg-[#080B16] border border-white/10 text-xs text-white"
              />
              <div className="flex gap-2 justify-end">
                <button type="button" onClick={() => setShowCustomForm(false)} className="px-3 py-1.5 text-xs text-slate-400 cursor-pointer">Cancel</button>
                <button type="submit" className="px-4 py-1.5 rounded-xl bg-purple-600 text-white text-xs font-bold cursor-pointer">Create Task</button>
              </div>
            </form>
          )}

          {/* Kanban Board */}
          <div className="grid grid-cols-1 md:grid-cols-3 lg:grid-cols-5 gap-3">
            {KANBAN_COLUMNS.map((col) => {
              const colTasks = filteredTasks.filter(
                (t) => t.status === col.id || (col.id === 'TODO' && t.status === 'REOPENED')
              );
              return (
                <div
                  key={col.id}
                  onDragOver={(e) => e.preventDefault()}
                  onDrop={() => {
                    if (draggedTaskId) {
                      handleStatusUpdate(draggedTaskId, col.id);
                      setDraggedTaskId(null);
                    }
                  }}
                  className={`p-3 rounded-2xl bg-[#101629] border-t-2 ${col.color} border-x border-b border-white/10 min-h-[260px] space-y-2.5`}
                >
                  <div className="flex items-center justify-between text-xs font-bold text-slate-200 pb-1">
                    <span>{col.label}</span>
                    <span className="font-mono text-[11px] px-1.5 py-0.5 rounded bg-white/5 text-slate-400">
                      {colTasks.length}
                    </span>
                  </div>

                  {colTasks.map((task) => (
                    <div
                      key={task.id}
                      draggable
                      onDragStart={() => setDraggedTaskId(task.id)}
                      onClick={() => {
                        setSelectedTask(task);
                        setNoteDraft(task.user_notes || '');
                        setVerifyMessage(null);
                      }}
                      className="p-3 rounded-xl bg-[#080B16] border border-white/10 hover:border-purple-500/40 cursor-pointer space-y-2 transition-colors"
                    >
                      <div className="flex items-center justify-between gap-1">
                        <span className={`px-1.5 py-0.5 rounded border text-[9px] font-mono font-bold ${PRIO_BADGE[task.priority]}`}>
                          {task.priority}
                        </span>
                        <span className="text-[10px] font-mono text-slate-500">
                          {task.priority_score.toFixed(0)}pt
                        </span>
                      </div>
                      <div className="text-xs font-bold text-white leading-snug">{task.title}</div>
                      <div className="flex items-center justify-between text-[10px] font-mono text-slate-400">
                        <span>{task.complexity}</span>
                        <span>{task.linked_finding_count} finding(s)</span>
                      </div>
                      {/* Accessible status menu fallback for non-drag users */}
                      <select
                        aria-label={`Move ${task.title}`}
                        value={task.status}
                        onClick={(e) => e.stopPropagation()}
                        onChange={(e) => {
                          e.stopPropagation();
                          handleStatusUpdate(task.id, e.target.value as TaskStatus);
                        }}
                        className="w-full mt-1 px-2 py-1 rounded bg-[#101629] border border-white/10 text-[10px] text-slate-300"
                      >
                        {(['TODO', 'IN_PROGRESS', 'BLOCKED', 'COMPLETED', 'VERIFIED', 'REOPENED', 'WONT_FIX'] as TaskStatus[]).map((s) => (
                          <option key={s} value={s}>{s}</option>
                        ))}
                      </select>
                    </div>
                  ))}
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* Task Detail Modal / Panel */}
      {selectedTask && (
        <div className="fixed inset-0 z-50 bg-black/80 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="w-full max-w-2xl max-h-[90vh] overflow-y-auto rounded-3xl bg-[#101629] border border-purple-500/30 p-6 space-y-4">
            <div className="flex items-start justify-between gap-3">
              <div className="space-y-1">
                <div className="flex items-center gap-2">
                  <span className={`px-2 py-0.5 rounded border text-[10px] font-mono font-bold ${PRIO_BADGE[selectedTask.priority]}`}>
                    {selectedTask.priority} ({selectedTask.priority_score}/100)
                  </span>
                  <span className="text-[10px] font-mono text-cyan-300">{selectedTask.status}</span>
                </div>
                <h3 className="text-lg font-black text-white">{selectedTask.title}</h3>
              </div>
              <button type="button" onClick={() => setSelectedTask(null)} aria-label="Close task panel" className="p-1.5 rounded-lg text-slate-400 hover:text-white cursor-pointer">
                <X className="w-5 h-5" />
              </button>
            </div>

            <p className="text-xs text-slate-300 leading-relaxed">{selectedTask.priority_reasoning}</p>

            {selectedTask.affected_files.length > 0 && (
              <div className="space-y-1">
                <div className="text-[10px] font-mono uppercase text-slate-400">Affected Files</div>
                <div className="flex flex-wrap gap-1.5">
                  {selectedTask.affected_files.map((fp) => (
                    <span key={fp} className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-[#080B16] border border-white/10 text-[11px] font-mono text-cyan-300">
                      <FileCode className="w-3 h-3" /> {fp}
                    </span>
                  ))}
                </div>
              </div>
            )}

            {selectedTask.steps.length > 0 && (
              <div className="space-y-1">
                <div className="text-[10px] font-mono uppercase text-slate-400">Suggested Steps</div>
                <ol className="list-decimal list-inside space-y-1 text-xs text-slate-200">
                  {selectedTask.steps.map((s, i) => (
                    <li key={i}>{s}</li>
                  ))}
                </ol>
              </div>
            )}

            {/* Notes */}
            <div className="space-y-2 pt-2 border-t border-white/10">
              <div className="text-[10px] font-mono uppercase text-slate-400">Personal Notes</div>
              <textarea
                rows={2}
                value={noteDraft}
                onChange={(e) => setNoteDraft(e.target.value)}
                placeholder="Add implementation notes..."
                className="w-full px-3 py-2 rounded-xl bg-[#080B16] border border-white/10 text-xs text-white"
              />
              <button type="button" onClick={handleSaveNotes} className="px-3 py-1.5 rounded-lg bg-white/10 hover:bg-white/15 text-xs text-white cursor-pointer">
                Save Notes
              </button>
            </div>

            {/* Verify Against Subsequent Snapshot */}
            <div className="p-3.5 rounded-2xl bg-emerald-500/5 border border-emerald-500/20 space-y-2">
              <div className="text-xs font-bold text-emerald-300 flex items-center gap-1.5">
                <ShieldCheck className="w-4 h-4" />
                Verify Against Newer Analysis Snapshot
              </div>
              <div className="flex flex-wrap gap-2">
                <select
                  aria-label="Verification snapshot"
                  value={verifyTargetId}
                  onChange={(e) => setVerifyTargetId(e.target.value)}
                  className="flex-1 min-w-[180px] px-3 py-1.5 rounded-xl bg-[#080B16] border border-white/10 text-xs text-slate-200"
                >
                  <option value="">Select newer snapshot...</option>
                  {snapshots.map((s) => (
                    <option key={s.analysis_id} value={s.analysis_id}>
                      {s.target_identifier} • {s.commit_sha ? s.commit_sha.slice(0, 7) : s.evaluation_date.slice(0, 10)}
                    </option>
                  ))}
                </select>
                <button
                  type="button"
                  disabled={!verifyTargetId}
                  onClick={handleVerifyTask}
                  className="px-3.5 py-1.5 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-xs font-bold text-white cursor-pointer disabled:opacity-40"
                >
                  Verify Fix
                </button>
              </div>
              {verifyMessage && (
                <div className="text-xs font-mono text-emerald-300 flex items-center gap-1.5">
                  <CheckCircle2 className="w-3.5 h-3.5" /> {verifyMessage}
                </div>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
