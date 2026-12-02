import React from 'react';
import { Sparkles } from 'lucide-react';

export default function TypingIndicator() {
  return (
    <div className="mt-4 animate-fade-in">
      <div className="flex items-center gap-2 mb-1.5 pl-0.5">
        <div className="w-7 h-7 rounded-xl bg-gradient-to-br from-orange-600 via-orange-500 to-amber-500 text-white flex items-center justify-center shadow-sm">
          <Sparkles size={14} strokeWidth={2.4} />
        </div>
        <span className="text-xs font-bold text-slate-800 dark:text-slate-200">Mai AI</span>
      </div>
      <div className="pl-9">
        <div className="inline-flex bg-white dark:bg-slate-900 rounded-2xl py-3 px-4 shadow-sm border border-slate-200/90 dark:border-slate-800 items-center gap-1.5">
          <span className="w-1.5 h-1.5 rounded-full bg-orange-500 dot-1" />
          <span className="w-1.5 h-1.5 rounded-full bg-orange-500 dot-2" />
          <span className="w-1.5 h-1.5 rounded-full bg-orange-500 dot-3" />
          <span className="text-xs text-slate-400 font-medium ml-1.5">Đang soạn câu trả lời...</span>
        </div>
      </div>
    </div>
  );
}
