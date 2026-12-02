import React, { useState, useEffect } from 'react';
import { Copy, Check, Clock, CheckCircle, QrCode } from 'lucide-react';

export default function QRPaymentCard({ card, onAction }) {
  if (!card) return null;

  const [copied, setCopied] = useState('');
  const [submitted, setSubmitted] = useState(false);
  const [qrFailed, setQrFailed] = useState(false);
  const [timeLeft, setTimeLeft] = useState(900);

  useEffect(() => {
    const timer = setInterval(() => {
      setTimeLeft((prev) => (prev > 0 ? prev - 1 : 0));
    }, 1000);
    return () => clearInterval(timer);
  }, []);

  const formatTimer = (sec) => {
    const m = Math.floor(sec / 60);
    const s = sec % 60;
    return `${m}:${s < 10 ? '0' : ''}${s}`;
  };

  const copyToClipboard = (text, field) => {
    navigator.clipboard.writeText(text);
    setCopied(field);
    setTimeout(() => setCopied(''), 2000);
  };

  const handleConfirmPaid = () => {
    if (submitted) return;
    setSubmitted(true);
    if (onAction) {
      onAction('Tôi đã chuyển khoản');
    }
  };

  return (
    <div className="bg-white dark:bg-slate-800 rounded-2xl p-4 shadow-[0_10px_30px_-8px_rgba(15,23,42,0.12)] border border-orange-200/80 dark:border-slate-700 my-1.5 text-sm text-slate-800 dark:text-slate-100 animate-fade-in w-full max-w-sm text-center">
      <div className="flex justify-between items-center mb-3 pb-2 border-b border-slate-100 dark:border-slate-700/80">
        <span className="text-xs font-bold text-slate-700 dark:text-slate-200 uppercase tracking-wide flex items-center gap-1.5">
          <QrCode size={15} className="text-orange-600" /> VietQR Thanh Toán
        </span>
        {submitted ? (
          <span className="text-[11px] px-2.5 py-0.5 rounded-full bg-emerald-100 dark:bg-emerald-950 text-emerald-700 dark:text-emerald-300 font-semibold">
            Đã xác nhận
          </span>
        ) : (
          <span className="text-xs px-2.5 py-0.5 rounded-full bg-rose-50 dark:bg-rose-950/70 text-rose-600 dark:text-rose-300 border border-rose-200/60 dark:border-rose-800/50 font-mono font-semibold flex items-center gap-1">
            <Clock size={12} /> {formatTimer(timeLeft)}
          </span>
        )}
      </div>

      <div className="bg-gradient-to-b from-orange-50/70 to-amber-50/40 dark:from-slate-900 dark:to-slate-900/70 p-3.5 rounded-2xl mb-3 border border-orange-100 dark:border-slate-700/60 flex justify-center">
        {card.qr_url && !qrFailed ? (
          <img
            src={card.qr_url}
            alt="VietQR code"
            className="w-48 h-48 rounded-xl shadow-sm bg-white p-1.5 object-contain"
            onError={() => setQrFailed(true)}
          />
        ) : (
          <div className="w-48 h-48 rounded-xl shadow-sm bg-white p-2.5 flex flex-col items-center justify-between border border-slate-200">
            <div className="text-[10px] font-extrabold tracking-wider text-rose-600 uppercase">
              VietQR • MB BANK
            </div>
            <svg viewBox="0 0 21 21" className="w-32 h-32 text-slate-900" fill="currentColor">
              {/* Top-left finder */}
              <path d="M0 0h7v7H0V0zm1 1v5h5V1H1zm1 1h3v3H2V2z" />
              {/* Top-right finder */}
              <path d="M14 0h7v7h-7V0zm1 1v5h5V1h-5zm1 1h3v3h-3V2z" />
              {/* Bottom-left finder */}
              <path d="M0 14h7v7H0v-7zm1 1v5h5v-5H1zm1 1h3v3H2v-3z" />
              {/* Deterministic QR modules */}
              <path d="M8 0h1v2H8zM10 1h2v1h-2zM8 3h2v1H8zM11 3h2v2h-2zM8 5h1v2H8zM10 6h1v2h-1zM12 6h1v1h-1zM0 8h2v1H0zM3 8h2v2H3zM6 8h3v1H6zM11 8h2v1h-2zM14 8h1v2h-1zM16 8h2v1h-2zM19 8h2v2h-2zM1 10h2v1H1zM5 10h2v2H5zM8 10h1v1H8zM12 10h2v2h-2zM15 11h2v1h-2zM18 11h2v1h-2zM0 12h3v1H0zM4 12h1v1H4zM7 12h2v2H7zM10 13h2v1h-2zM14 13h3v1h-3zM19 13h2v1h-2zM8 15h2v1H8zM11 15h1v2h-1zM13 15h2v2h-2zM16 15h3v1h-3zM20 15h1v2h-1zM9 17h1v2H9zM12 18h2v1h-2zM15 17h2v2h-2zM18 18h3v1h-3zM8 20h3v1H8zM13 20h2v1h-2zM17 20h2v1h-2zM20 20h1v1h-1z" />
              {/* Center brand badge */}
              <rect x="8.5" y="8.5" width="4" height="4" rx="0.7" fill="#ea580c" />
              <path d="M9.6 10.5l0.7 0.7 1.3-1.4" stroke="#fff" strokeWidth="0.6" fill="none" strokeLinecap="round" />
            </svg>
            <div className="text-[9.5px] font-mono font-bold text-slate-600">
              {Number(card.amount).toLocaleString()} VND
            </div>
          </div>
        )}
      </div>

      <div className="text-left space-y-1.5 text-xs bg-slate-50 dark:bg-slate-900/60 p-3 rounded-xl mb-3.5 border border-slate-200/60 dark:border-slate-700/60">
        <div className="flex justify-between items-center">
          <span className="text-slate-500">Ngân hàng:</span>
          <span className="font-semibold text-slate-800 dark:text-slate-200">
            {card.bank || 'MB Bank'}
          </span>
        </div>
        <div className="flex justify-between items-center">
          <span className="text-slate-500">Chủ tài khoản:</span>
          <span className="font-semibold text-slate-800 dark:text-slate-200">
            {card.account_name || 'CONG TY GIAO HANG MAI'}
          </span>
        </div>
        <div className="flex justify-between items-center">
          <span className="text-slate-500">Số tài khoản:</span>
          <button
            type="button"
            onClick={() => copyToClipboard(card.account_no || '0988889999', 'stk')}
            className="font-mono font-bold flex items-center gap-1 text-orange-600 dark:text-orange-400 hover:underline"
          >
            {card.account_no || '0988889999'}
            {copied === 'stk' ? <Check size={12} className="text-emerald-600" /> : <Copy size={12} />}
          </button>
        </div>
        <div className="flex justify-between items-center">
          <span className="text-slate-500">Số tiền cước:</span>
          <span className="font-bold text-orange-600 dark:text-orange-400 text-sm">
            {Number(card.amount).toLocaleString()}đ
          </span>
        </div>
        <div className="flex justify-between items-center">
          <span className="text-slate-500">Nội dung CK:</span>
          <button
            type="button"
            onClick={() => copyToClipboard(card.content || 'THANHTOAN', 'nd')}
            className="font-mono font-bold flex items-center gap-1 text-orange-600 dark:text-orange-400 hover:underline"
          >
            {card.content || 'THANHTOAN'}
            {copied === 'nd' ? <Check size={12} className="text-emerald-600" /> : <Copy size={12} />}
          </button>
        </div>
      </div>

      <button
        type="button"
        disabled={submitted}
        onClick={handleConfirmPaid}
        className={`w-full py-3 rounded-xl font-bold text-sm transition flex items-center justify-center gap-2 ${
          submitted
            ? 'bg-emerald-600 text-white cursor-default shadow-xs'
            : 'bg-gradient-to-r from-orange-600 to-amber-500 text-white shadow-md shadow-orange-500/25 hover:from-orange-700 hover:to-amber-600 active:scale-95'
        }`}
      >
        <CheckCircle size={17} />
        {submitted ? 'Đã gửi xác nhận chuyển khoản' : 'Tôi đã chuyển khoản'}
      </button>
    </div>
  );
}
