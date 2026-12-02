import React, { useState } from 'react';
import axios from 'axios';
import { X } from 'lucide-react';
import { formatCOP, toInputDate } from '../utils/format';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const EditPaymentModal = ({ payment, onClose, onSuccess }) => {
  const fechaInicial = toInputDate(payment.fecha);

  const [formData, setFormData] = useState({
    monto: payment.monto?.toString() || '',
    fecha: fechaInicial,
    nota: payment.nota || '',
    medio: payment.medio || 'efectivo'
  });
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setLoading(true);

    try {
      await axios.put(`${API}/admin/payments/${payment._id}`, {
        monto: parseFloat(formData.monto),
        fecha: formData.fecha,
        nota: formData.nota,
        medio: formData.medio
      });
      onSuccess();
      onClose();
    } catch (err) {
      const detail = err.response?.data?.detail;
      if (typeof detail === 'string') {
        setError(detail);
      } else if (Array.isArray(detail)) {
        setError(detail.map(e => e.msg || JSON.stringify(e)).join(' '));
      } else {
        setError('Error al actualizar pago');
      }
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="fixed inset-0 bg-black/50 flex items-center justify-center p-4 z-[90]" onClick={onClose}>
      <div
        className="bg-white border border-[#E5E3DB] rounded-2xl p-6 w-full max-w-md max-h-[90vh] overflow-y-auto"
        onClick={(e) => e.stopPropagation()}
        style={{ fontFamily: 'Manrope, sans-serif' }}
      >
        <div className="flex justify-between items-center mb-6">
          <h2 className="text-2xl font-bold text-[#13294B]" style={{ fontFamily: 'Georgia, serif' }}>
            Editar Pago
          </h2>
          <button
            data-testid="close-edit-payment"
            onClick={onClose}
            className="text-[#5B6B84] hover:text-[#16213A] transition-colors"
          >
            <X className="w-6 h-6" />
          </button>
        </div>

        <div className="bg-[#F9F8F6] border border-[#E5E3DB] rounded-xl p-3 text-sm mb-4">
          <p className="text-[#5B6B84]">Monto actual: <span className="font-bold text-[#16213A]">{formatCOP(payment.monto)}</span></p>
        </div>

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label className="block text-sm font-bold uppercase tracking-wider text-[#5B6B84] mb-2">
              Nuevo Monto *
            </label>
            <input
              data-testid="edit-input-monto"
              type="number"
              step="0.01"
              required
              value={formData.monto}
              onChange={(e) => setFormData({ ...formData, monto: e.target.value })}
              className="bg-[#F9F8F6] border border-[#E5E3DB] text-[#16213A] rounded-xl px-4 py-3 w-full focus:outline-none focus:ring-2 focus:ring-[#13294B]/20 focus:border-[#13294B] transition-all"
            />
            <p className="text-xs text-[#8A6A1F] mt-2">Al cambiar el monto, las semanas cubiertas se recalcularán automáticamente.</p>
          </div>

          <div>
            <label className="block text-sm font-bold uppercase tracking-wider text-[#5B6B84] mb-2">
              Fecha del Pago *
            </label>
            <input
              data-testid="edit-input-fecha"
              type="date"
              required
              value={formData.fecha}
              onChange={(e) => setFormData({ ...formData, fecha: e.target.value })}
              className="bg-[#F9F8F6] border border-[#E5E3DB] text-[#16213A] rounded-xl px-4 py-3 w-full focus:outline-none focus:ring-2 focus:ring-[#13294B]/20 focus:border-[#13294B] transition-all"
            />
          </div>

          <div>
            <label className="block text-sm font-bold uppercase tracking-wider text-[#5B6B84] mb-2">
              ¿Cómo pagó?
            </label>
            <select
              data-testid="edit-select-medio"
              value={formData.medio}
              onChange={(e) => setFormData({ ...formData, medio: e.target.value })}
              className="bg-[#F9F8F6] border border-[#E5E3DB] text-[#16213A] rounded-xl px-4 py-3 w-full focus:outline-none focus:ring-2 focus:ring-[#13294B]/20 focus:border-[#13294B] transition-all"
            >
              <option value="efectivo">Efectivo</option>
              <option value="transferencia">Transferencia</option>
            </select>
          </div>

          <div>
            <label className="block text-sm font-bold uppercase tracking-wider text-[#5B6B84] mb-2">
              Nota (Opcional)
            </label>
            <textarea
              data-testid="edit-input-nota"
              value={formData.nota}
              onChange={(e) => setFormData({ ...formData, nota: e.target.value })}
              rows="3"
              className="bg-[#F9F8F6] border border-[#E5E3DB] text-[#16213A] rounded-xl px-4 py-3 w-full focus:outline-none focus:ring-2 focus:ring-[#13294B]/20 focus:border-[#13294B] transition-all"
            />
          </div>

          {error && (
            <div data-testid="error-message" className="bg-[#FBEAE9] border border-[#9C3838] text-[#9C3838] rounded-xl px-4 py-3 text-sm font-medium">
              {error}
            </div>
          )}

          <div className="flex gap-3">
            <button
              type="button"
              onClick={onClose}
              className="flex-1 bg-[#F9F8F6] text-[#13294B] border border-[#E5E3DB] hover:bg-[#E5E3DB] rounded-xl px-6 py-3 font-bold transition-all"
            >
              Cancelar
            </button>
            <button
              data-testid="submit-edit-payment"
              type="submit"
              disabled={loading}
              className="flex-1 bg-[#13294B] text-white hover:bg-[#1E3A66] rounded-xl px-6 py-3 font-bold transition-all disabled:opacity-50"
            >
              {loading ? 'Guardando...' : 'Guardar'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
};

export default EditPaymentModal;
