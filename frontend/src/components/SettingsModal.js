import React, { useState, useEffect, useCallback } from 'react';
import axios from 'axios';
import { X, Settings as SettingsIcon } from 'lucide-react';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const SettingsModal = ({ onClose }) => {
  const [settings, setSettings] = useState(null);
  const [interesRate, setInteresRate] = useState('');
  const [semanasCiclo, setSemanasCiclo] = useState('');
  const [fechaInicioCiclo, setFechaInicioCiclo] = useState('');
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');
  const [loading, setLoading] = useState(false);

  const loadSettings = useCallback(async () => {
    try {
      const { data } = await axios.get(`${API}/admin/settings`);
      setSettings(data);
      setInteresRate((data.interes_rate * 100).toString());
      setSemanasCiclo(data.semanas_ciclo?.toString() || '52');
      setFechaInicioCiclo(data.fecha_inicio_ciclo || `${new Date().getFullYear()}-01-01`);
    } catch (err) {
      setError('Error al cargar configuración');
    }
  }, []);

  useEffect(() => {
    loadSettings();
  }, [loadSettings]);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setSuccess('');
    const rate = parseFloat(interesRate) / 100;
    if (isNaN(rate) || rate < 0 || rate > 1) {
      setError('La tasa debe estar entre 0% y 100%');
      return;
    }
    const semanas = parseInt(semanasCiclo);
    if (isNaN(semanas) || semanas < 1 || semanas > 104) {
      setError('Las semanas deben estar entre 1 y 104');
      return;
    }
    if (!/^\d{4}-\d{2}-\d{2}$/.test(fechaInicioCiclo)) {
      setError('Fecha inválida. Usa el selector.');
      return;
    }
    setLoading(true);
    try {
      await axios.put(`${API}/admin/settings`, {
        interes_rate: rate,
        semanas_ciclo: semanas,
        fecha_inicio_ciclo: fechaInicioCiclo,
      });
      setSuccess('Configuración actualizada exitosamente');
      setTimeout(() => onClose(), 1500);
    } catch (err) {
      setError(err.response?.data?.detail || 'Error al guardar');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="fixed inset-0 bg-black/50 flex items-center justify-center p-4 z-50" onClick={onClose}>
      <div className="bg-white border border-[#E5E3DB] rounded-2xl p-6 w-full max-w-md" onClick={(e) => e.stopPropagation()} style={{ fontFamily: 'Manrope, sans-serif' }}>
        <div className="flex justify-between items-center mb-6">
          <div className="flex items-center gap-2">
            <SettingsIcon className="w-6 h-6 text-[#1E3B2D]" />
            <h2 className="text-2xl font-bold text-[#1E3B2D]" style={{ fontFamily: 'Cabinet Grotesk, sans-serif' }}>Configuración</h2>
          </div>
          <button data-testid="close-settings" onClick={onClose} className="text-[#6B7A72] hover:text-[#1C2420]">
            <X className="w-6 h-6" />
          </button>
        </div>

        {!settings ? (
          <p className="text-center text-[#6B7A72] py-8">Cargando...</p>
        ) : (
          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label className="block text-sm font-bold uppercase tracking-wider text-[#6B7A72] mb-2">Tasa de Ganancia Anual (%)</label>
              <input data-testid="input-interes-rate" type="number" step="0.01" min="0" max="100" required value={interesRate} onChange={(e) => setInteresRate(e.target.value)} className="bg-[#F9F8F6] border border-[#E5E3DB] text-[#1C2420] rounded-xl px-4 py-3 w-full focus:outline-none focus:ring-2 focus:ring-[#1E3B2D]/20 focus:border-[#1E3B2D]" />
              <p className="text-xs text-[#6B7A72] mt-2">Ejemplo: 12 = 12%. Aplica a pagos del ciclo actual. Los ciclos ya entregados mantienen su tasa original.</p>
            </div>
            <div>
              <label className="block text-sm font-bold uppercase tracking-wider text-[#6B7A72] mb-2">Duración del Ciclo (semanas)</label>
              <input data-testid="input-semanas-ciclo" type="number" min="1" max="104" required value={semanasCiclo} onChange={(e) => setSemanasCiclo(e.target.value)} className="bg-[#F9F8F6] border border-[#E5E3DB] text-[#1C2420] rounded-xl px-4 py-3 w-full focus:outline-none focus:ring-2 focus:ring-[#1E3B2D]/20 focus:border-[#1E3B2D]" />
              <p className="text-xs text-[#6B7A72] mt-2">Normalmente 52 semanas (1 año).</p>
            </div>
            <div>
              <label className="block text-sm font-bold uppercase tracking-wider text-[#6B7A72] mb-2">Fecha de Inicio del Ciclo</label>
              <input data-testid="input-fecha-inicio-ciclo" type="date" required value={fechaInicioCiclo} onChange={(e) => setFechaInicioCiclo(e.target.value)} className="bg-[#F9F8F6] border border-[#E5E3DB] text-[#1C2420] rounded-xl px-4 py-3 w-full focus:outline-none focus:ring-2 focus:ring-[#1E3B2D]/20 focus:border-[#1E3B2D]" />
              <p className="text-xs text-[#6B7A72] mt-2">Determina desde qué fecha se cuentan las semanas del ciclo. Se usa para calcular pagos atrasados.</p>
            </div>
            {error && <div className="bg-[#FBEAE9] border border-[#9C3838] text-[#9C3838] rounded-xl px-4 py-3 text-sm">{error}</div>}
            {success && <div className="bg-[#EDF2EE] border border-[#2C5C38] text-[#2C5C38] rounded-xl px-4 py-3 text-sm">{success}</div>}
            <div className="flex gap-3">
              <button type="button" onClick={onClose} className="flex-1 bg-[#F9F8F6] text-[#1E3B2D] border border-[#E5E3DB] hover:bg-[#E5E3DB] rounded-xl px-6 py-3 font-bold">Cancelar</button>
              <button data-testid="submit-settings" type="submit" disabled={loading} className="flex-1 bg-[#1E3B2D] text-white hover:bg-[#2A4F3E] rounded-xl px-6 py-3 font-bold disabled:opacity-50">{loading ? 'Guardando...' : 'Guardar'}</button>
            </div>
          </form>
        )}
      </div>
    </div>
  );
};

export default SettingsModal;
