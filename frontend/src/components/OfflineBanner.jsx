import React from 'react';
import { WifiOff, RefreshCw } from 'lucide-react';

export default function OfflineBanner({ isOffline, onRetry }) {
  if (!isOffline) return null;

  return (
    <div className="fixed top-16 left-0 right-0 z-30 bg-amber-500 text-white text-xs font-semibold py-2 px-4 shadow-md flex items-center justify-between animate-fade-in">
      <div className="flex items-center gap-2">
        <WifiOff size={16} />
        <span>Mất kết nối mạng. Đang tự động thử lại...</span>
      </div>
      {onRetry && (
        <button
          onClick={onRetry}
          className="flex items-center gap-1 underline bg-amber-600 px-2 py-0.5 rounded text-[11px]"
        >
          <RefreshCw size={12} /> Thử ngay
        </button>
      )}
    </div>
  );
}

