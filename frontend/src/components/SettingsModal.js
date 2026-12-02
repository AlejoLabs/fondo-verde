import React, { useState, useEffect, useCallback } from 'react';
import axios from 'axios';
import { X, Settings as SettingsIcon } from 'lucide-react';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const SettingsModal = ({ onClose }) => {
  const [settings, setSettings] = useState(null);
  const [interesRate, setInteresRate] = useState('');
  const [semanasCiclo, setSemanasCiclo] = useState('');
  const [fechaInicioCiclo, setFechaInicioCiclo] = useState('');
  const [tasaCongelado, setTasaCongelado] = useState('');
  const [semanasCongelar, setSemanasCongelar] = useState('');
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');
  const [loading, setLoading] = useState(false);

  const loadSettings = useCallback(async () => {
    try {
      const { data } = await axios.get(`${API}/admin/settings`);
      setSettings(data);
      setInteresRate((data.interes_rate * 100).toString());
      setSemanasCiclo(data.semanas_ciclo?.toString() || '45');
      setTasaCongelado(((data.tasa_congelado ?? 0.03) * 100).toString());
      setSemanasCongelar((data.semanas_congelar ?? 4).toString());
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
    const rateCongelado = parseFloat(tasaCongelado) / 100;
    if (isNaN(rateCongelado) || rateCongelado < 0 || rateCongelado > 1) {
      setError('La ganancia de los congelados debe estar entre 0% y 100%');
      return;
    }
    const semCongelar = parseInt(semanasCongelar);
    if (isNaN(semCongelar) || semCongelar < 1 || semCongelar > 52) {
      setError('Las semanas para congelar deben estar entre 1 y 52');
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
        tasa_congelado: rateCongelado,
        semanas_congelar: semCongelar,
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
            <SettingsIcon className="w-6 h-6 text-[#13294B]" />
            <h2 className="text-2xl font-bold text-[#13294B]" style={{ fontFamily: 'Georgia, serif' }}>Configuración</h2>
          </div>
          <button data-testid="close-settings" onClick={onClose} className="text-[#5B6B84] hover:text-[#16213A]">
            <X className="w-6 h-6" />
          </button>
        </div>

        {!settings ? (
          <p className="text-center text-[#5B6B84] py-8">Cargando...</p>
        ) : (
          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label className="block text-sm font-bold uppercase tracking-wider text-[#5B6B84] mb-2">Tasa de Ganancia Anual (%)</label>
              <input data-testid="input-interes-rate" type="number" step="0.01" min="0" max="100" required value={interesRate} onChange={(e) => setInteresRate(e.target.value)} className="bg-[#F9F8F6] border border-[#E5E3DB] text-[#16213A] rounded-xl px-4 py-3 w-full focus:outline-none focus:ring-2 focus:ring-[#13294B]/20 focus:border-[#13294B]" />
              <p className="text-xs text-[#5B6B84] mt-2">Ejemplo: 12 = 12%. Aplica a pagos del ciclo actual. Los ciclos ya entregados mantienen su tasa original.</p>
            </div>
            <div>
              <label className="block text-sm font-bold uppercase tracking-wider text-[#5B6B84] mb-2">Duración del Ciclo (semanas)</label>
              <input data-testid="input-semanas-ciclo" type="number" min="1" max="104" required value={semanasCiclo} onChange={(e) => setSemanasCiclo(e.target.value)} className="bg-[#F9F8F6] border border-[#E5E3DB] text-[#16213A] rounded-xl px-4 py-3 w-full focus:outline-none focus:ring-2 focus:ring-[#13294B]/20 focus:border-[#13294B]" />
              <p className="text-xs text-[#5B6B84] mt-2">Para 2027 son 45 semanas.</p>
            </div>
            <div>
              <label className="block text-sm font-bold uppercase tracking-wider text-[#5B6B84] mb-2">Fecha de Inicio del Ciclo</label>
              <input data-testid="input-fecha-inicio-ciclo" type="date" required value={fechaInicioCiclo} onChange={(e) => setFechaInicioCiclo(e.target.value)} className="bg-[#F9F8F6] border border-[#E5E3DB] text-[#16213A] rounded-xl px-4 py-3 w-full focus:outline-none focus:ring-2 focus:ring-[#13294B]/20 focus:border-[#13294B]" />
              <p className="text-xs text-[#5B6B84] mt-2">Determina desde qué fecha se cuentan las semanas del ciclo (2027: 4 de enero). Se usa para calcular pagos atrasados.</p>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-sm font-bold uppercase tracking-wider text-[#5B6B84] mb-2">Ganancia congelados (%)</label>
                <input data-testid="input-tasa-congelado" type="number" step="0.01" min="0" max="100" required value={tasaCongelado} onChange={(e) => setTasaCongelado(e.target.value)} className="bg-[#F9F8F6] border border-[#E5E3DB] text-[#16213A] rounded-xl px-4 py-3 w-full focus:outline-none focus:ring-2 focus:ring-[#13294B]/20 focus:border-[#13294B]" />
              </div>
              <div>
                <label className="block text-sm font-bold uppercase tracking-wider text-[#5B6B84] mb-2">Avisar desde (semanas)</label>
                <input data-testid="input-semanas-congelar" type="number" min="1" max="52" required value={semanasCongelar} onChange={(e) => setSemanasCongelar(e.target.value)} className="bg-[#F9F8F6] border border-[#E5E3DB] text-[#16213A] rounded-xl px-4 py-3 w-full focus:outline-none focus:ring-2 focus:ring-[#13294B]/20 focus:border-[#13294B]" />
              </div>
            </div>
            <p className="text-xs text-[#5B6B84] -mt-2">Desde esas semanas de atraso el sistema te avisa que puedes congelarlo (gana el 3%). Congelar no es automático: lo decides tú.</p>
            {error && <div className="bg-[#FBEAE9] border border-[#9C3838] text-[#9C3838] rounded-xl px-4 py-3 text-sm">{error}</div>}
            {success && <div className="bg-[#E9EEF6] border border-[#24508A] text-[#24508A] rounded-xl px-4 py-3 text-sm">{success}</div>}
            <div className="flex gap-3">
              <button type="button" onClick={onClose} className="flex-1 bg-[#F9F8F6] text-[#13294B] border border-[#E5E3DB] hover:bg-[#E5E3DB] rounded-xl px-6 py-3 font-bold">Cancelar</button>
              <button data-testid="submit-settings" type="submit" disabled={loading} className="flex-1 bg-[#13294B] text-white hover:bg-[#1E3A66] rounded-xl px-6 py-3 font-bold disabled:opacity-50">{loading ? 'Guardando...' : 'Guardar'}</button>
            </div>
          </form>
        )}
      </div>
    </div>
  );
};

export default SettingsModal;
