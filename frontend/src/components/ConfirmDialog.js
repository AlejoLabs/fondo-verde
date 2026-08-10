import React, { useState } from 'react';
import { X, AlertTriangle } from 'lucide-react';

const ConfirmDialog = ({
  title,
  message,
  confirmText = 'Confirmar',
  cancelText = 'Cancelar',
  onConfirm,
  onCancel,
  requireText = null,
  variant = 'danger'
}) => {
  const [typed, setTyped] = useState('');
  const [loading, setLoading] = useState(false);

  const canConfirm = !requireText || typed === requireText;

  const handleConfirm = async () => {
    if (!canConfirm) return;
    setLoading(true);
    try {
      await onConfirm();
    } finally {
      setLoading(false);
    }
  };

  return (
    <div
      className="fixed inset-0 bg-black/50 flex items-center justify-center p-4 z-[100]"
      onClick={onCancel}
    >
      <div
        className="bg-white border border-[#E5E3DB] rounded-2xl p-6 w-full max-w-md"
        onClick={(e) => e.stopPropagation()}
        style={{ fontFamily: 'Manrope, sans-serif' }}
        data-testid="confirm-dialog"
      >
        <div className="flex justify-between items-start mb-4">
          <div className="flex items-center gap-3">
            <div className={`p-2 rounded-xl ${variant === 'danger' ? 'bg-[#FBEAE9]' : 'bg-[#FFF4E5]'}`}>
              <AlertTriangle className={`w-6 h-6 ${variant === 'danger' ? 'text-[#9C3838]' : 'text-[#8C501C]'}`} />
            </div>
            <h2 className="text-xl font-bold text-[#1C2420]" style={{ fontFamily: 'Cabinet Grotesk, sans-serif' }}>
              {title}
            </h2>
          </div>
          <button
            onClick={onCancel}
            className="text-[#6B7A72] hover:text-[#1C2420] transition-colors"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        <p className="text-[#1C2420] mb-4">{message}</p>

        {requireText && (
          <div className="mb-4">
            <label className="block text-sm font-medium text-[#6B7A72] mb-2">
              Escribe <span className="font-bold text-[#9C3838]">{requireText}</span> para confirmar:
            </label>
            <input
              data-testid="confirm-text-input"
              type="text"
              value={typed}
              onChange={(e) => setTyped(e.target.value)}
              className="bg-[#F9F8F6] border border-[#E5E3DB] text-[#1C2420] rounded-xl px-4 py-3 w-full focus:outline-none focus:ring-2 focus:ring-[#9C3838]/20 focus:border-[#9C3838] transition-all"
              autoFocus
            />
          </div>
        )}

        <div className="flex gap-3">
          <button
            data-testid="confirm-cancel-button"
            onClick={onCancel}
            disabled={loading}
            className="flex-1 bg-[#F9F8F6] text-[#1E3B2D] border border-[#E5E3DB] hover:bg-[#E5E3DB] rounded-xl px-6 py-3 font-bold transition-all disabled:opacity-50"
          >
            {cancelText}
          </button>
          <button
            data-testid="confirm-confirm-button"
            onClick={handleConfirm}
            disabled={!canConfirm || loading}
            className={`flex-1 text-white rounded-xl px-6 py-3 font-bold transition-all disabled:opacity-50 disabled:cursor-not-allowed ${
              variant === 'danger'
                ? 'bg-[#C26B51] hover:bg-[#D8795D]'
                : 'bg-[#1E3B2D] hover:bg-[#2A4F3E]'
            }`}
          >
            {loading ? 'Procesando...' : confirmText}
          </button>
        </div>
      </div>
    </div>
  );
};

export default ConfirmDialog;
