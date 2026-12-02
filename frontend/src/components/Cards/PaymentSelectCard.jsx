import React from 'react';
import { Banknote, QrCode, Smartphone, ChevronRight } from 'lucide-react';

export default function PaymentSelectCard({ card, onAction }) {
  if (!card) return null;

  const methods = [
    {
      id: 'vietqr',
      label: 'Chuyển khoản VietQR',
      icon: QrCode,
      badge: 'Khuyên dùng',
      desc: 'Quét mã QR ngân hàng • Ghi nhận tức thì',
      text: 'Chuyển khoản VietQR',
    },
    {
      id: 'cod',
      label: 'Tiền mặt cho shipper (COD)',
      icon: Banknote,
      badge: null,
      desc: 'Thanh toán trực tiếp khi gửi hoặc nhận hàng',
      text: 'Tiền mặt (COD)',
    },
    {
      id: 'wallet',
      label: 'Ví điện tử',
      icon: Smartphone,
      badge: null,
      desc: 'Momo, ZaloPay, ShopeePay',
      text: 'Ví điện tử',
    },
  ];

  return (
    <div className="bg-white dark:bg-slate-800 rounded-2xl p-4 shadow-[0_10px_28px_-8px_rgba(15,23,42,0.1)] border border-slate-200/80 dark:border-slate-700 my-1.5 text-sm text-slate-800 dark:text-slate-100 animate-fade-in w-full max-w-sm">
      <div className="border-b border-slate-100 dark:border-slate-700 pb-2.5 mb-3 flex items-center justify-between">
        <div>
          <h4 className="font-bold text-slate-900 dark:text-white">Phương Thức Thanh Toán</h4>
          <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
            Tổng cước:{' '}
            <span className="font-bold text-orange-600 dark:text-orange-400">
              {Number(card.total_fee).toLocaleString()}đ
            </span>
          </p>
        </div>
      </div>

      <div className="space-y-2">
        {methods.map((m) => {
          const Icon = m.icon;
          return (
            <button
              key={m.id}
              type="button"
              onClick={() => onAction && onAction(m.text)}
              className="w-full text-left p-3 rounded-xl border border-slate-200/90 dark:border-slate-700 hover:border-orange-400 dark:hover:border-orange-500 hover:bg-orange-50/40 dark:hover:bg-slate-700/60 transition flex items-center gap-3 active:scale-[0.98] group"
            >
              <div className="w-9 h-9 rounded-xl bg-orange-50 dark:bg-slate-700 text-orange-600 dark:text-orange-400 flex items-center justify-center shrink-0 group-hover:bg-orange-600 group-hover:text-white transition">
                <Icon size={18} />
              </div>
              <div className="flex-1 min-w-0">
                <div className="flex items-center gap-1.5">
                  <span className="font-semibold text-xs text-slate-900 dark:text-white">
                    {m.label}
                  </span>
                  {m.badge && (
                    <span className="px-1.5 py-0.5 rounded text-[9.5px] font-bold bg-emerald-100 dark:bg-emerald-950 text-emerald-700 dark:text-emerald-300">
                      {m.badge}
                    </span>
                  )}
                </div>
                <div className="text-[11px] text-slate-500 dark:text-slate-400 truncate">
                  {m.desc}
                </div>
              </div>
              <ChevronRight size={15} className="text-slate-400 group-hover:text-orange-500 shrink-0" />
            </button>
          );
        })}
      </div>
    </div>
  );
}
