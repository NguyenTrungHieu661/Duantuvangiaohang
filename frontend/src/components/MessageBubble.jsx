import React from 'react';
import { AlertCircle, RotateCcw, CheckCheck, BookOpen, Sparkles } from 'lucide-react';
import QuoteCard from './Cards/QuoteCard';
import OrderSummaryCard from './Cards/OrderSummaryCard';
import PaymentSelectCard from './Cards/PaymentSelectCard';
import QRPaymentCard from './Cards/QRPaymentCard';
import TrackingCard from './Cards/TrackingCard';
import OrderSuccessCard from './Cards/OrderSuccessCard';

function renderInlineSegments(line, isBot) {
  const tokenRegex = /(\*\*(?:\*{4}|[^*])+\*\*|_.*?_|(?:GH|TK|PAY)-\d{6,12}-\d{3,4})/g;
  const parts = line.split(tokenRegex);

  return parts.map((part, idx) => {
    if (!part) return null;
    if (part.startsWith('**') && part.endsWith('**')) {
      return (
        <strong
          key={idx}
          className={isBot ? 'font-semibold text-slate-900 dark:text-white' : 'font-semibold'}
        >
          {part.slice(2, -2)}
        </strong>
      );
    }
    if (part.startsWith('_') && part.endsWith('_') && part.length > 2) {
      return (
        <em key={idx} className="italic opacity-90">
          {part.slice(1, -1)}
        </em>
      );
    }
    if (/^(?:GH|TK|PAY)-\d{6,12}-\d{3,4}$/.test(part)) {
      return (
        <code
          key={idx}
          className={`px-1.5 py-0.5 mx-0.5 rounded-md font-mono text-[12.5px] font-bold ${
            isBot
              ? 'bg-orange-50 dark:bg-orange-950/70 text-orange-700 dark:text-orange-300 border border-orange-200/80 dark:border-orange-800/60'
              : 'bg-white/20 text-white border border-white/30'
          }`}
        >
          {part}
        </code>
      );
    }
    return <React.Fragment key={idx}>{part}</React.Fragment>;
  });
}

function formatRichContent(text, isBot) {
  if (!text) return null;
  const lines = text.split('\n');
  return lines.map((line, lIdx) => {
    const trimmed = line.trim();
    if (!trimmed) {
      return <div key={lIdx} className="h-1.5" />;
    }
    if (trimmed.startsWith('•') || trimmed.startsWith('- ')) {
      const cleanLine = trimmed.replace(/^[•-]\s*/, '');
      return (
        <div key={lIdx} className="flex items-start gap-2.5 pl-0.5 my-1">
          <span
            className={`mt-2 w-1.5 h-1.5 rounded-full shrink-0 ${
              isBot ? 'bg-orange-500' : 'bg-white'
            }`}
          />
          <span className="flex-1">{renderInlineSegments(cleanLine, isBot)}</span>
        </div>
      );
    }
    return (
      <div key={lIdx} className="my-0.5">
        {renderInlineSegments(line, isBot)}
      </div>
    );
  });
}

function formatLocalTime(ts) {
  if (!ts) return '';
  const normalized =
    typeof ts === 'string' && !ts.endsWith('Z') && !/[+-]\d{2}:\d{2}$/.test(ts)
      ? ts + 'Z'
      : ts;
  const d = new Date(normalized);
  if (Number.isNaN(d.getTime())) return '';
  return d.toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit' });
}

