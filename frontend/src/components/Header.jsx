import React from 'react';
import { Moon, Sun, RotateCcw, Truck, History, MessageSquarePlus } from 'lucide-react';

export default function Header({
  isDarkMode,
  setIsDarkMode,
  onResetChat,
  onNewChat,
  onOpenHistory,
  historyCount = 0,
}) {
  return (
    <header className="w-full z-30 bg-white/85 dark:bg-slate-900/85 backdrop-blur-xl border-b border-slate-200/80 dark:border-slate-800/80 shrink-0">
      <div className="max-w-5xl mx-auto px-3 sm:px-6 h-16 flex items-center justify-between gap-2">
        <div className="flex items-center gap-2.5 min-w-0">
          <div className="relative shrink-0">
            <div className="w-10 h-10 rounded-2xl bg-gradient-to-br from-orange-600 via-orange-500 to-amber-500 flex items-center justify-center text-white shadow-md shadow-orange-500/20">
              <Truck size={19} strokeWidth={2.3} />
            </div>
            <span className="absolute -bottom-0.5 -right-0.5 w-3 h-3 bg-emerald-500 border-2 border-white dark:border-slate-900 rounded-full" />
          </div>

          <div className="min-w-0">
            <div className="flex items-center gap-2">
              <h1 className="font-bold text-[15px] sm:text-[15.5px] tracking-tight text-slate-900 dark:text-white leading-tight truncate">
                Mai AI
              </h1>
              <span className="hidden xs:inline-flex sm:inline-flex items-center px-2 py-0.5 rounded-md text-[10.5px] font-semibold bg-orange-50 dark:bg-orange-950/70 text-orange-700 dark:text-orange-300 border border-orange-200/70 dark:border-orange-800/60">
                Giao Hàng & Tư Vấn
              </span>
            </div>
            <p className="text-[11px] sm:text-xs text-slate-500 dark:text-slate-400 flex items-center gap-1.5 mt-0.5 truncate">
              <span className="w-1.5 h-1.5 rounded-full bg-emerald-500 shrink-0" />
              <span className="truncate">Trực tuyến • Nhớ lịch sử & thông tin vận đơn</span>
            </p>
          </div>
        </div>

        <div className="flex items-center gap-1.5 sm:gap-2 shrink-0">
          <button
            type="button"
            onClick={onOpenHistory}
            className="h-9 px-2.5 sm:px-3 rounded-xl flex items-center gap-1.5 text-xs font-semibold text-slate-700 dark:text-slate-200 bg-slate-100 dark:bg-slate-800 hover:bg-orange-50 hover:text-orange-600 hover:border-orange-200 dark:hover:bg-slate-700 border border-slate-200/70 dark:border-slate-700 transition"
            title="Xem lịch sử các đoạn chat"
          >
            <History size={14} />
            <span className="hidden sm:inline">Lịch sử chat</span>
            {historyCount > 0 && (
              <span className="px-1.5 py-0.2 rounded-full text-[10px] font-bold bg-orange-100 dark:bg-orange-950 text-orange-700 dark:text-orange-300">
                {historyCount}
              </span>
            )}
          </button>

          <button
            type="button"
            onClick={onResetChat}
            className="h-9 px-2.5 sm:px-3 rounded-xl flex items-center gap-1.5 text-xs font-semibold text-rose-600 dark:text-rose-400 bg-rose-50/80 dark:bg-rose-950/40 hover:bg-rose-100 dark:hover:bg-rose-950/70 border border-rose-200/70 dark:border-rose-800/60 transition"
            title="Xóa sạch và làm mới đoạn chat hiện tại"
          >
            <RotateCcw size={13.5} />
            <span className="hidden md:inline">Reset chat</span>
          </button>

          <button
            type="button"
            onClick={onNewChat}
            className="h-9 px-2.5 sm:px-3.5 rounded-xl flex items-center gap-1.5 text-xs font-bold text-white bg-gradient-to-r from-orange-600 to-amber-500 hover:from-orange-700 hover:to-amber-600 shadow-xs transition"
            title="Tạo cuộc trò chuyện mới (vẫn lưu đoạn chat cũ trong Lịch sử)"
          >
            <MessageSquarePlus size={14} />
            <span className="hidden sm:inline">Chat mới</span>
          </button>

          <button
            type="button"
            onClick={() => setIsDarkMode(!isDarkMode)}
            className="w-9 h-9 rounded-xl flex items-center justify-center text-slate-600 dark:text-slate-300 bg-slate-100 dark:bg-slate-800 hover:bg-slate-200/80 dark:hover:bg-slate-700 border border-slate-200/70 dark:border-slate-700 transition"
            title={isDarkMode ? 'Giao diện sáng' : 'Giao diện tối'}
          >
            {isDarkMode ? <Sun size={16} className="text-amber-400" /> : <Moon size={16} />}
          </button>
        </div>
      </div>
    </header>
  );
}
