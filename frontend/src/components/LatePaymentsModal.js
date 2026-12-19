import React, { useState, useEffect, useCallback } from 'react';
import axios from 'axios';
import { X, AlertTriangle, Phone, Info } from 'lucide-react';
import { formatCOP } from '../utils/format';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const SEVERIDAD_STYLES = {
  leve: { bg: 'bg-[#FBF3E0]', text: 'text-[#8A6A1F]', label: 'Leve' },
  moderado: { bg: 'bg-[#FBEAE9]', text: 'text-[#9C3838]', label: 'Moderado' },
  grave: { bg: 'bg-[#9C3838]', text: 'text-white', label: 'Muy atrasado' }
};

const LatePaymentsModal = ({ onClose, anio }) => {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [minSemanas, setMinSemanas] = useState(1);
  const [showHelp, setShowHelp] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await axios.get(`${API}/admin/atrasados`, { params: { min_semanas: minSemanas, anio } });
      setData(res.data);
    } catch (err) {
      console.error(err);
    } finally {
      setLoading(false);
    }
  }, [minSemanas, anio]);

  useEffect(() => {
    load();
  }, [load]);

  return (
    <div className="fixed inset-0 bg-black/50 flex items-center justify-center p-4 z-50" onClick={onClose}>
      <div className="bg-white border border-[#E5E3DB] rounded-2xl p-6 w-full max-w-2xl max-h-[90vh] overflow-y-auto" onClick={(e) => e.stopPropagation()} style={{ fontFamily: 'Manrope, sans-serif' }}>
        <div className="flex justify-between items-center mb-4">
          <div className="flex items-center gap-2">
            <AlertTriangle className="w-6 h-6 text-[#8A6A1F]" />
            <h2 className="text-2xl font-bold text-[#13294B]" style={{ fontFamily: 'Georgia, serif' }}>Participantes Atrasados</h2>
          </div>
          <button data-testid="close-atrasados" onClick={onClose} className="text-[#5B6B84] hover:text-[#16213A]">
            <X className="w-6 h-6" />
          </button>
        </div>

        {/* Filter + Help */}
        <div className="bg-[#F9F8F6] border border-[#E5E3DB] rounded-xl p-3 mb-5">
          <div className="flex items-center justify-between gap-2 flex-wrap">
            <label className="text-sm font-medium text-[#16213A]">
              Mostrar quienes deben <strong>al menos</strong>:
            </label>
            <select
              data-testid="filter-min-semanas"
              value={minSemanas}
              onChange={(e) => setMinSemanas(parseInt(e.target.value))}
              className="bg-white border border-[#E5E3DB] text-[#16213A] rounded-lg px-3 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-[#13294B]/20"
            >
              <option value={1}>1 semana (sensible)</option>
              <option value={2}>2 semanas</option>
              <option value={3}>3 semanas</option>
              <option value={4}>4 semanas o más</option>
              <option value={6}>6 semanas</option>
              <option value={8}>8 semanas</option>
            </select>
          </div>
          <button
            data-testid="toggle-help"
            onClick={() => setShowHelp(!showHelp)}
            className="text-xs text-[#13294B] mt-2 flex items-center gap-1 hover:underline"
          >
            <Info className="w-3 h-3" />
            ¿Cómo se calcula?
          </button>
          {showHelp && (
            <div className="mt-2 p-3 bg-white border border-[#E5E3DB] rounded-lg text-xs text-[#5B6B84] leading-relaxed">
              <p className="mb-1"><strong>Fórmula:</strong> Semanas transcurridas desde la <strong>fecha de inicio del ciclo</strong> (configurable en Ajustes) × cuota semanal = lo que debería haber pagado.</p>
              <p className="mb-1"><strong>Deuda</strong> = esperado − pagado. Se considera atrasado si la deuda es ≥ {minSemanas} cuota{minSemanas > 1 ? 's' : ''} completa{minSemanas > 1 ? 's' : ''}.</p>
              <p className="mb-1"><strong>Severidad:</strong> Leve (1 sem), Moderado (2-3), Muy atrasado ({data?.semanas_congelar || 4}+). Desde {data?.semanas_congelar || 4} semanas el reglamento permite congelarlo, pero no es automático: solo queda congelado si tú lo congelas desde el detalle del participante. Mientras tanto puede seguir pagando.</p>
              <p className="mb-1">Los congelados, los que retiraron antes y los archivados no aparecen en esta lista.</p>
              {data?.fecha_inicio_ciclo && (
                <p className="mb-1"><strong>Ciclo inicia:</strong> {data.fecha_inicio_ciclo} · Semana actual: {data.semanas_transcurridas}</p>
              )}
              <p className="text-[#8A6A1F]"><strong>Nota:</strong> Todos los participantes deben desde el inicio del ciclo, sin importar cuándo se registraron. Quien se inscriba tarde debe ponerse al día con las semanas previas.</p>
            </div>
          )}
        </div>

        {loading ? (
          <p className="text-center text-[#5B6B84] py-8">Calculando...</p>
        ) : !data || data.atrasados.length === 0 ? (
          <div className="bg-[#E9EEF6] border border-[#24508A] rounded-xl p-6 text-center">
            <p className="text-[#24508A] font-bold">
              {minSemanas > 1 ? `Nadie atrasado por ${minSemanas}+ semanas` : '¡Todos al día!'}
            </p>
            <p className="text-sm text-[#5B6B84] mt-1">
              {minSemanas > 1 ? 'Prueba bajando el filtro para ver casos menos graves.' : 'No hay participantes atrasados.'}
            </p>
          </div>
        ) : (
          <>
            <div className="grid grid-cols-2 md:grid-cols-4 gap-3 mb-5">
              <div className="bg-[#FBF3E0] rounded-xl p-3">
                <p className="text-xs font-bold uppercase tracking-wider text-[#8A6A1F] mb-1">Atrasados</p>
                <p className="text-2xl font-extrabold text-[#8A6A1F]" style={{ fontFamily: 'Manrope, sans-serif' }}>{data.total_atrasados}</p>
              </div>
              <div className="bg-[#FBEAE9] rounded-xl p-3">
                <p className="text-xs font-bold uppercase tracking-wider text-[#9C3838] mb-1">Deuda Total</p>
                <p className="text-xl font-extrabold text-[#9C3838]" style={{ fontFamily: 'Manrope, sans-serif' }}>{formatCOP(data.deuda_total)}</p>
              </div>
              <div className="bg-[#FBF3E0] rounded-xl p-3">
                <p className="text-xs font-bold uppercase tracking-wider text-[#8A6A1F] mb-1">Leves</p>
                <p className="text-2xl font-extrabold text-[#8A6A1F]">{data.por_severidad?.leve || 0}</p>
              </div>
              <div className="bg-[#9C3838] rounded-xl p-3">
                <p className="text-xs font-bold uppercase tracking-wider text-white mb-1">Muy atrasados</p>
                <p className="text-2xl font-extrabold text-white">{data.por_severidad?.grave || 0}</p>
              </div>
            </div>

            <div className="space-y-3">
              {data.atrasados.map((p) => {
                const sev = SEVERIDAD_STYLES[p.severidad] || SEVERIDAD_STYLES.leve;
                return (
                  <div key={p._id} data-testid={`atrasado-${p._id}`} className="p-4 bg-[#F9F8F6] border border-[#E5E3DB] rounded-xl">
                    <div className="flex justify-between items-start mb-2 flex-wrap gap-2">
                      <div>
                        <p className="font-bold text-[#16213A]">{p.nombre}</p>
                        <p className="text-sm text-[#5B6B84]">{p.cedula ? `Cédula: ${p.cedula}` : `Código: ${p.codigo || '—'} (sin cédula)`}</p>
                        {p.telefono && (
                          <p className="text-sm text-[#5B6B84] flex items-center gap-1">
                            <Phone className="w-3 h-3" /> {p.telefono}
                          </p>
                        )}
                      </div>
                      <div className="flex flex-col items-end gap-1">
                        <span className={`px-3 py-1 rounded-full text-xs font-bold ${sev.bg} ${sev.text}`}>
                          {sev.label} · {p.semanas_atrasado} sem
                        </span>
                        <span className="text-xs text-[#5B6B84]">Semana {p.semanas_transcurridas} del ciclo</span>
                      </div>
                    </div>
                    <div className="grid grid-cols-3 gap-2 mt-3 pt-3 border-t border-[#E5E3DB]">
                      <div>
                        <p className="text-xs text-[#5B6B84]">Pagado</p>
                        <p className="text-sm font-bold text-[#16213A]">{formatCOP(p.total_pagado)}</p>
                      </div>
                      <div>
                        <p className="text-xs text-[#5B6B84]">Esperado</p>
                        <p className="text-sm font-bold text-[#16213A]">{formatCOP(p.total_esperado)}</p>
                      </div>
                      <div>
                        <p className="text-xs text-[#9C3838]">Debe</p>
                        <p className="text-sm font-bold text-[#9C3838]">{formatCOP(p.deuda)}</p>
                      </div>
                    </div>
                  </div>
                );
              })}
            </div>
          </>
        )}
      </div>
    </div>
  );
};

export default LatePaymentsModal;
