import React, { useState, useEffect, useCallback } from 'react';
import {
  MentorConversation,
  MentorMessage,
  MentorStatus,
} from '../../types';
import {
  createMentorConversation,
  deleteMentorConversation,
  getMentorConversation,
  getMentorStatus,
  listMentorConversations,
  sendMentorMessage,
} from '../../services/api';
import {
  Bot,
  Send,
  Plus,
  Trash2,
  Loader2,
  AlertTriangle,
  ExternalLink,
  FileCode,
  ShieldCheck,
} from 'lucide-react';

interface AiMentorPanelProps {
  analysisId: string;
  repositoryName?: string;
  commitSha?: string;
}

const EXAMPLE_QUESTIONS = [
  'Explain the project architecture and main modules.',
  'What are the highest-priority findings to fix first?',
  'Why did this repository receive its security score?',
  'How can I improve the testing structure?',
];

export const AiMentorPanel: React.FC<AiMentorPanelProps> = ({
  analysisId,
  repositoryName,
  commitSha,
}) => {
  const [status, setStatus] = useState<MentorStatus | null>(null);
  const [conversations, setConversations] = useState<MentorConversation[]>([]);
  const [activeConv, setActiveConv] = useState<MentorConversation | null>(null);
  const [messages, setMessages] = useState<MentorMessage[]>([]);
  const [input, setInput] = useState<string>('');
  const [sending, setSending] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);

  const loadInitial = useCallback(async () => {
    try {
      const [st, list] = await Promise.all([
        getMentorStatus().catch(() => null),
        listMentorConversations(analysisId).catch(() => []),
      ]);
      setStatus(st);
      setConversations(list);
      if (list.length > 0) {
        const full = await getMentorConversation(list[0].id);
        setActiveConv(full);
        setMessages(full.messages || []);
      }
    } catch {
      // handled gracefully in UI
    }
  }, [analysisId]);

  useEffect(() => {
    loadInitial();
  }, [loadInitial]);

  const handleNewConversation = async () => {
    setError(null);
    try {
      const conv = await createMentorConversation(analysisId);
      setConversations((prev) => [conv, ...prev]);
      setActiveConv(conv);
      setMessages([]);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Unable to start conversation.');
    }
  };

  const handleSelectConversation = async (id: string) => {
    try {
      const full = await getMentorConversation(id);
      setActiveConv(full);
      setMessages(full.messages || []);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Could not load conversation.');
    }
  };

  const handleDelete = async (id: string) => {
    try {
      await deleteMentorConversation(id);
      const remaining = conversations.filter((c) => c.id !== id);
      setConversations(remaining);
      if (activeConv?.id === id) {
        setActiveConv(null);
        setMessages([]);
      }
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Could not delete conversation.');
    }
  };

  const handleSend = async (promptText?: string) => {
    const q = (promptText ?? input).trim();
    if (!q || sending) return;
    setSending(true);
    setError(null);
    setInput('');

    try {
      let conv = activeConv;
      if (!conv) {
        conv = await createMentorConversation(analysisId, q.slice(0, 60));
        setConversations((prev) => [conv!, ...prev]);
        setActiveConv(conv);
      }

      const tempUser: MentorMessage = {
        id: `temp-${Date.now()}`,
        conversation_id: conv.id,
        role: 'user',
        content: q,
        citations: [],
        status: 'COMPLETE',
        created_at: new Date().toISOString(),
      };
      setMessages((prev) => [...prev, tempUser]);

      const reply = await sendMentorMessage(conv.id, q);
      setMessages((prev) => [...prev, reply]);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'AI Mentor request failed.');
    } finally {
      setSending(false);
    }
  };

  return (
    <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
      {/* Left: Conversations */}
      <div className="lg:col-span-3 p-4 rounded-2xl bg-[#101629] border border-white/10 space-y-3 h-[560px] flex flex-col">
        <button
          type="button"
          onClick={handleNewConversation}
          className="w-full py-2 rounded-xl bg-gradient-to-r from-purple-600 to-blue-600 text-xs font-bold text-white flex items-center justify-center gap-1.5 cursor-pointer"
        >
          <Plus className="w-3.5 h-3.5" /> New Chat
        </button>

        <div className="flex-1 overflow-y-auto space-y-1.5">
          {conversations.length === 0 ? (
            <p className="text-[11px] text-slate-500 text-center py-6">No conversations yet.</p>
          ) : (
            conversations.map((c) => (
              <div
                key={c.id}
                onClick={() => handleSelectConversation(c.id)}
                className={`p-2.5 rounded-xl border text-xs flex items-center justify-between gap-2 cursor-pointer ${
                  activeConv?.id === c.id
                    ? 'bg-[#151D33] border-purple-500/50 text-white'
                    : 'bg-[#080B16] border-white/5 text-slate-300 hover:border-white/20'
                }`}
              >
                <span className="truncate">{c.title}</span>
                <button
                  type="button"
                  aria-label="Delete conversation"
                  onClick={(e) => {
                    e.stopPropagation();
                    handleDelete(c.id);
                  }}
                  className="text-slate-500 hover:text-rose-400 shrink-0 cursor-pointer"
                >
                  <Trash2 className="w-3.5 h-3.5" />
                </button>
              </div>
            ))
          )}
        </div>
      </div>

      {/* Main: Chat Stream */}
      <div className="lg:col-span-6 p-4 rounded-2xl bg-[#101629] border border-white/10 h-[560px] flex flex-col">
        {status && !status.configured && (
          <div className="mb-3 p-3 rounded-xl bg-amber-500/10 border border-amber-500/30 text-amber-200 text-xs flex items-start gap-2">
            <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5 text-amber-400" />
            <span>
              AI provider <strong>{status.provider}</strong> is not configured on the backend (no API key set). Static retrieval citations are shown, and live AI answers activate once configured.
            </span>
          </div>
        )}

        <div className="flex-1 overflow-y-auto space-y-3 pr-1">
          {messages.length === 0 ? (
            <div className="h-full flex flex-col items-center justify-center text-center space-y-4 p-4">
              <Bot className="w-10 h-10 text-purple-400" />
              <div className="space-y-1">
                <h4 className="text-sm font-bold text-white">AI Repository Mentor (Read-Only)</h4>
                <p className="text-xs text-slate-400 max-w-sm">
                  Ask questions grounded strictly in this repository&apos;s analyzed architecture, findings, and tasks.
                </p>
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 w-full">
                {EXAMPLE_QUESTIONS.map((q) => (
                  <button
                    key={q}
                    type="button"
                    onClick={() => handleSend(q)}
                    className="p-2.5 rounded-xl bg-[#080B16] border border-white/10 hover:border-purple-500/40 text-left text-[11px] text-slate-300 cursor-pointer"
                  >
                    {q}
                  </button>
                ))}
              </div>
            </div>
          ) : (
            messages.map((m) => (
              <div
                key={m.id}
                className={`p-3.5 rounded-2xl text-xs leading-relaxed space-y-2 ${
                  m.role === 'user'
                    ? 'bg-purple-600/20 border border-purple-500/30 text-white ml-8'
                    : 'bg-[#080B16] border border-white/10 text-slate-200 mr-4'
                }`}
              >
                <div className="text-[10px] font-mono uppercase text-slate-400 flex items-center justify-between">
                  <span>{m.role === 'user' ? 'You' : `RepoScope Mentor${m.provider_used ? ` (${m.provider_used})` : ''}`}</span>
                  {m.status === 'UNCONFIGURED' && <span className="text-amber-300">UNCONFIGURED</span>}
                </div>
                <div className="whitespace-pre-wrap">{m.content}</div>
                {m.citations && m.citations.length > 0 && (
                  <div className="pt-2 border-t border-white/5 flex flex-wrap gap-1.5">
                    {m.citations.map((c, idx) => (
                      c.source_url ? (
                        <a
                          key={idx}
                          href={c.source_url}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-cyan-500/10 border border-cyan-500/25 text-[10px] font-mono text-cyan-300 hover:bg-cyan-500/20"
                        >
                          <FileCode className="w-3 h-3" />
                          <span>{c.file_path}{c.start_line ? `:${c.start_line}` : ''}</span>
                          <ExternalLink className="w-2.5 h-2.5" />
                        </a>
                      ) : (
                        <span
                          key={idx}
                          className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-white/5 border border-white/10 text-[10px] font-mono text-slate-300"
                        >
                          <FileCode className="w-3 h-3" />
                          <span>{c.file_path}{c.start_line ? `:${c.start_line}` : ''}</span>
                        </span>
                      )
                    ))}
                  </div>
                )}
              </div>
            ))
          )}
          {sending && (
            <div className="p-3 rounded-xl bg-[#080B16] border border-white/10 text-xs text-slate-400 flex items-center gap-2">
              <Loader2 className="w-3.5 h-3.5 animate-spin text-purple-400" />
              <span>Retrieving repository context...</span>
            </div>
          )}
        </div>

        {error && <p className="text-[11px] text-rose-400 py-1">{error}</p>}

        <form
          onSubmit={(e) => {
            e.preventDefault();
            handleSend();
          }}
          className="pt-3 mt-2 border-t border-white/10 flex gap-2"
        >
          <input
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder="Ask about architecture, findings, or scores..."
            aria-label="Ask AI Repository Mentor"
            className="flex-1 px-3 py-2 rounded-xl bg-[#080B16] border border-white/10 text-xs text-white placeholder-slate-500 focus:outline-none focus:border-purple-500"
          />
          <button
            type="submit"
            disabled={sending || !input.trim()}
            className="px-4 py-2 rounded-xl bg-purple-600 hover:bg-purple-500 text-white text-xs font-bold inline-flex items-center gap-1 cursor-pointer disabled:opacity-40"
          >
            <Send className="w-3.5 h-3.5" /> Send
          </button>
        </form>
      </div>

      {/* Right: Context Scope & Privacy */}
      <div className="lg:col-span-3 p-4 rounded-2xl bg-[#101629] border border-white/10 space-y-4 h-[560px] overflow-y-auto text-xs">
        <div className="space-y-1">
          <div className="text-[10px] font-mono uppercase text-cyan-400">Active Context Scope</div>
          <div className="font-bold text-white break-all">{repositoryName || 'Analyzed Snapshot'}</div>
          <div className="font-mono text-[11px] text-slate-400">
            Commit: {commitSha ? commitSha.slice(0, 8) : 'snapshot'}
          </div>
          <div className="font-mono text-[10px] text-slate-500">Analysis: {analysisId.slice(0, 8)}</div>
        </div>

        <div className="p-3 rounded-xl bg-emerald-500/5 border border-emerald-500/20 space-y-1.5">
          <div className="text-[11px] font-bold text-emerald-300 flex items-center gap-1.5">
            <ShieldCheck className="w-3.5 h-3.5" />
            Prompt-Injection & Privacy Controls
          </div>
          <p className="text-[11px] text-slate-400 leading-relaxed">
            Repository content is isolated inside untrusted evidence delimiters. Potential secrets are redacted before retrieval. Mentor is strictly read-only.
          </p>
        </div>

        {status && (
          <div className="p-3 rounded-xl bg-[#080B16] border border-white/10 space-y-1 text-[11px] text-slate-400">
            <div>Provider: <span className="text-white font-mono">{status.provider}</span></div>
            <div>Model: <span className="text-white font-mono">{status.model}</span></div>
            <div>Status: <span className={status.configured ? 'text-emerald-400 font-bold' : 'text-amber-400 font-bold'}>{status.configured ? 'Configured' : 'Not Configured'}</span></div>
          </div>
        )}
      </div>
    </div>
  );
};
