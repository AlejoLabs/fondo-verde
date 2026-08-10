import React, { useState, useEffect, useCallback } from 'react';
import axios from 'axios';
import { X, FileText, Download } from 'lucide-react';
import { formatCOP } from '../utils/format';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const MONTHS = [
  'Enero', 'Febrero', 'Marzo', 'Abril', 'Mayo', 'Junio',
  'Julio', 'Agosto', 'Septiembre', 'Octubre', 'Noviembre', 'Diciembre'
];

const MonthlyReportModal = ({ onClose }) => {
  const now = new Date();
  const [year, setYear] = useState(now.getFullYear());
  const [month, setMonth] = useState(now.getMonth() + 1);
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await axios.get(`${API}/admin/reports/monthly`, { params: { year, month } });
      setData(res.data);
    } catch (err) {
      console.error(err);
    } finally {
      setLoading(false);
    }
  }, [year, month]);

  useEffect(() => {
    load();
  }, [load]);

  const downloadPDF = async () => {
    try {
      const response = await axios.get(`${API}/admin/export/monthly`, {
        params: { year, month },
        responseType: 'blob'
      });
      const blob = new Blob([response.data], { type: 'application/pdf' });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `reporte-${year}-${month.toString().padStart(2, '0')}.pdf`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      alert('Error al descargar PDF');
    }
  };

  const years = [];
  for (let y = now.getFullYear(); y >= now.getFullYear() - 3; y--) years.push(y);

  return (
    <div className="fixed inset-0 bg-black/50 flex items-center justify-center p-4 z-50" onClick={onClose}>
      <div className="bg-white border border-[#E5E3DB] rounded-2xl p-6 w-full max-w-2xl max-h-[90vh] overflow-y-auto" onClick={(e) => e.stopPropagation()} style={{ fontFamily: 'Manrope, sans-serif' }}>
        <div className="flex justify-between items-center mb-6">
          <div className="flex items-center gap-2">
            <FileText className="w-6 h-6 text-[#1E3B2D]" />
            <h2 className="text-2xl font-bold text-[#1E3B2D]" style={{ fontFamily: 'Cabinet Grotesk, sans-serif' }}>Reporte Mensual</h2>
          </div>
          <button data-testid="close-report" onClick={onClose} className="text-[#6B7A72] hover:text-[#1C2420]">
            <X className="w-6 h-6" />
          </button>
        </div>

        <div className="grid grid-cols-2 gap-3 mb-4">
          <select data-testid="report-month" value={month} onChange={(e) => setMonth(parseInt(e.target.value))} className="bg-[#F9F8F6] border border-[#E5E3DB] text-[#1C2420] rounded-xl px-4 py-3 w-full">
            {MONTHS.map((m, i) => <option key={i + 1} value={i + 1}>{m}</option>)}
          </select>
          <select data-testid="report-year" value={year} onChange={(e) => setYear(parseInt(e.target.value))} className="bg-[#F9F8F6] border border-[#E5E3DB] text-[#1C2420] rounded-xl px-4 py-3 w-full">
            {years.map(y => <option key={y} value={y}>{y}</option>)}
          </select>
        </div>

        {loading ? (
          <p className="text-center text-[#6B7A72] py-8">Generando reporte...</p>
        ) : !data ? (
          <p className="text-center text-[#6B7A72] py-8">Sin datos</p>
        ) : (
          <>
            <div className="grid grid-cols-2 md:grid-cols-4 gap-3 mb-5">
              <div className="bg-[#EDF2EE] rounded-xl p-3">
                <p className="text-xs text-[#2C5C38] font-bold uppercase">Pagos</p>
                <p className="text-xl font-extrabold text-[#2C5C38]">{data.num_pagos}</p>
              </div>
              <div className="bg-[#F9F8F6] border border-[#E5E3DB] rounded-xl p-3">
                <p className="text-xs text-[#6B7A72] font-bold uppercase">Participantes</p>
                <p className="text-xl font-extrabold text-[#1C2420]">{data.participantes_que_pagaron}</p>
              </div>
              <div className="bg-[#EDF2EE] rounded-xl p-3 col-span-2">
                <p className="text-xs text-[#2C5C38] font-bold uppercase">Total Recaudado</p>
                <p className="text-xl font-extrabold text-[#2C5C38]">{formatCOP(data.total_recaudado)}</p>
              </div>
              {data.entregas_realizadas > 0 && (
                <div className="bg-[#FFF4E5] rounded-xl p-3 col-span-2 md:col-span-4">
                  <p className="text-xs text-[#8C501C] font-bold uppercase">Entregado este mes</p>
                  <p className="text-xl font-extrabold text-[#8C501C]">{data.entregas_realizadas} entrega{data.entregas_realizadas > 1 ? 's' : ''} - {formatCOP(data.total_entregado)}</p>
                </div>
              )}
            </div>

            {data.encargados_resumen && data.encargados_resumen.length > 0 && (
              <div className="mb-5">
                <h3 className="text-sm font-bold uppercase tracking-wider text-[#6B7A72] mb-2">Recaudación por Encargado</h3>
                <div className="space-y-2">
                  {data.encargados_resumen.map((e) => (
                    <div key={e.nombre} className="flex justify-between items-center p-3 bg-[#F9F8F6] border border-[#E5E3DB] rounded-xl">
                      <span className="font-medium text-[#1C2420]">{e.nombre}</span>
                      <span className="font-bold text-[#2C5C38]">{formatCOP(e.monto_recaudado)}</span>
                    </div>
                  ))}
                </div>
              </div>
            )}

            <button data-testid="download-report" onClick={downloadPDF} className="w-full bg-[#1E3B2D] text-white hover:bg-[#2A4F3E] rounded-xl px-6 py-3 font-bold flex items-center justify-center gap-2 mb-4">
              <Download className="w-5 h-5" />
              Descargar PDF del Reporte
            </button>

            {data.pagos_detalle && data.pagos_detalle.length > 0 && (
              <div>
                <h3 className="text-sm font-bold uppercase tracking-wider text-[#6B7A72] mb-2">Detalle ({data.pagos_detalle.length} pagos)</h3>
                <div className="space-y-1 max-h-64 overflow-y-auto">
                  {data.pagos_detalle.map((p, i) => (
                    <div key={`${p.cedula}-${p.fecha}-${i}`} className="flex justify-between items-center p-2 bg-[#F9F8F6] border border-[#E5E3DB] rounded-lg text-sm">
                      <div className="flex-1 min-w-0">
                        <p className="font-medium text-[#1C2420] truncate">{p.participante}</p>
                        <p className="text-xs text-[#6B7A72]">{new Date(p.fecha).toLocaleDateString('es-CO')} · {p.encargado}</p>
                      </div>
                      <p className="font-bold text-[#2C5C38] ml-2">{formatCOP(p.monto)}</p>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </>
        )}
      </div>
    </div>
  );
};

export default MonthlyReportModal;
