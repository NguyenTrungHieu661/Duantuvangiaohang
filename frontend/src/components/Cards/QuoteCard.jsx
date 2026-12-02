import React from 'react';
import { Package, Clock, ShieldCheck, DollarSign, ArrowRight } from 'lucide-react';

export default function QuoteCard({ card, onAction }) {
  if (!card) return null;

  return (
    <div className="bg-white dark:bg-slate-800 rounded-2xl p-4 shadow-md border border-orange-200/80 dark:border-slate-700 my-2 text-sm text-slate-800 dark:text-slate-100 animate-fade-in w-full max-w-sm">
      <div className="flex items-center justify-between border-b border-slate-100 dark:border-slate-700 pb-2.5 mb-3">
        <div className="flex items-center gap-2">
          <div className="w-8 h-8 rounded-xl bg-orange-100 dark:bg-orange-950 flex items-center justify-center text-orange-600">
            <Package size={18} />
          </div>
          <div>
            <h4 className="font-bold text-slate-900 dark:text-white">Báo Giá Vận Chuyển</h4>
            <span className="text-xs text-orange-600 dark:text-orange-400 font-semibold">
              {card.service_name}
            </span>
          </div>
        </div>
        <span className="text-xs px-2.5 py-1 rounded-full bg-emerald-100 dark:bg-emerald-950/80 text-emerald-700 dark:text-emerald-300 font-semibold flex items-center gap-1">
          <Clock size={12} /> {card.delivery_time}
        </span>
      </div>

      <div className="space-y-1.5 text-xs">
        <div className="flex justify-between py-1 border-b border-slate-50 dark:border-slate-700/50 gap-2">
          <span className="text-slate-500 dark:text-slate-400 shrink-0">Tuyến đường:</span>
          <span className="font-semibold text-right truncate">
            {card.pickup} → {card.delivery}
          </span>
        </div>
        <div className="flex justify-between py-1 border-b border-slate-50 dark:border-slate-700/50">
          <span className="text-slate-500 dark:text-slate-400">Khối lượng:</span>
          <span className="font-semibold">{card.weight}</span>
        </div>
        <div className="flex justify-between py-1 border-b border-slate-50 dark:border-slate-700/50">
          <span className="text-slate-500 dark:text-slate-400">Cước vận chuyển:</span>
          <span className="font-semibold">{Number(card.shipping_fee).toLocaleString()}đ</span>
        </div>
        {card.insurance_fee > 0 && (
          <div className="flex justify-between py-1 border-b border-slate-50 dark:border-slate-700/50 text-blue-600 dark:text-blue-400">
            <span className="flex items-center gap-1">
              <ShieldCheck size={12} /> Phí bảo hiểm:
            </span>
            <span>+{Number(card.insurance_fee).toLocaleString()}đ</span>
          </div>
        )}
        {card.cod_fee > 0 && (
          <div className="flex justify-between py-1 border-b border-slate-50 dark:border-slate-700/50 text-amber-600 dark:text-amber-400">
            <span className="flex items-center gap-1">
              <DollarSign size={12} /> Phí thu hộ COD:
            </span>
            <span>+{Number(card.cod_fee).toLocaleString()}đ</span>
          </div>
        )}
        <div className="flex justify-between items-center pt-2 text-sm font-bold text-orange-600 dark:text-orange-400">
          <span>Tổng cước phí:</span>
          <span className="text-base">{Number(card.total_fee).toLocaleString()}đ</span>
        </div>
      </div>

      {/* Multi-tier quick switch pills if available */}
      {card.tiers && card.tiers.length > 1 && (
        <div className="mt-3 pt-2.5 border-t border-slate-100 dark:border-slate-700/60">
          <div className="text-[10px] font-semibold uppercase text-slate-400 mb-1.5">
            So sánh nhanh các gói trên cùng tuyến:
          </div>
          <div className="grid grid-cols-2 sm:grid-cols-3 gap-1.5">
            {card.tiers.map((t) => {
              const active = t.name === card.service_name;
              return (
                <button
                  key={t.code}
                  type="button"
                  onClick={() => !active && onAction && onAction(t.name)}
                  className={`p-1.5 rounded-xl border text-left transition ${
                    active
                      ? 'bg-orange-50 dark:bg-orange-950/50 border-orange-400 text-orange-700 dark:text-orange-300'
                      : 'border-slate-200 dark:border-slate-700 hover:border-orange-300 text-slate-600 dark:text-slate-300'
                  }`}
                >
                  <div className="text-[10px] font-bold truncate">{t.name}</div>
                  <div className="text-[11px] font-extrabold text-orange-600 dark:text-orange-400">
                    {Number(t.total_fee).toLocaleString()}đ
                  </div>
                </button>
              );
            })}
          </div>
        </div>
      )}

      <div className="mt-4 flex gap-2">
        <button
          type="button"
          onClick={() => onAction && onAction('Đổi dịch vụ khác')}
          className="flex-1 min-h-[42px] py-2.5 px-3 rounded-xl border border-slate-300 dark:border-slate-600 text-slate-700 dark:text-slate-200 text-xs font-semibold hover:bg-slate-50 dark:hover:bg-slate-700 active:scale-95 transition"
        >
          Đổi dịch vụ
        </button>
        <button
          type="button"
          onClick={() => onAction && onAction('Xác nhận thông tin')}
          className="flex-1 min-h-[42px] py-2.5 px-3 rounded-xl bg-gradient-to-r from-orange-600 to-amber-500 text-white text-xs font-bold shadow-sm hover:from-orange-700 hover:to-amber-600 active:scale-95 transition flex items-center justify-center gap-1"
        >
          Tiếp tục <ArrowRight size={14} />
        </button>
      </div>
    </div>
  );
}
