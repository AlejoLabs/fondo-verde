import React, { useState } from 'react';
import axios from 'axios';
import { X, Download, FileText, Users, Receipt, Archive, AlertTriangle } from 'lucide-react';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const downloadPDF = async (endpoint, filename) => {
  const response = await axios.get(`${API}${endpoint}`, { responseType: 'blob' });
  const blob = new Blob([response.data], { type: 'application/pdf' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
};

const ExportModal = ({ onClose }) => {
  const [loading, setLoading] = useState(null);

  const handleDownload = async (type) => {
    setLoading(type);
    try {
      const map = {
        participants: { endpoint: '/admin/export/participants', filename: 'participantes.pdf' },
        payments: { endpoint: '/admin/export/payments', filename: 'pagos.pdf' },
        cycles: { endpoint: '/admin/export/cycles', filename: 'historial_entregas.pdf' },
        atrasados: { endpoint: '/admin/export/atrasados', filename: 'atrasados.pdf' }
      };
      const { endpoint, filename } = map[type];
      await downloadPDF(endpoint, filename);
    } catch (err) {
      alert('Error al descargar el PDF');
    } finally {
      setLoading(null);
    }
  };

  const buttons = [
    { type: 'participants', label: 'Listado de Participantes', desc: 'Con cuotas, ahorrado, ganancia y total a recibir', Icon: Users },
    { type: 'payments', label: 'Pagos del Ciclo Actual', desc: 'Detalle completo con fechas, montos y encargados', Icon: Receipt },
    { type: 'cycles', label: 'Historial de Entregas', desc: 'Ciclos anteriores con totales entregados', Icon: Archive },
    { type: 'atrasados', label: 'Participantes Atrasados', desc: 'Lista actualizada de quiénes deben dinero', Icon: AlertTriangle }
  ];

  return (
    <div className="fixed inset-0 bg-black/50 flex items-center justify-center p-4 z-50" onClick={onClose}>
      <div className="bg-white border border-[#E5E3DB] rounded-2xl p-6 w-full max-w-md max-h-[90vh] overflow-y-auto" onClick={(e) => e.stopPropagation()} style={{ fontFamily: 'Manrope, sans-serif' }}>
        <div className="flex justify-between items-center mb-6">
          <div className="flex items-center gap-2">
            <FileText className="w-6 h-6 text-[#13294B]" />
            <h2 className="text-2xl font-bold text-[#13294B]" style={{ fontFamily: 'Georgia, serif' }}>Descargar PDF</h2>
          </div>
          <button data-testid="close-export" onClick={onClose} className="text-[#5B6B84] hover:text-[#16213A]">
            <X className="w-6 h-6" />
          </button>
        </div>

        <p className="text-sm text-[#5B6B84] mb-5">Reportes profesionales en PDF listos para imprimir o compartir.</p>

        <div className="space-y-3">
          {buttons.map(({ type, label, desc, Icon }) => (
            <button
              key={type}
              data-testid={`export-${type}`}
              onClick={() => handleDownload(type)}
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
          ))}
        </div>
      </div>
    </div>
  );
};

export default ExportModal;
