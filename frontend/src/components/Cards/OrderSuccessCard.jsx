import React, { useState } from 'react';
import {
  CheckCircle2,
  Copy,
  Check,
  Truck,
  RefreshCw,
  ShieldCheck,
  Banknote,
  Package,
} from 'lucide-react';

export default function OrderSuccessCard({ card, onAction }) {
  if (!card) return null;
  const [copied, setCopied] = useState(false);

  const copyCode = () => {
    navigator.clipboard.writeText(card.order_code);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  const isPaidOnline =
    card.payment_status === 'da_thanh_toan' ||
    card.payment_method === 'vietqr' ||
    card.payment_method === 'vi_dien_tu';

  const methodLabel =
    card.payment_method === 'vietqr'
      ? 'Chuyển khoản VietQR'
      : card.payment_method === 'vi_dien_tu'
      ? 'Ví điện tử'
      : 'Tiền mặt (COD)';

  return (
    <div className="bg-white dark:bg-slate-800 rounded-2xl p-4 shadow-[0_10px_30px_-8px_rgba(16,185,129,0.2)] border border-emerald-200/90 dark:border-emerald-800/60 my-1.5 text-sm text-slate-800 dark:text-slate-100 animate-fade-in w-full max-w-sm">
      {/* Header */}
      <div className="flex items-center gap-2.5 border-b border-slate-100 dark:border-slate-700/80 pb-3 mb-3">
        <div className="w-9 h-9 rounded-xl bg-emerald-100 dark:bg-emerald-950/80 text-emerald-600 dark:text-emerald-400 flex items-center justify-center shrink-0">
          <CheckCircle2 size={21} />
        </div>
        <div>
          <h4 className="font-bold text-slate-900 dark:text-white leading-tight">
            Đặt Đơn Thành Công
          </h4>
          <span className="text-[11px] text-emerald-600 dark:text-emerald-400 font-medium">
            Hệ thống đã tiếp nhận & điều phối shipper
          </span>
        </div>
      </div>

      {/* Prominent Payment Status Verification Banner */}
      {isPaidOnline ? (
        <div className="mb-3 p-2.5 rounded-xl bg-emerald-50 dark:bg-emerald-950/50 border border-emerald-200/80 dark:border-emerald-800/60 flex items-start gap-2">
          <ShieldCheck size={17} className="text-emerald-600 dark:text-emerald-400 shrink-0 mt-0.5" />
          <div className="text-xs leading-snug">
            <div className="font-bold text-emerald-800 dark:text-emerald-300">
              Đã ghi nhận thanh toán • {Number(card.total_fee).toLocaleString()}đ
            </div>
            <div className="text-[11px] text-emerald-700/90 dark:text-emerald-400/90">
              Hình thức: {methodLabel}
              {card.payment_tx ? ` • Mã GD: ${card.payment_tx}` : ''}
            </div>
          </div>
        </div>
      ) : (
        <div className="mb-3 p-2.5 rounded-xl bg-amber-50/80 dark:bg-amber-950/40 border border-amber-200/80 dark:border-amber-800/60 flex items-start gap-2">
          <Banknote size={17} className="text-amber-600 dark:text-amber-400 shrink-0 mt-0.5" />
          <div className="text-xs leading-snug">
            <div className="font-bold text-amber-800 dark:text-amber-300">
              Thanh toán tiền mặt (COD) • {Number(card.total_fee).toLocaleString()}đ
            </div>
            <div className="text-[11px] text-amber-700/90 dark:text-amber-400/90">
              Thanh toán trực tiếp cho shipper khi gửi/nhận hàng
            </div>
          </div>
        </div>
      )}

      {/* Tracking Code Box */}
      <div className="bg-slate-50 dark:bg-slate-900/70 p-3 rounded-xl mb-3 border border-slate-200/70 dark:border-slate-700/60 flex items-center justify-between">
        <div>
          <div className="text-[10.5px] text-slate-400 uppercase font-bold tracking-wider">
            Mã vận đơn
          </div>
          <div className="font-mono font-bold text-base text-slate-900 dark:text-white">
            {card.order_code}
          </div>
        </div>
        <button
          type="button"
          onClick={copyCode}
          className="px-2.5 py-1.5 rounded-lg bg-white dark:bg-slate-800 shadow-xs border border-slate-200 dark:border-slate-700 text-slate-700 dark:text-slate-200 hover:bg-slate-50 dark:hover:bg-slate-700 flex items-center gap-1 text-xs font-medium transition"
        >
          {copied ? <Check size={13} className="text-emerald-600" /> : <Copy size={13} />}
          {copied ? 'Đã chép' : 'Sao chép'}
        </button>
      </div>

      {/* Order Details */}
      <div className="text-xs space-y-1.5 mb-4 text-slate-600 dark:text-slate-300">
        {card.item_type && (
          <div className="flex justify-between gap-2">
            <span className="text-slate-400 flex items-center gap-1">
              <Package size={12} /> Hàng hóa:
            </span>
            <span className="font-semibold text-slate-800 dark:text-slate-100 text-right">
              {card.item_type}
              {card.weight_kg ? ` (${card.weight_kg} kg)` : ''}
            </span>
          </div>
        )}
        {card.pickup_address && card.delivery_address && (
          <div className="flex justify-between gap-2">
            <span className="text-slate-400 shrink-0">Lộ trình:</span>
            <span className="font-medium text-slate-800 dark:text-slate-100 text-right truncate">
              {card.pickup_address} → {card.delivery_address}
            </span>
          </div>
        )}
        {card.sender_name && (
          <div className="flex justify-between gap-2">
            <span className="text-slate-400 shrink-0">Người gửi:</span>
            <span className="font-semibold text-slate-800 dark:text-slate-100 text-right">
              {card.sender_name}
              {card.sender_phone ? ` (${card.sender_phone})` : ''}
            </span>
          </div>
        )}
        <div className="flex justify-between gap-2">
          <span className="text-slate-400 shrink-0">Người nhận:</span>
          <span className="font-semibold text-slate-800 dark:text-slate-100 text-right">
            {card.receiver_name} ({card.receiver_phone})
          </span>
        </div>
        {Number(card.cod_amount) > 0 && (
          <div className="flex justify-between gap-2">
            <span className="text-slate-400">Thu hộ COD:</span>
            <span className="font-bold text-amber-600 dark:text-amber-400">
              {Number(card.cod_amount).toLocaleString()}đ
            </span>
          </div>
        )}
        <div className="flex justify-between gap-2">
          <span className="text-slate-400">Dự kiến giao:</span>
          <span className="font-semibold text-slate-800 dark:text-slate-100">
            {card.delivery_time}
          </span>
        </div>
      </div>

      {/* Actions */}
      <div className="flex gap-2">
        <button
          type="button"
          onClick={() => onAction && onAction(`Tra cứu đơn ${card.order_code}`)}
          className="flex-1 py-2.5 px-3 rounded-xl border border-slate-300 dark:border-slate-600 text-slate-700 dark:text-slate-200 text-xs font-semibold hover:bg-slate-50 dark:hover:bg-slate-700 active:scale-95 transition flex items-center justify-center gap-1.5"
        >
          <Truck size={14} /> Theo dõi đơn
        </button>
        <button
          type="button"
          onClick={() => onAction && onAction('Tạo đơn giao hàng mới')}
          className="flex-1 py-2.5 px-3 rounded-xl bg-gradient-to-r from-orange-600 to-amber-500 text-white text-xs font-bold shadow-sm hover:from-orange-700 hover:to-amber-600 active:scale-95 transition flex items-center justify-center gap-1.5"
        >
          <RefreshCw size={14} /> Đơn mới
        </button>
      </div>
    </div>
  );
}
