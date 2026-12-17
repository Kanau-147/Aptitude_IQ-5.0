import React, { useCallback, useEffect, useRef, useState } from 'react';
import {
  AlertTriangle,
  BarChart3,
  BookOpen,
  Check,
  CheckCircle2,
  ChevronsLeft,
  ChevronsRight,
  Clock,
  Copy,
  Download,
  ImagePlus,
  LogIn,
  LogOut,
  Menu,
  MessageSquare,
  Plus,
  Send,
  Trash2,
  User,
  X,
} from 'lucide-react';
import { AuthModal } from './components/AuthModal';
import { DownloadsModal } from './components/DownloadsModal';
import { MarkdownText } from './components/MarkdownText';
import { ExamView, NotesView, PracticeView, ProgressView } from './components/WorkspaceViews';
import type {
  ChatMessage,
  ChatSession,
  DashboardSummary,
  LlmProviderInfo,
  NoteMeta,
  SolveMode,
  UserAccount,
  WorkspaceView,
} from './types';

const SESSION_KEY = 'aiq_cloud_session_token';
const GUEST_ID_KEY = 'aiq_cloud_guest_id';

function getOrCreateGuestId(): string {
  try {
    let existing = localStorage.getItem(GUEST_ID_KEY);
    if (!existing || !/^[a-zA-Z0-9_-]{4,48}$/.test(existing)) {
      existing = `g_${Math.random().toString(36).slice(2, 12)}${Date.now().toString(36).slice(-4)}`;
      localStorage.setItem(GUEST_ID_KEY, existing);
    }
    return existing;
  } catch {
    return 'local_guest';
  }
}

const EMPTY_DASHBOARD: DashboardSummary = {
  total_attempts: 0,
  correct_attempts: 0,
  accuracy_pct: 0,
  readiness_score: 0,
  topics_practiced: 0,
  topic_stats: [],
  weak_topics: [],
  recent_exams: [],
  recent_mistakes: [],
};

const NAV_ITEMS: Array<{
  id: WorkspaceView;
  label: string;
  icon: React.ComponentType<{ className?: string }>;
  activeClass: string;
}> = [
  { id: 'tutor', label: 'Chat Tutor', icon: MessageSquare, activeClass: 'bg-blue-600/25 text-blue-300 font-semibold border border-blue-500/40' },
  { id: 'practice', label: 'Practice', icon: CheckCircle2, activeClass: 'bg-emerald-600/25 text-emerald-300 font-semibold border border-emerald-500/40' },
  { id: 'exam', label: 'Mock Exam', icon: Clock, activeClass: 'bg-orange-600/25 text-orange-300 font-semibold border border-orange-500/40' },
  { id: 'progress', label: 'Progress', icon: BarChart3, activeClass: 'bg-violet-600/25 text-violet-300 font-semibold border border-violet-500/40' },
  { id: 'notes', label: 'Study Notes', icon: BookOpen, activeClass: 'bg-cyan-600/25 text-cyan-300 font-semibold border border-cyan-500/40' },
];

const MODEL_DISPLAY_NAMES: Record<string, string> = {
  'openai/gpt-oss-120b': 'GPT-OSS 120B',
  'openai/gpt-oss-20b': 'GPT-OSS 20B',
  'qwen/qwen3-32b': 'Qwen 3 32B',
  'qwen/qwen3-32b:free': 'Qwen 3 32B',
  'llama-3.3-70b-versatile': 'Llama 3.3 70B Versatile',
  'llama-3.1-8b-instant': 'Llama 3.1 8B Instant',
  'gemini-4-hydrogen': 'Gemini 4 Hydrogen',
  'gemini-3.5-flash-lite': 'Gemini 3.5 Flash Lite',
  'gemini-2.5-flash': 'Gemini 2.5 Flash',
  'gemini-2.5-flash-lite': 'Gemini 2.5 Flash Lite',
  'gemini-2.5-pro': 'Gemini 2.5 Pro',
  'meta-llama/llama-3.3-70b-instruct:free': 'Llama 3.3 70B Instruct',
  'google/gemma-3-27b-it:free': 'Gemma 3 27B',
  'deepseek/deepseek-r1-0528:free': 'DeepSeek R1',
  'mistral-small-latest': 'Mistral Small',
  'open-mistral-nemo': 'Open Mistral Nemo',
};

