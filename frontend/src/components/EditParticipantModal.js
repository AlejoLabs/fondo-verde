import React, { useState } from 'react';
import axios from 'axios';
import { X } from 'lucide-react';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const EditParticipantModal = ({ participant, onClose, onSuccess }) => {
  const [formData, setFormData] = useState({
    nombre: participant.nombre || '',
    cuota_semanal: participant.cuota_semanal?.toString() || '',
    telefono: participant.telefono || '',
    cedula: participant.cedula || ''
  });
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  // Regla: la cuota es fija durante el ciclo (año). Solo se puede cambiar si aún no tiene pagos en ese año.
  const inscrito = participant.inscrito !== false;
  const cuotaBloqueada = !inscrito || (participant.payments?.length || 0) > 0;

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setLoading(true);
    try {
      await axios.put(`${API}/admin/participants/${participant._id}`, {
        nombre: formData.nombre,
        ...(cuotaBloqueada ? {} : { cuota_semanal: parseFloat(formData.cuota_semanal), anio: participant.anio }),
        telefono: formData.telefono,
        ...(formData.cedula.trim() ? { cedula: formData.cedula.trim() } : {})
      });
      onSuccess();
      onClose();
    } catch (err) {
      const detail = err.response?.data?.detail;
      setError(typeof detail === 'string' ? detail : 'Error al actualizar participante');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="fixed inset-0 bg-black/50 flex items-center justify-center p-4 z-[90]" onClick={onClose}>
      <div className="bg-white border border-[#E5E3DB] rounded-2xl p-6 w-full max-w-md" onClick={(e) => e.stopPropagation()} style={{ fontFamily: 'Manrope, sans-serif' }}>
        <div className="flex justify-between items-center mb-6">
          <h2 className="text-2xl font-bold text-[#13294B]" style={{ fontFamily: 'Georgia, serif' }}>
            Editar Participante
          </h2>
          <button data-testid="close-edit-participant" onClick={onClose} className="text-[#5B6B84] hover:text-[#16213A]">
            <X className="w-6 h-6" />
          </button>
        </div>

        <div className="bg-[#F9F8F6] border border-[#E5E3DB] rounded-xl p-3 text-sm mb-4">
          <p className="text-[#5B6B84]">Código: <span className="font-bold text-[#16213A]">{participant.codigo || '—'}</span></p>
          <p className="text-xs text-[#5B6B84] mt-1">Identificador único, no cambia.</p>
        </div>

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label className="block text-sm font-bold uppercase tracking-wider text-[#5B6B84] mb-2">Número de Cédula (Opcional)</label>
            <input data-testid="edit-input-cedula" type="text" value={formData.cedula} onChange={(e) => setFormData({ ...formData, cedula: e.target.value })} className="bg-[#F9F8F6] border border-[#E5E3DB] text-[#16213A] rounded-xl px-4 py-3 w-full focus:outline-none focus:ring-2 focus:ring-[#13294B]/20 focus:border-[#13294B]" />
            {!participant.cedula && (
              <p className="text-xs text-[#8A6A1F] mt-2">Este participante todavía no tiene cédula: no puede consultar sus aportes hasta que se la agregues aquí.</p>
            )}
          </div>
          <div>
            <label className="block text-sm font-bold uppercase tracking-wider text-[#5B6B84] mb-2">Nombre *</label>
            <input data-testid="edit-input-nombre" type="text" required value={formData.nombre} onChange={(e) => setFormData({ ...formData, nombre: e.target.value })} className="bg-[#F9F8F6] border border-[#E5E3DB] text-[#16213A] rounded-xl px-4 py-3 w-full focus:outline-none focus:ring-2 focus:ring-[#13294B]/20 focus:border-[#13294B]" />
          </div>
          <div>
            <label className="block text-sm font-bold uppercase tracking-wider text-[#5B6B84] mb-2">Cuota Semanal *</label>
            <input data-testid="edit-input-cuota" type="number" step="0.01" min="1" required disabled={cuotaBloqueada} value={formData.cuota_semanal} onChange={(e) => setFormData({ ...formData, cuota_semanal: e.target.value })} className="bg-[#F9F8F6] border border-[#E5E3DB] text-[#16213A] rounded-xl px-4 py-3 w-full focus:outline-none focus:ring-2 focus:ring-[#13294B]/20 focus:border-[#13294B] disabled:opacity-60 disabled:cursor-not-allowed" />
            <p className="text-xs text-[#8A6A1F] mt-2">
              {!inscrito
                ? `No está inscrito en ${participant.anio}: la cuota se define al inscribirlo.`
                : cuotaBloqueada
                ? `Cuota de ${participant.anio}: es fija porque ya tiene pagos en ese año. En el próximo ciclo la puedes cambiar.`
                : `Cuota de ${participant.anio}: queda fija cuando se registre el primer pago de ese año.`}
            </p>
          </div>
          <div>
            <label className="block text-sm font-bold uppercase tracking-wider text-[#5B6B84] mb-2">Teléfono</label>
            <input data-testid="edit-input-telefono" type="text" value={formData.telefono} onChange={(e) => setFormData({ ...formData, telefono: e.target.value })} className="bg-[#F9F8F6] border border-[#E5E3DB] text-[#16213A] rounded-xl px-4 py-3 w-full focus:outline-none focus:ring-2 focus:ring-[#13294B]/20 focus:border-[#13294B]" />
          </div>
          {error && <div className="bg-[#FBEAE9] border border-[#9C3838] text-[#9C3838] rounded-xl px-4 py-3 text-sm">{error}</div>}
          <div className="flex gap-3">
            <button type="button" onClick={onClose} className="flex-1 bg-[#F9F8F6] text-[#13294B] border border-[#E5E3DB] hover:bg-[#E5E3DB] rounded-xl px-6 py-3 font-bold">Cancelar</button>
            <button data-testid="submit-edit-participant" type="submit" disabled={loading} className="flex-1 bg-[#13294B] text-white hover:bg-[#1E3A66] rounded-xl px-6 py-3 font-bold disabled:opacity-50">{loading ? 'Guardando...' : 'Guardar'}</button>
          </div>
        </form>
      </div>
    </div>
  );
};

export default EditParticipantModal;
