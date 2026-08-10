import React, { useState, useEffect, useCallback } from 'react';
import axios from 'axios';
import { X } from 'lucide-react';
import { formatCOP } from '../utils/format';
import { useAuth } from '../contexts/AuthContext';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const CreatePaymentModal = ({ onClose, onSuccess, participants }) => {
  const { user } = useAuth();
  const today = new Date().toISOString().split('T')[0];
  const [formData, setFormData] = useState({
    participante_id: '',
    monto: '',
    fecha: today,
    encargado_id: user?._id || '',
    nota: ''
  });
  const [encargados, setEncargados] = useState([]);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  const loadEncargados = useCallback(async () => {
    try {
      const { data } = await axios.get(`${API}/admin/encargados`);
      setEncargados(data);
    } catch (err) {
      console.error('Error loading encargados:', err);
    }
  }, []);

  useEffect(() => {
    loadEncargados();
  }, [loadEncargados]);

  const selectedParticipant = participants.find(p => p._id === formData.participante_id);
  const cuota = selectedParticipant?.cuota_semanal || 0;
  const totalPagado = selectedParticipant?.total_pagado || 0;
  const montoNum = parseFloat(formData.monto) || 0;

  let weeksPreview = null;
  if (cuota > 0 && montoNum > 0) {
    const semAntes = Math.floor(totalPagado / cuota);
    const semAhora = Math.floor((totalPagado + montoNum) / cuota);
    if (semAhora > semAntes) {
      const weeks = [];
      for (let i = semAntes + 1; i <= semAhora; i++) weeks.push(i);
      weeksPreview = `Cubre semana${weeks.length > 1 ? 's' : ''}: ${weeks.join(', ')}`;
    } else {
      weeksPreview = `Abono parcial a semana ${semAntes + 1}`;
    }
  }

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setLoading(true);

    try {
      await axios.post(`${API}/admin/payments`, {
        participante_id: formData.participante_id,
        monto: parseFloat(formData.monto),
        fecha: formData.fecha,
        encargado_id: formData.encargado_id || undefined,
        nota: formData.nota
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
        setError('Error al registrar pago');
      }
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="fixed inset-0 bg-black/50 flex items-center justify-center p-4 z-50" onClick={onClose}>
      <div
        className="bg-white border border-[#E5E3DB] rounded-2xl p-6 w-full max-w-md max-h-[90vh] overflow-y-auto"
        onClick={(e) => e.stopPropagation()}
        style={{ fontFamily: 'Manrope, sans-serif' }}
      >
        <div className="flex justify-between items-center mb-6">
          <h2 className="text-2xl font-bold text-[#1E3B2D]" style={{ fontFamily: 'Cabinet Grotesk, sans-serif' }}>
            Registrar Pago
          </h2>
          <button
            data-testid="close-modal"
            onClick={onClose}
            className="text-[#6B7A72] hover:text-[#1C2420] transition-colors"
          >
            <X className="w-6 h-6" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label className="block text-sm font-bold uppercase tracking-wider text-[#6B7A72] mb-2">
              Participante *
            </label>
            <select
              data-testid="select-participante"
              required
              value={formData.participante_id}
              onChange={(e) => setFormData({ ...formData, participante_id: e.target.value })}
              className="bg-[#F9F8F6] border border-[#E5E3DB] text-[#1C2420] rounded-xl px-4 py-3 w-full focus:outline-none focus:ring-2 focus:ring-[#1E3B2D]/20 focus:border-[#1E3B2D] transition-all"
            >
              <option value="">Seleccionar participante...</option>
              {participants.map((p) => (
                <option key={p._id} value={p._id}>
                  {p.nombre} - {p.cedula || `Código ${p.codigo || p._id.slice(-6)}`}
                </option>
              ))}
            </select>
          </div>

          {selectedParticipant && (
            <div className="bg-[#F9F8F6] border border-[#E5E3DB] rounded-xl p-3 text-sm">
              <p className="text-[#6B7A72]">Cuota semanal: <span className="font-bold text-[#1C2420]">{formatCOP(cuota)}</span></p>
              <p className="text-[#6B7A72]">Total acumulado: <span className="font-bold text-[#1C2420]">{formatCOP(totalPagado)}</span></p>
            </div>
          )}

          <div>
            <label className="block text-sm font-bold uppercase tracking-wider text-[#6B7A72] mb-2">
              Monto ($) *
            </label>
            <input
              data-testid="input-monto"
              type="number"
              step="0.01"
              required
              value={formData.monto}
              onChange={(e) => setFormData({ ...formData, monto: e.target.value })}
              className="bg-[#F9F8F6] border border-[#E5E3DB] text-[#1C2420] rounded-xl px-4 py-3 w-full focus:outline-none focus:ring-2 focus:ring-[#1E3B2D]/20 focus:border-[#1E3B2D] transition-all"
            />
            {weeksPreview && (
              <p className="text-sm text-[#2C5C38] font-medium mt-2" data-testid="weeks-preview">
                {weeksPreview}
              </p>
            )}
          </div>

          <div>
            <label className="block text-sm font-bold uppercase tracking-wider text-[#6B7A72] mb-2">
              Recibido por *
            </label>
            <select
              data-testid="select-encargado"
              required
              value={formData.encargado_id}
              onChange={(e) => setFormData({ ...formData, encargado_id: e.target.value })}
              className="bg-[#F9F8F6] border border-[#E5E3DB] text-[#1C2420] rounded-xl px-4 py-3 w-full focus:outline-none focus:ring-2 focus:ring-[#1E3B2D]/20 focus:border-[#1E3B2D] transition-all"
            >
              <option value="">Seleccionar encargado...</option>
              {encargados.map((e) => (
                <option key={e._id} value={e._id}>
                  {e.name} {e.role === 'admin' ? '(Admin)' : '(Encargado)'}
                </option>
              ))}
            </select>
            <p className="text-xs text-[#6B7A72] mt-1">Por defecto: {user?.name}</p>
          </div>

          <div>
            <label className="block text-sm font-bold uppercase tracking-wider text-[#6B7A72] mb-2">
              Fecha del Pago *
            </label>
            <input
              data-testid="input-fecha"
              type="date"
              required
              value={formData.fecha}
              onChange={(e) => setFormData({ ...formData, fecha: e.target.value })}
              className="bg-[#F9F8F6] border border-[#E5E3DB] text-[#1C2420] rounded-xl px-4 py-3 w-full focus:outline-none focus:ring-2 focus:ring-[#1E3B2D]/20 focus:border-[#1E3B2D] transition-all"
            />
          </div>

          <div>
            <label className="block text-sm font-bold uppercase tracking-wider text-[#6B7A72] mb-2">
              Nota (Opcional)
            </label>
            <textarea
              data-testid="input-nota"
              value={formData.nota}
              onChange={(e) => setFormData({ ...formData, nota: e.target.value })}
              rows="2"
              className="bg-[#F9F8F6] border border-[#E5E3DB] text-[#1C2420] rounded-xl px-4 py-3 w-full focus:outline-none focus:ring-2 focus:ring-[#1E3B2D]/20 focus:border-[#1E3B2D] transition-all"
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
              className="flex-1 bg-[#F9F8F6] text-[#1E3B2D] border border-[#E5E3DB] hover:bg-[#E5E3DB] rounded-xl px-6 py-3 font-bold transition-all"
            >
              Cancelar
            </button>
            <button
              data-testid="submit-registrar-pago"
              type="submit"
              disabled={loading}
              className="flex-1 bg-[#1E3B2D] text-white hover:bg-[#2A4F3E] rounded-xl px-6 py-3 font-bold transition-all disabled:opacity-50"
            >
              {loading ? 'Registrando...' : 'Registrar'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
};

export default CreatePaymentModal;
