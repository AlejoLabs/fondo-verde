import React, { useState, useEffect, useCallback } from 'react';
import { useAuth } from '../contexts/AuthContext';
import { useNavigate } from 'react-router-dom';
import axios from 'axios';
import { Users, DollarSign, TrendingUp, Plus, Search, LogOut, UserPlus, Receipt, Settings, Key, Filter, X as XIcon, AlertTriangle, ScrollText, FileText, FileSpreadsheet } from 'lucide-react';
import CreateParticipantModal from '../components/CreateParticipantModal';
import CreatePaymentModal from '../components/CreatePaymentModal';
import CreateStaffModal from '../components/CreateStaffModal';
import StaffManagementModal from '../components/StaffManagementModal';
import ChangeMyPasswordModal from '../components/ChangeMyPasswordModal';
import ParticipantDetailModal from '../components/ParticipantDetailModal';
import SettingsModal from '../components/SettingsModal';
import AuditLogsModal from '../components/AuditLogsModal';
import LatePaymentsModal from '../components/LatePaymentsModal';
import MonthlyReportModal from '../components/MonthlyReportModal';
import ExportModal from '../components/ExportModal';
import { formatCOP } from '../utils/format';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const AdminDashboard = () => {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const [stats, setStats] = useState(null);
  const [participants, setParticipants] = useState([]);
  const [searchQuery, setSearchQuery] = useState('');
  const [loading, setLoading] = useState(true);
  const [showCreateParticipant, setShowCreateParticipant] = useState(false);
  const [showCreatePayment, setShowCreatePayment] = useState(false);
  const [showCreateStaff, setShowCreateStaff] = useState(false);
  const [showStaffManagement, setShowStaffManagement] = useState(false);
  const [showChangePassword, setShowChangePassword] = useState(false);
  const [showSettings_, setShowSettings_] = useState(false);
  const [showAudit, setShowAudit] = useState(false);
  const [showAtrasados, setShowAtrasados] = useState(false);
  const [showReport, setShowReport] = useState(false);
  const [showExport, setShowExport] = useState(false);
  const [selectedParticipant, setSelectedParticipant] = useState(null);
  const [showSettings, setShowSettings] = useState(false);
  const [dateFrom, setDateFrom] = useState('');
  const [dateTo, setDateTo] = useState('');
  const [showFilters, setShowFilters] = useState(false);
  const [globalSettings, setGlobalSettings] = useState(null);

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const statsParams = {};
      if (dateFrom) statsParams.desde = dateFrom;
      if (dateTo) statsParams.hasta = dateTo;

      const [statsRes, participantsRes, settingsRes] = await Promise.all([
        axios.get(`${API}/admin/stats`, { params: statsParams }),
        axios.get(`${API}/admin/participants`),
        axios.get(`${API}/admin/settings`)
      ]);
      setStats(statsRes.data);
      setParticipants(participantsRes.data);
      setGlobalSettings(settingsRes.data);
    } catch (error) {
      console.error('Error loading data:', error);
    } finally {
      setLoading(false);
    }
  }, [dateFrom, dateTo]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const filteredParticipants = participants.filter(p =>
    p.nombre.toLowerCase().includes(searchQuery.toLowerCase()) ||
    (p.cedula || '').includes(searchQuery) ||
    (p.codigo || '').toLowerCase().includes(searchQuery.toLowerCase())
  );

  const handleLogout = async () => {
    await logout();
    navigate('/login');
  };

  const clearDateFilter = () => {
    setDateFrom('');
    setDateTo('');
  };

  const hasFilter = dateFrom || dateTo;

  if (loading && !stats) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-[#F9F8F6]">
        <div className="text-lg font-medium text-[#6B7A72]">Cargando...</div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-[#F9F8F6] p-4 md:p-8" style={{ fontFamily: 'Manrope, sans-serif' }}>
      <div className="max-w-7xl mx-auto">
        <div className="flex flex-col md:flex-row justify-between items-start md:items-center mb-8 gap-4">
          <div>
            <h1 className="text-3xl md:text-4xl font-bold text-[#1E3B2D] mb-1" style={{ fontFamily: 'Cabinet Grotesk, sans-serif' }}>
              Panel de Control
            </h1>
            <p className="text-sm font-medium text-[#6B7A72]">{user?.name} - {user?.role === 'admin' ? 'Administrador' : 'Encargado'}</p>
          </div>
          <div className="flex gap-2 relative">
            <button
              data-testid="settings-button"
              onClick={() => setShowSettings(!showSettings)}
              className="bg-[#F9F8F6] text-[#1E3B2D] border border-[#E5E3DB] hover:bg-[#E5E3DB] rounded-xl px-4 py-2 font-bold transition-all flex items-center gap-2"
            >
              <Settings className="w-4 h-4" />
              Ajustes
            </button>
            <button
              data-testid="logout-button"
              onClick={handleLogout}
              className="bg-[#F9F8F6] text-[#1E3B2D] border border-[#E5E3DB] hover:bg-[#E5E3DB] rounded-xl px-4 py-2 font-bold transition-all flex items-center gap-2"
            >
              <LogOut className="w-4 h-4" />
              Salir
            </button>

            {showSettings && (
              <div className="absolute right-0 top-12 bg-white border border-[#E5E3DB] rounded-xl shadow-lg p-2 z-40 min-w-[240px]">
                <button
                  data-testid="menu-change-password"
                  onClick={() => { setShowChangePassword(true); setShowSettings(false); }}
                  className="w-full text-left px-3 py-2 hover:bg-[#F9F8F6] rounded-lg flex items-center gap-2 text-[#1C2420]"
                >
                  <Key className="w-4 h-4" />
                  Cambiar mi contraseña
                </button>
                <button
                  data-testid="menu-atrasados"
                  onClick={() => { setShowAtrasados(true); setShowSettings(false); }}
                  className="w-full text-left px-3 py-2 hover:bg-[#F9F8F6] rounded-lg flex items-center gap-2 text-[#1C2420]"
                >
                  <AlertTriangle className="w-4 h-4" />
                  Lista de Atrasados
                </button>
                <button
                  data-testid="menu-report"
                  onClick={() => { setShowReport(true); setShowSettings(false); }}
                  className="w-full text-left px-3 py-2 hover:bg-[#F9F8F6] rounded-lg flex items-center gap-2 text-[#1C2420]"
                >
                  <FileText className="w-4 h-4" />
                  Reporte Mensual
                </button>
                <button
                  data-testid="menu-export"
                  onClick={() => { setShowExport(true); setShowSettings(false); }}
                  className="w-full text-left px-3 py-2 hover:bg-[#F9F8F6] rounded-lg flex items-center gap-2 text-[#1C2420]"
                >
                  <FileSpreadsheet className="w-4 h-4" />
                  Exportar a PDF
                </button>
                {user?.role === 'admin' && (
                  <>
                    <div className="border-t border-[#E5E3DB] my-1" />
                    <button
                      data-testid="menu-configuration"
                      onClick={() => { setShowSettings_(true); setShowSettings(false); }}
                      className="w-full text-left px-3 py-2 hover:bg-[#F9F8F6] rounded-lg flex items-center gap-2 text-[#1C2420]"
                    >
                      <Settings className="w-4 h-4" />
                      Tasa & Configuración
                    </button>
                    <button
                      data-testid="menu-manage-staff"
                      onClick={() => { setShowStaffManagement(true); setShowSettings(false); }}
                      className="w-full text-left px-3 py-2 hover:bg-[#F9F8F6] rounded-lg flex items-center gap-2 text-[#1C2420]"
                    >
                      <Users className="w-4 h-4" />
                      Gestionar Staff
                    </button>
                    <button
                      data-testid="menu-audit"
                      onClick={() => { setShowAudit(true); setShowSettings(false); }}
                      className="w-full text-left px-3 py-2 hover:bg-[#F9F8F6] rounded-lg flex items-center gap-2 text-[#1C2420]"
                    >
                      <ScrollText className="w-4 h-4" />
                      Auditoría
                    </button>
                  </>
                )}
              </div>
            )}
          </div>
        </div>

        {/* Date filter */}
        <div className="bg-white border border-[#E5E3DB] rounded-2xl p-4 mb-6">
          <div className="flex flex-col md:flex-row items-start md:items-center justify-between gap-3">
            <button
              data-testid="toggle-filters"
              onClick={() => setShowFilters(!showFilters)}
              className="flex items-center gap-2 text-[#1E3B2D] font-bold"
            >
              <Filter className="w-4 h-4" />
              Filtrar por rango de fechas
              {hasFilter && (
                <span className="bg-[#1E3B2D] text-white text-xs px-2 py-1 rounded-full">Activo</span>
              )}
            </button>
            {hasFilter && (
              <button
                data-testid="clear-filter"
                onClick={clearDateFilter}
                className="text-sm text-[#9C3838] font-medium flex items-center gap-1"
              >
                <XIcon className="w-4 h-4" />
                Limpiar filtro
              </button>
            )}
          </div>
          {showFilters && (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3 mt-4">
              <div>
                <label className="block text-xs font-bold uppercase tracking-wider text-[#6B7A72] mb-2">Desde</label>
                <input
                  data-testid="filter-date-from"
                  type="date"
                  value={dateFrom}
                  onChange={(e) => setDateFrom(e.target.value)}
                  className="bg-[#F9F8F6] border border-[#E5E3DB] text-[#1C2420] rounded-xl px-4 py-3 w-full focus:outline-none focus:ring-2 focus:ring-[#1E3B2D]/20 focus:border-[#1E3B2D] transition-all"
                />
              </div>
              <div>
                <label className="block text-xs font-bold uppercase tracking-wider text-[#6B7A72] mb-2">Hasta</label>
                <input
                  data-testid="filter-date-to"
                  type="date"
                  value={dateTo}
                  onChange={(e) => setDateTo(e.target.value)}
                  className="bg-[#F9F8F6] border border-[#E5E3DB] text-[#1C2420] rounded-xl px-4 py-3 w-full focus:outline-none focus:ring-2 focus:ring-[#1E3B2D]/20 focus:border-[#1E3B2D] transition-all"
                />
              </div>
            </div>
          )}
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4 mb-8">
          <div className="bg-white border border-[#E5E3DB] rounded-2xl p-5 md:p-6">
            <div className="flex items-center gap-3 mb-3">
              <div className="bg-[#EDF2EE] p-3 rounded-xl">
                <Users className="w-6 h-6 text-[#2C5C38]" />
              </div>
              <p className="text-xs font-bold uppercase tracking-wider text-[#6B7A72]">Participantes</p>
            </div>
            <p data-testid="stat-participants" className="text-3xl font-extrabold text-[#1E3B2D]" style={{ fontFamily: 'Cabinet Grotesk, sans-serif' }}>
              {stats?.total_participantes || 0}
            </p>
          </div>

          <div className="bg-white border border-[#E5E3DB] rounded-2xl p-5 md:p-6">
            <div className="flex items-center gap-3 mb-3">
              <div className="bg-[#EDF2EE] p-3 rounded-xl">
                <DollarSign className="w-6 h-6 text-[#2C5C38]" />
              </div>
              <p className="text-xs font-bold uppercase tracking-wider text-[#6B7A72]">{hasFilter ? 'Recaudado (filtrado)' : 'Total Recaudado'}</p>
            </div>
            <p data-testid="stat-recaudado" className="text-2xl md:text-3xl font-extrabold text-[#1E3B2D]" style={{ fontFamily: 'Cabinet Grotesk, sans-serif' }}>
              {formatCOP(stats?.total_recaudado || 0)}
            </p>
          </div>

          <div className="bg-white border border-[#E5E3DB] rounded-2xl p-5 md:p-6">
            <div className="flex items-center gap-3 mb-3">
              <div className="bg-[#FFF4E5] p-3 rounded-xl">
                <TrendingUp className="w-6 h-6 text-[#8C501C]" />
              </div>
              <p className="text-xs font-bold uppercase tracking-wider text-[#6B7A72]">Ganancia (12%)</p>
            </div>
            <p data-testid="stat-ganancia" className="text-2xl md:text-3xl font-extrabold text-[#8C501C]" style={{ fontFamily: 'Cabinet Grotesk, sans-serif' }}>
              {formatCOP(stats?.ganancia_total || 0)}
            </p>
          </div>

          <div className="bg-white border border-[#E5E3DB] rounded-2xl p-5 md:p-6">
            <div className="flex items-center gap-3 mb-3">
              <div className="bg-[#FFF4E5] p-3 rounded-xl">
                <Receipt className="w-6 h-6 text-[#8C501C]" />
              </div>
              <p className="text-xs font-bold uppercase tracking-wider text-[#6B7A72]">Total a Entregar</p>
            </div>
            <p data-testid="stat-entregar" className="text-2xl md:text-3xl font-extrabold text-[#C26B51]" style={{ fontFamily: 'Cabinet Grotesk, sans-serif' }}>
              {formatCOP(stats?.total_a_entregar || 0)}
            </p>
          </div>
        </div>

        <div className="flex flex-wrap gap-3 mb-6">
          <button
            data-testid="btn-registrar-pago"
            onClick={() => setShowCreatePayment(true)}
            className="bg-[#1E3B2D] text-white hover:bg-[#2A4F3E] rounded-xl px-6 py-3 font-bold transition-all active:scale-[0.98] flex items-center gap-2"
          >
            <Plus className="w-5 h-5" />
            Registrar Pago
          </button>
          <button
            data-testid="btn-nuevo-participante"
            onClick={() => setShowCreateParticipant(true)}
            className="bg-[#F9F8F6] text-[#1E3B2D] border border-[#E5E3DB] hover:bg-[#E5E3DB] rounded-xl px-6 py-3 font-bold transition-all active:scale-[0.98] flex items-center gap-2"
          >
            <UserPlus className="w-5 h-5" />
            Nuevo Participante
          </button>
          {user?.role === 'admin' && (
            <button
              data-testid="btn-crear-staff"
              onClick={() => setShowCreateStaff(true)}
              className="bg-[#F9F8F6] text-[#1E3B2D] border border-[#E5E3DB] hover:bg-[#E5E3DB] rounded-xl px-6 py-3 font-bold transition-all active:scale-[0.98] flex items-center gap-2"
            >
              <UserPlus className="w-5 h-5" />
              Nuevo Staff
            </button>
          )}
        </div>

        <div className="bg-white border border-[#E5E3DB] rounded-2xl p-6">
          <div className="flex flex-col md:flex-row justify-between items-start md:items-center gap-4 mb-6">
            <h3 className="text-xl font-bold text-[#1C2420]" style={{ fontFamily: 'Cabinet Grotesk, sans-serif' }}>
              Lista de Participantes
            </h3>
            <div className="relative w-full md:w-80">
              <Search className="absolute left-3 top-1/2 transform -translate-y-1/2 w-5 h-5 text-[#6B7A72]" />
              <input
                data-testid="search-participants"
                type="text"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Buscar por nombre o cédula..."
                className="w-full bg-[#F9F8F6] border border-[#E5E3DB] text-[#1C2420] rounded-xl pl-11 pr-4 py-3 focus:outline-none focus:ring-2 focus:ring-[#1E3B2D]/20 focus:border-[#1E3B2D] transition-all"
              />
            </div>
          </div>

          <div className="space-y-3">
            {filteredParticipants.length > 0 ? (
              filteredParticipants.map((participant) => {
                // Use the global cycle start date (settings.fecha_inicio_ciclo) to mirror
                // the backend `atrasados` calculation. Falls back to Jan 1 of current year.
                const semanasCiclo = globalSettings?.semanas_ciclo || 52;
                const fechaInicioStr = globalSettings?.fecha_inicio_ciclo
                  || `${new Date().getFullYear()}-01-01`;
                const cycleStart = new Date(`${fechaInicioStr}T00:00:00Z`);
                const daysElapsed = Math.floor((Date.now() - cycleStart.getTime()) / (24 * 60 * 60 * 1000));
                const weeksElapsed = Math.max(0, Math.min(semanasCiclo, Math.floor(daysElapsed / 7)));
                const expected = (participant.cuota_semanal || 0) * weeksElapsed;
                const debt = expected - (participant.total_pagado || 0);
                // Mirror backend logic: atrasado only if owing at least 1 full weekly fee.
                const isUpToDate = weeksElapsed === 0 || debt < (participant.cuota_semanal || 0);
                return (
                  <div
                    key={participant._id}
                    data-testid={`participant-item-${participant._id}`}
                    onClick={() => setSelectedParticipant(participant._id)}
                    className="flex flex-col md:flex-row justify-between items-start md:items-center p-4 bg-[#F9F8F6] border border-[#E5E3DB] rounded-xl hover:shadow-[0_8px_30px_rgba(28,36,32,0.06)] transition-all cursor-pointer gap-3"
                  >
                    <div className="flex-1">
                      <p className="font-bold text-[#1C2420]">{participant.nombre}</p>
                      <p className="text-sm text-[#6B7A72]">
                        Código: {participant.codigo || '—'}
                        {participant.cedula ? ` · Cédula: ${participant.cedula}` : ' · Sin cédula (no puede consultar aportes)'}
                      </p>
                    </div>
                    <div className="flex flex-wrap items-center gap-3">
                      <div className="text-right">
                        <p className="text-xs text-[#6B7A72]">Pagado</p>
                        <p className="font-bold text-[#1C2420]">{formatCOP(participant.total_pagado || 0)}</p>
                      </div>
                      <div className="text-right">
                        <p className="text-xs text-[#6B7A72]">A Recibir</p>
                        <p className="font-bold text-[#2C5C38]">{formatCOP(participant.total_a_recibir || 0)}</p>
                      </div>
                      <span
                        className={`px-3 py-1 rounded-full text-xs font-bold ${
                          participant.entregado
                            ? 'bg-[#EDF2EE] text-[#2C5C38]'
                            : isUpToDate
                            ? 'bg-[#EDF2EE] text-[#2C5C38]'
                            : 'bg-[#FFF4E5] text-[#8C501C]'
                        }`}
                      >
                        {participant.entregado ? 'Entregado' : isUpToDate ? 'Al día' : 'Atrasado'}
                      </span>
                    </div>
                  </div>
                );
              })
            ) : (
              <p className="text-center text-[#6B7A72] py-8">No se encontraron participantes</p>
            )}
          </div>
        </div>
      </div>

      {showCreateParticipant && (
        <CreateParticipantModal
          onClose={() => setShowCreateParticipant(false)}
          onSuccess={loadData}
        />
      )}

      {showCreatePayment && (
        <CreatePaymentModal
          onClose={() => setShowCreatePayment(false)}
          onSuccess={loadData}
          participants={participants}
        />
      )}

      {showCreateStaff && (
        <CreateStaffModal
          onClose={() => setShowCreateStaff(false)}
        />
      )}

      {showStaffManagement && (
        <StaffManagementModal
          onClose={() => setShowStaffManagement(false)}
        />
      )}

      {showChangePassword && (
        <ChangeMyPasswordModal
          onClose={() => setShowChangePassword(false)}
        />
      )}

      {selectedParticipant && (
        <ParticipantDetailModal
          participantId={selectedParticipant}
          onClose={() => setSelectedParticipant(null)}
          onUpdate={loadData}
        />
      )}

      {showSettings_ && <SettingsModal onClose={() => { setShowSettings_(false); loadData(); }} />}
      {showAudit && <AuditLogsModal onClose={() => setShowAudit(false)} />}
      {showAtrasados && <LatePaymentsModal onClose={() => setShowAtrasados(false)} />}
      {showReport && <MonthlyReportModal onClose={() => setShowReport(false)} />}
      {showExport && <ExportModal onClose={() => setShowExport(false)} />}
    </div>
  );
};

export default AdminDashboard;
