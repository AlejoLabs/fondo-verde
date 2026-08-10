import React, { useState, useEffect, useCallback } from 'react';
import axios from 'axios';
import { X, ScrollText } from 'lucide-react';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const ACTION_LABELS = {
  create: { label: 'Creó', color: 'bg-[#EDF2EE] text-[#2C5C38]' },
  update: { label: 'Editó', color: 'bg-[#FFF4E5] text-[#8C501C]' },
  delete: { label: 'Eliminó', color: 'bg-[#FBEAE9] text-[#9C3838]' },
  deliver: { label: 'Entregó', color: 'bg-[#FFF4E5] text-[#8C501C]' }
};

const ENTITY_LABELS = {
  participant: 'Participante',
  payment: 'Pago',
  staff: 'Staff',
  staff_password: 'Contraseña Staff',
  cycle: 'Ciclo',
  settings: 'Configuración'
};

const AuditLogsModal = ({ onClose }) => {
  const [logs, setLogs] = useState([]);
  const [loading, setLoading] = useState(true);
  const [filter, setFilter] = useState('');

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const params = {};
      if (filter) params.entity_type = filter;
      const { data } = await axios.get(`${API}/admin/audit-logs`, { params });
      setLogs(data);
    } catch (err) {
      console.error(err);
    } finally {
      setLoading(false);
    }
  }, [filter]);

  useEffect(() => {
    load();
  }, [load]);

  const renderDetails = (log) => {
    const d = log.details || {};
    if (log.entity_type === 'participant' && log.action === 'create') {
      return `${d.nombre || ''} (cédula ${d.cedula || ''})`;
    }
    if (log.entity_type === 'participant' && log.action === 'delete') {
      return `${d.nombre || ''} (${d.pagos_eliminados || 0} pagos eliminados)`;
    }
    if (log.entity_type === 'participant' && log.action === 'update') {
      const changes = d.changes || {};
      return Object.keys(changes).map(k => `${k}: ${changes[k]}`).join(', ');
    }
    if (log.entity_type === 'payment' && log.action === 'create') {
      return `${d.participante_nombre || ''} - $${(d.monto || 0).toLocaleString('es-CO')}`;
    }
    if (log.entity_type === 'payment' && log.action === 'delete') {
      return `Monto: $${(d.monto || 0).toLocaleString('es-CO')}`;
    }
    if (log.entity_type === 'payment' && log.action === 'update') {
      return `Anterior: $${(d.monto_anterior || 0).toLocaleString('es-CO')}`;
    }
    if (log.entity_type === 'cycle' && log.action === 'deliver') {
      return `${d.participante_nombre || ''} - Ciclo #${d.ciclo_numero || 1} - Entregado: $${(d.monto_entregado || 0).toLocaleString('es-CO')}`;
    }
    if (log.entity_type === 'staff') {
      return `${d.email || d.name || ''}`;
    }
    if (log.entity_type === 'settings') {
      const nv = d.new_values || {};
      return Object.keys(nv).map(k => `${k}=${nv[k]}`).join(', ');
    }
    return JSON.stringify(d);
  };

  return (
    <div className="fixed inset-0 bg-black/50 flex items-center justify-center p-4 z-50" onClick={onClose}>
      <div className="bg-white border border-[#E5E3DB] rounded-2xl p-6 w-full max-w-3xl max-h-[90vh] overflow-y-auto" onClick={(e) => e.stopPropagation()} style={{ fontFamily: 'Manrope, sans-serif' }}>
        <div className="flex justify-between items-center mb-6">
          <div className="flex items-center gap-2">
            <ScrollText className="w-6 h-6 text-[#1E3B2D]" />
            <h2 className="text-2xl font-bold text-[#1E3B2D]" style={{ fontFamily: 'Cabinet Grotesk, sans-serif' }}>Auditoría</h2>
          </div>
          <button data-testid="close-audit" onClick={onClose} className="text-[#6B7A72] hover:text-[#1C2420]">
            <X className="w-6 h-6" />
          </button>
        </div>

        <div className="flex gap-2 mb-4 flex-wrap">
          {['', 'participant', 'payment', 'cycle', 'staff', 'settings'].map((f) => (
            <button
              key={f}
              data-testid={`audit-filter-${f || 'all'}`}
              onClick={() => setFilter(f)}
              className={`px-3 py-1 rounded-full text-xs font-bold transition-all ${filter === f ? 'bg-[#1E3B2D] text-white' : 'bg-[#F9F8F6] text-[#1E3B2D] border border-[#E5E3DB]'}`}
            >
              {f === '' ? 'Todo' : ENTITY_LABELS[f] || f}
            </button>
          ))}
        </div>

        {loading ? (
          <p className="text-center text-[#6B7A72] py-8">Cargando...</p>
        ) : logs.length === 0 ? (
          <p className="text-center text-[#6B7A72] py-8">No hay registros de auditoría aún</p>
        ) : (
          <div className="space-y-2">
            {logs.map((log) => {
              const action = ACTION_LABELS[log.action] || { label: log.action, color: 'bg-[#F9F8F6] text-[#1C2420]' };
              return (
                <div key={log._id} data-testid={`audit-${log._id}`} className="p-3 bg-[#F9F8F6] border border-[#E5E3DB] rounded-xl">
                  <div className="flex justify-between items-start gap-2 mb-1 flex-wrap">
                    <div className="flex items-center gap-2 flex-wrap">
                      <span className={`px-2 py-0.5 rounded-full text-xs font-bold ${action.color}`}>
                        {action.label}
                      </span>
                      <span className="text-sm font-bold text-[#1C2420]">{ENTITY_LABELS[log.entity_type] || log.entity_type}</span>
                    </div>
                    <span className="text-xs text-[#6B7A72]">
                      {new Date(log.timestamp).toLocaleString('es-CO')}
                    </span>
                  </div>
                  <p className="text-sm text-[#1C2420]">{renderDetails(log)}</p>
                  <p className="text-xs text-[#6B7A72] mt-1">Por: {log.user_name}</p>
                </div>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
};

export default AuditLogsModal;
