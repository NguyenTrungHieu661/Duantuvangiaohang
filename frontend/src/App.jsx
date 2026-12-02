import React, { useState, useEffect, useRef, useCallback } from 'react';
import { Package, Truck, Search, ShieldCheck, ArrowUpRight, Sparkles } from 'lucide-react';
import Header from './components/Header';
import MessageBubble from './components/MessageBubble';
import TypingIndicator from './components/TypingIndicator';
import QuickReplies from './components/QuickReplies';
import InputBar from './components/InputBar';
import OfflineBanner from './components/OfflineBanner';
import ChatHistoryDrawer from './components/ChatHistoryDrawer';

const SESSION_KEY = 'mai_chat_session_id';
const SESSION_LIST_KEY = 'mai_chat_session_list';
const MESSAGES_PREFIX = 'mai_chat_msgs_';

const STARTER_PROMPTS = [
  {
    icon: Package,
    color: 'text-orange-600 dark:text-orange-400 bg-orange-50 dark:bg-orange-950/60',
    title: 'Báo giá nhanh 63 tỉnh',
    desc: 'Ship 2kg từ Hà Nội đi Đà Nẵng giao nhanh',
    prompt: 'Báo giá gửi 2kg từ Hà Nội đi Đà Nẵng giao nhanh',
  },
  {
    icon: Truck,
    color: 'text-emerald-600 dark:text-emerald-400 bg-emerald-50 dark:bg-emerald-950/60',
    title: 'Đặt đơn giao hàng mới',
    desc: 'Lên đơn tự động & thanh toán VietQR tức thì',
    prompt: 'Tôi muốn tạo đơn giao hàng',
  },
  {
    icon: Search,
    color: 'text-blue-600 dark:text-blue-400 bg-blue-50 dark:bg-blue-950/60',
    title: 'Tra cứu hành trình đơn',
    desc: 'Kiểm tra trạng thái giao & thông tin người gửi/nhận',
    prompt: 'Tra cứu đơn hàng',
  },
  {
    icon: ShieldCheck,
    color: 'text-amber-600 dark:text-amber-400 bg-amber-50 dark:bg-amber-950/60',
    title: 'Chính sách COD & Bảo hiểm',
    desc: 'Phí thu hộ COD và bồi thường hàng dễ vỡ',
    prompt: 'COD là gì và phí thu hộ bao nhiêu?',
  },
];

function createSessionId() {
  return 'sess_' + Math.random().toString(36).substring(2, 10) + '_' + Date.now();
}

