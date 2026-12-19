import React, { useState, useEffect, useCallback } from 'react';
import axios from 'axios';
import { X } from 'lucide-react';
import { formatCOP, toInputDate } from '../utils/format';
import { useAuth } from '../contexts/AuthContext';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const CreatePaymentModal = ({ onClose, onSuccess, participants, participanteInicial = '', anio }) => {
  const { user } = useAuth();
  const today = toInputDate();
  const [formData, setFormData] = useState({
    participante_id: participanteInicial,
    monto: '',
    fecha: today,
    encargado_id: user?._id || '',
    nota: '',
    medio: 'efectivo'
  });
  // Congelados, retirados y archivados no pueden pagar (reglamento)
  const pagadores = participants.filter((p) => !p.estado || p.estado === 'activo');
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

  // Deuda según las semanas del ciclo que ya vencieron
  const vencidas = selectedParticipant?.semanas_vencidas;
  const hayCiclo = cuota > 0 && typeof vencidas === 'number';
  const deudaHoy = hayCiclo ? cuota * vencidas - totalPagado : 0;
  const resumenDeuda = (deuda) => {
    if (deuda <= 0.5) {
      const adelanto = Math.floor(-deuda / cuota);
      return adelanto > 0
        ? { tono: 'ok', texto: `Adelantado ${adelanto} semana${adelanto > 1 ? 's' : ''}` }
        : { tono: 'ok', texto: 'Al día' };
    }
    const semanas = Math.floor(deuda / cuota);
    const resto = deuda - semanas * cuota;
    const sem = `${semanas} semana${semanas > 1 ? 's' : ''}`;
    let texto;
    if (semanas > 0 && resto > 0.5) texto = `Debe ${formatCOP(deuda)} · ${sem} y ${formatCOP(resto)}`;
    else if (semanas > 0) texto = `Debe ${sem} · ${formatCOP(deuda)}`;
    else texto = `Debe ${formatCOP(resto)} · parte de 1 semana`;
    return { tono: semanas >= 2 ? 'mal' : 'aviso', texto };
  };
  const hoy = hayCiclo ? resumenDeuda(deudaHoy) : null;
  const luego = hayCiclo && montoNum > 0 ? resumenDeuda(deudaHoy - montoNum) : null;
  const estiloTono = {
    ok: 'bg-[#E9EEF6] text-[#24508A] border-[#24508A]/30',
    aviso: 'bg-[#FBF3E0] text-[#8A6A1F] border-[#8A6A1F]/30',
    mal: 'bg-[#FBEAE9] text-[#9C3838] border-[#9C3838]/30',
  };

  // Tira de semanas: pagadas, las que cubre este pago y las que debe
  const semPagadas = cuota > 0 ? Math.floor(totalPagado / cuota) : 0;
  const semConPago = cuota > 0 ? Math.floor((totalPagado + montoNum) / cuota) : 0;
  const cuadros = hayCiclo ? Math.min(Math.max(vencidas, semConPago, 1), 60) : 0;
  const claseCuadro = (n) => {
    if (n <= semPagadas) return 'bg-[#13294B] border-[#13294B]';
    if (n <= semConPago) return 'bg-[#C9A54A] border-[#C9A54A]';
    if (n <= vencidas) return 'bg-white border-[#9C3838]';
    return 'bg-white border-[#E5E3DB]';
  };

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
        nota: formData.nota,
        medio: formData.medio,
        ...(anio ? { anio } : {})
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
    <div className="fixed inset-0 bg-black/50 flex items-center justify-center p-4 z-[90]" onClick={onClose}>
      <div
        className="bg-white border border-[#E5E3DB] rounded-2xl p-6 w-full max-w-md max-h-[90vh] overflow-y-auto"
        onClick={(e) => e.stopPropagation()}
        style={{ fontFamily: 'Manrope, sans-serif' }}
      >
        <div className="flex justify-between items-center mb-6">
          <h2 className="text-2xl font-bold text-[#13294B]" style={{ fontFamily: 'Georgia, serif' }}>
            Registrar Pago{anio ? ` · ${anio}` : ''}
          </h2>
          <button
            data-testid="close-modal"
            onClick={onClose}
            className="text-[#5B6B84] hover:text-[#16213A] transition-colors"
          >
            <X className="w-6 h-6" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label className="block text-sm font-bold uppercase tracking-wider text-[#5B6B84] mb-2">
              Participante *
            </label>
            <select
              data-testid="select-participante"
              required
              value={formData.participante_id}
              onChange={(e) => setFormData({ ...formData, participante_id: e.target.value })}
              className="bg-[#F9F8F6] border border-[#E5E3DB] text-[#16213A] rounded-xl px-4 py-3 w-full focus:outline-none focus:ring-2 focus:ring-[#13294B]/20 focus:border-[#13294B] transition-all"
            >
              <option value="">Seleccionar participante...</option>
              {pagadores.map((p) => (
                <option key={p._id} value={p._id}>
                  {p.nombre} - {p.cedula || `Código ${p.codigo || p._id.slice(-6)}`}
                </option>
              ))}
            </select>
          </div>

          {selectedParticipant && (
            <div data-testid="resumen-participante" className="bg-[#F9F8F6] border border-[#E5E3DB] rounded-xl p-3 text-sm">
              <div className="grid grid-cols-2 gap-2">
                <div>
                  <p className="text-xs text-[#5B6B84]">Cuota semanal</p>
                  <p className="font-bold text-[#16213A]">{formatCOP(cuota)}</p>
                </div>
                <div>
                  <p className="text-xs text-[#5B6B84]">Total acumulado</p>
                  <p className="font-bold text-[#16213A]">{formatCOP(totalPagado)}</p>
                </div>
              </div>

              {hayCiclo && (
                <>
                  <div className="mt-3 pt-3 border-t border-[#E5E3DB]">
                    <p className="text-xs text-[#5B6B84] mb-1.5">
                      Semanas vencidas: <span className="font-bold text-[#16213A]">{vencidas}</span>
                      {' · '}pagadas: <span className="font-bold text-[#16213A]">{semPagadas}</span>
                    </p>
                    <div className="flex flex-wrap gap-[3px]" aria-hidden="true">
                      {Array.from({ length: cuadros }, (_, i) => (
                        <span key={i} title={`Semana ${i + 1}`} className={`w-[11px] h-[11px] rounded-[2px] border ${claseCuadro(i + 1)}`} />
                      ))}
                    </div>
                    <div className="flex flex-wrap gap-x-3 gap-y-1 mt-1.5 text-[11px] text-[#5B6B84]">
                      <span className="flex items-center gap-1"><span className="w-2.5 h-2.5 rounded-[2px] bg-[#13294B]" />Pagada</span>
                      {montoNum > 0 && semConPago > semPagadas && (
                        <span className="flex items-center gap-1"><span className="w-2.5 h-2.5 rounded-[2px] bg-[#C9A54A]" />Este pago</span>
                      )}
                      <span className="flex items-center gap-1"><span className="w-2.5 h-2.5 rounded-[2px] bg-white border border-[#9C3838]" />Debe</span>
                    </div>
                  </div>

                  <div className="mt-3 space-y-1.5">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-xs font-bold uppercase tracking-wider text-[#5B6B84]">Hoy</span>
                      <span data-testid="deuda-actual" className={`text-xs font-bold border rounded-full px-2.5 py-1 ${estiloTono[hoy.tono]}`}>{hoy.texto}</span>
                    </div>
                    {luego && (
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-xs font-bold uppercase tracking-wider text-[#5B6B84]">Con este pago</span>
                        <span data-testid="deuda-despues" className={`text-xs font-bold border rounded-full px-2.5 py-1 ${estiloTono[luego.tono]}`}>{luego.texto}</span>
                      </div>
                    )}
                  </div>
                </>
              )}
            </div>
          )}

          <div>
            <label className="block text-sm font-bold uppercase tracking-wider text-[#5B6B84] mb-2">
              Monto ($) *
            </label>
            <input
              data-testid="input-monto"
              type="number"
              step="0.01"
              required
              value={formData.monto}
              onChange={(e) => setFormData({ ...formData, monto: e.target.value })}
              className="bg-[#F9F8F6] border border-[#E5E3DB] text-[#16213A] rounded-xl px-4 py-3 w-full focus:outline-none focus:ring-2 focus:ring-[#13294B]/20 focus:border-[#13294B] transition-all"
            />
            {weeksPreview && (
              <p className="text-sm text-[#24508A] font-medium mt-2" data-testid="weeks-preview">
                {weeksPreview}
              </p>
            )}
          </div>

          <div>
            <label className="block text-sm font-bold uppercase tracking-wider text-[#5B6B84] mb-2">
              ¿Cómo pagó? *
            </label>
            <div className="grid grid-cols-2 gap-2">
              {[['efectivo', 'Efectivo'], ['transferencia', 'Transferencia']].map(([valor, texto]) => (
                <button
                  key={valor}
                  type="button"
                  data-testid={`medio-${valor}`}
                  onClick={() => setFormData({ ...formData, medio: valor })}
                  className={`rounded-xl px-4 py-3 font-bold border transition-all ${
                    formData.medio === valor
                      ? 'bg-[#13294B] text-white border-[#13294B]'
                      : 'bg-[#F9F8F6] text-[#16213A] border-[#E5E3DB] hover:bg-[#E5E3DB]'
                  }`}
                >
                  {texto}
                </button>
              ))}
            </div>
            {formData.medio === 'transferencia' && (
              <p className="text-xs text-[#8A6A1F] mt-2">
                Solo a las cuentas autorizadas del fondo. El valor debe incluir el 4x1000.
              </p>
            )}
          </div>

          <div>
            <label className="block text-sm font-bold uppercase tracking-wider text-[#5B6B84] mb-2">
              Recibido por *
            </label>
            <select
              data-testid="select-encargado"
              required
              value={formData.encargado_id}
              onChange={(e) => setFormData({ ...formData, encargado_id: e.target.value })}
              className="bg-[#F9F8F6] border border-[#E5E3DB] text-[#16213A] rounded-xl px-4 py-3 w-full focus:outline-none focus:ring-2 focus:ring-[#13294B]/20 focus:border-[#13294B] transition-all"
            >
              <option value="">Seleccionar encargado...</option>
              {encargados.map((e) => (
                <option key={e._id} value={e._id}>
                  {e.name} {e.role === 'admin' ? '(Admin)' : '(Encargado)'}
                </option>
              ))}
            </select>
            <p className="text-xs text-[#5B6B84] mt-1">Por defecto: {user?.name}</p>
          </div>

          <div>
            <label className="block text-sm font-bold uppercase tracking-wider text-[#5B6B84] mb-2">
              Fecha del Pago *
            </label>
            <p className="text-xs text-[#5B6B84] mb-2">Si se te olvidó registrarlo, pon la fecha en que recibiste la plata.</p>
            <input
              data-testid="input-fecha"
              type="date"
              required
              value={formData.fecha}
              onChange={(e) => setFormData({ ...formData, fecha: e.target.value })}
              className="bg-[#F9F8F6] border border-[#E5E3DB] text-[#16213A] rounded-xl px-4 py-3 w-full focus:outline-none focus:ring-2 focus:ring-[#13294B]/20 focus:border-[#13294B] transition-all"
            />
          </div>

          <div>
            <label className="block text-sm font-bold uppercase tracking-wider text-[#5B6B84] mb-2">
              Nota (Opcional)
            </label>
            <textarea
              data-testid="input-nota"
              value={formData.nota}
              onChange={(e) => setFormData({ ...formData, nota: e.target.value })}
              rows="2"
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
              data-testid="submit-registrar-pago"
              type="submit"
              disabled={loading}
              className="flex-1 bg-[#13294B] text-white hover:bg-[#1E3A66] rounded-xl px-6 py-3 font-bold transition-all disabled:opacity-50"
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
