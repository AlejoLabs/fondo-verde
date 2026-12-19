import React, { useState } from 'react';
import axios from 'axios';
import { X } from 'lucide-react';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const CreateParticipantModal = ({ onClose, onSuccess, anio }) => {
  const [formData, setFormData] = useState({
    cedula: '',
    nombre: '',
    cuota_semanal: '',
    telefono: ''
  });
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setLoading(true);

    try {
      await axios.post(
        `${API}/admin/participants`,
        {
          ...formData,
          cuota_semanal: parseFloat(formData.cuota_semanal),
          ...(anio ? { anio } : {})
        },
        { withCredentials: true }
      );
      onSuccess();
      onClose();
    } catch (err) {
      const detail = err.response?.data?.detail;
      if (typeof detail === 'string') {
        setError(detail);
      } else if (Array.isArray(detail)) {
        setError(detail.map(e => e.msg || JSON.stringify(e)).join(' '));
      } else {
        setError('Error al crear participante');
      }
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="fixed inset-0 bg-black/50 flex items-center justify-center p-4 z-50" onClick={onClose}>
      <div
        className="bg-white border border-[#E5E3DB] rounded-2xl p-6 w-full max-w-md max-h-[90vh] overflow-y-auto"
        onClick={(e) => e.stopPropagation()}
        style={{ fontFamily: 'Manrope, sans-serif' }}
      >
        <div className="flex justify-between items-center mb-6">
          <h2 className="text-2xl font-bold text-[#13294B]" style={{ fontFamily: 'Georgia, serif' }}>
            Nuevo Participante
          </h2>
          <button
            data-testid="close-modal"
            onClick={onClose}
            className="text-[#5B6B84] hover:text-[#16213A] transition-colors"
          >
            <X className="w-6 h-6" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label className="block text-sm font-bold uppercase tracking-wider text-[#5B6B84] mb-2">
              Número de Cédula (Opcional)
            </label>
            <input
              data-testid="modal-nuevo-participante-cedula"
              type="text"
              value={formData.cedula}
              onChange={(e) => setFormData({ ...formData, cedula: e.target.value })}
              className="bg-[#F9F8F6] border border-[#E5E3DB] text-[#16213A] rounded-xl px-4 py-3 w-full focus:outline-none focus:ring-2 focus:ring-[#13294B]/20 focus:border-[#13294B] transition-all"
            />
            <p className="text-xs text-[#5B6B84] mt-2">
              Si no la das ahora, el participante recibe un código único automático y podrás agregar la cédula después. Sin cédula, nadie puede consultar sus aportes todavía.
            </p>
          </div>

          <div>
            <label className="block text-sm font-bold uppercase tracking-wider text-[#5B6B84] mb-2">
              Nombre Completo *
            </label>
            <input
              data-testid="modal-nuevo-participante-nombre"
              type="text"
              required
              value={formData.nombre}
              onChange={(e) => setFormData({ ...formData, nombre: e.target.value })}
              className="bg-[#F9F8F6] border border-[#E5E3DB] text-[#16213A] rounded-xl px-4 py-3 w-full focus:outline-none focus:ring-2 focus:ring-[#13294B]/20 focus:border-[#13294B] transition-all"
            />
          </div>

          <div>
            <label className="block text-sm font-bold uppercase tracking-wider text-[#5B6B84] mb-2">
              Cuota Semanal ($) *
            </label>
            <input
              data-testid="modal-nuevo-participante-cuota"
              type="number"
              step="0.01"
              required
              value={formData.cuota_semanal}
              onChange={(e) => setFormData({ ...formData, cuota_semanal: e.target.value })}
              className="bg-[#F9F8F6] border border-[#E5E3DB] text-[#16213A] rounded-xl px-4 py-3 w-full focus:outline-none focus:ring-2 focus:ring-[#13294B]/20 focus:border-[#13294B] transition-all"
            />
          </div>

          <div>
            <label className="block text-sm font-bold uppercase tracking-wider text-[#5B6B84] mb-2">
              Teléfono (Opcional)
            </label>
            <input
              data-testid="modal-nuevo-participante-telefono"
              type="text"
              value={formData.telefono}
              onChange={(e) => setFormData({ ...formData, telefono: e.target.value })}
              className="bg-[#F9F8F6] border border-[#E5E3DB] text-[#16213A] rounded-xl px-4 py-3 w-full focus:outline-none focus:ring-2 focus:ring-[#13294B]/20 focus:border-[#13294B] transition-all"
            />
          </div>

          {error && (
            <div data-testid="error-message" className="bg-[#FBEAE9] border border-[#9C3838] text-[#9C3838] rounded-xl px-4 py-3 text-sm font-medium">
              {error}
            </div>
          )}

          <div className="flex gap-3">
            <button
              type="button"
              onClick={onClose}
              className="flex-1 bg-[#F9F8F6] text-[#13294B] border border-[#E5E3DB] hover:bg-[#E5E3DB] rounded-xl px-6 py-3 font-bold transition-all"
            >
              Cancelar
            </button>
            <button
              data-testid="submit-nuevo-participante"
              type="submit"
              disabled={loading}
              className="flex-1 bg-[#13294B] text-white hover:bg-[#1E3A66] rounded-xl px-6 py-3 font-bold transition-all disabled:opacity-50"
            >
              {loading ? 'Creando...' : 'Crear'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
};

export default CreateParticipantModal;
