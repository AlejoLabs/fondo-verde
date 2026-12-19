import React, { useState, useEffect, useCallback } from 'react';
import axios from 'axios';
import { X, Trash2, Key, UserPlus } from 'lucide-react';
import ConfirmDialog from './ConfirmDialog';
import CreateStaffModal from './CreateStaffModal';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const StaffManagementModal = ({ onClose }) => {
  const [staff, setStaff] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [showCreate, setShowCreate] = useState(false);
  const [staffToDelete, setStaffToDelete] = useState(null);
  const [staffToChangePassword, setStaffToChangePassword] = useState(null);
  const [newPassword, setNewPassword] = useState('');

  const loadStaff = useCallback(async () => {
    setLoading(true);
    try {
      const { data } = await axios.get(`${API}/admin/staff`);
      setStaff(data);
    } catch (err) {
      setError('Error al cargar usuarios staff');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadStaff();
  }, [loadStaff]);

  const handleDelete = async () => {
    if (!staffToDelete) return;
    try {
      await axios.delete(`${API}/admin/staff/${staffToDelete._id}`);
      setStaffToDelete(null);
      loadStaff();
    } catch (err) {
      setError(err.response?.data?.detail || 'Error al eliminar usuario');
      setStaffToDelete(null);
    }
  };

  const handleChangePassword = async () => {
    if (!staffToChangePassword || !newPassword) return;
    if (newPassword.length < 4) {
      setError('La contraseña debe tener al menos 4 caracteres');
      return;
    }
    try {
      await axios.put(`${API}/admin/staff/${staffToChangePassword._id}/password`, {
        new_password: newPassword
      });
      setStaffToChangePassword(null);
      setNewPassword('');
      setError('');
      alert('Contraseña actualizada correctamente');
    } catch (err) {
      setError(err.response?.data?.detail || 'Error al cambiar contraseña');
    }
  };

  return (
    <div className="fixed inset-0 bg-black/50 flex items-center justify-center p-4 z-50" onClick={onClose}>
      <div
        className="bg-white border border-[#E5E3DB] rounded-2xl p-6 w-full max-w-2xl max-h-[90vh] overflow-y-auto"
        onClick={(e) => e.stopPropagation()}
        style={{ fontFamily: 'Manrope, sans-serif' }}
      >
        <div className="flex justify-between items-center mb-6">
          <h2 className="text-2xl font-bold text-[#13294B]" style={{ fontFamily: 'Georgia, serif' }}>
            Gestión de Usuarios Staff
          </h2>
          <button
            data-testid="close-staff-modal"
            onClick={onClose}
            className="text-[#5B6B84] hover:text-[#16213A] transition-colors"
          >
            <X className="w-6 h-6" />
          </button>
        </div>

        <button
          data-testid="btn-add-staff-from-list"
          onClick={() => setShowCreate(true)}
          className="w-full mb-4 bg-[#13294B] text-white hover:bg-[#1E3A66] rounded-xl px-6 py-3 font-bold transition-all flex items-center justify-center gap-2"
        >
          <UserPlus className="w-5 h-5" />
          Agregar Nuevo Staff
        </button>

        {error && (
          <div className="bg-[#FBEAE9] border border-[#9C3838] text-[#9C3838] rounded-xl px-4 py-3 text-sm font-medium mb-4">
            {error}
          </div>
        )}

        {loading ? (
          <p className="text-center text-[#5B6B84] py-8">Cargando...</p>
        ) : staff.length === 0 ? (
          <p className="text-center text-[#5B6B84] py-8">No hay usuarios staff registrados</p>
        ) : (
          <div className="space-y-3">
            {staff.map((user) => (
              <div
                key={user._id}
                data-testid={`staff-item-${user._id}`}
                className="flex flex-col md:flex-row justify-between items-start md:items-center p-4 bg-[#F9F8F6] border border-[#E5E3DB] rounded-xl gap-3"
              >
                <div className="flex-1">
                  <p className="font-bold text-[#16213A]">{user.name}</p>
                  <p className="text-sm text-[#5B6B84]">{user.email}</p>
                </div>
                <div className="flex gap-2">
                  <button
                    data-testid={`change-password-${user._id}`}
                    onClick={() => setStaffToChangePassword(user)}
                    className="bg-[#FBF3E0] text-[#8A6A1F] hover:bg-[#F3E3BC] rounded-xl px-3 py-2 font-bold transition-all flex items-center gap-1 text-sm"
                  >
                    <Key className="w-4 h-4" />
                    Contraseña
                  </button>
                  <button
                    data-testid={`delete-staff-${user._id}`}
                    onClick={() => setStaffToDelete(user)}
                    className="bg-[#FBEAE9] text-[#9C3838] hover:bg-[#F5D5D2] rounded-xl px-3 py-2 font-bold transition-all flex items-center gap-1 text-sm"
                  >
                    <Trash2 className="w-4 h-4" />
                    Eliminar
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}

        {showCreate && (
          <CreateStaffModal
            onClose={() => {
              setShowCreate(false);
              loadStaff();
            }}
          />
        )}

        {staffToDelete && (
          <ConfirmDialog
            title="¿Seguro que quieres eliminar a este encargado?"
            message={`¿Estás seguro de eliminar a ${staffToDelete.name} (${staffToDelete.email})? Esta acción no se puede deshacer. Sus pagos registrados se conservan.`}
            requireText="ELIMINAR"
            confirmText="Eliminar"
            onConfirm={handleDelete}
            onCancel={() => setStaffToDelete(null)}
          />
        )}

        {staffToChangePassword && (
          <div className="fixed inset-0 bg-black/50 flex items-center justify-center p-4 z-[100]" onClick={() => setStaffToChangePassword(null)}>
            <div
              className="bg-white border border-[#E5E3DB] rounded-2xl p-6 w-full max-w-md"
              onClick={(e) => e.stopPropagation()}
            >
              <h3 className="text-xl font-bold text-[#13294B] mb-2" style={{ fontFamily: 'Georgia, serif' }}>
                Cambiar Contraseña
              </h3>
              <p className="text-sm text-[#5B6B84] mb-4">{staffToChangePassword.name} - {staffToChangePassword.email}</p>
              <input
                data-testid="input-new-password"
                type="password"
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
                placeholder="Nueva contraseña"
                className="bg-[#F9F8F6] border border-[#E5E3DB] text-[#16213A] rounded-xl px-4 py-3 w-full focus:outline-none focus:ring-2 focus:ring-[#13294B]/20 focus:border-[#13294B] transition-all mb-4"
              />
              <div className="flex gap-3">
                <button
                  onClick={() => { setStaffToChangePassword(null); setNewPassword(''); }}
                  className="flex-1 bg-[#F9F8F6] text-[#13294B] border border-[#E5E3DB] hover:bg-[#E5E3DB] rounded-xl px-6 py-3 font-bold transition-all"
                >
                  Cancelar
                </button>
                <button
                  data-testid="confirm-change-password"
                  onClick={handleChangePassword}
                  className="flex-1 bg-[#13294B] text-white hover:bg-[#1E3A66] rounded-xl px-6 py-3 font-bold transition-all"
                >
                  Cambiar
                </button>
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
};

export default StaffManagementModal;