function getStoredSessionIds() {
  try {
    const raw = localStorage.getItem(SESSION_LIST_KEY);
    const parsed = raw ? JSON.parse(raw) : [];
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

function registerSessionId(id) {
  if (!id) return;
  const list = getStoredSessionIds();
  if (!list.includes(id)) {
    const updated = [id, ...list].slice(0, 50);
    localStorage.setItem(SESSION_LIST_KEY, JSON.stringify(updated));
  }
}

function unregisterSessionId(id) {
  const list = getStoredSessionIds().filter((x) => x !== id);
  localStorage.setItem(SESSION_LIST_KEY, JSON.stringify(list));
}

export default function App() {
  const [sessionId, setSessionId] = useState(() => {
    let id = localStorage.getItem(SESSION_KEY);
    if (!id) {
      id = createSessionId();
      localStorage.setItem(SESSION_KEY, id);
    }
    registerSessionId(id);
    return id;
  });

  const [messages, setMessages] = useState(() => {
    try {
      const id = localStorage.getItem(SESSION_KEY);
      const saved = id ? localStorage.getItem(MESSAGES_PREFIX + id) : null;
      return saved ? JSON.parse(saved) : [];
    } catch {
      return [];
    }
  });

  const [quickReplies, setQuickReplies] = useState([]);
  const [isTyping, setIsTyping] = useState(false);
  const [isOffline, setIsOffline] = useState(!navigator.onLine);
  const [isHistoryOpen, setIsHistoryOpen] = useState(false);
  const [sessionsList, setSessionsList] = useState([]);
  const [isHistoryLoading, setIsHistoryLoading] = useState(false);
  const [isDarkMode, setIsDarkMode] = useState(() => {
    const saved = localStorage.getItem('theme');
    return saved ? saved === 'dark' : false;
  });

  const scrollMainRef = useRef(null);

  const fetchSessionsList = useCallback(async () => {
    setIsHistoryLoading(true);
    try {
      const ownedIds = getStoredSessionIds();
      const query =
        ownedIds.length > 0
          ? `?session_ids=${encodeURIComponent(ownedIds.join(','))}&limit=40`
          : '?limit=40';
      const res = await fetch(`/api/chat/sessions${query}`);
      if (res.ok) {
        const data = await res.json();
        setSessionsList(data.sessions || []);
      }
    } catch (e) {
      console.error('Sessions list error:', e);
    } finally {
      setIsHistoryLoading(false);
    }
  }, []);

  useEffect(() => {
    if (isDarkMode) {
      document.documentElement.classList.add('dark');
      localStorage.setItem('theme', 'dark');
    } else {
      document.documentElement.classList.remove('dark');
      localStorage.setItem('theme', 'light');
    }
  }, [isDarkMode]);

  useEffect(() => {
    if (!sessionId) return;
    registerSessionId(sessionId);
    try {
      localStorage.setItem(MESSAGES_PREFIX + sessionId, JSON.stringify(messages));
    } catch (e) {
      console.error(e);
    }
  }, [messages, sessionId]);

  useEffect(() => {
    const handleOnline = () => setIsOffline(false);
    const handleOffline = () => setIsOffline(true);
    window.addEventListener('online', handleOnline);
    window.addEventListener('offline', handleOffline);
    return () => {
      window.removeEventListener('online', handleOnline);
      window.removeEventListener('offline', handleOffline);
    };
  }, []);

  // Scroll strictly inside <main> so <header> never shifts off-screen
  useEffect(() => {
    const el = scrollMainRef.current;
    if (!el) return;
    const hasUserTurns = messages.some((m) => m.role === 'user');
    if (hasUserTurns || isTyping) {
      el.scrollTo({ top: el.scrollHeight, behavior: 'smooth' });
    }
  }, [messages, isTyping]);

  const loadSessionHistory = async (targetSessionId, sendGreetIfEmpty = true) => {
    try {
      const res = await fetch(`/api/chat/history?session_id=${encodeURIComponent(targetSessionId)}`);
      if (res.ok) {
        const data = await res.json();
        if (data.messages && data.messages.length > 0) {
          const visible = data.messages.filter(
            (m, idx) => !(idx === 0 && m.role === 'user' && m.content?.trim().toLowerCase() === 'xin chào')
          );
          setMessages(visible);
          setQuickReplies(data.quick_replies || []);
          return;
        }
      }
    } catch (e) {
      console.error('History load error:', e);
    }
    setMessages([]);
    setQuickReplies([]);
    if (sendGreetIfEmpty) {
      await sendGreeting(targetSessionId);
    }
  };

  // Restore full conversation from SQLite on mount, or send greeting if empty
  useEffect(() => {
    loadSessionHistory(sessionId, true);
    fetchSessionsList();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const playTypingSequence = async (
    botMessages,
    newReplies = [],
    attachedCard = null,
    ragSources = []
  ) => {
    setIsTyping(true);
    setQuickReplies([]);

    for (let i = 0; i < botMessages.length; i++) {
      const msg = botMessages[i];
      const isLast = i === botMessages.length - 1;
      const delay = Math.min(280, Math.max(100, (msg.content?.length || 20) * 1.5));
      await new Promise((r) => setTimeout(r, delay));

      setMessages((prev) => [
        ...prev,
        {
          id: msg.id || Date.now() + i,
          role: 'assistant',
          content: msg.content,
          timestamp: msg.timestamp || new Date().toISOString(),
          card: isLast ? attachedCard : null,
          rag_sources: isLast ? ragSources || [] : [],
        },
      ]);
    }

    setIsTyping(false);
    setQuickReplies(newReplies || []);
  };

  const sendGreeting = async (targetSessionId) => {
    setIsTyping(true);
    try {
      const res = await fetch('/api/chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ session_id: targetSessionId, message: 'xin chào' }),
      });
      if (res.ok) {
        const data = await res.json();
        await playTypingSequence(
          data.messages,
          data.quick_replies,
          data.card,
          data.rag_sources
        );
        fetchSessionsList();
      } else {
        setIsTyping(false);
      }
    } catch {
      setIsTyping(false);
    }
  };

  const sendMessage = async (text) => {
    if (!text || !text.trim()) return;
    const cleanText = text.trim();

    const userMsg = {
      id: 'u_' + Date.now(),
      role: 'user',
      content: cleanText,
      timestamp: new Date().toISOString(),
      status: 'sending',
    };

    setMessages((prev) => [...prev, userMsg]);
    setQuickReplies([]);
    setIsTyping(true);

    try {
      const res = await fetch('/api/chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ session_id: sessionId, message: cleanText }),
      });

      if (!res.ok) throw new Error('Network error');
      const data = await res.json();

      setMessages((prev) =>
        prev.map((m) => (m.id === userMsg.id ? { ...m, status: 'sent' } : m))
      );

      await playTypingSequence(
        data.messages,
        data.quick_replies,
        data.card,
        data.rag_sources
      );
      fetchSessionsList();
    } catch {
      setIsTyping(false);
      setMessages((prev) =>
        prev.map((m) => (m.id === userMsg.id ? { ...m, status: 'failed' } : m))
      );
    }
  };

  const handleRetry = (failedMsg) => {
    setMessages((prev) => prev.filter((m) => m.id !== failedMsg.id));
    sendMessage(failedMsg.content);
  };

  // Reset ONLY the current conversation (wipes current session messages & starts fresh)
  const handleResetChat = async () => {
    try {
      await fetch(
        `/api/chat/history?session_id=${encodeURIComponent(sessionId)}&delete_session=true`,
        { method: 'DELETE' }
      );
    } catch (e) {
      console.error(e);
    }
    localStorage.removeItem(MESSAGES_PREFIX + sessionId);
    unregisterSessionId(sessionId);

    const freshId = createSessionId();
    localStorage.setItem(SESSION_KEY, freshId);
    registerSessionId(freshId);
    setSessionId(freshId);
    setMessages([]);
    setQuickReplies([]);
    if (scrollMainRef.current) {
      scrollMainRef.current.scrollTop = 0;
    }
    await sendGreeting(freshId);
  };

  // Start a brand-new conversation while KEEPING the current conversation in History!
  const handleNewChat = async () => {
    const newId = createSessionId();
    localStorage.setItem(SESSION_KEY, newId);
    registerSessionId(newId);
    setSessionId(newId);
    setMessages([]);
    setQuickReplies([]);
    if (scrollMainRef.current) {
      scrollMainRef.current.scrollTop = 0;
    }
    await sendGreeting(newId);
  };

  const handleSelectSession = async (targetId) => {
    if (!targetId || targetId === sessionId) return;
    localStorage.setItem(SESSION_KEY, targetId);
    registerSessionId(targetId);
    setSessionId(targetId);
    setMessages([]);
    setQuickReplies([]);
    if (scrollMainRef.current) {
      scrollMainRef.current.scrollTop = 0;
    }
    await loadSessionHistory(targetId, true);
  };

  const handleDeleteSession = async (targetId) => {
    try {
      await fetch(
        `/api/chat/history?session_id=${encodeURIComponent(targetId)}&delete_session=true`,
        { method: 'DELETE' }
      );
    } catch (e) {
      console.error(e);
    }
    localStorage.removeItem(MESSAGES_PREFIX + targetId);
    unregisterSessionId(targetId);

    if (targetId === sessionId) {
      const remaining = getStoredSessionIds();
      if (remaining.length > 0) {
        const nextId = remaining[0];
        localStorage.setItem(SESSION_KEY, nextId);
        setSessionId(nextId);
        await loadSessionHistory(nextId, true);
      } else {
        const freshId = createSessionId();
        localStorage.setItem(SESSION_KEY, freshId);
        registerSessionId(freshId);
        setSessionId(freshId);
        setMessages([]);
        setQuickReplies([]);
        await sendGreeting(freshId);
      }
    }
    fetchSessionsList();
  };

  const handleClearAllHistory = async () => {
    const owned = getStoredSessionIds();
    try {
      if (owned.length > 0) {
        await fetch(
          `/api/chat/sessions?session_ids=${encodeURIComponent(owned.join(','))}`,
          { method: 'DELETE' }
        );
      }
    } catch (e) {
      console.error(e);
    }
    owned.forEach((id) => localStorage.removeItem(MESSAGES_PREFIX + id));
    localStorage.removeItem(SESSION_LIST_KEY);

    const freshId = createSessionId();
    localStorage.setItem(SESSION_KEY, freshId);
    registerSessionId(freshId);
    setSessionId(freshId);
    setMessages([]);
    setQuickReplies([]);
    setSessionsList([]);
    if (scrollMainRef.current) {
      scrollMainRef.current.scrollTop = 0;
    }
    await sendGreeting(freshId);
  };

  const handleOpenHistory = () => {
    fetchSessionsList();
    setIsHistoryOpen(true);
  };

  const hasUserMessages = messages.some((m) => m.role === 'user');

  return (
    <div className="flex flex-col w-full h-[100dvh] studio-bg text-slate-900 dark:text-slate-100 overflow-hidden">
      <Header
        isDarkMode={isDarkMode}
        setIsDarkMode={setIsDarkMode}
        onResetChat={handleResetChat}
        onNewChat={handleNewChat}
        onOpenHistory={handleOpenHistory}
        historyCount={sessionsList.length}
      />

      <ChatHistoryDrawer
        isOpen={isHistoryOpen}
        onClose={() => setIsHistoryOpen(false)}
        sessions={sessionsList}
        currentSessionId={sessionId}
        onSelectSession={handleSelectSession}
        onNewChat={handleNewChat}
        onDeleteSession={handleDeleteSession}
        onClearAllHistory={handleClearAllHistory}
        isLoading={isHistoryLoading}
      />

      <OfflineBanner
        isOffline={isOffline}
        onRetry={() => setIsOffline(!navigator.onLine)}
      />

      <main ref={scrollMainRef} className="flex-1 overflow-y-auto px-4 sm:px-6 pt-5 pb-4">
        <div className="max-w-3xl mx-auto w-full">
          {/* Welcome Hero Section when starting a conversation */}
          {!hasUserMessages && (
            <div className="mb-6 animate-fade-in">
              <div className="rounded-3xl p-5 sm:p-6 bg-white/90 dark:bg-slate-900/90 border border-slate-200/80 dark:border-slate-800 shadow-sm">
                <div className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-semibold bg-orange-50 dark:bg-orange-950/70 text-orange-600 dark:text-orange-300 border border-orange-200/60 dark:border-orange-800/60 mb-3">
                  <Sparkles size={13} /> Trợ lý Giao Hàng Thông Minh • Hybrid RAG
                </div>
                <h2 className="text-xl sm:text-2xl font-bold tracking-tight text-slate-900 dark:text-white">
                  Chào bạn, Mai có thể hỗ trợ gì hôm nay?
                </h2>
                <p className="text-sm text-slate-500 dark:text-slate-400 mt-1 leading-relaxed">
                  Tự động báo giá 63 tỉnh thành, lên vận đơn chuẩn xác thông tin người gửi/nhận, thanh toán VietQR tức thì và quản lý lịch sử các đoạn chat.
                </p>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 mt-4">
                  {STARTER_PROMPTS.map((item, idx) => {
                    const Icon = item.icon;
                    return (
                      <button
                        key={idx}
                        type="button"
                        onClick={() => sendMessage(item.prompt)}
                        className="group text-left p-3.5 rounded-2xl bg-slate-50/80 dark:bg-slate-800/70 hover:bg-white dark:hover:bg-slate-800 border border-slate-200/70 dark:border-slate-700/70 hover:border-orange-300 dark:hover:border-orange-500/50 hover:shadow-md transition-all flex items-start gap-3"
                      >
                        <div className={`w-9 h-9 rounded-xl flex items-center justify-center shrink-0 ${item.color}`}>
                          <Icon size={18} />
                        </div>
                        <div className="flex-1 min-w-0">
                          <div className="flex items-center justify-between gap-1">
                            <span className="font-semibold text-[13.5px] text-slate-900 dark:text-white group-hover:text-orange-600 dark:group-hover:text-orange-400 transition-colors">
                              {item.title}
                            </span>
                            <ArrowUpRight
                              size={14}
                              className="text-slate-400 group-hover:text-orange-500 group-hover:translate-x-0.5 group-hover:-translate-y-0.5 transition-transform shrink-0"
                            />
                          </div>
                          <p className="text-xs text-slate-500 dark:text-slate-400 truncate mt-0.5">
                            {item.desc}
                          </p>
                        </div>
                      </button>
                    );
                  })}
                </div>
              </div>
            </div>
          )}

          {/* Conversation Stream */}
          <div className="space-y-1">
            {messages.map((msg, idx) => {
              const prev = idx > 0 ? messages[idx - 1] : null;
              const isGrouped = prev && prev.role === msg.role;
              return (
                <MessageBubble
                  key={msg.id}
                  message={msg}
                  isGrouped={isGrouped}
                  onAction={(actionText) => sendMessage(actionText)}
                  onRetry={handleRetry}
                />
              );
            })}

            {isTyping && <TypingIndicator />}
          </div>
        </div>
      </main>

      {/* Floating Modern AI Composer Dock */}
      <div className="shrink-0 w-full px-4 sm:px-6 pb-3 sm:pb-4 pt-1 bg-gradient-to-t from-[#f8fafc] via-[#f8fafc]/95 to-transparent dark:from-[#0b0f19] dark:via-[#0b0f19]/95">
        <div className="max-w-3xl mx-auto w-full">
          {quickReplies && quickReplies.length > 0 && (
            <QuickReplies
              replies={quickReplies}
              onSelect={(reply) => sendMessage(reply)}
            />
          )}

          <InputBar onSendMessage={sendMessage} disabled={isTyping} />
        </div>
      </div>
    </div>
  );
}
