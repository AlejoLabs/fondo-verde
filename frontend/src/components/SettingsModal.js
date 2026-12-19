import React, { useState, useEffect, useCallback } from 'react';
import axios from 'axios';
import { X, Settings as SettingsIcon, CalendarPlus } from 'lucide-react';
import { errorDe } from '../utils/descargar';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const inputCls = 'bg-[#F9F8F6] border border-[#E5E3DB] text-[#16213A] rounded-xl px-4 py-3 w-full focus:outline-none focus:ring-2 focus:ring-[#13294B]/20 focus:border-[#13294B]';
const labelCls = 'block text-sm font-bold uppercase tracking-wider text-[#5B6B84] mb-2';

// Primer lunes del año (YYYY-MM-DD), fecha sugerida de inicio de un ciclo
const primerLunes = (anio) => {
  const d = new Date(anio, 0, 1);
  while (d.getDay() !== 1) d.setDate(d.getDate() + 1);
  return `${anio}-01-${String(d.getDate()).padStart(2, '0')}`;
};

// Valida los campos comunes; devuelve [error, valores]
const validar = ({ interesRate, semanasCiclo, fechaInicio, tasaCongelado, semanasCongelar }) => {
  const rate = parseFloat(interesRate) / 100;
  if (isNaN(rate) || rate < 0 || rate > 1) return ['La tasa debe estar entre 0% y 100%'];
  const semanas = parseInt(semanasCiclo, 10);
  if (isNaN(semanas) || semanas < 1 || semanas > 104) return ['Las semanas deben estar entre 1 y 104'];
  const rateCongelado = parseFloat(tasaCongelado) / 100;
  if (isNaN(rateCongelado) || rateCongelado < 0 || rateCongelado > 1) return ['La ganancia de los congelados debe estar entre 0% y 100%'];
  const semCongelar = parseInt(semanasCongelar, 10);
  if (isNaN(semCongelar) || semCongelar < 1 || semCongelar > 52) return ['Las semanas para avisar deben estar entre 1 y 52'];
  if (!/^\d{4}-\d{2}-\d{2}$/.test(fechaInicio)) return ['Fecha inválida. Usa el selector.'];
  return [null, { interes_rate: rate, semanas_ciclo: semanas, fecha_inicio_ciclo: fechaInicio, tasa_congelado: rateCongelado, semanas_congelar: semCongelar }];
};

const CamposCiclo = ({ v, set, prefijo = '' }) => (
  <>
    <div>
      <label className={labelCls}>Tasa de Ganancia (%)</label>
      <input data-testid={`${prefijo}input-interes-rate`} type="number" step="0.01" min="0" max="100" required value={v.interesRate} onChange={(e) => set({ ...v, interesRate: e.target.value })} className={inputCls} />
      <p className="text-xs text-[#5B6B84] mt-2">Ejemplo: 12 = 12%. Las entregas ya registradas mantienen la tasa con la que se hicieron.</p>
    </div>
    <div className="grid grid-cols-2 gap-3">
      <div>
        <label className={labelCls}>Semanas</label>
        <input data-testid={`${prefijo}input-semanas-ciclo`} type="number" min="1" max="104" required value={v.semanasCiclo} onChange={(e) => set({ ...v, semanasCiclo: e.target.value })} className={inputCls} />
      </div>
      <div>
        <label className={labelCls}>Inicia</label>
        <input data-testid={`${prefijo}input-fecha-inicio-ciclo`} type="date" required value={v.fechaInicio} onChange={(e) => set({ ...v, fechaInicio: e.target.value })} className={inputCls} />
      </div>
    </div>
    <p className="text-xs text-[#5B6B84] -mt-2">Desde esa fecha se cuentan las semanas para saber quién va atrasado.</p>
    <div className="grid grid-cols-2 gap-3">
      <div>
        <label className={labelCls}>Ganancia congelados (%)</label>
        <input data-testid={`${prefijo}input-tasa-congelado`} type="number" step="0.01" min="0" max="100" required value={v.tasaCongelado} onChange={(e) => set({ ...v, tasaCongelado: e.target.value })} className={inputCls} />
      </div>
      <div>
        <label className={labelCls}>Avisar desde (semanas)</label>
        <input data-testid={`${prefijo}input-semanas-congelar`} type="number" min="1" max="52" required value={v.semanasCongelar} onChange={(e) => set({ ...v, semanasCongelar: e.target.value })} className={inputCls} />
      </div>
    </div>
    <p className="text-xs text-[#5B6B84] -mt-2">Desde esas semanas de atraso el sistema te avisa que puedes congelarlo. Congelar no es automático: lo decides tú.</p>
  </>
);

