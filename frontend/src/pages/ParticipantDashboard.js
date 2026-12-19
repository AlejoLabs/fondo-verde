import React, { useState, useEffect } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import axios from 'axios';
import { TrendingUp, Calendar, DollarSign, LogOut, FileDown } from 'lucide-react';
import { formatCOP, formatDateShort, formatPct } from '../utils/format';
import { Sello } from '../components/Marca';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const ParticipantDashboard = () => {
  const location = useLocation();
  const navigate = useNavigate();
  const [participant, setParticipant] = useState(location.state?.participant || null);
  const [loading, setLoading] = useState(!participant);

  useEffect(() => {
    if (!participant) {
      navigate('/login');
    }
  }, [participant, navigate]);

  if (loading || !participant) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-[#F9F8F6]">
        <div className="text-lg font-medium text-[#5B6B84]">Cargando...</div>
      </div>
    );
  }

  const progressPercentage = participant.total_esperado > 0
    ? (participant.total_pagado / participant.total_esperado) * 100
    : 0;

  return (
    <div className="min-h-screen bg-[#F9F8F6] p-4 md:p-8" style={{ fontFamily: 'Manrope, sans-serif' }}>
      <div className="max-w-4xl mx-auto">
        <div className="flex justify-between items-center mb-8">
          <div className="flex items-center gap-4">
            <Sello size={56} className="hidden sm:block shrink-0" />
            <div>
            <p className="text-sm italic text-[#9C7A2E]" style={{ fontFamily: 'Georgia, serif' }}>Fondo de Ahorro{participant.anio ? ` · Ciclo ${participant.anio}` : ''}</p>
            <h1 className="text-3xl md:text-4xl font-bold text-[#13294B] mb-1" style={{ fontFamily: 'Georgia, serif' }}>
              Hola, {participant.nombre}
            </h1>
            <p className="text-sm font-medium text-[#5B6B84]">Cédula: {participant.cedula}</p>
            </div>
          </div>
          <button
            data-testid="logout-button"
            onClick={() => navigate('/login')}
            className="bg-[#F9F8F6] text-[#13294B] border border-[#E5E3DB] hover:bg-[#E5E3DB] rounded-xl px-4 py-2 font-bold transition-all"
          >
            <LogOut className="w-5 h-5" />
          </button>
        </div>

        <button
          data-testid="participant-download-pdf"
          onClick={async () => {
            try {
              const response = await axios.get(`${API}/participant/${participant.cedula}/pdf`, { responseType: 'blob' });
              const blob = new Blob([response.data], { type: 'application/pdf' });
              const url = URL.createObjectURL(blob);
              const a = document.createElement('a');
              a.href = url;
              a.download = `mi_estado_cuenta_${participant.cedula}${participant.anio ? `_${participant.anio}` : ''}.pdf`;
              a.click();
              URL.revokeObjectURL(url);
            } catch (err) {
              alert('Error al descargar PDF');
            }
          }}
          className="w-full mb-6 bg-[#E9EEF6] text-[#24508A] hover:bg-[#D6E0EF] border border-[#24508A]/20 rounded-xl px-6 py-3 font-bold transition-all flex items-center justify-center gap-2"
        >
          <FileDown className="w-5 h-5" />
          Descargar mi Estado de Cuenta (PDF)
        </button>

        {participant.estado === 'congelado' && (
          <div data-testid="aviso-congelado" className="bg-[#E3F0F7] border border-[#1F5F7A]/30 text-[#1F5F7A] rounded-xl px-4 py-3 mb-6 text-sm">
            <strong>Tu ahorro está congelado</strong> porque se dejaron de hacer los pagos semanales.
            Ya no se reciben más pagos y en la entrega recibirás tu ahorro más el {formatPct(participant.interes_rate)} de ganancia.
          </div>
        )}
        {participant.estado === 'retirado' && (
          <div className="bg-[#E4F2E8] border border-[#2E6B45]/30 text-[#2E6B45] rounded-xl px-4 py-3 mb-6 text-sm">
            Ya retiraste tu ahorro del ciclo {participant.anio} antes de la fecha de entrega: {formatCOP(participant.total_a_recibir || 0)}.
          </div>
        )}
        {participant.estado === 'entregado' && (
          <div data-testid="aviso-entregado" className="bg-[#E4F2E8] border border-[#2E6B45]/30 text-[#2E6B45] rounded-xl px-4 py-3 mb-6 text-sm">
            <strong>Ya recibiste tu ahorro del ciclo {participant.anio}:</strong> {formatCOP(participant.total_a_recibir || 0)}. ¡Gracias por ahorrar con nosotros!
          </div>
        )}

        <div className="bg-white border border-[#E5E3DB] rounded-2xl p-6 md:p-8 mb-6">
          <p className="text-xs font-bold uppercase tracking-wider text-[#5B6B84] mb-2">Tu Ahorro Actual</p>
          <h2 className="text-5xl md:text-6xl font-extrabold text-[#13294B] mb-6" style={{ fontFamily: 'Georgia, serif' }}>
            {formatCOP(participant.total_pagado || 0)}
          </h2>
          
          <div className="mb-4">
            <div className="flex justify-between text-sm font-medium text-[#5B6B84] mb-2">
              <span>Progreso</span>
              <span>{progressPercentage.toFixed(0)}%</span>
            </div>
            <div className="w-full bg-[#E5E3DB] rounded-full h-3 overflow-hidden">
              <div
                data-testid="progress-bar"
                className="bg-[#13294B] h-full rounded-full transition-all duration-500"
                style={{ width: `${Math.min(progressPercentage, 100)}%` }}
              />
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-4 mt-6">
            <div className="bg-[#E9EEF6] rounded-xl p-4">
              <div className="flex items-center gap-2 mb-2">
                <TrendingUp className="w-5 h-5 text-[#24508A]" />
                <p className="text-xs font-bold uppercase tracking-wider text-[#24508A]">Ganancia ({formatPct(participant.interes_rate)})</p>
              </div>
              <p data-testid="ganancia-value" className="text-2xl font-bold text-[#24508A]">
                {formatCOP(participant.ganancia_final || 0)}
              </p>
            </div>

            <div className="bg-[#FBF3E0] rounded-xl p-4">
              <div className="flex items-center gap-2 mb-2">
                <DollarSign className="w-5 h-5 text-[#8A6A1F]" />
                <p className="text-xs font-bold uppercase tracking-wider text-[#8A6A1F]">{participant.entregado ? 'Recibiste' : 'Total a Recibir'}</p>
              </div>
              <p data-testid="total-recibir-value" className="text-2xl font-bold text-[#8A6A1F]">
                {formatCOP(participant.total_a_recibir || 0)}
              </p>
            </div>

            <div className="bg-[#F9F8F6] border border-[#E5E3DB] rounded-xl p-4">
              <div className="flex items-center gap-2 mb-2">
                <Calendar className="w-5 h-5 text-[#5B6B84]" />
                <p className="text-xs font-bold uppercase tracking-wider text-[#5B6B84]">Cuota Semanal</p>
              </div>
              <p className="text-2xl font-bold text-[#16213A]">
                {formatCOP(participant.cuota_semanal || 0)}
              </p>
            </div>
          </div>
        </div>

        <div className="bg-white border border-[#E5E3DB] rounded-2xl p-6">
          <h3 className="text-xl font-bold text-[#16213A] mb-4" style={{ fontFamily: 'Georgia, serif' }}>
            Pagos del ciclo {participant.anio || 'actual'}
          </h3>
          
          {participant.payments && participant.payments.length > 0 ? (
            <div className="space-y-3">
              {participant.payments.map((payment) => {
                const semanas = payment.semanas_cubiertas || [];
                const esAbono = payment.es_abono_parcial;
                const semanasText = esAbono
                  ? `Abono parcial a semana ${semanas[0] || '?'}`
                  : semanas.length > 0
                  ? `Semana${semanas.length > 1 ? 's' : ''} ${semanas.join(', ')}`
                  : `Pago registrado`;
                return (
                  <div
                    key={payment._id}
                    data-testid={`payment-item-${payment._id}`}
                    className="flex justify-between items-center p-4 bg-[#F9F8F6] border border-[#E5E3DB] rounded-xl"
                  >
                    <div>
                      <p className="font-bold text-[#16213A]">{semanasText}</p>
                      <p className="text-sm text-[#5B6B84]">
                        {formatDateShort(payment.fecha)}
                      </p>
                    </div>
                    <p className="text-lg font-bold text-[#24508A]">{formatCOP(payment.monto)}</p>
                  </div>
                );
              })}
            </div>
          ) : (
            <p className="text-center text-[#5B6B84] py-8">No hay pagos registrados aún</p>
          )}
        </div>

        {participant.cycles && participant.cycles.length > 0 && (
          <div className="bg-white border border-[#E5E3DB] rounded-2xl p-6 mt-6">
            <h3 className="text-xl font-bold text-[#16213A] mb-4" style={{ fontFamily: 'Georgia, serif' }}>
              Mis Ciclos Anteriores ({participant.cycles.length})
            </h3>
            <div className="space-y-3">
              {participant.cycles.map((cycle) => (
                <div
                  key={cycle._id}
                  data-testid={`my-cycle-${cycle._id}`}
                  className="p-4 bg-[#E9EEF6] border border-[#24508A]/20 rounded-xl"
                >
                  <div className="flex justify-between items-start mb-2">
                    <div>
                      <p className="font-bold text-[#13294B]">Ciclo {cycle.anio || `#${cycle.ciclo_numero}`}</p>
                      <p className="text-xs text-[#5B6B84]">Recibido el {new Date(cycle.fecha_entrega).toLocaleDateString('es-CO')}</p>
                    </div>
                    <div className="text-right">
                      <p className="text-xs text-[#5B6B84]">Recibí</p>
                      <p className="text-lg font-bold text-[#24508A]">{formatCOP(cycle.monto_entregado)}</p>
                    </div>
                  </div>
                  <div className="grid grid-cols-2 gap-2 mt-3 pt-3 border-t border-[#24508A]/20">
                    <div>
                      <p className="text-xs text-[#5B6B84]">Ahorrado</p>
                      <p className="text-sm font-bold text-[#16213A]">{formatCOP(cycle.total_pagado)}</p>
                    </div>
                    <div>
                      <p className="text-xs text-[#5B6B84]">Ganancia{cycle.interes_rate_usado != null ? ` (${formatPct(cycle.interes_rate_usado)})` : ''}</p>
                      <p className="text-sm font-bold text-[#24508A]">{formatCOP(cycle.ganancia)}</p>
                    </div>
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
    </div>
  );
};

export default ParticipantDashboard;
