import React from 'react';
import { Truck, XCircle, ShieldCheck, Banknote } from 'lucide-react';

export default function TrackingCard({ card, onAction }) {
  if (!card) return null;

  const isPaid =
    card.payment_status === 'da_thanh_toan' ||
    card.payment_method === 'vietqr' ||
    card.payment_method === 'vi_dien_tu';

  return (
    <div className="bg-white dark:bg-slate-800 rounded-2xl p-4 shadow-[0_10px_28px_-8px_rgba(15,23,42,0.1)] border border-slate-200/80 dark:border-slate-700 my-1.5 text-sm text-slate-800 dark:text-slate-100 animate-fade-in w-full max-w-sm">
      <div className="flex items-center justify-between border-b border-slate-100 dark:border-slate-700 pb-2.5 mb-3">
        <div className="flex items-center gap-2.5">
          <div className="w-9 h-9 rounded-xl bg-blue-50 dark:bg-blue-950/80 text-blue-600 dark:text-blue-400 flex items-center justify-center">
            <Truck size={18} />
          </div>
          <div>
            <div className="text-[10.5px] text-slate-400 uppercase font-semibold">Mã vận đơn</div>
            <div className="font-bold text-slate-900 dark:text-white font-mono text-xs">
              {card.order_code}
            </div>
          </div>
        </div>
        <span className="text-xs px-2.5 py-1 rounded-full bg-blue-50 text-blue-700 dark:bg-blue-950 dark:text-blue-300 font-semibold border border-blue-200/60 dark:border-blue-800/50">
          {card.status_display}
        </span>
      </div>

      <div className="text-xs space-y-1.5 mb-3 bg-slate-50 dark:bg-slate-900/60 p-3 rounded-xl border border-slate-200/60 dark:border-slate-700/50">
        <div className="text-slate-600 dark:text-slate-300 truncate">
          <span className="text-slate-400">Từ:</span>{' '}
          <strong className="font-medium text-slate-800 dark:text-slate-100">
            {card.pickup_address}
          </strong>
        </div>
        <div className="text-slate-600 dark:text-slate-300 truncate">
          <span className="text-slate-400">Đến:</span>{' '}
          <strong className="font-medium text-slate-800 dark:text-slate-100">
            {card.delivery_address}
          </strong>
        </div>
        {card.sender_name && (
          <div className="text-slate-600 dark:text-slate-300 flex justify-between gap-2 pt-1 border-t border-slate-200/50 dark:border-slate-700/40">
            <span className="text-slate-400 shrink-0">Người gửi:</span>
            <strong className="font-semibold text-slate-800 dark:text-slate-100 text-right">
              {card.sender_name}
              {card.sender_phone ? ` (${card.sender_phone})` : ''}
            </strong>
          </div>
        )}
        {card.receiver_name && (
          <div className="text-slate-600 dark:text-slate-300 flex justify-between gap-2">
            <span className="text-slate-400 shrink-0">Người nhận:</span>
            <strong className="font-semibold text-slate-800 dark:text-slate-100 text-right">
              {card.receiver_name}
              {card.receiver_phone ? ` (${card.receiver_phone})` : ''}
            </strong>
          </div>
        )}
        {card.total_fee !== undefined && (
          <div className="pt-1 border-t border-slate-200/60 dark:border-slate-700/60 flex items-center justify-between">
            <span className="text-slate-400">Thanh toán cước:</span>
            {isPaid ? (
              <span className="inline-flex items-center gap-1 font-semibold text-emerald-600 dark:text-emerald-400">
                <ShieldCheck size={13} /> Đã thanh toán ({Number(card.total_fee).toLocaleString()}đ)
              </span>
            ) : (
              <span className="inline-flex items-center gap-1 font-semibold text-amber-600 dark:text-amber-400">
                <Banknote size={13} /> Tiền mặt COD ({Number(card.total_fee).toLocaleString()}đ)
              </span>
            )}
          </div>
        )}
      </div>

      {/* Timeline */}
      <div className="relative pl-6 space-y-3.5 my-3 before:absolute before:left-2 before:top-2 before:bottom-2 before:w-0.5 before:bg-slate-200 dark:before:bg-slate-700">
        {(card.timeline || []).map((ev, idx) => (
          <div key={idx} className="relative text-xs">
            <span
              className={`absolute -left-6 top-1 w-3.5 h-3.5 rounded-full border-2 border-white dark:border-slate-800 ${
                idx === 0
                  ? 'bg-orange-600 ring-2 ring-orange-200 dark:ring-orange-900'
                  : 'bg-slate-300 dark:bg-slate-600'
              }`}
            />
            <div className="font-semibold text-slate-900 dark:text-white">{ev.status}</div>
            <div className="text-[11px] text-slate-400">{ev.time}</div>
            {ev.note && (
              <div className="text-slate-600 dark:text-slate-300 mt-0.5 leading-snug">{ev.note}</div>
            )}
          </div>
        ))}
      </div>

      {card.can_cancel && (
        <button
          type="button"
          onClick={() => onAction && onAction(`Hủy đơn hàng ${card.order_code}`)}
          className="w-full mt-2 py-2 px-3 rounded-xl border border-rose-300 dark:border-rose-800/60 text-rose-600 dark:text-rose-400 text-xs font-semibold hover:bg-rose-50 dark:hover:bg-rose-950/30 transition flex items-center justify-center gap-1.5"
        >
          <XCircle size={14} /> Hủy đơn hàng này
        </button>
      )}
    </div>
  );
}
