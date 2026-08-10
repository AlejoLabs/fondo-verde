import React, { useState } from 'react';
import axios from 'axios';
import { X } from 'lucide-react';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const CreateStaffModal = ({ onClose }) => {
  const [formData, setFormData] = useState({
    email: '',
    password: '',
    name: ''
  });
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setSuccess('');
    setLoading(true);

    try {
      await axios.post(
        `${API}/admin/staff`,
        formData,
        { withCredentials: true }
      );
      setSuccess('Usuario staff creado exitosamente');
      setTimeout(() => {
        onClose();
      }, 1500);
    } catch (err) {
      const detail = err.response?.data?.detail;
      if (typeof detail === 'string') {
        setError(detail);
      } else if (Array.isArray(detail)) {
        setError(detail.map(e => e.msg || JSON.stringify(e)).join(' '));
      } else {
        setError('Error al crear usuario staff');
      }
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="fixed inset-0 bg-black/50 flex items-center justify-center p-4 z-50" onClick={onClose}>
      <div
        className="bg-white border border-[#E5E3DB] rounded-2xl p-6 w-full max-w-md"
        onClick={(e) => e.stopPropagation()}
        style={{ fontFamily: 'Manrope, sans-serif' }}
      >
        <div className="flex justify-between items-center mb-6">
          <h2 className="text-2xl font-bold text-[#1E3B2D]" style={{ fontFamily: 'Cabinet Grotesk, sans-serif' }}>
            Crear Usuario Staff
          </h2>
          <button
            data-testid="close-modal"
            onClick={onClose}
            className="text-[#6B7A72] hover:text-[#1C2420] transition-colors"
          >
            <X className="w-6 h-6" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label className="block text-sm font-bold uppercase tracking-wider text-[#6B7A72] mb-2">
              Nombre Completo *
            </label>
            <input
              data-testid="input-name"
              type="text"
              required
              value={formData.name}
              onChange={(e) => setFormData({ ...formData, name: e.target.value })}
              className="bg-[#F9F8F6] border border-[#E5E3DB] text-[#1C2420] rounded-xl px-4 py-3 w-full focus:outline-none focus:ring-2 focus:ring-[#1E3B2D]/20 focus:border-[#1E3B2D] transition-all"
            />
          </div>

          <div>
            <label className="block text-sm font-bold uppercase tracking-wider text-[#6B7A72] mb-2">
              Email *
            </label>
            <input
              data-testid="input-email"
              type="email"
              required
              value={formData.email}
              onChange={(e) => setFormData({ ...formData, email: e.target.value })}
              className="bg-[#F9F8F6] border border-[#E5E3DB] text-[#1C2420] rounded-xl px-4 py-3 w-full focus:outline-none focus:ring-2 focus:ring-[#1E3B2D]/20 focus:border-[#1E3B2D] transition-all"
            />
          </div>

          <div>
            <label className="block text-sm font-bold uppercase tracking-wider text-[#6B7A72] mb-2">
              Contraseña *
            </label>
            <input
              data-testid="input-password"
              type="password"
              required
              value={formData.password}
              onChange={(e) => setFormData({ ...formData, password: e.target.value })}
              className="bg-[#F9F8F6] border border-[#E5E3DB] text-[#1C2420] rounded-xl px-4 py-3 w-full focus:outline-none focus:ring-2 focus:ring-[#1E3B2D]/20 focus:border-[#1E3B2D] transition-all"
            />
          </div>

          {error && (
            <div data-testid="error-message" className="bg-[#FBEAE9] border border-[#9C3838] text-[#9C3838] rounded-xl px-4 py-3 text-sm font-medium">
              {error}
            </div>
          )}

          {success && (
            <div data-testid="success-message" className="bg-[#EDF2EE] border border-[#2C5C38] text-[#2C5C38] rounded-xl px-4 py-3 text-sm font-medium">
              {success}
            </div>
          )}

          <div className="flex gap-3">
            <button
              type="button"
              onClick={onClose}
              className="flex-1 bg-[#F9F8F6] text-[#1E3B2D] border border-[#E5E3DB] hover:bg-[#E5E3DB] rounded-xl px-6 py-3 font-bold transition-all"
            >
              Cancelar
            </button>
            <button
              data-testid="submit-crear-staff"
              type="submit"
              disabled={loading}
              className="flex-1 bg-[#1E3B2D] text-white hover:bg-[#2A4F3E] rounded-xl px-6 py-3 font-bold transition-all disabled:opacity-50"
            >
              {loading ? 'Creando...' : 'Crear'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
};

export default CreateStaffModal;
