import React, { useState, useRef } from 'react';
import { ArrowUp, MessageSquareText } from 'lucide-react';

export default function InputBar({ onSendMessage, disabled }) {
  const [text, setText] = useState('');
  const inputRef = useRef(null);

  const handleSubmit = (e) => {
    e.preventDefault();
    if (!text.trim() || disabled) return;
    onSendMessage(text.trim());
    setText('');
    if (inputRef.current) {
      inputRef.current.focus();
    }
  };

  const handleKeyDown = (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      handleSubmit(e);
    }
  };

  return (
    <form onSubmit={handleSubmit} className="w-full pb-[env(safe-area-inset-bottom)]">
      <div className="flex items-center gap-2.5 p-2 pl-4 rounded-2xl bg-white dark:bg-slate-900 border border-slate-200/90 dark:border-slate-700/90 shadow-lg shadow-slate-900/5 focus-within:border-orange-500/80 focus-within:ring-4 focus-within:ring-orange-500/10 transition-all">
        <MessageSquareText size={18} className="text-slate-400 dark:text-slate-500 shrink-0 hidden sm:block" />

        <input
          ref={inputRef}
          type="text"
          value={text}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={handleKeyDown}
          placeholder="Nhập tin nhắn hỏi Mai về giá ship, đặt đơn, thanh toán..."
          disabled={disabled}
          className="flex-1 min-h-[42px] py-1.5 bg-transparent text-slate-900 dark:text-slate-100 placeholder-slate-400 dark:placeholder-slate-500 text-[15px] focus:outline-none"
        />

        <button
          type="submit"
          disabled={!text.trim() || disabled}
          className={`h-10 px-4 rounded-xl flex items-center justify-center gap-1.5 shrink-0 font-semibold text-xs transition-all ${text.trim() && !disabled
              ? 'bg-gradient-to-r from-orange-600 to-amber-500 text-white shadow-md shadow-orange-500/25 hover:from-orange-700 hover:to-amber-600 active:scale-95'
              : 'bg-slate-100 dark:bg-slate-800 text-slate-400 dark:text-slate-600 cursor-not-allowed'
            }`}
          title="Gửi tin nhắn"
        >
          <span className="hidden sm:inline">Gửi</span>
          <ArrowUp size={16} strokeWidth={2.5} />
        </button>
      </div>
    </form>
  );
}
