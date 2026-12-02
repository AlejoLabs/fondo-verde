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
import { formatCOP, formatPct } from '../utils/format';
import EstadoBadge from '../components/EstadoBadge';
import { Sello } from '../components/Marca';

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
  const [verArchivados, setVerArchivados] = useState(false);

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const statsParams = {};
      if (dateFrom) statsParams.desde = dateFrom;
      if (dateTo) statsParams.hasta = dateTo;

      const [statsRes, participantsRes, settingsRes] = await Promise.all([
        axios.get(`${API}/admin/stats`, { params: statsParams }),
        axios.get(`${API}/admin/participants`, { params: { incluir_archivados: verArchivados } }),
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
  }, [dateFrom, dateTo, verArchivados]);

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
        <div className="text-lg font-medium text-[#5B6B84]">Cargando...</div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-[#F9F8F6] p-4 md:p-8" style={{ fontFamily: 'Manrope, sans-serif' }}>
      <div className="max-w-7xl mx-auto">
        <div className="flex flex-col md:flex-row justify-between items-start md:items-center mb-8 gap-4">
          <div className="flex items-center gap-4">
            <Sello size={56} className="hidden sm:block shrink-0" />
            <div>
            <p className="text-sm italic text-[#9C7A2E]" style={{ fontFamily: 'Georgia, serif' }}>Fondo de Ahorro Johana Estrada</p>
            <h1 className="text-3xl md:text-4xl font-bold text-[#13294B] mb-1" style={{ fontFamily: 'Georgia, serif' }}>
              Panel de Control
            </h1>
            <p className="text-sm font-medium text-[#5B6B84]">{user?.name} - {user?.role === 'admin' ? 'Administrador' : 'Encargado'}</p>
            </div>
          </div>
          <div className="flex gap-2 relative">
            <button
              data-testid="settings-button"
              onClick={() => setShowSettings(!showSettings)}
              className="bg-[#F9F8F6] text-[#13294B] border border-[#E5E3DB] hover:bg-[#E5E3DB] rounded-xl px-4 py-2 font-bold transition-all flex items-center gap-2"
            >
              <Settings className="w-4 h-4" />
              Ajustes
            </button>
            <button
              data-testid="logout-button"
              onClick={handleLogout}
              className="bg-[#F9F8F6] text-[#13294B] border border-[#E5E3DB] hover:bg-[#E5E3DB] rounded-xl px-4 py-2 font-bold transition-all flex items-center gap-2"
            >
              <LogOut className="w-4 h-4" />
              Salir
            </button>

            {showSettings && (
              <div className="absolute right-0 top-12 bg-white border border-[#E5E3DB] rounded-xl shadow-lg p-2 z-40 min-w-[240px]">
                <button
                  data-testid="menu-change-password"
                  onClick={() => { setShowChangePassword(true); setShowSettings(false); }}
                  className="w-full text-left px-3 py-2 hover:bg-[#F9F8F6] rounded-lg flex items-center gap-2 text-[#16213A]"
                >
                  <Key className="w-4 h-4" />
                  Cambiar mi contraseña
                </button>
                <button
                  data-testid="menu-atrasados"
                  onClick={() => { setShowAtrasados(true); setShowSettings(false); }}
                  className="w-full text-left px-3 py-2 hover:bg-[#F9F8F6] rounded-lg flex items-center gap-2 text-[#16213A]"
                >
                  <AlertTriangle className="w-4 h-4" />
                  Lista de Atrasados
                </button>
                <button
                  data-testid="menu-report"
                  onClick={() => { setShowReport(true); setShowSettings(false); }}
                  className="w-full text-left px-3 py-2 hover:bg-[#F9F8F6] rounded-lg flex items-center gap-2 text-[#16213A]"
                >
                  <FileText className="w-4 h-4" />
                  Reporte Mensual
                </button>
                <button
                  data-testid="menu-export"
                  onClick={() => { setShowExport(true); setShowSettings(false); }}
                  className="w-full text-left px-3 py-2 hover:bg-[#F9F8F6] rounded-lg flex items-center gap-2 text-[#16213A]"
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
                      className="w-full text-left px-3 py-2 hover:bg-[#F9F8F6] rounded-lg flex items-center gap-2 text-[#16213A]"
                    >
                      <Settings className="w-4 h-4" />
                      Tasa & Configuración
                    </button>
                    <button
                      data-testid="menu-manage-staff"
                      onClick={() => { setShowStaffManagement(true); setShowSettings(false); }}
                      className="w-full text-left px-3 py-2 hover:bg-[#F9F8F6] rounded-lg flex items-center gap-2 text-[#16213A]"
                    >
                      <Users className="w-4 h-4" />
                      Gestionar Staff
                    </button>
                    <button
                      data-testid="menu-audit"
                      onClick={() => { setShowAudit(true); setShowSettings(false); }}
                      className="w-full text-left px-3 py-2 hover:bg-[#F9F8F6] rounded-lg flex items-center gap-2 text-[#16213A]"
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
              className="flex items-center gap-2 text-[#13294B] font-bold"
            >
              <Filter className="w-4 h-4" />
              Filtrar por rango de fechas
              {hasFilter && (
                <span className="bg-[#13294B] text-white text-xs px-2 py-1 rounded-full">Activo</span>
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
                <label className="block text-xs font-bold uppercase tracking-wider text-[#5B6B84] mb-2">Desde</label>
                <input
                  data-testid="filter-date-from"
                  type="date"
                  value={dateFrom}
                  onChange={(e) => setDateFrom(e.target.value)}
                  className="bg-[#F9F8F6] border border-[#E5E3DB] text-[#16213A] rounded-xl px-4 py-3 w-full focus:outline-none focus:ring-2 focus:ring-[#13294B]/20 focus:border-[#13294B] transition-all"
                />
              </div>
              <div>
                <label className="block text-xs font-bold uppercase tracking-wider text-[#5B6B84] mb-2">Hasta</label>
                <input
                  data-testid="filter-date-to"
                  type="date"
                  value={dateTo}
                  onChange={(e) => setDateTo(e.target.value)}
                  className="bg-[#F9F8F6] border border-[#E5E3DB] text-[#16213A] rounded-xl px-4 py-3 w-full focus:outline-none focus:ring-2 focus:ring-[#13294B]/20 focus:border-[#13294B] transition-all"
                />
              </div>
            </div>
          )}
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4 mb-8">
          <div className="bg-white border border-[#E5E3DB] rounded-2xl p-5 md:p-6">
            <div className="flex items-center gap-3 mb-3">
              <div className="bg-[#E9EEF6] p-3 rounded-xl">
                <Users className="w-6 h-6 text-[#24508A]" />
              </div>
              <p className="text-xs font-bold uppercase tracking-wider text-[#5B6B84]">Participantes</p>
            </div>
            <p data-testid="stat-participants" className="text-3xl font-extrabold text-[#13294B]" style={{ fontFamily: 'Manrope, sans-serif' }}>
              {stats?.total_participantes || 0}
            </p>
            {(stats?.participantes_congelados > 0 || stats?.participantes_retirados > 0) && (
              <p className="text-xs text-[#5B6B84] mt-1">
                {stats.participantes_congelados > 0 && `${stats.participantes_congelados} congelado${stats.participantes_congelados > 1 ? 's' : ''}`}
                {stats.participantes_congelados > 0 && stats.participantes_retirados > 0 && ' · '}
                {stats.participantes_retirados > 0 && `${stats.participantes_retirados} retiró antes`}
              </p>
            )}
          </div>

          <div className="bg-white border border-[#E5E3DB] rounded-2xl p-5 md:p-6">
            <div className="flex items-center gap-3 mb-3">
              <div className="bg-[#E9EEF6] p-3 rounded-xl">
                <DollarSign className="w-6 h-6 text-[#24508A]" />
              </div>
              <p className="text-xs font-bold uppercase tracking-wider text-[#5B6B84]">{hasFilter ? 'Recaudado (filtrado)' : 'Total Recaudado'}</p>
            </div>
            <p data-testid="stat-recaudado" className="text-2xl md:text-3xl font-extrabold text-[#13294B]" style={{ fontFamily: 'Manrope, sans-serif' }}>
              {formatCOP(stats?.total_recaudado || 0)}
            </p>
          </div>

          <div className="bg-white border border-[#E5E3DB] rounded-2xl p-5 md:p-6">
            <div className="flex items-center gap-3 mb-3">
              <div className="bg-[#FBF3E0] p-3 rounded-xl">
                <TrendingUp className="w-6 h-6 text-[#8A6A1F]" />
              </div>
              <p className="text-xs font-bold uppercase tracking-wider text-[#5B6B84]">
                Ganancia ({formatPct(stats?.interes_rate)}{stats?.participantes_congelados > 0 ? ` y ${formatPct(stats?.tasa_congelado)} congelados` : ''})
              </p>
            </div>
            <p data-testid="stat-ganancia" className="text-2xl md:text-3xl font-extrabold text-[#8A6A1F]" style={{ fontFamily: 'Manrope, sans-serif' }}>
              {formatCOP(stats?.ganancia_total || 0)}
            </p>
          </div>

          <div className="bg-white border border-[#E5E3DB] rounded-2xl p-5 md:p-6">
            <div className="flex items-center gap-3 mb-3">
              <div className="bg-[#FBF3E0] p-3 rounded-xl">
                <Receipt className="w-6 h-6 text-[#8A6A1F]" />
              </div>
              <p className="text-xs font-bold uppercase tracking-wider text-[#5B6B84]">Total a Entregar</p>
            </div>
            <p data-testid="stat-entregar" className="text-2xl md:text-3xl font-extrabold text-[#9C7A2E]" style={{ fontFamily: 'Manrope, sans-serif' }}>
              {formatCOP(stats?.total_a_entregar || 0)}
            </p>
          </div>
        </div>

        <div className="flex flex-wrap gap-3 mb-6">
          <button
            data-testid="btn-registrar-pago"
            onClick={() => setShowCreatePayment(true)}
            className="bg-[#13294B] text-white hover:bg-[#1E3A66] rounded-xl px-6 py-3 font-bold transition-all active:scale-[0.98] flex items-center gap-2"
          >
            <Plus className="w-5 h-5" />
            Registrar Pago
          </button>
          <button
            data-testid="btn-nuevo-participante"
            onClick={() => setShowCreateParticipant(true)}
            className="bg-[#F9F8F6] text-[#13294B] border border-[#E5E3DB] hover:bg-[#E5E3DB] rounded-xl px-6 py-3 font-bold transition-all active:scale-[0.98] flex items-center gap-2"
          >
            <UserPlus className="w-5 h-5" />
            Nuevo Participante
          </button>
          {user?.role === 'admin' && (
            <button
              data-testid="btn-crear-staff"
              onClick={() => setShowCreateStaff(true)}
              className="bg-[#F9F8F6] text-[#13294B] border border-[#E5E3DB] hover:bg-[#E5E3DB] rounded-xl px-6 py-3 font-bold transition-all active:scale-[0.98] flex items-center gap-2"
            >
              <UserPlus className="w-5 h-5" />
              Nuevo Staff
            </button>
          )}
        </div>

        <div className="bg-white border border-[#E5E3DB] rounded-2xl p-6">
          <div className="flex flex-col md:flex-row justify-between items-start md:items-center gap-4 mb-6">
            <div className="flex items-center gap-4 flex-wrap">
              <h3 className="text-xl font-bold text-[#16213A]" style={{ fontFamily: 'Georgia, serif' }}>
                Lista de Participantes
              </h3>
              <label className="flex items-center gap-2 text-sm text-[#5B6B84] cursor-pointer select-none">
                <input
                  data-testid="toggle-archivados"
                  type="checkbox"
                  checked={verArchivados}
                  onChange={(e) => setVerArchivados(e.target.checked)}
                  className="w-4 h-4 accent-[#13294B]"
                />
                Ver archivados
              </label>
            </div>
            <div className="relative w-full md:w-80">
              <Search className="absolute left-3 top-1/2 transform -translate-y-1/2 w-5 h-5 text-[#5B6B84]" />
              <input
                data-testid="search-participants"
                type="text"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Buscar por nombre o cédula..."
                className="w-full bg-[#F9F8F6] border border-[#E5E3DB] text-[#16213A] rounded-xl pl-11 pr-4 py-3 focus:outline-none focus:ring-2 focus:ring-[#13294B]/20 focus:border-[#13294B] transition-all"
              />
            </div>
          </div>

          <div className="space-y-3">
            {filteredParticipants.length > 0 ? (
              filteredParticipants.map((participant) => {
                // El backend calcula semanas_atrasado con la fecha de inicio del ciclo (Ajustes).
                const estado = participant.estado || 'activo';
                const semanasAtraso = participant.semanas_atrasado || 0;
                const semanasCongelar = globalSettings?.semanas_congelar || 4;
                const isUpToDate = semanasAtraso < 1;
                return (
                  <div
                    key={participant._id}
                    data-testid={`participant-item-${participant._id}`}
                    onClick={() => setSelectedParticipant(participant._id)}
                    className="flex flex-col md:flex-row justify-between items-start md:items-center p-4 bg-[#F9F8F6] border border-[#E5E3DB] rounded-xl hover:shadow-[0_8px_30px_rgba(28,36,32,0.06)] transition-all cursor-pointer gap-3"
                  >
                    <div className="flex-1">
                      <p className="font-bold text-[#16213A]">{participant.nombre}</p>
                      <p className="text-sm text-[#5B6B84]">
                        Código: {participant.codigo || '—'}
                        {participant.cedula ? ` · Cédula: ${participant.cedula}` : ' · Sin cédula (no puede consultar aportes)'}
                      </p>
                    </div>
                    <div className="flex flex-wrap items-center gap-3">
                      <div className="text-right">
                        <p className="text-xs text-[#5B6B84]">Pagado</p>
                        <p className="font-bold text-[#16213A]">{formatCOP(participant.total_pagado || 0)}</p>
                      </div>
                      <div className="text-right">
                        <p className="text-xs text-[#5B6B84]">A Recibir</p>
                        <p className="font-bold text-[#24508A]">{formatCOP(participant.total_a_recibir || 0)}</p>
                      </div>
                      {estado !== 'activo' ? (
                        <EstadoBadge estado={estado} />
                      ) : (
                        <span
                          className={`px-3 py-1 rounded-full text-xs font-bold ${
                            isUpToDate
                              ? 'bg-[#E9EEF6] text-[#24508A]'
                              : semanasAtraso >= semanasCongelar
                              ? 'bg-[#9C3838] text-white'
                              : 'bg-[#FBF3E0] text-[#8A6A1F]'
                          }`}
                        >
                          {isUpToDate
                            ? 'Al día'
                            : semanasAtraso >= semanasCongelar
                            ? `Para congelar · ${semanasAtraso} sem`
                            : `Atrasado · ${semanasAtraso} sem`}
                        </span>
                      )}
                    </div>
                  </div>
                );
              })
            ) : (
              <p className="text-center text-[#5B6B84] py-8">No se encontraron participantes</p>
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
