import React, { useState, useEffect, useCallback } from 'react';
import axios from 'axios';
import {
  X, Trash2, Edit2, DollarSign, Plus, Archive, UserCog, FileDown, Snowflake, Sun, RotateCcw, AlertTriangle, Landmark,
  CheckCircle2, Undo2, FileSignature, UserMinus, UserPlus, History,
} from 'lucide-react';
import { useAuth } from '../contexts/AuthContext';
import ConfirmDialog from './ConfirmDialog';
import EditPaymentModal from './EditPaymentModal';
import CreatePaymentModal from './CreatePaymentModal';
import EditParticipantModal from './EditParticipantModal';
import EstadoBadge from './EstadoBadge';
import { formatCOP, formatDate, formatPct } from '../utils/format';
import { descargarPDF, errorDe } from '../utils/descargar';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const btnBase = 'flex-1 min-w-[180px] rounded-xl px-5 py-3 font-bold transition-all flex items-center justify-center gap-2';

const ParticipantDetailModal = ({ participantId, anio, onClose, onUpdate }) => {
  const { user } = useAuth();
  const esAdmin = user?.role === 'admin';
  const [participant, setParticipant] = useState(null);
  const [loading, setLoading] = useState(true);
  const [showEntrega, setShowEntrega] = useState(false);
  const [tipoEntrega, setTipoEntrega] = useState('final');
  // Interés de la entrega en % (texto del campo). null = el del reglamento
  const [tasaPct, setTasaPct] = useState(null);
  const [confirmTextDelivery, setConfirmTextDelivery] = useState('');
  const [paymentToDelete, setPaymentToDelete] = useState(null);
  const [paymentToEdit, setPaymentToEdit] = useState(null);
  // congelar | descongelar | archivar | restaurar | eliminar | deshacer | quitar
  const [accion, setAccion] = useState(null);
  const [showEditParticipant, setShowEditParticipant] = useState(false);
  const [showPago, setShowPago] = useState(false);
  const [cuotaInscribir, setCuotaInscribir] = useState('');
  const [error, setError] = useState('');

  const loadParticipant = useCallback(async () => {
    try {
      const { data } = await axios.get(`${API}/admin/participants/${participantId}`, { params: { anio } });
      setParticipant(data);
    } catch (err) {
      setError(await errorDe(err, 'Error al cargar participante'));
    } finally {
      setLoading(false);
    }
  }, [participantId, anio]);

  useEffect(() => {
    loadParticipant();
  }, [loadParticipant]);

  const recargar = async () => {
    await loadParticipant();
    onUpdate();
  };

  const handleDeletePayment = async () => {
    if (!paymentToDelete) return;
    try {
      await axios.delete(`${API}/admin/payments/${paymentToDelete._id}`);
      setPaymentToDelete(null);
      await recargar();
    } catch (err) {
      setError(await errorDe(err, 'Error al eliminar pago'));
      setPaymentToDelete(null);
    }
  };

  const ejecutarAccion = async () => {
    try {
      if (accion === 'eliminar') {
        await axios.post(`${API}/admin/participants/${participantId}/eliminar`, { confirmacion: 'ELIMINAR' });
        setAccion(null);
        onUpdate();
        onClose();
        return;
      }
      if (accion === 'deshacer') {
        await axios.post(`${API}/admin/deshacer-entrega`, { participante_id: participantId, anio: participant.anio, confirmacion: 'DESHACER' });
      } else if (accion === 'quitar') {
        await axios.post(`${API}/admin/participants/${participantId}/quitar-del-ciclo`, null, { params: { anio: participant.anio } });
        setAccion(null);
        onUpdate();
        onClose();
        return;
      } else if (accion === 'congelar' || accion === 'descongelar') {
        await axios.post(`${API}/admin/participants/${participantId}/${accion}`, {}, { params: { anio: participant.anio } });
      } else {
        await axios.post(`${API}/admin/participants/${participantId}/${accion}`, {});
      }
      const cerrar = accion === 'archivar';
      setAccion(null);
      if (cerrar) {
        onUpdate();
        onClose();
        return;
      }
      await recargar();
    } catch (err) {
      setError(await errorDe(err, 'No se pudo completar la acción'));
      setAccion(null);
    }
  };

  const inscribir = async () => {
    const cuota = parseFloat(cuotaInscribir);
    if (!cuota || cuota <= 0) {
      setError('Escribe la cuota semanal para este ciclo');
      return;
    }
    try {
      await axios.post(`${API}/admin/participants/${participantId}/inscribir`, { anio: participant.anio, cuota_semanal: cuota });
      setCuotaInscribir('');
      await recargar();
    } catch (err) {
      setError(await errorDe(err, 'No se pudo inscribir'));
    }
  };

  const cerrarEntrega = () => {
    setShowEntrega(false);
    setConfirmTextDelivery('');
    setTipoEntrega('final');
    setTasaPct(null);
  };

  const handleEntrega = async () => {
    try {
      await axios.post(`${API}/admin/mark-delivered`, { participante_id: participantId, tipo: tipoEntrega, anio: participant.anio, tasa: tasaEntrega });
      cerrarEntrega();
      await recargar();
    } catch (err) {
      setError(await errorDe(err, 'Error al registrar la entrega'));
      cerrarEntrega();
    }
  };

  const descargar = async (ruta, nombre) => {
    try {
      await descargarPDF(ruta, nombre, { anio: participant.anio });
    } catch (err) {
      setError(await errorDe(err, 'Error al descargar el PDF'));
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

  if (!participant) {
    return (
      <div className="fixed inset-0 bg-black/50 flex items-center justify-center p-4 z-50" onClick={onClose}>
        <div className="bg-white border border-[#E5E3DB] rounded-2xl p-8 text-[#9C3838]">{error || 'No se encontró el participante'}</div>
      </div>
    );
  }

  const estado = participant.estado || 'activo';
  const entregado = estado === 'entregado' || estado === 'retirado';
  const totalPagado = participant.total_pagado || 0;
  const numPagos = participant.payments?.length || 0;
  const tasa = participant.interes_rate ?? 0;
  const identificador = participant.cedula || participant.codigo || participantId;
  const debeCongelarse = estado === 'activo'
    && (participant.semanas_atrasado || 0) >= (participant.semanas_congelar || 4);

  // Montos de la entrega según el tipo elegido
  const tasaReglamento = tipoEntrega === 'anticipado' ? 0 : tasa;
  const pctTexto = tasaPct ?? String(Math.round(tasaReglamento * 10000) / 100);
  const pctNum = parseFloat(String(pctTexto).replace(',', '.'));
  const tasaValida = !isNaN(pctNum) && pctNum >= 0 && pctNum <= 100;
  const tasaEntrega = tasaValida ? Math.round(pctNum * 100) / 10000 : tasaReglamento;
  const tasaEspecial = tasaValida && Math.abs(tasaEntrega - tasaReglamento) > 1e-9;
  // ¿Pagó completo el ciclo? (normalmente se entrega al 12% a quien completó)
  const cuotaCiclo = participant.cuota_semanal || 0;
  const esperado = participant.total_esperado || 0;
  const pagoCompleto = esperado > 0 && totalPagado >= esperado;
  const semanasPagadas = cuotaCiclo > 0 ? Math.floor(totalPagado / cuotaCiclo) : 0;
  const gananciaEntrega = totalPagado * tasaEntrega;
  const totalEntrega = totalPagado + gananciaEntrega;

  const textos = {
    congelar: {
      title: 'Congelar participante',
      message: `${participant.nombre} no podrá seguir pagando en ${participant.anio} y al final recibirá su ahorro más solo el ${formatPct(participant.tasa_congelado ?? 0.03)} de ganancia, en vez del ${formatPct(participant.tasa_normal ?? 0.12)}.`,
      confirmText: 'Congelar',
      requireText: 'CONGELAR',
    },
    descongelar: {
      title: 'Quitar congelamiento',
      message: `${participant.nombre} vuelve a estar activo: podrá pagar de nuevo y recupera la ganancia normal.`,
      confirmText: 'Descongelar',
      variant: 'normal',
    },
    archivar: {
      title: 'Archivar participante',
      message: `${participant.nombre} deja de aparecer en las listas de todos los años y no se le pueden registrar pagos. No se borra nada: se puede restaurar cuando quieras.`,
      confirmText: 'Archivar',
      requireText: 'ARCHIVAR',
    },
    restaurar: {
      title: 'Restaurar participante',
      message: `${participant.nombre} vuelve a aparecer en las listas con todos sus pagos.`,
      confirmText: 'Restaurar',
      variant: 'normal',
    },
    eliminar: {
      title: '¿Seguro que quieres eliminar a este participante?',
      message: `Se borrará PARA SIEMPRE a ${participant.nombre} con todos sus pagos, de todos los años, y su historial de entregas. Esto no se puede deshacer. Si solo quieres sacarlo de la lista, usa "Archivar".`,
      confirmText: 'Eliminar para siempre',
      requireText: 'ELIMINAR',
    },
    deshacer: {
      title: 'Deshacer entrega',
      message: `La entrega de ${formatCOP(participant.monto_entregado || participant.total_a_recibir)} a ${participant.nombre} en el ciclo ${participant.anio} se borrará y volverá a quedar "por entregar". Sus pagos no cambian. Úsalo solo si la entrega se registró por error.`,
      confirmText: 'Deshacer entrega',
      requireText: 'DESHACER',
    },
    quitar: {
      title: `Quitar del ciclo ${participant.anio}`,
      message: `${participant.nombre} no participa en ${participant.anio}: sale de la lista de ese año. Sus otros años no cambian y lo puedes volver a inscribir.`,
      confirmText: 'Quitar del ciclo',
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
              <span className="text-xs font-bold px-2.5 py-1 rounded-full bg-[#13294B] text-white">Ciclo {participant.anio}</span>
            </div>
            <p className="text-sm text-[#5B6B84]">Código: {participant.codigo || '—'}</p>
            <p className="text-sm text-[#5B6B84]">
              {participant.cedula ? `Cédula: ${participant.cedula}` : 'Sin cédula (aún no puede consultar sus aportes)'}
            </p>
            {participant.telefono && <p className="text-sm text-[#5B6B84]">Tel: {participant.telefono}</p>}
            {participant.inscrito && <p className="text-sm text-[#5B6B84]">Cuota {participant.anio}: {formatCOP(participant.cuota_semanal)}/semana</p>}
          </div>
          <button data-testid="close-modal" onClick={onClose} className="text-[#5B6B84] hover:text-[#16213A] transition-colors">
            <X className="w-6 h-6" />
          </button>
        </div>

        {error && (
          <div className="bg-[#FBEAE9] border border-[#9C3838] text-[#9C3838] rounded-xl px-4 py-3 text-sm font-medium mb-4">
            {error}
          </div>
        )}

        {/* Avisos de estado */}
        {entregado && (
          <div data-testid="aviso-entregado" className="bg-[#E4F2E8] border border-[#2E6B45]/30 rounded-xl px-4 py-3 mb-4 flex flex-col md:flex-row md:items-center gap-3">
            <CheckCircle2 className="w-5 h-5 text-[#2E6B45] shrink-0" />
            <p className="text-sm text-[#16213A] flex-1">
              {estado === 'retirado' ? <strong>Retiró su ahorro antes de la fecha</strong> : <strong>Ya se le entregó su ahorro</strong>}
              {' '}de {participant.anio}: {formatCOP(participant.monto_entregado ?? participant.total_a_recibir)}
              {' '}(interés del {formatPct(tasa)}{participant.tasa_especial ? ', especial' : ''})
              {participant.fecha_entrega ? ` el ${formatDate(participant.fecha_entrega)}` : ''}
              {participant.entregado_por ? ` (por ${participant.entregado_por})` : ''}.
            </p>
            <button
              data-testid="btn-comprobante"
              onClick={() => descargar(`/admin/export/comprobante/${participantId}`, `comprobante_entrega_${identificador}_${participant.anio}.pdf`)}
              className="bg-[#2E6B45] text-white hover:bg-[#3A7F55] rounded-xl px-4 py-2 text-sm font-bold flex items-center gap-2"
            >
              <FileSignature className="w-4 h-4" /> Comprobante
            </button>
          </div>
        )}
        {debeCongelarse && (
          <div data-testid="aviso-congelar" className="bg-[#FBF3E0] border border-[#8A6A1F]/40 rounded-xl px-4 py-3 mb-4 flex flex-col md:flex-row md:items-center gap-3">
            <AlertTriangle className="w-5 h-5 text-[#8A6A1F] shrink-0" />
            <p className="text-sm text-[#16213A] flex-1">
              Lleva <strong>{participant.semanas_atrasado} semanas</strong> sin completar sus pagos. Si lo decides, puedes
              <strong> congelarlo</strong> (ya no paga y gana el {formatPct(participant.tasa_congelado ?? 0.03)}).
              Mientras no lo congeles, puede seguir pagando normalmente.
            </p>
            {esAdmin && (
              <button onClick={() => setAccion('congelar')} className="bg-[#13294B] text-white hover:bg-[#1E3A66] rounded-xl px-4 py-2 text-sm font-bold flex items-center gap-2">
                <Snowflake className="w-4 h-4" /> Congelar
              </button>
            )}
          </div>
        )}
        {estado === 'congelado' && (
          <div className="bg-[#E3F0F7] border border-[#1F5F7A]/30 rounded-xl px-4 py-3 mb-4 text-sm text-[#1F5F7A]">
            <strong>Congelado</strong>{participant.fecha_congelado ? ` desde el ${formatDate(participant.fecha_congelado)}` : ''}: no se le reciben más pagos
            en {participant.anio} y en la entrega recibe su ahorro más el {formatPct(tasa)}.
          </div>
        )}
        {estado === 'archivado' && (
          <div className="bg-[#F1EFEA] border border-[#6B6457]/30 rounded-xl px-4 py-3 mb-4 text-sm text-[#6B6457]">
            <strong>Archivado</strong>: no aparece en las listas ni cuenta en los totales. Sus pagos se conservan.
          </div>
        )}
        {estado === 'no_inscrito' && (
          <div className="bg-[#EEF0F3] border border-[#5B6B84]/30 rounded-xl px-4 py-3 mb-4">
            <p className="text-sm text-[#16213A] mb-3">
              <strong>No está inscrito en el ciclo {participant.anio}.</strong> Para que participe, escribe su cuota semanal de este año.
            </p>
            <div className="flex flex-col sm:flex-row gap-2">
              <input
                data-testid="input-cuota-inscribir"
                type="number"
                min="1"
                placeholder="Cuota semanal, ej: 100000"
                value={cuotaInscribir}
                onChange={(e) => setCuotaInscribir(e.target.value)}
                className="flex-1 bg-white border border-[#E5E3DB] text-[#16213A] rounded-xl px-4 py-2 focus:outline-none focus:ring-2 focus:ring-[#13294B]/20"
              />
              <button data-testid="btn-inscribir" onClick={inscribir} className="bg-[#13294B] text-white hover:bg-[#1E3A66] rounded-xl px-4 py-2 font-bold flex items-center justify-center gap-2">
                <UserPlus className="w-4 h-4" /> Inscribir en {participant.anio}
              </button>
            </div>
          </div>
        )}

        {participant.inscrito && (
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4 mb-6">
            <div className="bg-[#F9F8F6] border border-[#E5E3DB] rounded-xl p-4">
              <p className="text-xs font-bold uppercase tracking-wider text-[#5B6B84] mb-1">Total Pagado</p>
              <p data-testid="total-pagado" className="text-2xl font-bold text-[#16213A]">{formatCOP(totalPagado)}</p>
            </div>
            <div className="bg-[#E9EEF6] rounded-xl p-4">
              <p className="text-xs font-bold uppercase tracking-wider text-[#24508A] mb-1">Ganancia ({formatPct(tasa)})</p>
              <p data-testid="ganancia" className="text-2xl font-bold text-[#24508A]">{formatCOP(participant.ganancia_final || 0)}</p>
            </div>
            <div className={`${entregado ? 'bg-[#E4F2E8]' : 'bg-[#FBF3E0]'} rounded-xl p-4`}>
              <p className={`text-xs font-bold uppercase tracking-wider mb-1 ${entregado ? 'text-[#2E6B45]' : 'text-[#8A6A1F]'}`}>
                {entregado ? 'Entregado' : 'Total a Recibir'}
              </p>
              <p data-testid="total-recibir" className={`text-2xl font-bold ${entregado ? 'text-[#2E6B45]' : 'text-[#8A6A1F]'}`}>
                {formatCOP(participant.total_a_recibir || 0)}
              </p>
            </div>
          </div>
        )}

        <div className="flex flex-wrap gap-2 mb-6">
          {estado === 'activo' && (
            <button data-testid="btn-registrar-pago-detalle" onClick={() => setShowPago(true)} className={`${btnBase} bg-[#13294B] text-white hover:bg-[#1E3A66]`}>
              <Plus className="w-5 h-5" /> Registrar Pago
            </button>
          )}
          {esAdmin && totalPagado > 0 && (estado === 'activo' || estado === 'congelado') && (
            <button data-testid="btn-mark-delivered" onClick={() => setShowEntrega(true)} className={`${btnBase} bg-[#9C7A2E] text-white hover:bg-[#B08D3C]`}>
              <DollarSign className="w-5 h-5" /> Registrar Entrega
            </button>
          )}
          <button data-testid="btn-edit-participant" onClick={() => setShowEditParticipant(true)} className={`${btnBase} bg-[#F9F8F6] text-[#13294B] hover:bg-[#E5E3DB] border border-[#E5E3DB]`}>
            <UserCog className="w-5 h-5" /> Editar Datos
          </button>
          {participant.inscrito && (
            <button
              data-testid="btn-download-statement"
              onClick={() => descargar(`/admin/export/participant/${participantId}`, `estado_cuenta_${identificador}_${participant.anio}.pdf`)}
              className={`${btnBase} bg-[#E9EEF6] text-[#24508A] hover:bg-[#D6E0EF] border border-[#24508A]/20`}
            >
              <FileDown className="w-5 h-5" /> Estado de cuenta
            </button>
          )}
        </div>

        {esAdmin && (
          <div className="flex flex-wrap gap-2 mb-6 pt-4 border-t border-[#E5E3DB]">
            {estado === 'activo' && !debeCongelarse && (
              <button data-testid="btn-congelar" onClick={() => setAccion('congelar')} className={`${btnBase} bg-[#E3F0F7] text-[#1F5F7A] hover:bg-[#D2E6F1] border border-[#1F5F7A]/20`}>
                <Snowflake className="w-5 h-5" /> Congelar
              </button>
            )}
            {estado === 'congelado' && (
              <button data-testid="btn-descongelar" onClick={() => setAccion('descongelar')} className={`${btnBase} bg-[#F9F8F6] text-[#13294B] hover:bg-[#E5E3DB] border border-[#E5E3DB]`}>
                <Sun className="w-5 h-5" /> Descongelar
              </button>
            )}
            {entregado && (
              <button data-testid="btn-deshacer-entrega" onClick={() => setAccion('deshacer')} className={`${btnBase} bg-[#F9F8F6] text-[#8A6A1F] hover:bg-[#FBF3E0] border border-[#8A6A1F]/30`}>
                <Undo2 className="w-5 h-5" /> Deshacer entrega
              </button>
            )}
            {participant.inscrito && numPagos === 0 && !entregado && estado !== 'archivado' && (
              <button data-testid="btn-quitar-ciclo" onClick={() => setAccion('quitar')} className={`${btnBase} bg-[#F9F8F6] text-[#5B6B84] hover:bg-[#EEF0F3] border border-[#E5E3DB]`}>
                <UserMinus className="w-5 h-5" /> Quitar del ciclo {participant.anio}
              </button>
            )}
            {estado === 'archivado' ? (
              <button data-testid="btn-restaurar" onClick={() => setAccion('restaurar')} className={`${btnBase} bg-[#13294B] text-white hover:bg-[#1E3A66]`}>
                <RotateCcw className="w-5 h-5" /> Restaurar
              </button>
            ) : (
              <button data-testid="btn-archivar" onClick={() => setAccion('archivar')} className={`${btnBase} bg-[#F1EFEA] text-[#6B6457] hover:bg-[#E6E2D8] border border-[#6B6457]/20`}>
                <Archive className="w-5 h-5" /> Archivar
              </button>
            )}
            <button data-testid="btn-eliminar" onClick={() => setAccion('eliminar')} className={`${btnBase} bg-white text-[#9C3838] hover:bg-[#FBEAE9] border border-[#9C3838]/40`}>
              <Trash2 className="w-5 h-5" /> Eliminar
            </button>
          </div>
        )}

        {participant.inscrito && (
          <div>
            <h3 className="text-xl font-bold text-[#16213A] mb-4" style={{ fontFamily: 'Georgia, serif' }}>
              Pagos del ciclo {participant.anio} ({numPagos})
            </h3>
            {entregado && numPagos > 0 && (
              <p className="text-xs text-[#5B6B84] mb-3">Ya se entregó: los pagos quedan como registro y no se pueden cambiar (salvo que deshagas la entrega).</p>
            )}

            {numPagos > 0 ? (
              <div className="space-y-3">
                {participant.payments.map((payment) => {
                  const semanas = payment.semanas_cubiertas || [];
                  const semanasText = payment.es_abono_parcial
                    ? `Abono parcial a semana ${semanas[0] || '?'}`
                    : semanas.length > 0
                    ? `Semana${semanas.length > 1 ? 's' : ''} ${semanas.length > 6 ? `${semanas[0]} a ${semanas[semanas.length - 1]}` : semanas.join(', ')}`
                    : 'Pago registrado';
                  return (
                    <div key={payment._id} data-testid={`payment-detail-${payment._id}`} className="flex flex-col md:flex-row justify-between md:items-center p-4 bg-[#F9F8F6] border border-[#E5E3DB] rounded-xl gap-3">
                      <div className="flex-1">
                        <div className="flex items-center gap-2 mb-1 flex-wrap">
                          <p className="font-bold text-[#16213A]">{semanasText}</p>
                          <span className="text-xs bg-[#E5E3DB] text-[#5B6B84] px-2 py-1 rounded-full">{payment.encargado?.name || 'Desconocido'}</span>
                          {payment.medio === 'transferencia' && (
                            <span className="text-xs bg-[#FBF3E0] text-[#8A6A1F] px-2 py-1 rounded-full inline-flex items-center gap-1">
                              <Landmark className="w-3 h-3" /> Transferencia
                            </span>
                          )}
                        </div>
                        <p className="text-sm text-[#5B6B84]">{formatDate(payment.fecha)}</p>
                        {payment.nota && <p className="text-sm text-[#5B6B84] mt-1 italic">{payment.nota}</p>}
                      </div>
                      <div className="flex items-center justify-between md:justify-end gap-3">
                        <p className="text-lg font-bold text-[#24508A]">{formatCOP(payment.monto)}</p>
                        {!entregado && (
                          <>
                            <button data-testid={`edit-payment-${payment._id}`} onClick={() => setPaymentToEdit(payment)} className="text-[#13294B] hover:text-[#1E3A66] transition-colors p-1" title="Editar">
                              <Edit2 className="w-5 h-5" />
                            </button>
                            <button data-testid={`delete-payment-${payment._id}`} onClick={() => setPaymentToDelete(payment)} className="text-[#9C3838] hover:text-[#B04A4A] transition-colors p-1" title="Eliminar">
                              <Trash2 className="w-5 h-5" />
                            </button>
                          </>
                        )}
                      </div>
                    </div>
                  );
                })}
              </div>
            ) : (
              <p className="text-center text-[#5B6B84] py-8">No hay pagos registrados en {participant.anio}</p>
            )}
          </div>
        )}

        {participant.anios && participant.anios.length > 0 && (
          <div className="mt-8">
            <h3 className="text-xl font-bold text-[#16213A] mb-4 flex items-center gap-2" style={{ fontFamily: 'Georgia, serif' }}>
              <History className="w-5 h-5" /> Sus años en el fondo
            </h3>
            <div className="space-y-2">
              {participant.anios.map((a) => {
                const entrega = (participant.cycles || []).find((c) => c.anio === a.anio);
                return (
                  <div key={a.anio} className={`p-3 rounded-xl border flex flex-wrap justify-between items-center gap-2 ${a.anio === participant.anio ? 'border-[#13294B] bg-[#E9EEF6]' : 'border-[#E5E3DB] bg-[#F9F8F6]'}`}>
                    <div>
                      <p className="font-bold text-[#13294B]">Ciclo {a.anio}</p>
                      <p className="text-xs text-[#5B6B84]">Cuota {formatCOP(a.cuota_semanal)}/semana</p>
                    </div>
                    <div className="text-right">
                      {a.entregado ? (
                        <>
                          <p className="text-xs text-[#2E6B45] font-bold">
                            {a.tipo_entrega === 'anticipado' ? 'Retiró antes' : 'Entregado'}{entrega ? ` el ${formatDate(entrega.fecha_entrega)}` : ''}
                          </p>
                          <p className="font-bold text-[#2E6B45]">{formatCOP(a.monto_entregado)}</p>
                          {entrega && (
                            <p className="text-xs text-[#5B6B84]">
                              Ahorró {formatCOP(entrega.total_pagado)} + ganancia {formatCOP(entrega.ganancia)}
                              {entrega.interes_rate_usado != null ? ` (${formatPct(entrega.interes_rate_usado)}${entrega.tasa_especial ? ', especial' : ''})` : ''}
                            </p>
                          )}
                        </>
                      ) : (
                        <p className="text-xs text-[#8A6A1F] font-bold">Por entregar</p>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        )}

        {showEntrega && (
          <div className="fixed inset-0 bg-black/50 flex items-center justify-center p-4 z-[100]" onClick={cerrarEntrega}>
            <div className="bg-white border border-[#E5E3DB] rounded-2xl p-6 w-full max-w-md max-h-[90vh] overflow-y-auto" onClick={(e) => e.stopPropagation()} style={{ fontFamily: 'Manrope, sans-serif' }} data-testid="mark-delivered-modal">
              <div className="flex items-center gap-3 mb-4">
                <div className="bg-[#FBF3E0] p-2 rounded-xl"><DollarSign className="w-6 h-6 text-[#8A6A1F]" /></div>
                <h3 className="text-xl font-bold text-[#13294B]" style={{ fontFamily: 'Georgia, serif' }}>Registrar Entrega · {participant.anio}</h3>
              </div>

              <p className="text-sm font-bold uppercase tracking-wider text-[#5B6B84] mb-2">Tipo de entrega</p>
              <div className="grid grid-cols-1 gap-2 mb-4">
                <label className={`flex gap-3 p-3 rounded-xl border cursor-pointer ${tipoEntrega === 'final' ? 'border-[#13294B] bg-[#E9EEF6]' : 'border-[#E5E3DB]'}`}>
                  <input type="radio" name="tipo" value="final" checked={tipoEntrega === 'final'} onChange={() => { setTipoEntrega('final'); setTasaPct(null); }} data-testid="tipo-final" className="mt-1" />
                  <span>
                    <span className="block font-bold text-[#16213A]">Entrega final del ciclo</span>
                    <span className="block text-xs text-[#5B6B84]">En la fecha de entrega. Ganancia del {formatPct(tasa)}{estado === 'congelado' ? ' (congelado)' : ''}.</span>
                  </span>
                </label>
                <label className={`flex gap-3 p-3 rounded-xl border cursor-pointer ${tipoEntrega === 'anticipado' ? 'border-[#13294B] bg-[#E9EEF6]' : 'border-[#E5E3DB]'}`}>
                  <input type="radio" name="tipo" value="anticipado" checked={tipoEntrega === 'anticipado'} onChange={() => { setTipoEntrega('anticipado'); setTasaPct(null); }} data-testid="tipo-anticipado" className="mt-1" />
                  <span>
                    <span className="block font-bold text-[#16213A]">Retiro antes de la fecha</span>
                    <span className="block text-xs text-[#5B6B84]">La persona pide su ahorro antes. Se entrega <strong>sin intereses</strong> y no sigue pagando este ciclo.</span>
                  </span>
                </label>
              </div>

              {esperado > 0 && (
                <div data-testid="entrega-completo" className={`rounded-xl px-3 py-2 mb-4 text-sm border ${pagoCompleto ? 'bg-[#E4F2E8] border-[#2E6B45]/30 text-[#2E6B45]' : 'bg-[#FBF3E0] border-[#8A6A1F]/30 text-[#8A6A1F]'}`}>
                  {pagoCompleto
                    ? <><strong>Pagó completo</strong> ({participant.semanas_ciclo} semanas).</>
                    : <><strong>No pagó completo:</strong> pagó {semanasPagadas} de {participant.semanas_ciclo} semanas, le faltaron {formatCOP(esperado - totalPagado)}. Si acordaron otro interés, escríbelo abajo.</>}
                </div>
              )}

              <div className="mb-4">
                <label className="block text-sm font-bold uppercase tracking-wider text-[#5B6B84] mb-2">Interés con el que entregas</label>
                <div className="flex items-center gap-2">
                  <input
                    data-testid="entrega-tasa"
                    type="number"
                    inputMode="decimal"
                    step="0.1"
                    min="0"
                    max="100"
                    value={pctTexto}
                    onChange={(e) => setTasaPct(e.target.value)}
                    className={`bg-[#F9F8F6] border text-[#16213A] rounded-xl px-4 py-3 w-32 text-lg font-bold focus:outline-none focus:ring-2 focus:ring-[#13294B]/20 ${tasaValida ? 'border-[#E5E3DB]' : 'border-[#9C3838]'}`}
                  />
                  <span className="text-lg font-bold text-[#16213A]">%</span>
                  {tasaEspecial && (
                    <button type="button" onClick={() => setTasaPct(null)} className="ml-auto text-xs font-bold text-[#13294B] underline">
                      Volver al {formatPct(tasaReglamento)}
                    </button>
                  )}
                </div>
                <p className={`text-xs mt-2 ${tasaEspecial ? 'text-[#8A6A1F] font-medium' : 'text-[#5B6B84]'}`}>
                  {!tasaValida
                    ? 'Escribe un interés entre 0 y 100.'
                    : tasaEspecial
                    ? `Interés especial: el reglamento dice ${formatPct(tasaReglamento)}. Quedará guardado que se entregó al ${formatPct(tasaEntrega)}.`
                    : `Es el del reglamento. Si a esta persona le entregas con otro interés, cámbialo aquí.`}
                </p>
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

              <div className="bg-[#E9EEF6] border border-[#24508A]/30 rounded-xl p-3 mb-4">
                <p className="text-xs text-[#24508A]">
                  Los pagos <strong>no se borran</strong>: {participant.nombre} queda marcado como <strong>entregado</strong> en {participant.anio} y se sigue
                  viendo lo que pagó y lo que recibió. Después puedes descargar el comprobante para firmar. Si te equivocas, se puede deshacer.
                </p>
              </div>

              <label className="block text-sm font-medium text-[#5B6B84] mb-2">
                Escribe <span className="font-bold text-[#9C3838]">ENTREGAR</span> para confirmar:
              </label>
              <input data-testid="confirm-delivery-text" type="text" value={confirmTextDelivery} onChange={(e) => setConfirmTextDelivery(e.target.value)} className="bg-[#F9F8F6] border border-[#E5E3DB] text-[#16213A] rounded-xl px-4 py-3 w-full focus:outline-none focus:ring-2 focus:ring-[#9C3838]/20 focus:border-[#9C3838] transition-all mb-5" autoFocus />

              <div className="flex gap-3">
                <button data-testid="cancel-mark-delivered" onClick={cerrarEntrega} className="flex-1 bg-[#F9F8F6] text-[#13294B] border border-[#E5E3DB] hover:bg-[#E5E3DB] rounded-xl px-6 py-3 font-bold transition-all">Cancelar</button>
                <button data-testid="confirm-mark-delivered" onClick={handleEntrega} disabled={confirmTextDelivery !== 'ENTREGAR' || !tasaValida} className="flex-1 bg-[#9C7A2E] text-white hover:bg-[#B08D3C] rounded-xl px-6 py-3 font-bold transition-all disabled:opacity-50 disabled:cursor-not-allowed">Confirmar Entrega</button>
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

        {accion && <ConfirmDialog {...textos[accion]} onConfirm={ejecutarAccion} onCancel={() => setAccion(null)} />}

        {paymentToEdit && <EditPaymentModal payment={paymentToEdit} onClose={() => setPaymentToEdit(null)} onSuccess={recargar} />}

        {showPago && (
          <CreatePaymentModal
            participants={[{ ...participant, _id: participantId }]}
            participanteInicial={participantId}
            anio={participant.anio}
            onClose={() => setShowPago(false)}
            onSuccess={recargar}
          />
        )}

        {showEditParticipant && (
          <EditParticipantModal participant={participant} onClose={() => setShowEditParticipant(false)} onSuccess={recargar} />
        )}
      </div>
    </div>
  );
};

export default ParticipantDetailModal;