const SettingsModal = ({ onClose, anio, onCicloCreado, modoNuevo = false }) => {
  const [cfg, setCfg] = useState(null);
  const [valores, setValores] = useState(null);
  const [nuevo, setNuevo] = useState(null);
  const [copiar, setCopiar] = useState(true);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');
  const [loading, setLoading] = useState(false);

  const cargar = useCallback(async () => {
    try {
      const { data } = await axios.get(`${API}/admin/settings`, { params: { anio } });
      setCfg(data);
      const v = {
        interesRate: String(Math.round(data.interes_rate * 10000) / 100),
        semanasCiclo: String(data.semanas_ciclo ?? 45),
        fechaInicio: data.fecha_inicio_ciclo || primerLunes(data.anio),
        tasaCongelado: String(Math.round((data.tasa_congelado ?? 0.03) * 10000) / 100),
        semanasCongelar: String(data.semanas_congelar ?? 4),
      };
      setValores(v);
      if (modoNuevo) {
        const siguiente = (data.ciclo_actual || new Date().getFullYear()) + 1;
        setNuevo({ ...v, anio: String(siguiente), semanasCiclo: '45', fechaInicio: primerLunes(siguiente) });
      }
    } catch (err) {
      setError('Error al cargar configuración');
    }
  }, [anio, modoNuevo]);

  useEffect(() => {
    cargar();
  }, [cargar]);

  const guardar = async (e) => {
    e.preventDefault();
    setError('');
    setSuccess('');
    const [err, datos] = validar(valores);
    if (err) return setError(err);
    setLoading(true);
    try {
      await axios.put(`${API}/admin/settings`, { ...datos, anio: cfg.anio });
      setSuccess(`Configuración del ciclo ${cfg.anio} guardada`);
      setTimeout(() => onClose(), 1200);
    } catch (e2) {
      setError(await errorDe(e2, 'Error al guardar'));
    } finally {
      setLoading(false);
    }
  };

  const abrirNuevo = () => {
    const siguiente = (cfg?.ciclo_actual || new Date().getFullYear()) + 1;
    setError('');
    setSuccess('');
    setNuevo({ ...valores, anio: String(siguiente), semanasCiclo: '45', fechaInicio: primerLunes(siguiente) });
  };

  const crearCiclo = async (e) => {
    e.preventDefault();
    setError('');
    const anioNuevo = parseInt(nuevo.anio, 10);
    if (isNaN(anioNuevo) || anioNuevo < 2000 || anioNuevo > 2100) return setError('Escribe un año válido');
    const [err, datos] = validar(nuevo);
    if (err) return setError(err);
    setLoading(true);
    try {
      const { data } = await axios.post(`${API}/admin/ciclos`, { ...datos, anio: anioNuevo, copiar_participantes: copiar });
      setSuccess(`Ciclo ${anioNuevo} iniciado${copiar ? ` con ${data.inscritos} participantes` : ''}. Todo arranca en 0.`);
      setTimeout(() => (onCicloCreado ? onCicloCreado(anioNuevo) : onClose()), 1500);
    } catch (e2) {
      setError(await errorDe(e2, 'No se pudo iniciar el ciclo'));
    } finally {
      setLoading(false);
    }
  };

  const esActual = cfg && cfg.anio === cfg.ciclo_actual;

  return (
    <div className="fixed inset-0 bg-black/50 flex items-center justify-center p-4 z-50" onClick={onClose}>
      <div className="bg-white border border-[#E5E3DB] rounded-2xl p-6 w-full max-w-md max-h-[90vh] overflow-y-auto" onClick={(e) => e.stopPropagation()} style={{ fontFamily: 'Manrope, sans-serif' }}>
        <div className="flex justify-between items-center mb-6">
          <div className="flex items-center gap-2">
            {nuevo ? <CalendarPlus className="w-6 h-6 text-[#13294B]" /> : <SettingsIcon className="w-6 h-6 text-[#13294B]" />}
            <h2 className="text-2xl font-bold text-[#13294B]" style={{ fontFamily: 'Georgia, serif' }}>
              {nuevo ? 'Iniciar nuevo ciclo' : `Ciclo ${cfg?.anio || ''}`}
            </h2>
          </div>
          <button data-testid="close-settings" onClick={onClose} className="text-[#5B6B84] hover:text-[#16213A]">
            <X className="w-6 h-6" />
          </button>
        </div>

        {!cfg || !valores ? (
          <p className="text-center text-[#5B6B84] py-8">{error || 'Cargando...'}</p>
        ) : nuevo ? (
          <form onSubmit={crearCiclo} className="space-y-4">
            <div className="bg-[#E9EEF6] border border-[#24508A]/30 rounded-xl p-3 text-xs text-[#24508A]">
              El ciclo nuevo pasa a ser el actual y todo arranca en 0. El ciclo {cfg.ciclo_actual} no se borra: lo puedes
              seguir viendo en el selector de año, con quién falta por pagar o por recibir.
            </div>
            <div>
              <label className={labelCls}>Año del ciclo</label>
              <input data-testid="nuevo-anio" type="number" min="2000" max="2100" required value={nuevo.anio}
                onChange={(e) => {
                  const a = e.target.value;
                  setNuevo({ ...nuevo, anio: a, fechaInicio: /^\d{4}$/.test(a) ? primerLunes(parseInt(a, 10)) : nuevo.fechaInicio });
                }}
                className={inputCls} />
            </div>
            <CamposCiclo v={nuevo} set={setNuevo} prefijo="nuevo-" />
            <label className="flex gap-3 items-start p-3 rounded-xl border border-[#E5E3DB] cursor-pointer">
              <input data-testid="nuevo-copiar" type="checkbox" checked={copiar} onChange={(e) => setCopiar(e.target.checked)} className="mt-1 w-4 h-4 accent-[#13294B]" />
              <span className="text-sm text-[#16213A]">
                Inscribir a los participantes de {cfg.ciclo_actual} con la misma cuota
                <span className="block text-xs text-[#5B6B84]">Después puedes cambiarle la cuota a quien quiera dar más o menos (antes de su primer pago), o quitar del ciclo a quien no siga.</span>
              </span>
            </label>
            {error && <div className="bg-[#FBEAE9] border border-[#9C3838] text-[#9C3838] rounded-xl px-4 py-3 text-sm">{error}</div>}
            {success && <div className="bg-[#E9EEF6] border border-[#24508A] text-[#24508A] rounded-xl px-4 py-3 text-sm">{success}</div>}
            <div className="flex gap-3">
              <button type="button" onClick={() => { setNuevo(null); setError(''); }} className="flex-1 bg-[#F9F8F6] text-[#13294B] border border-[#E5E3DB] hover:bg-[#E5E3DB] rounded-xl px-6 py-3 font-bold">Volver</button>
              <button data-testid="crear-ciclo" type="submit" disabled={loading || !!success} className="flex-1 bg-[#13294B] text-white hover:bg-[#1E3A66] rounded-xl px-6 py-3 font-bold disabled:opacity-50">{loading ? 'Creando...' : `Iniciar ${nuevo.anio}`}</button>
            </div>
          </form>
        ) : (
          <form onSubmit={guardar} className="space-y-4">
            {!esActual && (
              <div className="bg-[#FBF3E0] border border-[#8A6A1F]/30 rounded-xl p-3 text-xs text-[#8A6A1F]">
                Estás cambiando un ciclo anterior ({cfg.anio}). El ciclo actual es {cfg.ciclo_actual}.
              </div>
            )}
            <CamposCiclo v={valores} set={setValores} />
            {error && <div className="bg-[#FBEAE9] border border-[#9C3838] text-[#9C3838] rounded-xl px-4 py-3 text-sm">{error}</div>}
            {success && <div className="bg-[#E9EEF6] border border-[#24508A] text-[#24508A] rounded-xl px-4 py-3 text-sm">{success}</div>}
            <div className="flex gap-3">
              <button type="button" onClick={onClose} className="flex-1 bg-[#F9F8F6] text-[#13294B] border border-[#E5E3DB] hover:bg-[#E5E3DB] rounded-xl px-6 py-3 font-bold">Cancelar</button>
              <button data-testid="submit-settings" type="submit" disabled={loading} className="flex-1 bg-[#13294B] text-white hover:bg-[#1E3A66] rounded-xl px-6 py-3 font-bold disabled:opacity-50">{loading ? 'Guardando...' : 'Guardar'}</button>
            </div>
            {esActual && (
              <button data-testid="btn-nuevo-ciclo" type="button" onClick={abrirNuevo} className="w-full mt-2 bg-white text-[#9C7A2E] border border-[#9C7A2E]/50 hover:bg-[#FBF3E0] rounded-xl px-6 py-3 font-bold flex items-center justify-center gap-2">
                <CalendarPlus className="w-5 h-5" /> Iniciar ciclo {cfg.ciclo_actual + 1}
              </button>
            )}
          </form>
        )}
      </div>
    </div>
  );
};

export default SettingsModal;
