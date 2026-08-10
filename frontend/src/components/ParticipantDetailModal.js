import React, { useState, useEffect, useCallback } from 'react';
import axios from 'axios';
import { X, Trash2, Edit2, UserX, DollarSign, Archive, UserCog, FileDown } from 'lucide-react';
import { useAuth } from '../contexts/AuthContext';
import ConfirmDialog from './ConfirmDialog';
import EditPaymentModal from './EditPaymentModal';
import EditParticipantModal from './EditParticipantModal';
import { formatCOP, formatDate } from '../utils/format';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const ParticipantDetailModal = ({ participantId, onClose, onUpdate }) => {
  const { user } = useAuth();
  const [participant, setParticipant] = useState(null);
  const [loading, setLoading] = useState(true);
  const [showMarkDelivered, setShowMarkDelivered] = useState(false);
  const [confirmTextDelivery, setConfirmTextDelivery] = useState('');
  const [paymentToDelete, setPaymentToDelete] = useState(null);
  const [paymentToEdit, setPaymentToEdit] = useState(null);
  const [showDeleteParticipant, setShowDeleteParticipant] = useState(false);
  const [showEditParticipant, setShowEditParticipant] = useState(false);
  const [error, setError] = useState('');

  const loadParticipant = useCallback(async () => {
    try {
      const { data } = await axios.get(`${API}/admin/participants/${participantId}`);
      setParticipant(data);
    } catch (error) {
      console.error('Error loading participant:', error);
      setError('Error al cargar participante');
    } finally {
      setLoading(false);
    }
  }, [participantId]);

  useEffect(() => {
    loadParticipant();
  }, [loadParticipant]);

  const handleDeletePayment = async () => {
    if (!paymentToDelete) return;
    try {
      await axios.delete(`${API}/admin/payments/${paymentToDelete._id}`);
      setPaymentToDelete(null);
      await loadParticipant();
      onUpdate();
    } catch (err) {
      setError(err.response?.data?.detail || 'Error al eliminar pago');
      setPaymentToDelete(null);
    }
  };

  const handleDeleteParticipant = async () => {
    try {
      await axios.delete(`${API}/admin/participants/${participantId}`);
      setShowDeleteParticipant(false);
      onUpdate();
      onClose();
    } catch (err) {
      setError(err.response?.data?.detail || 'Error al eliminar participante');
      setShowDeleteParticipant(false);
    }
  };

  const handleMarkDelivered = async () => {
    if (!participant) return;
    try {
      await axios.post(`${API}/admin/mark-delivered`, {
        participante_id: participantId,
        monto_entregado: participant.total_a_recibir
      });
      await loadParticipant();
      onUpdate();
      setShowMarkDelivered(false);
      setConfirmTextDelivery('');
    } catch (err) {
      setError(err.response?.data?.detail || 'Error al marcar como entregado');
      setShowMarkDelivered(false);
    }
  };

  if (loading) {
    return (
      <div className="fixed inset-0 bg-black/50 flex items-center justify-center p-4 z-50">
        <div className="bg-white border border-[#E5E3DB] rounded-2xl p-8">
          <p className="text-[#6B7A72]">Cargando...</p>
        </div>
      </div>
    );
  }

  if (!participant) return null;

  return (
    <div className="fixed inset-0 bg-black/50 flex items-center justify-center p-4 z-50" onClick={onClose}>
      <div
        className="bg-white border border-[#E5E3DB] rounded-2xl p-6 w-full max-w-3xl max-h-[90vh] overflow-y-auto"
        onClick={(e) => e.stopPropagation()}
        style={{ fontFamily: 'Manrope, sans-serif' }}
      >
        <div className="flex justify-between items-start mb-6">
          <div>
            <h2 className="text-2xl md:text-3xl font-bold text-[#1E3B2D] mb-1" style={{ fontFamily: 'Cabinet Grotesk, sans-serif' }}>
              {participant.nombre}
            </h2>
            <p className="text-sm text-[#6B7A72]">Código: {participant.codigo || '—'}</p>
            <p className="text-sm text-[#6B7A72]">
              {participant.cedula ? `Cédula: ${participant.cedula}` : 'Sin cédula (aún no puede consultar sus aportes)'}
            </p>
            {participant.telefono && <p className="text-sm text-[#6B7A72]">Tel: {participant.telefono}</p>}
            <p className="text-sm text-[#6B7A72]">Cuota: {formatCOP(participant.cuota_semanal)}/semana</p>
          </div>
          <button
            data-testid="close-modal"
            onClick={onClose}
            className="text-[#6B7A72] hover:text-[#1C2420] transition-colors"
          >
            <X className="w-6 h-6" />
          </button>
        </div>

        {error && (
          <div className="bg-[#FBEAE9] border border-[#9C3838] text-[#9C3838] rounded-xl px-4 py-3 text-sm font-medium mb-4">
            {error}
          </div>
        )}

        <div className="grid grid-cols-1 md:grid-cols-3 gap-4 mb-6">
          <div className="bg-[#F9F8F6] border border-[#E5E3DB] rounded-xl p-4">
            <p className="text-xs font-bold uppercase tracking-wider text-[#6B7A72] mb-1">Total Pagado</p>
            <p data-testid="total-pagado" className="text-2xl font-bold text-[#1C2420]">{formatCOP(participant.total_pagado || 0)}</p>
          </div>
          <div className="bg-[#EDF2EE] rounded-xl p-4">
            <p className="text-xs font-bold uppercase tracking-wider text-[#2C5C38] mb-1">Ganancia (12%)</p>
            <p data-testid="ganancia" className="text-2xl font-bold text-[#2C5C38]">{formatCOP(participant.ganancia_final || 0)}</p>
          </div>
          <div className="bg-[#FFF4E5] rounded-xl p-4">
            <p className="text-xs font-bold uppercase tracking-wider text-[#8C501C] mb-1">Total a Recibir</p>
            <p data-testid="total-recibir" className="text-2xl font-bold text-[#8C501C]">{formatCOP(participant.total_a_recibir || 0)}</p>
          </div>
        </div>

        <div className="flex flex-wrap gap-2 mb-6">
          {user?.role === 'admin' && (participant.total_pagado || 0) > 0 && (
            <button
              data-testid="btn-mark-delivered"
              onClick={() => setShowMarkDelivered(true)}
              className="flex-1 min-w-[200px] bg-[#C26B51] text-white hover:bg-[#D8795D] rounded-xl px-6 py-3 font-bold transition-all"
            >
              Marcar como Entregado
            </button>
          )}
          <button
            data-testid="btn-edit-participant"
            onClick={() => setShowEditParticipant(true)}
            className="flex-1 min-w-[200px] bg-[#F9F8F6] text-[#1E3B2D] hover:bg-[#E5E3DB] border border-[#E5E3DB] rounded-xl px-6 py-3 font-bold transition-all flex items-center justify-center gap-2"
          >
            <UserCog className="w-5 h-5" />
            Editar Datos
          </button>
          <button
            data-testid="btn-download-statement"
            onClick={async () => {
              try {
                const response = await axios.get(`${API}/admin/export/participant/${participantId}`, { responseType: 'blob' });
                const blob = new Blob([response.data], { type: 'application/pdf' });
                const url = URL.createObjectURL(blob);
                const a = document.createElement('a');
                a.href = url;
                a.download = `estado_cuenta_${participant.cedula || participant.codigo || participantId}.pdf`;
                a.click();
                URL.revokeObjectURL(url);
              } catch (err) {
                setError('Error al descargar PDF');
              }
            }}
            className="flex-1 min-w-[200px] bg-[#EDF2EE] text-[#2C5C38] hover:bg-[#DCE8E0] border border-[#2C5C38]/20 rounded-xl px-6 py-3 font-bold transition-all flex items-center justify-center gap-2"
          >
            <FileDown className="w-5 h-5" />
            Descargar PDF
          </button>
          {user?.role === 'admin' && (
            <button
              data-testid="btn-delete-participant"
              onClick={() => setShowDeleteParticipant(true)}
              className="flex-1 min-w-[200px] bg-[#FBEAE9] text-[#9C3838] hover:bg-[#F5D5D2] border border-[#9C3838]/20 rounded-xl px-6 py-3 font-bold transition-all flex items-center justify-center gap-2"
            >
              <UserX className="w-5 h-5" />
              Eliminar Participante
            </button>
          )}
        </div>

        {participant.cycles && participant.cycles.length > 0 && (
          <div className="bg-[#EDF2EE] border border-[#2C5C38] rounded-xl px-4 py-3 mb-6 flex items-center gap-2">
            <Archive className="w-5 h-5 text-[#2C5C38]" />
            <p className="text-sm font-bold text-[#2C5C38]">
              {participant.cycles.length} ciclo{participant.cycles.length > 1 ? 's' : ''} completado{participant.cycles.length > 1 ? 's' : ''} anteriormente
            </p>
          </div>
        )}

        <div>
          <h3 className="text-xl font-bold text-[#1C2420] mb-4" style={{ fontFamily: 'Cabinet Grotesk, sans-serif' }}>
            Pagos del Ciclo Actual ({participant.payments?.length || 0})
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
                    data-testid={`payment-detail-${payment._id}`}
                    className="flex flex-col md:flex-row justify-between md:items-center p-4 bg-[#F9F8F6] border border-[#E5E3DB] rounded-xl gap-3"
                  >
                    <div className="flex-1">
                      <div className="flex items-center gap-2 mb-1 flex-wrap">
                        <p className="font-bold text-[#1C2420]">{semanasText}</p>
                        <span className="text-xs bg-[#E5E3DB] text-[#6B7A72] px-2 py-1 rounded-full">
                          {payment.encargado?.name || 'Desconocido'}
                        </span>
                      </div>
                      <p className="text-sm text-[#6B7A72]">{formatDate(payment.fecha)}</p>
                      {payment.nota && (
                        <p className="text-sm text-[#6B7A72] mt-1 italic">{payment.nota}</p>
                      )}
                    </div>
                    <div className="flex items-center justify-between md:justify-end gap-3">
                      <p className="text-lg font-bold text-[#2C5C38]">{formatCOP(payment.monto)}</p>
                      <button
                        data-testid={`edit-payment-${payment._id}`}
                        onClick={() => setPaymentToEdit(payment)}
                        className="text-[#1E3B2D] hover:text-[#2A4F3E] transition-colors p-1"
                        title="Editar"
                      >
                        <Edit2 className="w-5 h-5" />
                      </button>
                      <button
                        data-testid={`delete-payment-${payment._id}`}
                        onClick={() => setPaymentToDelete(payment)}
                        className="text-[#9C3838] hover:text-[#C26B51] transition-colors p-1"
                        title="Eliminar"
                      >
                        <Trash2 className="w-5 h-5" />
                      </button>
                    </div>
                  </div>
                );
              })}
            </div>
          ) : (
            <p className="text-center text-[#6B7A72] py-8">No hay pagos registrados</p>
          )}
        </div>

        {participant.cycles && participant.cycles.length > 0 && (
          <div className="mt-8">
            <h3 className="text-xl font-bold text-[#1C2420] mb-4 flex items-center gap-2" style={{ fontFamily: 'Cabinet Grotesk, sans-serif' }}>
              <Archive className="w-5 h-5" />
              Historial de Ciclos Anteriores ({participant.cycles.length})
            </h3>
            <div className="space-y-3">
              {participant.cycles.map((cycle) => (
                <div
                  key={cycle._id}
                  data-testid={`cycle-${cycle._id}`}
                  className="p-4 bg-[#EDF2EE] border border-[#2C5C38]/20 rounded-xl"
                >
                  <div className="flex justify-between items-start mb-2">
                    <div>
                      <p className="font-bold text-[#1E3B2D]">Ciclo #{cycle.ciclo_numero}</p>
                      <p className="text-xs text-[#6B7A72]">Entregado el {formatDate(cycle.fecha_entrega)}</p>
                      <p className="text-xs text-[#6B7A72]">Por: {cycle.entregado_por}</p>
                    </div>
                    <div className="text-right">
                      <p className="text-xs text-[#6B7A72]">Total entregado</p>
                      <p className="text-lg font-bold text-[#2C5C38]">{formatCOP(cycle.monto_entregado)}</p>
                    </div>
                  </div>
                  <div className="grid grid-cols-3 gap-2 mt-3 pt-3 border-t border-[#2C5C38]/20">
                    <div>
                      <p className="text-xs text-[#6B7A72]">Ahorrado</p>
                      <p className="text-sm font-bold text-[#1C2420]">{formatCOP(cycle.total_pagado)}</p>
                    </div>
                    <div>
                      <p className="text-xs text-[#6B7A72]">Ganancia</p>
                      <p className="text-sm font-bold text-[#2C5C38]">{formatCOP(cycle.ganancia)}</p>
                    </div>
                    <div>
                      <p className="text-xs text-[#6B7A72]">Pagos</p>
                      <p className="text-sm font-bold text-[#1C2420]">{cycle.num_pagos}</p>
                    </div>
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}

        {showMarkDelivered && (
          <div className="fixed inset-0 bg-black/50 flex items-center justify-center p-4 z-[100]" onClick={() => { setShowMarkDelivered(false); setConfirmTextDelivery(''); }}>
            <div
              className="bg-white border border-[#E5E3DB] rounded-2xl p-6 w-full max-w-md max-h-[90vh] overflow-y-auto"
              onClick={(e) => e.stopPropagation()}
              style={{ fontFamily: 'Manrope, sans-serif' }}
              data-testid="mark-delivered-modal"
            >
              <div className="flex items-center gap-3 mb-4">
                <div className="bg-[#FFF4E5] p-2 rounded-xl">
                  <DollarSign className="w-6 h-6 text-[#8C501C]" />
                </div>
                <h3 className="text-xl font-bold text-[#1E3B2D]" style={{ fontFamily: 'Cabinet Grotesk, sans-serif' }}>
                  Confirmar Entrega
                </h3>
              </div>

              <p className="text-[#1C2420] mb-4">
                Vas a entregar el dinero a <strong>{participant.nombre}</strong> y se iniciará un nuevo ciclo:
              </p>

              <div className="space-y-3 mb-5">
                <div className="flex justify-between items-center p-3 bg-[#F9F8F6] border border-[#E5E3DB] rounded-xl">
                  <span className="text-sm font-medium text-[#6B7A72]">Dinero ahorrado</span>
                  <span data-testid="entrega-pagado" className="text-lg font-bold text-[#1C2420]">{formatCOP(participant.total_pagado || 0)}</span>
                </div>
                <div className="flex justify-between items-center p-3 bg-[#EDF2EE] rounded-xl">
                  <span className="text-sm font-medium text-[#2C5C38]">Ganancia (12%)</span>
                  <span data-testid="entrega-ganancia" className="text-lg font-bold text-[#2C5C38]">+ {formatCOP(participant.ganancia_final || 0)}</span>
                </div>
                <div className="flex justify-between items-center p-4 bg-[#FFF4E5] border-2 border-[#8C501C] rounded-xl">
                  <span className="text-sm font-bold text-[#8C501C]">Total a Entregar</span>
                  <span data-testid="entrega-total" className="text-xl font-extrabold text-[#8C501C]" style={{ fontFamily: 'Cabinet Grotesk, sans-serif' }}>{formatCOP(participant.total_a_recibir || 0)}</span>
                </div>
              </div>

              <div className="bg-[#FBEAE9] border border-[#9C3838]/30 rounded-xl p-3 mb-4">
                <p className="text-sm text-[#9C3838] font-medium mb-1">⚠️ Acción importante</p>
                <p className="text-xs text-[#9C3838]">El ciclo actual se archivará en el historial y se reiniciarán los pagos para un nuevo año.</p>
              </div>

              <label className="block text-sm font-medium text-[#6B7A72] mb-2">
                Escribe <span className="font-bold text-[#9C3838]">ENTREGAR</span> para confirmar:
              </label>
              <input
                data-testid="confirm-delivery-text"
                type="text"
                value={confirmTextDelivery}
                onChange={(e) => setConfirmTextDelivery(e.target.value)}
                className="bg-[#F9F8F6] border border-[#E5E3DB] text-[#1C2420] rounded-xl px-4 py-3 w-full focus:outline-none focus:ring-2 focus:ring-[#9C3838]/20 focus:border-[#9C3838] transition-all mb-5"
                autoFocus
              />

              <div className="flex gap-3">
                <button
                  data-testid="cancel-mark-delivered"
                  onClick={() => { setShowMarkDelivered(false); setConfirmTextDelivery(''); }}
                  className="flex-1 bg-[#F9F8F6] text-[#1E3B2D] border border-[#E5E3DB] hover:bg-[#E5E3DB] rounded-xl px-6 py-3 font-bold transition-all"
                >
                  Cancelar
                </button>
                <button
                  data-testid="confirm-mark-delivered"
                  onClick={handleMarkDelivered}
                  disabled={confirmTextDelivery !== 'ENTREGAR'}
                  className="flex-1 bg-[#C26B51] text-white hover:bg-[#D8795D] rounded-xl px-6 py-3 font-bold transition-all disabled:opacity-50 disabled:cursor-not-allowed"
                >
                  Confirmar Entrega
                </button>
              </div>
            </div>
          </div>
        )}

        {paymentToDelete && (
          <ConfirmDialog
            title="Eliminar Pago"
            message={`¿Estás seguro de eliminar este pago de ${formatCOP(paymentToDelete.monto)}? Las semanas cubiertas se recalcularán.`}
            confirmText="Eliminar"
            onConfirm={handleDeletePayment}
            onCancel={() => setPaymentToDelete(null)}
          />
        )}

        {showDeleteParticipant && (
          <ConfirmDialog
            title="Eliminar Participante"
            message={`Esta acción eliminará a ${participant.nombre} y TODOS sus pagos (${participant.payments?.length || 0} registrados). Esta acción no se puede deshacer.`}
            confirmText="Eliminar Permanentemente"
            requireText="ELIMINAR"
            onConfirm={handleDeleteParticipant}
            onCancel={() => setShowDeleteParticipant(false)}
          />
        )}

        {paymentToEdit && (
          <EditPaymentModal
            payment={paymentToEdit}
            onClose={() => setPaymentToEdit(null)}
            onSuccess={async () => {
              await loadParticipant();
              onUpdate();
            }}
          />
        )}

        {showEditParticipant && (
          <EditParticipantModal
            participant={participant}
            onClose={() => setShowEditParticipant(false)}
            onSuccess={async () => {
              await loadParticipant();
              onUpdate();
            }}
          />
        )}
      </div>
    </div>
  );
};

export default ParticipantDetailModal;