export default function MessageBubble({ message, isGrouped = false, onAction, onRetry }) {
  const isBot = message.role === 'assistant';
  const ragSources = message.rag_sources || [];

  const renderCard = () => {
    if (!message.card) return null;
    switch (message.card.type) {
      case 'quote':
        return <QuoteCard card={message.card} onAction={onAction} />;
      case 'order_summary':
        return <OrderSummaryCard card={message.card} onAction={onAction} />;
      case 'payment_selection':
        return <PaymentSelectCard card={message.card} onAction={onAction} />;
      case 'qr_payment':
        return <QRPaymentCard card={message.card} onAction={onAction} />;
      case 'tracking':
        return <TrackingCard card={message.card} onAction={onAction} />;
      case 'order_success':
        return <OrderSuccessCard card={message.card} onAction={onAction} />;
      default:
        return null;
    }
  };

  return (
    <div
      className={`flex flex-col animate-fade-in ${
        isGrouped ? 'mt-1.5' : 'mt-5'
      } ${isBot ? 'items-start' : 'items-end'}`}
    >
      {/* Author label on first bot message of a group */}
      {isBot && !isGrouped && (
        <div className="flex items-center gap-2 mb-1.5 pl-0.5">
          <div className="w-7 h-7 rounded-xl bg-gradient-to-br from-orange-600 via-orange-500 to-amber-500 text-white flex items-center justify-center shadow-sm">
            <Sparkles size={14} strokeWidth={2.4} />
          </div>
          <span className="text-xs font-bold text-slate-800 dark:text-slate-200">Mai AI</span>
          {message.timestamp && (
            <span className="text-[11px] text-slate-400 dark:text-slate-500">
              • {formatLocalTime(message.timestamp)}
            </span>
          )}
        </div>
      )}

      <div
        className={`flex items-end gap-2.5 max-w-[92%] sm:max-w-[84%] ${
          isBot ? 'pl-9' : 'flex-row-reverse'
        }`}
      >
        <div
          className={`py-3 px-4 rounded-2xl text-[15px] leading-relaxed break-words ${
            isBot
              ? 'bg-white dark:bg-slate-900 text-slate-700 dark:text-slate-100 border border-slate-200/90 dark:border-slate-800 shadow-sm'
              : 'bg-gradient-to-br from-orange-600 to-orange-500 text-white rounded-tr-md shadow-md shadow-orange-600/20'
          } ${
            message.status === 'failed'
              ? '!border-2 !border-red-400 !bg-red-50 dark:!bg-red-950/40 !text-red-900 dark:!text-red-100 !shadow-none'
              : ''
          }`}
        >
          {formatRichContent(message.content, isBot)}

          {isBot && ragSources.length > 0 && (
            <div className="mt-2.5 pt-2 border-t border-slate-100 dark:border-slate-800 flex flex-wrap items-center gap-1.5">
              <span className="inline-flex items-center gap-1 text-[11px] font-semibold text-slate-400">
                <BookOpen size={11} className="text-orange-500" /> Nguồn đối chiếu:
              </span>
              {ragSources.slice(0, 2).map((src, sIdx) => (
                <span
                  key={sIdx}
                  className="px-2 py-0.5 rounded-md text-[11px] font-medium bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300"
                >
                  {src.title || src.doc_id}
                </span>
              ))}
            </div>
          )}
        </div>
      </div>

      {renderCard() && (
        <div className={`w-full flex mt-2 ${isBot ? 'justify-start pl-9' : 'justify-end'}`}>
          {renderCard()}
        </div>
      )}

      {message.status === 'failed' && (
        <div className="flex items-center gap-1.5 mt-1 mr-1 text-xs text-red-500">
          <AlertCircle size={13} />
          <span>Chưa gửi được</span>
          <button
            type="button"
            onClick={() => onRetry && onRetry(message)}
            className="flex items-center gap-0.5 underline font-semibold hover:text-red-600"
          >
            <RotateCcw size={11} /> Thử lại
          </button>
        </div>
      )}

      {!isBot && message.timestamp && (
        <div className="flex items-center gap-1 text-[11px] text-slate-400 dark:text-slate-500 mt-1 pr-1">
          <span>{formatLocalTime(message.timestamp)}</span>
          {message.status !== 'failed' && (
            <CheckCheck size={13} className="text-orange-500" />
          )}
        </div>
      )}
    </div>
  );
}