function formatModelName(rawModel: string): string {
  const key = (rawModel || '').trim();
  if (!key) return '';
  if (MODEL_DISPLAY_NAMES[key]) return MODEL_DISPLAY_NAMES[key];
  const stripped = key.replace(/^[^/]+\//, '').replace(/:free$/i, '').replace(/-latest$/i, '');
  return stripped
    .split('-')
    .filter(Boolean)
    .map((part) => (/^\d/.test(part) ? part.toUpperCase() : part.charAt(0).toUpperCase() + part.slice(1)))
    .join(' ');
}

const DEFAULT_PROVIDERS: LlmProviderInfo[] = [
  {
    id: 'groq',
    label: 'Groq',
    configured: true,
    active_model: 'openai/gpt-oss-120b',
    models: ['openai/gpt-oss-120b', 'openai/gpt-oss-20b', 'qwen/qwen3-32b', 'llama-3.3-70b-versatile', 'llama-3.1-8b-instant'],
  },
  {
    id: 'gemini',
    label: 'Google Gemini',
    configured: true,
    active_model: 'gemini-4-hydrogen',
    models: ['gemini-4-hydrogen', 'gemini-3.5-flash-lite', 'gemini-2.5-flash', 'gemini-2.5-flash-lite', 'gemini-2.5-pro'],
  },
  {
    id: 'openrouter',
    label: 'OpenRouter (Free)',
    configured: false,
    active_model: 'meta-llama/llama-3.3-70b-instruct:free',
    models: ['meta-llama/llama-3.3-70b-instruct:free', 'qwen/qwen3-32b:free', 'google/gemma-3-27b-it:free', 'deepseek/deepseek-r1-0528:free'],
  },
  {
    id: 'mistral',
    label: 'Mistral',
    configured: false,
    active_model: 'mistral-small-latest',
    models: ['mistral-small-latest', 'open-mistral-nemo'],
  },
];

export default function App() {
  const [sidebarExpanded, setSidebarExpanded] = useState(true);
  const [mobileDrawerOpen, setMobileDrawerOpen] = useState(false);
  const [activeView, setActiveView] = useState<WorkspaceView>('tutor');

  const [sessionToken, setSessionToken] = useState<string>(() => {
    try {
      return localStorage.getItem(SESSION_KEY) || '';
    } catch {
      return '';
    }
  });
  const [guestId] = useState<string>(() => getOrCreateGuestId());
  const [user, setUser] = useState<UserAccount | null>(null);

  const [authModalOpen, setAuthModalOpen] = useState(false);
  const [downloadsOpen, setDownloadsOpen] = useState(false);

  const [chats, setChats] = useState<ChatSession[]>([]);
  const [activeChatId, setActiveChatId] = useState<string>('');
  const [solveMode, setSolveMode] = useState<SolveMode>('direct');
  const [providers, setProviders] = useState<LlmProviderInfo[]>(DEFAULT_PROVIDERS);
  const [selectedLlm, setSelectedLlm] = useState<string>('groq::openai/gpt-oss-120b');
  const [promptInput, setPromptInput] = useState('');
  const [imageAttachment, setImageAttachment] = useState<{ base64: string; mime: string; previewUrl: string } | null>(
    null
  );
  const [sending, setSending] = useState(false);
  const [chatError, setChatError] = useState('');
  const [copiedMsgId, setCopiedMsgId] = useState('');

  const [subjects, setSubjects] = useState<string[]>([]);
  const [topics, setTopics] = useState<string[]>([]);
  const [subjectTopics, setSubjectTopics] = useState<Record<string, string[]>>({});
  const [notes, setNotes] = useState<NoteMeta[]>([]);
  const [dashboard, setDashboard] = useState<DashboardSummary>(EMPTY_DASHBOARD);

  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const threadEndRef = useRef<HTMLDivElement | null>(null);
  const mainRef = useRef<HTMLElement | null>(null);

  const getApiHeaders = useCallback((): Record<string, string> => {
    const hdrs: Record<string, string> = { 'X-Guest-Id': guestId };
    if (sessionToken) {
      hdrs['X-Session-Token'] = sessionToken;
    }
    return hdrs;
  }, [guestId, sessionToken]);

  const loadBootstrap = useCallback(
    async (overrideToken?: string) => {
      const hdrs: Record<string, string> = { 'X-Guest-Id': guestId };
      const tok = overrideToken !== undefined ? overrideToken : sessionToken;
      if (tok) hdrs['X-Session-Token'] = tok;

      try {
        const res = await fetch('/api/bootstrap', { headers: hdrs });
        const data = await res.json();
        if (!res.ok || !data.ok) return;

        setUser(data.user || null);
        if (!data.user && tok) {
          try {
            localStorage.removeItem(SESSION_KEY);
          } catch {
            // ignore
          }
          setSessionToken('');
        }
        setChats(Array.isArray(data.chats) ? data.chats : []);
        setSubjects(Array.isArray(data.subjects) ? data.subjects : []);
        setTopics(Array.isArray(data.topics) ? data.topics : []);
        if (data.subject_topics && typeof data.subject_topics === 'object') {
          setSubjectTopics(data.subject_topics);
        }
        setNotes(Array.isArray(data.notes) ? data.notes : []);
        if (Array.isArray(data.providers) && data.providers.length > 0) {
          const provList = data.providers as LlmProviderInfo[];
          setProviders(provList);
          const configuredProv =
            provList.find((p) => p.id === data.active_provider && p.configured) ||
            provList.find((p) => p.configured);
          const fallbackPick = configuredProv
            ? `${configuredProv.id}::${configuredProv.active_model}`
            : data.active_provider && data.active_model
              ? `${data.active_provider}::${data.active_model}`
              : '';
          if (fallbackPick) {
            setSelectedLlm((prev) => {
              const [prevProv] = prev.split('::');
              const prevInfo = provList.find((p) => p.id === prevProv);
              const allValues = provList.flatMap((p) => p.models.map((m) => `${p.id}::${m}`));
              if (allValues.includes(prev) && (prevInfo?.configured || !configuredProv)) {
                return prev;
              }
              return fallbackPick;
            });
          }
        }
        if (data.dashboard) setDashboard(data.dashboard);
      } catch {
        // Ignore transient startup network errors
      }
    },
    [guestId, sessionToken]
  );

  useEffect(() => {
    void loadBootstrap();
  }, [loadBootstrap]);

  const activeChat = chats.find((c) => c.id === activeChatId) || null;
  const messages = activeChat?.messages || [];

  useEffect(() => {
    if (activeView === 'tutor' && messages.length > 0) {
      threadEndRef.current?.scrollIntoView({ behavior: 'smooth' });
    }
  }, [messages.length, sending, activeChatId, activeView]);

  useEffect(() => {
    if (mainRef.current) {
      mainRef.current.scrollTop = 0;
    }
  }, [activeView]);

  const handleAuthenticated = (authedUser: UserAccount, token: string) => {
    try {
      localStorage.setItem(SESSION_KEY, token);
    } catch {
      // ignore
    }
    setSessionToken(token);
    setUser(authedUser);
    setActiveChatId('');
    void loadBootstrap(token);
  };

  const handleLogout = async () => {
    try {
      await fetch('/api/auth/logout', { method: 'POST', headers: getApiHeaders() });
    } catch {
      // ignore
    }
    try {
      localStorage.removeItem(SESSION_KEY);
    } catch {
      // ignore
    }
    setSessionToken('');
    setUser(null);
    setActiveChatId('');
    void loadBootstrap('');
  };

  const startNewChat = () => {
    setActiveChatId('');
    setActiveView('tutor');
    setChatError('');
    setMobileDrawerOpen(false);
  };

  const selectChat = (chat: ChatSession) => {
    setActiveChatId(chat.id);
    setSolveMode(chat.mode || 'direct');
    setActiveView('tutor');
    setChatError('');
    setMobileDrawerOpen(false);
  };

  const deleteChat = async (chatId: string, e: React.MouseEvent) => {
    e.stopPropagation();
    setChats((prev) => prev.filter((c) => c.id !== chatId));
    if (activeChatId === chatId) setActiveChatId('');
    try {
      await fetch(`/api/chats/${encodeURIComponent(chatId)}`, {
        method: 'DELETE',
        headers: getApiHeaders(),
      });
    } catch {
      // ignore
    }
  };

  const persistChat = async (chat: ChatSession) => {
    try {
      await fetch('/api/chats/save', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', ...getApiHeaders() },
        body: JSON.stringify({
          id: chat.id,
          title: chat.title,
          mode: chat.mode,
          messages: chat.messages.map((m) => ({
            ...m,
            imagePreview: undefined,
          })),
        }),
      });
    } catch {
      // ignore persistence failure
    }
  };

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    if (!file.type.startsWith('image/')) {
      setChatError('Please attach a PNG, JPG, or WEBP image.');
      return;
    }
    if (file.size > 5 * 1024 * 1024) {
      setChatError('Image must be under 5 MB.');
      return;
    }
    const reader = new FileReader();
    reader.onload = () => {
      const resultStr = typeof reader.result === 'string' ? reader.result : '';
      const commaIdx = resultStr.indexOf(',');
      if (commaIdx > 0) {
        setImageAttachment({
          base64: resultStr.slice(commaIdx + 1),
          mime: file.type,
          previewUrl: resultStr,
        });
        setChatError('');
      }
    };
    reader.readAsDataURL(file);
    e.target.value = '';
  };

  const sendMessage = async (e?: React.FormEvent) => {
    if (e) e.preventDefault();
    const text = promptInput.trim();
    if ((!text && !imageAttachment) || sending) return;

    setChatError('');
    setSending(true);

    const chatId = activeChatId || `c_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 6)}`;
    const nowIso = new Date().toISOString();

    const userMsg: ChatMessage = {
      id: `m_${Date.now()}`,
      role: 'user',
      text: text || 'Solve the attached problem',
      mode: solveMode,
      imagePreview: imageAttachment?.previewUrl,
      createdAt: nowIso,
    };

    const existingChat = chats.find((c) => c.id === chatId);
    const updatedMessages = [...(existingChat?.messages || []), userMsg];
    const title = existingChat?.title || (text || 'Photo problem').slice(0, 48);

    const draftChat: ChatSession = {
      id: chatId,
      title,
      mode: solveMode,
      messages: updatedMessages,
      updated_at: nowIso,
    };

    setChats((prev) => [draftChat, ...prev.filter((c) => c.id !== chatId)]);
    setActiveChatId(chatId);
    setPromptInput('');
    const attached = imageAttachment;
    setImageAttachment(null);

    const [pickedProvider = 'groq', pickedModel = 'openai/gpt-oss-120b'] = selectedLlm.split('::');

    try {
      const res = await fetch('/api/solve', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', ...getApiHeaders() },
        body: JSON.stringify({
          question: text,
          mode: solveMode,
          provider: pickedProvider,
          model: pickedModel,
          history: (existingChat?.messages || []).slice(-8).map((m) => ({ role: m.role, text: m.text })),
          image_base64: attached?.base64 || '',
          image_mime: attached?.mime || '',
        }),
      });
      const rawBody = await res.text();
      let data: Record<string, any> = {};
      try {
        data = JSON.parse(rawBody) as Record<string, any>;
      } catch {
        setChatError(`Unexpected server response (${res.status}). Please retry.`);
        void persistChat(draftChat);
        return;
      }

      if (!res.ok || !data.ok) {
        setChatError(String(data.error || 'Could not get an answer right now.'));
        void persistChat(draftChat);
        return;
      }

      const assistantMsg: ChatMessage = {
        id: `m_${Date.now() + 1}`,
        role: 'assistant',
        text: data.answer,
        mode: solveMode,
        provider: data.provider || pickedProvider,
        provider_label: data.provider_label || '',
        model: data.model || pickedModel,
        failover_used: Boolean(data.failover_used),
        failover_notice: typeof data.failover_notice === 'string' ? data.failover_notice : '',
        citations: Array.isArray(data.citations) ? data.citations : [],
        createdAt: new Date().toISOString(),
      };

      const completedChat: ChatSession = {
        ...draftChat,
        messages: [...updatedMessages, assistantMsg],
        updated_at: new Date().toISOString(),
      };

      setChats((prev) => [completedChat, ...prev.filter((c) => c.id !== chatId)]);
      void persistChat(completedChat);
    } catch {
      setChatError('Network error reaching AI tutor. Please try again.');
    } finally {
      setSending(false);
    }
  };

  const copyMessage = async (id: string, text: string) => {
    try {
      await navigator.clipboard.writeText(text);
      setCopiedMsgId(id);
      setTimeout(() => setCopiedMsgId(''), 1500);
    } catch {
      // ignore
    }
  };

  const activeViewLabel = NAV_ITEMS.find((n) => n.id === activeView)?.label || 'Chat Tutor';

  return (
    <div className="h-[100dvh] flex bg-slate-50 text-slate-900 overflow-hidden">
      {/* Mobile Drawer Backdrop */}
      {mobileDrawerOpen && (
        <div
          className="fixed inset-0 z-40 bg-slate-900/50 md:hidden"
          onClick={() => setMobileDrawerOpen(false)}
          aria-hidden="true"
        />
      )}

      {/* Left Sidebar Alone (Desktop Collapsible Rail + Mobile Slide-over Drawer) */}
      <aside
        aria-label="Workspace navigation"
        className={`fixed inset-y-0 left-0 z-50 md:static md:z-auto flex flex-col bg-slate-900 text-slate-100 border-r border-slate-800 transition-transform duration-200 md:transition-[width] ${
          mobileDrawerOpen ? 'translate-x-0 w-[280px]' : '-translate-x-full md:translate-x-0'
        } ${sidebarExpanded ? 'md:w-[264px]' : 'md:w-[72px]'}`}
      >
        <div className="h-14 px-3 flex items-center justify-between border-b border-slate-800/80 shrink-0">
          <button
            type="button"
            onClick={startNewChat}
            className="flex items-center gap-2.5 text-left min-w-0 min-h-[44px]"
          >
            <span className="h-8 w-8 rounded-lg bg-gradient-to-br from-blue-500 via-violet-500 to-orange-500 text-white font-bold text-xs flex items-center justify-center shrink-0 shadow-sm">
              IQ
            </span>
            <span className={`font-semibold text-sm tracking-tight whitespace-nowrap truncate ${!sidebarExpanded ? 'md:hidden' : ''}`}>
              AptitudeIQ
            </span>
          </button>

          <button
            type="button"
            onClick={() => setSidebarExpanded((v) => !v)}
            aria-label={sidebarExpanded ? 'Collapse sidebar' : 'Expand sidebar'}
            className="hidden md:inline-flex min-h-[40px] min-w-[40px] items-center justify-center rounded-lg text-slate-400 hover:text-white hover:bg-slate-800"
          >
            {sidebarExpanded ? <ChevronsLeft className="h-4 w-4" /> : <ChevronsRight className="h-4 w-4" />}
          </button>

          <button
            type="button"
            onClick={() => setMobileDrawerOpen(false)}
            aria-label="Close navigation drawer"
            className="md:hidden min-h-[44px] min-w-[44px] inline-flex items-center justify-center rounded-lg text-slate-300 hover:text-white"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="p-2.5 shrink-0">
          <button
            type="button"
            onClick={startNewChat}
            title="New chat"
            className={`w-full min-h-[44px] flex items-center gap-2.5 px-3 rounded-xl bg-gradient-to-r from-blue-600 via-indigo-600 to-violet-600 hover:brightness-110 text-white text-sm font-semibold shadow-sm transition-all ${
              !sidebarExpanded ? 'md:justify-center md:px-0' : ''
            }`}
          >
            <Plus className="h-4 w-4 shrink-0" />
            <span className={`whitespace-nowrap ${!sidebarExpanded ? 'md:hidden' : ''}`}>New chat</span>
          </button>
        </div>

        <nav className="px-2.5 space-y-1 shrink-0" aria-label="Workspace modes">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active = activeView === item.id;
            return (
              <button
                key={item.id}
                type="button"
                title={item.label}
                onClick={() => {
                  setActiveView(item.id);
                  setMobileDrawerOpen(false);
                }}
                className={`w-full min-h-[44px] flex items-center gap-3 px-3 rounded-xl text-sm transition-colors whitespace-nowrap ${
                  !sidebarExpanded ? 'md:justify-center md:px-0' : ''
                } ${
                  active
                    ? item.activeClass
                    : 'text-slate-300 hover:bg-slate-800/80 hover:text-white border border-transparent'
                }`}
              >
                <Icon className="h-4 w-4 shrink-0" />
                <span className={`truncate ${!sidebarExpanded ? 'md:hidden' : ''}`}>{item.label}</span>
              </button>
            );
          })}
        </nav>

        {/* Saved Chats Section */}
        <div className={`flex-1 overflow-y-auto px-2.5 pt-4 pb-2 space-y-1 ${!sidebarExpanded ? 'md:hidden' : ''}`}>
          <div className="px-2 pb-1 text-[11px] font-medium text-slate-400">Recent Chats</div>
          {chats.length === 0 ? (
            <p className="px-2 py-2 text-xs text-slate-500">Your solved problems will appear here.</p>
          ) : (
            chats.map((chat) => (
              <div
                key={chat.id}
                onClick={() => selectChat(chat)}
                role="button"
                tabIndex={0}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' || e.key === ' ') selectChat(chat);
                }}
                className={`group min-h-[44px] flex items-center justify-between gap-2 px-3 py-2 rounded-xl text-xs cursor-pointer transition-colors ${
                  activeChatId === chat.id && activeView === 'tutor'
                    ? 'bg-slate-800 text-white font-medium'
                    : 'text-slate-300 hover:bg-slate-800/60 hover:text-white'
                }`}
              >
                <span className="truncate">{chat.title}</span>
                <button
                  type="button"
                  aria-label={`Delete ${chat.title}`}
                  onClick={(e) => void deleteChat(chat.id, e)}
                  className="opacity-70 md:opacity-0 group-hover:opacity-100 p-1 text-slate-400 hover:text-rose-400 shrink-0"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
            ))
          )}
        </div>

        {/* Footer: Downloads + Email Account */}
        <div className="mt-auto p-2.5 border-t border-slate-800 space-y-1.5 shrink-0">
          <button
            type="button"
            title="Download Desktop Source"
            onClick={() => {
              setDownloadsOpen(true);
              setMobileDrawerOpen(false);
            }}
            className={`w-full min-h-[44px] flex items-center gap-2.5 px-3 rounded-xl text-xs text-slate-300 hover:bg-slate-800 hover:text-white transition-colors ${
              !sidebarExpanded ? 'md:justify-center md:px-0' : ''
            }`}
          >
            <Download className="h-4 w-4 shrink-0" />
            <span className={`truncate ${!sidebarExpanded ? 'md:hidden' : ''}`}>Windows ZIP &amp; Source</span>
          </button>

          {user ? (
            <div className="flex items-center gap-1.5 min-w-0 overflow-hidden">
              <div
                title={`${user.display_name} (${user.email})`}
                className={`flex-1 min-w-0 overflow-hidden min-h-[44px] flex items-center gap-2.5 px-3 rounded-xl bg-slate-800/80 border border-slate-700/60 ${
                  !sidebarExpanded ? 'md:justify-center md:px-0' : ''
                }`}
              >
                <span className="h-7 w-7 rounded-full bg-gradient-to-br from-emerald-500 to-blue-600 text-white text-xs font-semibold flex items-center justify-center shrink-0">
                  {user.display_name.slice(0, 1).toUpperCase()}
                </span>
                <div className={`min-w-0 flex-1 overflow-hidden ${!sidebarExpanded ? 'md:hidden' : ''}`}>
                  <div className="text-xs font-medium text-white truncate">{user.display_name}</div>
                  <div className="text-[11px] text-slate-400 truncate">{user.email}</div>
                </div>
              </div>
              <button
                type="button"
                onClick={() => void handleLogout()}
                title="Log out"
                aria-label="Log out"
                className={`min-h-[44px] min-w-[44px] inline-flex items-center justify-center rounded-xl text-slate-400 hover:text-white hover:bg-slate-800 shrink-0 ${
                  !sidebarExpanded ? 'md:hidden' : ''
                }`}
              >
                <LogOut className="h-4 w-4" />
              </button>
            </div>
          ) : (
            <button
              type="button"
              onClick={() => {
                setAuthModalOpen(true);
                setMobileDrawerOpen(false);
              }}
              className={`w-full min-h-[44px] flex items-center gap-2.5 px-3 rounded-xl bg-gradient-to-r from-blue-600 to-violet-600 hover:brightness-110 text-white text-xs font-semibold transition-all ${
                !sidebarExpanded ? 'md:justify-center md:px-0' : ''
              }`}
            >
              <LogIn className="h-4 w-4 shrink-0" />
              <span className={`truncate ${!sidebarExpanded ? 'md:hidden' : ''}`}>Log in / Sign up</span>
            </button>
          )}
        </div>
      </aside>

      {/* Main Content Workspace (No Desktop Upper Nav Bar) */}
      <div className="flex-1 flex flex-col min-w-0 h-full bg-gradient-to-br from-blue-50/70 via-purple-50/40 to-amber-50/55">
        {/* Compact Mobile Drawer Bar ONLY (< 768px) — <= 48px (< 8% height) */}
        <div className="md:hidden h-12 px-2 flex items-center justify-between border-b border-slate-200 bg-white/90 backdrop-blur-xs shrink-0">
          <button
            type="button"
            onClick={() => setMobileDrawerOpen(true)}
            aria-label="Open menu"
            className="min-h-[44px] min-w-[44px] inline-flex items-center justify-center rounded-xl text-slate-700 hover:bg-slate-100"
          >
            <Menu className="h-5 w-5" />
          </button>

          <span className="text-sm font-semibold text-slate-900 truncate">{activeViewLabel}</span>

          <button
            type="button"
            onClick={() => (user ? void handleLogout() : setAuthModalOpen(true))}
            aria-label={user ? 'Account signed in' : 'Sign in'}
            className="min-h-[44px] min-w-[44px] inline-flex items-center justify-center rounded-xl text-slate-700 hover:bg-slate-100"
          >
            {user ? (
              <span className="h-7 w-7 rounded-full bg-gradient-to-br from-emerald-500 to-blue-600 text-white text-xs font-semibold flex items-center justify-center">
                {user.display_name.slice(0, 1).toUpperCase()}
              </span>
            ) : (
              <User className="h-5 w-5" />
            )}
          </button>
        </div>

        {/* Workspace Content */}
        <main ref={mainRef} className="flex-1 overflow-y-auto flex flex-col min-h-0">
          {activeView === 'tutor' && (
            <div className="flex-1 flex flex-col min-h-0">
              {/* Messages / Welcome Area */}
              <div className="flex-1 overflow-y-auto px-4 sm:px-6">
                {messages.length === 0 ? (
                  <div className="h-full min-h-[260px] flex flex-col items-center justify-center text-center max-w-xl mx-auto py-8">
                    <h1 className="text-2xl sm:text-4xl font-bold tracking-tight bg-gradient-to-r from-blue-600 via-violet-600 to-orange-500 bg-clip-text text-transparent text-balance pb-1">
                      {user ? `Ready when you are, ${user.display_name.split(' ')[0]}.` : 'What math or aptitude problem are we solving?'}
                    </h1>
                    <p className="text-sm text-slate-600 mt-2.5 leading-relaxed">
                      Ask any question from Quantitative Aptitude, Logical Reasoning, Verbal Ability, or Class 9 to Engineering Mathematics — or upload a photo from your phone.
                    </p>
                  </div>
                ) : (
                  <div className="max-w-3xl mx-auto py-6 space-y-6">
                    {messages.map((m) => (
                      <div key={m.id} className={m.role === 'user' ? 'flex justify-end' : 'flex justify-start'}>
                        {m.role === 'user' ? (
                          <div className="max-w-[85%] sm:max-w-[75%] rounded-2xl bg-gradient-to-br from-blue-600 via-indigo-600 to-violet-600 text-white px-4 py-3 text-sm leading-relaxed space-y-2 shadow-sm">
                            {m.imagePreview && (
                              <img
                                src={m.imagePreview}
                                alt="Uploaded math problem"
                                className="max-h-56 rounded-xl border border-white/30 object-contain"
                              />
                            )}
                            <p className="whitespace-pre-wrap">{m.text}</p>
                          </div>
                        ) : (
                          <div className="w-full bg-white/95 border border-indigo-100 rounded-2xl p-4 sm:p-5 space-y-3 shadow-xs">
                            {(m.failover_notice || m.failover_used) && (
                              <div
                                role="status"
                                className="flex items-start gap-2 rounded-xl bg-amber-50 border border-amber-200 px-3 py-2 text-xs text-amber-900"
                              >
                                <AlertTriangle className="h-4 w-4 shrink-0 text-amber-600 mt-0.5" />
                                <span>
                                  <strong className="font-semibold">Model Switched: </strong>
                                  {m.failover_notice ||
                                    `Previous LLM reached its limit or was unavailable — automatically switched to ${m.provider_label || m.provider || 'backup provider'}${m.model ? ` (${formatModelName(m.model)})` : ''}.`}
                                </span>
                              </div>
                            )}

                            <MarkdownText content={m.text} />

                            <div className="pt-2 border-t border-slate-100 flex flex-wrap items-center justify-between gap-2 text-xs text-slate-500">
                              <div className="truncate">
                                {[
                                  m.provider_label || m.provider
                                    ? `${m.provider_label || m.provider}${m.model ? ` · ${formatModelName(m.model)}` : ''}${m.failover_used ? ' (auto-failover)' : ''}`
                                    : '',
                                  m.citations && m.citations.length > 0
                                    ? `Notes: ${m.citations.map((c) => c.title).join(' · ')}`
                                    : '',
                                ]
                                  .filter(Boolean)
                                  .join('  •  ') || 'AptitudeIQ AI Tutor'}
                              </div>
                              <button
                                type="button"
                                onClick={() => void copyMessage(m.id, m.text)}
                                className="inline-flex items-center gap-1 text-slate-500 hover:text-slate-900 min-h-[36px] px-2 rounded-lg"
                              >
                                {copiedMsgId === m.id ? (
                                  <Check className="h-3.5 w-3.5 text-emerald-600" />
                                ) : (
                                  <Copy className="h-3.5 w-3.5" />
                                )}
                                <span>{copiedMsgId === m.id ? 'Copied' : 'Copy'}</span>
                              </button>
                            </div>
                          </div>
                        )}
                      </div>
                    ))}

                    {sending && (
                      <div className="bg-white border border-slate-200 rounded-2xl px-4 py-3.5 text-sm text-slate-500 w-fit">
                        Thinking through the steps...
                      </div>
                    )}
                    <div ref={threadEndRef} />
                  </div>
                )}
              </div>

              {/* Error Banner */}
              {chatError && (
                <div className="max-w-3xl mx-auto w-full px-4 sm:px-6 pb-2">
                  <div className="p-3 rounded-xl bg-rose-50 border border-rose-200 text-xs text-rose-800">
                    {chatError}
                  </div>
                </div>
              )}

              {/* Bottom Prompt Composer (Mobile + Desktop Friendly) */}
              <div className="px-3 sm:px-6 pb-3 sm:pb-5 pt-2 shrink-0">
                <form
                  onSubmit={(e) => void sendMessage(e)}
                  className="max-w-3xl mx-auto bg-white border border-indigo-200/80 focus-within:border-violet-400 focus-within:ring-2 focus-within:ring-violet-100 rounded-2xl shadow-sm p-2.5 sm:p-3 space-y-2.5 transition-all"
                >
                  {imageAttachment && (
                    <div className="flex items-center gap-3 px-2.5 py-1.5 rounded-xl bg-gradient-to-r from-indigo-50 to-purple-50 border border-indigo-200">
                      <img
                        src={imageAttachment.previewUrl}
                        alt="Selected problem preview"
                        className="h-12 w-12 rounded-lg object-cover border border-indigo-200"
                      />
                      <span className="text-xs font-medium text-indigo-900 flex-1 truncate">Photo attached</span>
                      <button
                        type="button"
                        onClick={() => setImageAttachment(null)}
                        aria-label="Remove attached photo"
                        className="min-h-[36px] min-w-[36px] inline-flex items-center justify-center rounded-lg text-slate-500 hover:text-rose-600"
                      >
                        <X className="h-4 w-4" />
                      </button>
                    </div>
                  )}

                  <textarea
                    rows={2}
                    value={promptInput}
                    onChange={(e) => setPromptInput(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter' && !e.shiftKey) {
                        e.preventDefault();
                        void sendMessage();
                      }
                    }}
                    placeholder="Ask any aptitude or math question..."
                    className="w-full resize-none px-2 py-1 text-sm sm:text-[15px] text-slate-900 placeholder:text-slate-400 focus:outline-none"
                  />

                  <div className="flex flex-wrap items-center justify-between gap-2 pt-1.5 border-t border-slate-100">
                    <div className="flex items-center gap-2 flex-wrap">
                      <input
                        ref={fileInputRef}
                        type="file"
                        accept="image/*"
                        onChange={handleFileChange}
                        className="hidden"
                      />
                      <button
                        type="button"
                        onClick={() => fileInputRef.current?.click()}
                        title="Upload photo of a question"
                        aria-label="Upload photo of a question"
                        className="min-h-[38px] inline-flex items-center gap-1.5 px-3 rounded-xl border border-emerald-200 bg-emerald-50 text-emerald-700 text-xs font-semibold hover:bg-emerald-100 transition-colors"
                      >
                        <ImagePlus className="h-4 w-4" />
                        <span>Photos</span>
                      </button>

                      <select
                        aria-label="Select AI model"
                        value={selectedLlm}
                        onChange={(e) => setSelectedLlm(e.target.value)}
                        className="min-h-[38px] max-w-[240px] px-3 rounded-xl border border-blue-200 bg-blue-50 text-blue-700 text-xs font-semibold focus:outline-none focus:ring-2 focus:ring-blue-200 truncate"
                      >
                        {providers.map((prov, idx) => (
                          <optgroup
                            key={prov.id}
                            label={`${prov.label}${idx === 0 ? ' (Main)' : ''}`}
                          >
                            {prov.models.map((m) => (
                              <option key={`${prov.id}::${m}`} value={`${prov.id}::${m}`}>
                                {formatModelName(m)}
                              </option>
                            ))}
                          </optgroup>
                        ))}
                      </select>

                      <select
                        aria-label="Select solving method"
                        value={solveMode}
                        onChange={(e) => setSolveMode(e.target.value as SolveMode)}
                        className="min-h-[38px] px-3 rounded-xl border border-purple-200 bg-purple-50 text-purple-700 text-xs font-semibold focus:outline-none focus:ring-2 focus:ring-purple-200"
                      >
                        <option value="direct">Direct Answer</option>
                        <option value="socratic">Socratic</option>
                        <option value="multipath">Compare Methods</option>
                      </select>
                    </div>

                    <button
                      type="submit"
                      disabled={sending || (!promptInput.trim() && !imageAttachment)}
                      aria-label="Send message"
                      className="min-h-[40px] min-w-[44px] inline-flex items-center justify-center gap-1.5 px-4 rounded-xl bg-gradient-to-r from-blue-600 via-violet-600 to-orange-500 text-white text-xs font-semibold shadow-sm hover:brightness-110 disabled:opacity-40 transition-all"
                    >
                      <Send className="h-4 w-4" />
                      <span className="hidden sm:inline">Solve</span>
                    </button>
                  </div>
                </form>
              </div>
            </div>
          )}

          {activeView === 'practice' && (
            <PracticeView
              subjects={subjects}
              topics={topics}
              subjectTopics={subjectTopics}
              getHeaders={getApiHeaders}
              onDashboardUpdate={setDashboard}
            />
          )}

          {activeView === 'exam' && (
            <ExamView subjects={subjects} getHeaders={getApiHeaders} onDashboardUpdate={setDashboard} />
          )}

          {activeView === 'progress' && <ProgressView dashboard={dashboard} />}

          {activeView === 'notes' && <NotesView notes={notes} />}
        </main>
      </div>

      <AuthModal
        open={authModalOpen}
        onClose={() => setAuthModalOpen(false)}
        onAuthenticated={handleAuthenticated}
      />

      <DownloadsModal open={downloadsOpen} onClose={() => setDownloadsOpen(false)} />
    </div>
  );
}
