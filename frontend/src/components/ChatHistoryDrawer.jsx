import React, { useState } from 'react';
import {
  X,
  History,
  MessageSquarePlus,
  Trash2,
  Package,
  Clock,
  MessageSquare,
  AlertTriangle,
} from 'lucide-react';

function formatRelativeTime(isoStr) {
  if (!isoStr) return '';
  const normalized =
    typeof isoStr === 'string' && !isoStr.endsWith('Z') && !/[+-]\d{2}:\d{2}$/.test(isoStr)
      ? isoStr + 'Z'
      : isoStr;
  const d = new Date(normalized);
  if (Number.isNaN(d.getTime())) return '';
  return d.toLocaleString('vi-VN', {
    hour: '2-digit',
    minute: '2-digit',
    day: '2-digit',
    month: '2-digit',
  });
}

export default function ChatHistoryDrawer({
  isOpen,
  onClose,
  sessions,
  currentSessionId,
  onSelectSession,
  onNewChat,
  onDeleteSession,
  onClearAllHistory,
  isLoading,
}) {
  const [confirmClearAll, setConfirmClearAll] = useState(false);

  if (!isOpen) return null;

  return (
    <div className="fixed inset-0 z-50 flex justify-end animate-fade-in">
      {/* Backdrop */}
      <div
        className="fixed inset-0 bg-slate-900/45 backdrop-blur-xs"
        onClick={() => {
          setConfirmClearAll(false);
          onClose();
        }}
      />

      {/* Drawer Panel */}
      <aside className="relative z-10 w-full max-w-sm h-full bg-white dark:bg-slate-900 border-l border-slate-200 dark:border-slate-800 shadow-2xl flex flex-col">
        {/* Header */}
        <div className="px-4 py-4 border-b border-slate-200/80 dark:border-slate-800 flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <div className="w-9 h-9 rounded-xl bg-orange-50 dark:bg-orange-950/70 text-orange-600 dark:text-orange-400 flex items-center justify-center border border-orange-200/60 dark:border-orange-800/60">
              <History size={18} />
            </div>
            <div>
              <h3 className="font-bold text-sm text-slate-900 dark:text-white">
                Lịch sử trò chuyện
              </h3>
              <p className="text-[11px] text-slate-500 dark:text-slate-400">
                {sessions.length} cuộc trò chuyện đã lưu
              </p>
            </div>
          </div>

          <button
            type="button"
            onClick={() => {
              setConfirmClearAll(false);
              onClose();
            }}
            className="w-8 h-8 rounded-lg flex items-center justify-center text-slate-500 hover:bg-slate-100 dark:hover:bg-slate-800 transition"
            title="Đóng"
          >
            <X size={18} />
          </button>
        </div>

        {/* New Chat Button */}
        <div className="p-3 border-b border-slate-100 dark:border-slate-800/80">
          <button
            type="button"
            onClick={() => {
              setConfirmClearAll(false);
              onNewChat();
              onClose();
            }}
            className="w-full py-2.5 px-3.5 rounded-xl bg-gradient-to-r from-orange-600 to-amber-500 hover:from-orange-700 hover:to-amber-600 text-white text-xs font-bold shadow-sm flex items-center justify-center gap-2 transition active:scale-[0.99]"
          >
            <MessageSquarePlus size={15} />
            <span>Tạo đoạn chat mới</span>
          </button>
        </div>

        {/* Session List */}
        <div className="flex-1 overflow-y-auto p-3 space-y-2">
          {isLoading ? (
            <div className="py-10 text-center text-xs text-slate-400">
              Đang tải lịch sử trò chuyện...
            </div>
          ) : sessions.length === 0 ? (
            <div className="py-12 px-4 text-center">
              <MessageSquare size={28} className="mx-auto text-slate-300 dark:text-slate-700 mb-2" />
              <p className="text-xs font-medium text-slate-500 dark:text-slate-400">
                Chưa có lịch sử trò chuyện nào.
              </p>
            </div>
          ) : (
            sessions.map((sess) => {
              const isActive = sess.session_id === currentSessionId;
              return (
                <div
                  key={sess.session_id}
                  onClick={() => {
                    onSelectSession(sess.session_id);
                    onClose();
                  }}
                  className={`group relative p-3 rounded-2xl border cursor-pointer transition-all ${
                    isActive
                      ? 'bg-orange-50/90 dark:bg-orange-950/40 border-orange-300 dark:border-orange-700 shadow-xs'
                      : 'bg-slate-50/70 dark:bg-slate-800/50 hover:bg-white dark:hover:bg-slate-800 border-slate-200/70 dark:border-slate-700/60'
                  }`}
                >
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0 flex-1">
                      <div className="flex items-center gap-1.5">
                        <span className="font-bold text-xs text-slate-900 dark:text-white truncate">
                          {sess.title || 'Cuộc trò chuyện'}
                        </span>
                        {isActive && (
                          <span className="shrink-0 px-1.5 py-0.5 rounded-md text-[10px] font-bold bg-orange-600 text-white">
                            Đang mở
                          </span>
                        )}
                      </div>

                      {sess.preview && (
                        <p className="text-[11.5px] text-slate-500 dark:text-slate-400 line-clamp-2 mt-1 leading-snug">
                          {sess.preview}
                        </p>
                      )}

                      <div className="flex flex-wrap items-center gap-2 mt-2 text-[10.5px] text-slate-400">
                        {sess.updated_at && (
                          <span className="inline-flex items-center gap-1">
                            <Clock size={10} /> {formatRelativeTime(sess.updated_at)}
                          </span>
                        )}
                        <span>• {sess.message_count || 0} tin nhắn</span>
                        {sess.order_codes && sess.order_codes.length > 0 && (
                          <span className="inline-flex items-center gap-0.5 px-1.5 py-0.5 rounded bg-emerald-50 dark:bg-emerald-950/60 text-emerald-700 dark:text-emerald-300 font-semibold">
                            <Package size={10} /> {sess.order_codes.length} đơn
                          </span>
                        )}
                      </div>
                    </div>

                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation();
                        onDeleteSession(sess.session_id);
                      }}
                      className="shrink-0 w-7 h-7 rounded-lg flex items-center justify-center text-slate-400 hover:text-rose-600 hover:bg-rose-50 dark:hover:bg-rose-950/50 transition"
                      title="Xóa đoạn chat này"
                    >
                      <Trash2 size={14} />
                    </button>
                  </div>
                </div>
              );
            })
          )}
        </div>

        {/* Footer: Clear All History */}
        {sessions.length > 0 && (
          <div className="p-3 border-t border-slate-200/80 dark:border-slate-800 bg-slate-50/60 dark:bg-slate-900">
            {!confirmClearAll ? (
              <button
                type="button"
                onClick={() => setConfirmClearAll(true)}
                className="w-full py-2 px-3 rounded-xl border border-rose-200 dark:border-rose-900/60 text-rose-600 dark:text-rose-400 hover:bg-rose-50 dark:hover:bg-rose-950/40 text-xs font-semibold flex items-center justify-center gap-1.5 transition"
              >
                <Trash2 size={13.5} />
                <span>Xóa toàn bộ lịch sử chat</span>
              </button>
            ) : (
              <div className="p-2.5 rounded-xl bg-rose-50 dark:bg-rose-950/50 border border-rose-200 dark:border-rose-800 space-y-2">
                <div className="flex items-center gap-1.5 text-xs font-semibold text-rose-700 dark:text-rose-300">
                  <AlertTriangle size={14} />
                  <span>Xác nhận xóa tất cả các đoạn chat?</span>
                </div>
                <div className="flex gap-2">
                  <button
                    type="button"
                    onClick={() => setConfirmClearAll(false)}
                    className="flex-1 py-1.5 rounded-lg bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700 text-xs font-medium text-slate-700 dark:text-slate-200"
                  >
                    Hủy
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setConfirmClearAll(false);
                      onClearAllHistory();
                      onClose();
                    }}
                    className="flex-1 py-1.5 rounded-lg bg-rose-600 hover:bg-rose-700 text-white text-xs font-bold"
                  >
                    Xóa hết
                  </button>
                </div>
              </div>
            )}
          </div>
        )}
      </aside>
    </div>
  );
}
