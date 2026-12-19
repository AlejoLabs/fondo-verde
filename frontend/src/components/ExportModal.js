import React, { useState } from 'react';
import { X, Download, FileText, Users, Receipt, Archive, AlertTriangle, ClipboardCheck } from 'lucide-react';
import { descargarPDF, errorDe } from '../utils/descargar';

const ExportModal = ({ onClose, anio }) => {
  const [loading, setLoading] = useState(null);
  const [error, setError] = useState('');

  const buttons = [
    { type: 'cierre', endpoint: '/admin/export/cierre', filename: `cierre_ciclo_${anio}.pdf`, label: `Cierre del ciclo ${anio}`, desc: 'Quién ya recibió, cuánto y cuándo, y a quién le falta', Icon: ClipboardCheck },
    { type: 'participants', endpoint: '/admin/export/participants', filename: `participantes_${anio}.pdf`, label: 'Listado de Participantes', desc: 'Con cuotas, ahorrado, ganancia y total a recibir', Icon: Users },
    { type: 'payments', endpoint: '/admin/export/payments', filename: `pagos_${anio}.pdf`, label: `Pagos del ciclo ${anio}`, desc: 'Detalle completo con fechas, montos y encargados', Icon: Receipt },
    { type: 'cycles', endpoint: '/admin/export/cycles', filename: `entregas_${anio}.pdf`, label: `Entregas de ${anio}`, desc: 'Lo que se le entregó a cada persona', Icon: Archive },
    { type: 'atrasados', endpoint: '/admin/export/atrasados', filename: `atrasados_${anio}.pdf`, label: 'Participantes Atrasados', desc: 'Lista actualizada de quiénes deben dinero', Icon: AlertTriangle },
  ];

  const handleDownload = async ({ type, endpoint, filename }) => {
    setLoading(type);
    setError('');
    try {
      await descargarPDF(endpoint, filename, { anio });
    } catch (err) {
      setError(await errorDe(err, 'Error al descargar el PDF'));
    } finally {
      setLoading(null);
    }
  };

  return (
    <div className="fixed inset-0 bg-black/50 flex items-center justify-center p-4 z-50" onClick={onClose}>
      <div className="bg-white border border-[#E5E3DB] rounded-2xl p-6 w-full max-w-md max-h-[90vh] overflow-y-auto" onClick={(e) => e.stopPropagation()} style={{ fontFamily: 'Manrope, sans-serif' }}>
        <div className="flex justify-between items-center mb-6">
          <div className="flex items-center gap-2">
            <FileText className="w-6 h-6 text-[#13294B]" />
            <h2 className="text-2xl font-bold text-[#13294B]" style={{ fontFamily: 'Georgia, serif' }}>Descargar PDF · {anio}</h2>
          </div>
          <button data-testid="close-export" onClick={onClose} className="text-[#5B6B84] hover:text-[#16213A]">
            <X className="w-6 h-6" />
          </button>
        </div>

        <p className="text-sm text-[#5B6B84] mb-5">Reportes del ciclo {anio} listos para imprimir o compartir.</p>
        {error && <div className="bg-[#FBEAE9] border border-[#9C3838] text-[#9C3838] rounded-xl px-4 py-3 text-sm mb-4">{error}</div>}

        <div className="space-y-3">
          {buttons.map((b) => {
            const { type, label, desc, Icon } = b;
            return (
              <button
                key={type}
                data-testid={`export-${type}`}
                onClick={() => handleDownload(b)}
                disabled={loading === type}
                className="w-full text-left p-4 bg-[#F9F8F6] hover:bg-[#E9EEF6] border border-[#E5E3DB] rounded-xl transition-all disabled:opacity-50 group"
              >
                <div className="flex items-center justify-between gap-3">
                  <div className="flex items-center gap-3 flex-1">
                    <div className="bg-white border border-[#E5E3DB] p-2 rounded-lg group-hover:bg-[#13294B] transition-all">
                      <Icon className="w-5 h-5 text-[#13294B] group-hover:text-white transition-all" />
                    </div>
                    <div className="flex-1">
                      <p className="font-bold text-[#16213A]">{label}</p>
                      <p className="text-xs text-[#5B6B84]">{desc}</p>
                    </div>
                  </div>
                  <Download className={`w-5 h-5 text-[#13294B] ${loading === type ? 'animate-pulse' : ''}`} />
                </div>
              </button>
            );
          })}
        </div>
      </div>
    </div>
  );
};

export default ExportModal;
