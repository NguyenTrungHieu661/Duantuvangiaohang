import React from 'react';
import { Sparkles } from 'lucide-react';

export default function QuickReplies({ replies, onSelect }) {
  if (!replies || replies.length === 0) return null;

  return (
    <div className="w-full overflow-x-auto pb-2.5 pt-1 flex gap-2 no-scrollbar animate-fade-in scroll-smooth">
      {replies.map((reply, idx) => (
        <button
          key={idx}
          type="button"
          onClick={() => onSelect(reply)}
          className="whitespace-nowrap px-3.5 py-2 min-h-[38px] rounded-full text-xs font-semibold bg-white dark:bg-slate-900 text-slate-700 dark:text-slate-200 border border-slate-200/90 dark:border-slate-700 shadow-sm hover:border-orange-400 hover:text-orange-600 dark:hover:border-orange-500 dark:hover:text-orange-400 hover:-translate-y-0.5 active:scale-95 transition-all flex items-center gap-1.5 shrink-0"
        >
          <Sparkles size={12} className="text-orange-500 shrink-0" />
          <span>{reply}</span>
        </button>
      ))}
    </div>
  );
}
