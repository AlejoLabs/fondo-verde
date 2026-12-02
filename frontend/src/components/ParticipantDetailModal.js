import React, { useState, useEffect, useCallback } from 'react';
import axios from 'axios';
import {
  X, Trash2, Edit2, DollarSign, Plus, Archive, UserCog, FileDown, Snowflake, Sun, RotateCcw, AlertTriangle, Landmark,
} from 'lucide-react';
import { useAuth } from '../contexts/AuthContext';
import ConfirmDialog from './ConfirmDialog';
import EditPaymentModal from './EditPaymentModal';
import CreatePaymentModal from './CreatePaymentModal';
import EditParticipantModal from './EditParticipantModal';
import EstadoBadge from './EstadoBadge';
import { formatCOP, formatDate, formatPct } from '../utils/format';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const btnBase = 'flex-1 min-w-[180px] rounded-xl px-5 py-3 font-bold transition-all flex items-center justify-center gap-2';

const ParticipantDetailModal = ({ participantId, onClose, onUpdate }) => {
  const { user } = useAuth();
  const esAdmin = user?.role === 'admin';
  const [participant, setParticipant] = useState(null);
  const [loading, setLoading] = useState(true);
  const [showEntrega, setShowEntrega] = useState(false);
  const [tipoEntrega, setTipoEntrega] = useState('final');
  const [confirmTextDelivery, setConfirmTextDelivery] = useState('');
  const [paymentToDelete, setPaymentToDelete] = useState(null);
  const [paymentToEdit, setPaymentToEdit] = useState(null);
  const [accionEstado, setAccionEstado] = useState(null); // congelar | descongelar | reactivar | archivar | restaurar
  const [showEditParticipant, setShowEditParticipant] = useState(false);
  const [showPago, setShowPago] = useState(false);
  const [error, setError] = useState('');

  const loadParticipant = useCallback(async () => {
    try {
      const { data } = await axios.get(`${API}/admin/participants/${participantId}`);
      setParticipant(data);
    } catch (err) {
      console.error('Error loading participant:', err);
      setError('Error al cargar participante');
    } finally {
      setLoading(false);
    }
  }, [participantId]);

  useEffect(() => {
    loadParticipant();
  }, [loadParticipant]);

  const errorDe = (err, porDefecto) => {
    const detail = err.response?.data?.detail;
    return typeof detail === 'string' ? detail : porDefecto;
  };

  const handleDeletePayment = async () => {
    if (!paymentToDelete) return;
    try {
      await axios.delete(`${API}/admin/payments/${paymentToDelete._id}`);
      setPaymentToDelete(null);
      await loadParticipant();
      onUpdate();
    } catch (err) {
      setError(errorDe(err, 'Error al eliminar pago'));
      setPaymentToDelete(null);
    }
  };

  const handleCambioEstado = async () => {
    try {
      await axios.post(`${API}/admin/participants/${participantId}/${accionEstado}`, {});
      setAccionEstado(null);
      if (accionEstado === 'archivar') {
        onUpdate();
        onClose();
        return;
      }
      await loadParticipant();
      onUpdate();
    } catch (err) {
      setError(errorDe(err, 'No se pudo cambiar el estado'));
      setAccionEstado(null);
    }
  };

  const cerrarEntrega = () => {
    setShowEntrega(false);
    setConfirmTextDelivery('');
    setTipoEntrega('final');
  };

  const handleEntrega = async () => {
    if (!participant) return;
    try {
      await axios.post(`${API}/admin/mark-delivered`, {
        participante_id: participantId,
        tipo: tipoEntrega,
      });
      await loadParticipant();
      onUpdate();
      cerrarEntrega();
    } catch (err) {
      setError(errorDe(err, 'Error al registrar la entrega'));
      cerrarEntrega();
    }
  };

  if (loading) {
    return (
      <div className="fixed inset-0 bg-black/50 flex items-center justify-center p-4 z-50">
        <div className="bg-white border border-[#E5E3DB] rounded-2xl p-8">
          <p className="text-[#5B6B84]">Cargando...</p>
        </div>
      </div>
    );
  }

  if (!participant) return null;

  const estado = participant.estado || 'activo';
  const totalPagado = participant.total_pagado || 0;
  const tasa = participant.interes_rate ?? 0;
  const debeCongelarse = estado === 'activo'
    && (participant.semanas_atrasado || 0) >= (participant.semanas_congelar || 4);

  // Montos de la entrega según el tipo elegido
  const tasaEntrega = tipoEntrega === 'anticipado' ? 0 : tasa;
  const gananciaEntrega = totalPagado * tasaEntrega;
  const totalEntrega = totalPagado + gananciaEntrega;

  const textosEstado = {
    congelar: {
      title: 'Congelar participante',
      message: `${participant.nombre} no podrá seguir pagando y al final recibirá su ahorro más solo el ${formatPct(participant.tasa_congelado ?? 0.03)} de ganancia, en vez del ${formatPct(participant.tasa_normal ?? 0.12)}.`,
      confirmText: 'Congelar',
      requireText: 'CONGELAR',
    },
    descongelar: {
      title: 'Quitar congelamiento',
      message: `${participant.nombre} vuelve a estar activo: podrá pagar de nuevo y recupera la ganancia normal. Úsalo solo si se congeló por error.`,
      confirmText: 'Descongelar',
      variant: 'normal',
    },
    reactivar: {
      title: 'Reactivar para el nuevo ciclo',
      message: `${participant.nombre} vuelve a participar en el fondo y se le pueden registrar pagos otra vez.`,
      confirmText: 'Reactivar',
      variant: 'normal',
    },
    archivar: {
      title: 'Archivar participante',
      message: `${participant.nombre} deja de aparecer en la lista y no se le pueden registrar pagos. No se borra nada: sus ${participant.payments?.length || 0} pagos se conservan y se puede restaurar cuando quieras.`,
      confirmText: 'Archivar',
      requireText: 'ARCHIVAR',
    },
    restaurar: {
      title: 'Restaurar participante',
      message: `${participant.nombre} vuelve a aparecer en la lista con todos sus pagos.`,
      confirmText: 'Restaurar',
      variant: 'normal',
    },
  };

  return (
    <div className="fixed inset-0 bg-black/50 flex items-center justify-center p-4 z-50" onClick={onClose}>
      <div
        className="bg-white border border-[#E5E3DB] rounded-2xl p-6 w-full max-w-3xl max-h-[90vh] overflow-y-auto"
        onClick={(e) => e.stopPropagation()}
        style={{ fontFamily: 'Manrope, sans-serif' }}
      >
        <div className="flex justify-between items-start mb-6">
          <div>
            <div className="flex items-center gap-3 flex-wrap mb-1">
              <h2 className="text-2xl md:text-3xl font-bold text-[#13294B]" style={{ fontFamily: 'Georgia, serif' }}>
                {participant.nombre}
              </h2>
              <EstadoBadge estado={estado} />
            </div>
            <p className="text-sm text-[#5B6B84]">Código: {participant.codigo || '—'}</p>
            <p className="text-sm text-[#5B6B84]">
              {participant.cedula ? `Cédula: ${participant.cedula}` : 'Sin cédula (aún no puede consultar sus aportes)'}
            </p>
            {participant.telefono && <p className="text-sm text-[#5B6B84]">Tel: {participant.telefono}</p>}
            <p className="text-sm text-[#5B6B84]">Cuota: {formatCOP(participant.cuota_semanal)}/semana</p>
          </div>
          <button
            data-testid="close-modal"
            onClick={onClose}
            className="text-[#5B6B84] hover:text-[#16213A] transition-colors"
          >
            <X className="w-6 h-6" />
          </button>
        </div>

        {error && (
          <div className="bg-[#FBEAE9] border border-[#9C3838] text-[#9C3838] rounded-xl px-4 py-3 text-sm font-medium mb-4">
            {error}
          </div>
        )}

        {/* Avisos de estado */}
        {debeCongelarse && (
          <div data-testid="aviso-congelar" className="bg-[#FBF3E0] border border-[#8A6A1F]/40 rounded-xl px-4 py-3 mb-4 flex flex-col md:flex-row md:items-center gap-3">
            <AlertTriangle className="w-5 h-5 text-[#8A6A1F] shrink-0" />
            <p className="text-sm text-[#16213A] flex-1">
              Lleva <strong>{participant.semanas_atrasado} semanas</strong> sin completar sus pagos. Si lo decides, puedes
              <strong> congelarlo</strong> (ya no paga y gana el {formatPct(participant.tasa_congelado ?? 0.03)}).
              Mientras no lo congeles, puede seguir pagando normalmente.
            </p>
            {esAdmin && (
              <button
                onClick={() => setAccionEstado('congelar')}
                className="bg-[#13294B] text-white hover:bg-[#1E3A66] rounded-xl px-4 py-2 text-sm font-bold flex items-center gap-2"
              >
                <Snowflake className="w-4 h-4" /> Congelar
              </button>
            )}
          </div>
        )}
        {estado === 'congelado' && (
          <div className="bg-[#E3F0F7] border border-[#1F5F7A]/30 rounded-xl px-4 py-3 mb-4 text-sm text-[#1F5F7A]">
            <strong>Congelado</strong>{participant.fecha_congelado ? ` desde el ${formatDate(participant.fecha_congelado)}` : ''}: no se le reciben más pagos
            y en la entrega recibe su ahorro más el {formatPct(tasa)}.
          </div>
        )}
        {estado === 'retirado' && (
          <div className="bg-[#EEF0F3] border border-[#5B6B84]/30 rounded-xl px-4 py-3 mb-4 text-sm text-[#5B6B84]">
            <strong>Retiró su ahorro antes de la fecha</strong> (sin intereses). No recibe pagos en este ciclo.
            Para el próximo ciclo usa <em>Reactivar</em>.
          </div>
        )}
        {estado === 'archivado' && (
          <div className="bg-[#F1EFEA] border border-[#6B6457]/30 rounded-xl px-4 py-3 mb-4 text-sm text-[#6B6457]">
            <strong>Archivado</strong>: no aparece en la lista ni cuenta en los totales. Sus pagos se conservan.
          </div>
        )}

        <div className="grid grid-cols-1 md:grid-cols-3 gap-4 mb-6">
          <div className="bg-[#F9F8F6] border border-[#E5E3DB] rounded-xl p-4">
            <p className="text-xs font-bold uppercase tracking-wider text-[#5B6B84] mb-1">Total Pagado</p>
            <p data-testid="total-pagado" className="text-2xl font-bold text-[#16213A]">{formatCOP(totalPagado)}</p>
          </div>
          <div className="bg-[#E9EEF6] rounded-xl p-4">
            <p className="text-xs font-bold uppercase tracking-wider text-[#24508A] mb-1">Ganancia ({formatPct(tasa)})</p>
            <p data-testid="ganancia" className="text-2xl font-bold text-[#24508A]">{formatCOP(participant.ganancia_final || 0)}</p>
          </div>
          <div className="bg-[#FBF3E0] rounded-xl p-4">
            <p className="text-xs font-bold uppercase tracking-wider text-[#8A6A1F] mb-1">Total a Recibir</p>
            <p data-testid="total-recibir" className="text-2xl font-bold text-[#8A6A1F]">{formatCOP(participant.total_a_recibir || 0)}</p>
          </div>
        </div>

        <div className="flex flex-wrap gap-2 mb-6">
          {estado === 'activo' && (
            <button
              data-testid="btn-registrar-pago-detalle"
              onClick={() => setShowPago(true)}
              className={`${btnBase} bg-[#13294B] text-white hover:bg-[#1E3A66]`}
            >
              <Plus className="w-5 h-5" />
              Registrar Pago
            </button>
          )}
          {esAdmin && totalPagado > 0 && (estado === 'activo' || estado === 'congelado') && (
            <button
              data-testid="btn-mark-delivered"
              onClick={() => setShowEntrega(true)}
              className={`${btnBase} bg-[#9C7A2E] text-white hover:bg-[#B08D3C]`}
            >
              <DollarSign className="w-5 h-5" />
              Registrar Entrega
            </button>
          )}
          <button
            data-testid="btn-edit-participant"
            onClick={() => setShowEditParticipant(true)}
            className={`${btnBase} bg-[#F9F8F6] text-[#13294B] hover:bg-[#E5E3DB] border border-[#E5E3DB]`}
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
            className={`${btnBase} bg-[#E9EEF6] text-[#24508A] hover:bg-[#D6E0EF] border border-[#24508A]/20`}
          >
            <FileDown className="w-5 h-5" />
            Descargar PDF
          </button>
        </div>

        {esAdmin && (
          <div className="flex flex-wrap gap-2 mb-6 pt-4 border-t border-[#E5E3DB]">
            {estado === 'activo' && !debeCongelarse && (
              <button data-testid="btn-congelar" onClick={() => setAccionEstado('congelar')}
                className={`${btnBase} bg-[#E3F0F7] text-[#1F5F7A] hover:bg-[#D2E6F1] border border-[#1F5F7A]/20`}>
                <Snowflake className="w-5 h-5" /> Congelar
              </button>
            )}
            {estado === 'congelado' && (
              <button data-testid="btn-descongelar" onClick={() => setAccionEstado('descongelar')}
                className={`${btnBase} bg-[#F9F8F6] text-[#13294B] hover:bg-[#E5E3DB] border border-[#E5E3DB]`}>
                <Sun className="w-5 h-5" /> Descongelar
              </button>
            )}
            {estado === 'retirado' && (
              <button data-testid="btn-reactivar" onClick={() => setAccionEstado('reactivar')}
                className={`${btnBase} bg-[#13294B] text-white hover:bg-[#1E3A66]`}>
                <RotateCcw className="w-5 h-5" /> Reactivar
              </button>
            )}
            {estado === 'archivado' ? (
              <button data-testid="btn-restaurar" onClick={() => setAccionEstado('restaurar')}
                className={`${btnBase} bg-[#13294B] text-white hover:bg-[#1E3A66]`}>
                <RotateCcw className="w-5 h-5" /> Restaurar
              </button>
            ) : (
              <button data-testid="btn-delete-participant" onClick={() => setAccionEstado('archivar')}
                className={`${btnBase} bg-[#F1EFEA] text-[#6B6457] hover:bg-[#E6E2D8] border border-[#6B6457]/20`}>
                <Archive className="w-5 h-5" /> Archivar
              </button>
            )}
          </div>
        )}

        {participant.cycles && participant.cycles.length > 0 && (
          <div className="bg-[#E9EEF6] border border-[#24508A]/40 rounded-xl px-4 py-3 mb-6 flex items-center gap-2">
            <Archive className="w-5 h-5 text-[#24508A]" />
            <p className="text-sm font-bold text-[#24508A]">
              {participant.cycles.length} ciclo{participant.cycles.length > 1 ? 's' : ''} completado{participant.cycles.length > 1 ? 's' : ''} anteriormente
            </p>
          </div>
        )}

        <div>
          <h3 className="text-xl font-bold text-[#16213A] mb-4" style={{ fontFamily: 'Georgia, serif' }}>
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
                        <p className="font-bold text-[#16213A]">{semanasText}</p>
                        <span className="text-xs bg-[#E5E3DB] text-[#5B6B84] px-2 py-1 rounded-full">
                          {payment.encargado?.name || 'Desconocido'}
                        </span>
                        {payment.medio === 'transferencia' && (
                          <span className="text-xs bg-[#FBF3E0] text-[#8A6A1F] px-2 py-1 rounded-full inline-flex items-center gap-1">
                            <Landmark className="w-3 h-3" /> Transferencia
                          </span>
                        )}
                      </div>
                      <p className="text-sm text-[#5B6B84]">{formatDate(payment.fecha)}</p>
                      {payment.nota && (
                        <p className="text-sm text-[#5B6B84] mt-1 italic">{payment.nota}</p>
                      )}
                    </div>
                    <div className="flex items-center justify-between md:justify-end gap-3">
                      <p className="text-lg font-bold text-[#24508A]">{formatCOP(payment.monto)}</p>
                      <button
                        data-testid={`edit-payment-${payment._id}`}
                        onClick={() => setPaymentToEdit(payment)}
                        className="text-[#13294B] hover:text-[#1E3A66] transition-colors p-1"
                        title="Editar"
                      >
                        <Edit2 className="w-5 h-5" />
                      </button>
                      <button
                        data-testid={`delete-payment-${payment._id}`}
                        onClick={() => setPaymentToDelete(payment)}
                        className="text-[#9C3838] hover:text-[#B04A4A] transition-colors p-1"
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
            <p className="text-center text-[#5B6B84] py-8">No hay pagos registrados</p>
          )}
        </div>

        {participant.cycles && participant.cycles.length > 0 && (
          <div className="mt-8">
            <h3 className="text-xl font-bold text-[#16213A] mb-4 flex items-center gap-2" style={{ fontFamily: 'Georgia, serif' }}>
              <Archive className="w-5 h-5" />
              Historial de Ciclos Anteriores ({participant.cycles.length})
            </h3>
            <div className="space-y-3">
              {participant.cycles.map((cycle) => (
                <div
                  key={cycle._id}
                  data-testid={`cycle-${cycle._id}`}
                  className="p-4 bg-[#E9EEF6] border border-[#24508A]/20 rounded-xl"
                >
                  <div className="flex justify-between items-start mb-2">
                    <div>
                      <p className="font-bold text-[#13294B]">
                        Ciclo #{cycle.ciclo_numero}
                        {cycle.tipo_entrega === 'anticipado' && <span className="ml-2 text-xs font-bold text-[#5B6B84]">· Retiro anticipado</span>}
                        {cycle.estaba_congelado && <span className="ml-2 text-xs font-bold text-[#1F5F7A]">· Congelado</span>}
                      </p>
                      <p className="text-xs text-[#5B6B84]">Entregado el {formatDate(cycle.fecha_entrega)}</p>
                      <p className="text-xs text-[#5B6B84]">Por: {cycle.entregado_por}</p>
                    </div>
                    <div className="text-right">
                      <p className="text-xs text-[#5B6B84]">Total entregado</p>
                      <p className="text-lg font-bold text-[#24508A]">{formatCOP(cycle.monto_entregado)}</p>
                    </div>
                  </div>
                  <div className="grid grid-cols-3 gap-2 mt-3 pt-3 border-t border-[#24508A]/20">
                    <div>
                      <p className="text-xs text-[#5B6B84]">Ahorrado</p>
                      <p className="text-sm font-bold text-[#16213A]">{formatCOP(cycle.total_pagado)}</p>
                    </div>
                    <div>
                      <p className="text-xs text-[#5B6B84]">
                        Ganancia{cycle.interes_rate_usado != null ? ` (${formatPct(cycle.interes_rate_usado)})` : ''}
                      </p>
                      <p className="text-sm font-bold text-[#24508A]">{formatCOP(cycle.ganancia)}</p>
                    </div>
                    <div>
                      <p className="text-xs text-[#5B6B84]">Pagos</p>
                      <p className="text-sm font-bold text-[#16213A]">{cycle.num_pagos}</p>
                    </div>
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}

        {showEntrega && (
          <div className="fixed inset-0 bg-black/50 flex items-center justify-center p-4 z-[100]" onClick={cerrarEntrega}>
            <div
              className="bg-white border border-[#E5E3DB] rounded-2xl p-6 w-full max-w-md max-h-[90vh] overflow-y-auto"
              onClick={(e) => e.stopPropagation()}
              style={{ fontFamily: 'Manrope, sans-serif' }}
              data-testid="mark-delivered-modal"
            >
              <div className="flex items-center gap-3 mb-4">
                <div className="bg-[#FBF3E0] p-2 rounded-xl">
                  <DollarSign className="w-6 h-6 text-[#8A6A1F]" />
                </div>
                <h3 className="text-xl font-bold text-[#13294B]" style={{ fontFamily: 'Georgia, serif' }}>
                  Registrar Entrega
                </h3>
              </div>

              <p className="text-sm font-bold uppercase tracking-wider text-[#5B6B84] mb-2">Tipo de entrega</p>
              <div className="grid grid-cols-1 gap-2 mb-4">
                <label className={`flex gap-3 p-3 rounded-xl border cursor-pointer ${tipoEntrega === 'final' ? 'border-[#13294B] bg-[#E9EEF6]' : 'border-[#E5E3DB]'}`}>
                  <input type="radio" name="tipo" value="final" checked={tipoEntrega === 'final'}
                    onChange={() => setTipoEntrega('final')} data-testid="tipo-final" className="mt-1" />
                  <span>
                    <span className="block font-bold text-[#16213A]">Entrega final del ciclo</span>
                    <span className="block text-xs text-[#5B6B84]">
                      En la fecha de entrega. Ganancia del {formatPct(tasa)}{estado === 'congelado' ? ' (congelado)' : ''}.
                    </span>
                  </span>
                </label>
                <label className={`flex gap-3 p-3 rounded-xl border cursor-pointer ${tipoEntrega === 'anticipado' ? 'border-[#13294B] bg-[#E9EEF6]' : 'border-[#E5E3DB]'}`}>
                  <input type="radio" name="tipo" value="anticipado" checked={tipoEntrega === 'anticipado'}
                    onChange={() => setTipoEntrega('anticipado')} data-testid="tipo-anticipado" className="mt-1" />
                  <span>
                    <span className="block font-bold text-[#16213A]">Retiro antes de la fecha</span>
                    <span className="block text-xs text-[#5B6B84]">
                      La persona pide su ahorro antes. Se entrega <strong>sin intereses</strong> y no sigue pagando este ciclo.
                    </span>
                  </span>
                </label>
              </div>

              <div className="space-y-3 mb-5">
                <div className="flex justify-between items-center p-3 bg-[#F9F8F6] border border-[#E5E3DB] rounded-xl">
                  <span className="text-sm font-medium text-[#5B6B84]">Dinero ahorrado</span>
                  <span data-testid="entrega-pagado" className="text-lg font-bold text-[#16213A]">{formatCOP(totalPagado)}</span>
                </div>
                <div className="flex justify-between items-center p-3 bg-[#E9EEF6] rounded-xl">
                  <span className="text-sm font-medium text-[#24508A]">Ganancia ({formatPct(tasaEntrega)})</span>
                  <span data-testid="entrega-ganancia" className="text-lg font-bold text-[#24508A]">+ {formatCOP(gananciaEntrega)}</span>
                </div>
                <div className="flex justify-between items-center p-4 bg-[#FBF3E0] border-2 border-[#8A6A1F] rounded-xl">
                  <span className="text-sm font-bold text-[#8A6A1F]">Total a Entregar</span>
                  <span data-testid="entrega-total" className="text-xl font-extrabold text-[#8A6A1F]">{formatCOP(totalEntrega)}</span>
                </div>
              </div>

              <div className="bg-[#FBEAE9] border border-[#9C3838]/30 rounded-xl p-3 mb-4">
                <p className="text-sm text-[#9C3838] font-medium mb-1">⚠️ Acción importante</p>
                <p className="text-xs text-[#9C3838]">
                  {tipoEntrega === 'anticipado'
                    ? 'Los pagos se archivarán en el historial y la persona quedará retirada hasta el próximo ciclo.'
                    : 'El ciclo actual se archivará en el historial y se reiniciarán los pagos para un nuevo año.'}
                </p>
              </div>

              <label className="block text-sm font-medium text-[#5B6B84] mb-2">
                Escribe <span className="font-bold text-[#9C3838]">ENTREGAR</span> para confirmar:
              </label>
              <input
                data-testid="confirm-delivery-text"
                type="text"
                value={confirmTextDelivery}
                onChange={(e) => setConfirmTextDelivery(e.target.value)}
                className="bg-[#F9F8F6] border border-[#E5E3DB] text-[#16213A] rounded-xl px-4 py-3 w-full focus:outline-none focus:ring-2 focus:ring-[#9C3838]/20 focus:border-[#9C3838] transition-all mb-5"
                autoFocus
              />

              <div className="flex gap-3">
                <button
                  data-testid="cancel-mark-delivered"
                  onClick={cerrarEntrega}
                  className="flex-1 bg-[#F9F8F6] text-[#13294B] border border-[#E5E3DB] hover:bg-[#E5E3DB] rounded-xl px-6 py-3 font-bold transition-all"
                >
                  Cancelar
                </button>
                <button
                  data-testid="confirm-mark-delivered"
                  onClick={handleEntrega}
                  disabled={confirmTextDelivery !== 'ENTREGAR'}
                  className="flex-1 bg-[#9C7A2E] text-white hover:bg-[#B08D3C] rounded-xl px-6 py-3 font-bold transition-all disabled:opacity-50 disabled:cursor-not-allowed"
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

        {accionEstado && (
          <ConfirmDialog
            {...textosEstado[accionEstado]}
            onConfirm={handleCambioEstado}
            onCancel={() => setAccionEstado(null)}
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

        {showPago && (
          <CreatePaymentModal
            participants={[{ ...participant, _id: participantId }]}
            participanteInicial={participantId}
            onClose={() => setShowPago(false)}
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
