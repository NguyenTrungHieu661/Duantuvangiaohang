import React from 'react';
import { ClipboardList, MapPin, User, Phone, CheckCircle2, Edit3 } from 'lucide-react';

export default function OrderSummaryCard({ card, onAction }) {
  if (!card) return null;

  return (
    <div className="bg-white dark:bg-slate-800 rounded-2xl p-4 shadow-md border-2 border-orange-200 dark:border-orange-900/50 my-2 text-sm text-gray-800 dark:text-gray-100 animate-fade-in max-w-sm">
      <div className="flex items-center gap-2 border-b border-gray-100 dark:border-slate-700 pb-2 mb-3 text-orange-600">
        <ClipboardList size={20} />
        <h4 className="font-bold text-gray-900 dark:text-white">Xác Nhận Đơn Hàng</h4>
      </div>

      <div className="space-y-2 text-xs">
        <div className="flex gap-2">
          <MapPin size={14} className="text-gray-400 shrink-0 mt-0.5" />
          <div>
            <div className="text-gray-400">Lấy hàng:</div>
            <div className="font-medium text-gray-800 dark:text-gray-200">{card.pickup_address}</div>
          </div>
        </div>

        <div className="flex gap-2">
          <MapPin size={14} className="text-orange-500 shrink-0 mt-0.5" />
          <div>
            <div className="text-gray-400">Giao đến:</div>
            <div className="font-medium text-gray-800 dark:text-gray-200">{card.delivery_address}</div>
          </div>
        </div>

        {card.sender_name && (
          <div className="flex gap-2 border-t border-gray-50 dark:border-slate-700/50 pt-2">
            <User size={14} className="text-orange-500 shrink-0 mt-0.5" />
            <div className="flex-1 flex justify-between gap-2">
              <span className="text-gray-500 shrink-0">Người gửi:</span>
              <span className="font-medium text-right">
                {card.sender_name}
                {card.sender_phone ? ` (${card.sender_phone})` : ''}
              </span>
            </div>
          </div>
        )}

        <div className="flex gap-2 border-t border-gray-50 dark:border-slate-700/50 pt-2">
          <User size={14} className="text-gray-400 shrink-0 mt-0.5" />
          <div className="flex-1 flex justify-between gap-2">
            <span className="text-gray-500 shrink-0">Người nhận:</span>
            <span className="font-medium text-right">{card.receiver_name} ({card.receiver_phone})</span>
          </div>
        </div>

        <div className="flex justify-between py-1 border-t border-gray-50 dark:border-slate-700/50">
          <span className="text-gray-500">Hàng hóa / Gói cước:</span>
          <span className="font-medium">{card.item_type} • {card.service_name}</span>
        </div>

        {card.cod_amount > 0 && (
          <div className="flex justify-between py-1 text-amber-600">
            <span>Thu hộ COD:</span>
            <span className="font-bold">{Number(card.cod_amount).toLocaleString()}đ</span>
          </div>
        )}

        <div className="flex justify-between items-center pt-2 border-t border-gray-200 dark:border-slate-700 font-bold text-sm">
          <span>Tổng thanh toán:</span>
          <span className="text-orange-600 dark:text-orange-400 text-base">{Number(card.total_fee).toLocaleString()}đ</span>
        </div>
      </div>

      <div className="mt-4 flex gap-2">
        <button
          onClick={() => onAction && onAction("Sửa thông tin")}
          className="py-2.5 px-3 rounded-xl border border-gray-300 dark:border-slate-600 text-gray-700 dark:text-gray-200 text-xs font-medium hover:bg-gray-50 active:scale-95 transition flex items-center justify-center gap-1"
        >
          <Edit3 size={14} /> Sửa
        </button>
        <button
          onClick={() => onAction && onAction("Xác nhận đặt đơn")}
          className="flex-1 py-2.5 px-3 rounded-xl bg-green-600 text-white text-xs font-bold shadow-md hover:bg-green-700 active:scale-95 transition flex items-center justify-center gap-1.5"
        >
          <CheckCircle2 size={16} /> Xác nhận đặt đơn
        </button>
      </div>
    </div>
  );
}

