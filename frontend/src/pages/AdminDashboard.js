import React, { useState, useEffect, useCallback, useMemo } from 'react';
import { useAuth } from '../contexts/AuthContext';
import { useNavigate } from 'react-router-dom';
import axios from 'axios';
import {
  Users, DollarSign, TrendingUp, Plus, Search, LogOut, UserPlus, Receipt, Settings, Key, Filter, X as XIcon,
  AlertTriangle, ScrollText, FileText, FileSpreadsheet, HandCoins, CalendarDays, CalendarPlus,
} from 'lucide-react';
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
import { API } from '../utils/api';

// Grupo de cada participante en la lista (para filtrar, ordenar y colorear)
const grupoDe = (p) => {
  const estado = p.estado || 'activo';
  if (estado === 'entregado' || estado === 'retirado') return 'entregado';
  if (estado === 'congelado') return 'congelado';
  if (estado === 'archivado' || estado === 'no_inscrito') return 'otro';
  if ((p.semanas_atrasado || 0) >= 1) return 'atrasado';
  if (p.completo) return 'pagado';
  return 'al_dia';
};

const ORDEN_GRUPO = { atrasado: 0, al_dia: 1, pagado: 2, congelado: 3, entregado: 4, otro: 5 };

const FILTROS = [
  { id: 'todos', label: 'Todos' },
  { id: 'atrasado', label: 'Atrasados' },
  { id: 'al_dia', label: 'Al día' },
  { id: 'pagado', label: 'Pagados' },
  { id: 'por_entregar', label: 'Por entregar' },
  { id: 'entregado', label: 'Entregados' },
  { id: 'congelado', label: 'Congelados' },
];

const cumpleFiltro = (p, filtro) => {
  if (filtro === 'todos') return true;
  const g = grupoDe(p);
  if (filtro === 'por_entregar') return (g === 'atrasado' || g === 'al_dia' || g === 'pagado' || g === 'congelado') && (p.total_pagado || 0) > 0;
  return g === filtro;
};

// Color de la fila según el grupo
const ESTILO_FILA = {
  atrasado: 'bg-[#FDF5F4] border-[#E9C9C6] border-l-4 border-l-[#9C3838]',
  al_dia: 'bg-[#F9F8F6] border-[#E5E3DB] border-l-4 border-l-[#24508A]',
  pagado: 'bg-[#F3F6FB] border-[#D6E0EF] border-l-4 border-l-[#13294B]',
  congelado: 'bg-[#F2F8FB] border-[#CFE3EE] border-l-4 border-l-[#1F5F7A]',
  entregado: 'bg-[#F1F8F3] border-[#CFE6D7] border-l-4 border-l-[#2E6B45]',
  otro: 'bg-[#F6F5F2] border-[#E5E3DB] border-l-4 border-l-[#B5AFA3] opacity-80',
};

const ORDENES = {
  estado: { label: 'Por estado', fn: (a, b) => (ORDEN_GRUPO[grupoDe(a)] - ORDEN_GRUPO[grupoDe(b)])
    || (grupoDe(a) === 'atrasado' ? (b.semanas_atrasado || 0) - (a.semanas_atrasado || 0) : 0)
    || a.nombre.localeCompare(b.nombre, 'es') },
  nombre: { label: 'Por nombre', fn: (a, b) => a.nombre.localeCompare(b.nombre, 'es') },
  pagado: { label: 'Más pagado', fn: (a, b) => (b.total_pagado || 0) - (a.total_pagado || 0) },
  codigo: { label: 'Por código', fn: (a, b) => (a.codigo || '').localeCompare(b.codigo || '') },
};

const AdminDashboard = () => {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const esAdmin = user?.role === 'admin';
  const [stats, setStats] = useState(null);
  const [participants, setParticipants] = useState([]);
  const [ciclos, setCiclos] = useState([]);
  const [anio, setAnio] = useState(null);
  const [searchQuery, setSearchQuery] = useState('');
  const [filtro, setFiltro] = useState('todos');
  const [orden, setOrden] = useState('estado');
  const [loading, setLoading] = useState(true);
  const [errorCarga, setErrorCarga] = useState(false);
  const [showCreateParticipant, setShowCreateParticipant] = useState(false);
  const [showCreatePayment, setShowCreatePayment] = useState(false);
  const [showCreateStaff, setShowCreateStaff] = useState(false);
  const [showStaffManagement, setShowStaffManagement] = useState(false);
  const [showChangePassword, setShowChangePassword] = useState(false);
  const [showConfig, setShowConfig] = useState(false);
  const [showAudit, setShowAudit] = useState(false);
  const [showAtrasados, setShowAtrasados] = useState(false);
  const [showReport, setShowReport] = useState(false);
  const [showExport, setShowExport] = useState(false);
  const [selectedParticipant, setSelectedParticipant] = useState(null);
  const [showMenu, setShowMenu] = useState(false);
  const [dateFrom, setDateFrom] = useState('');
  const [dateTo, setDateTo] = useState('');
  const [showFilters, setShowFilters] = useState(false);
  const [verArchivados, setVerArchivados] = useState(false);

  const loadCiclos = useCallback(async (seleccionar) => {
    try {
      const { data } = await axios.get(`${API}/admin/ciclos`);
      setCiclos(data);
      const actual = data.find((c) => c.actual) || data[0];
      setAnio((prev) => seleccionar || prev || actual?.anio || new Date().getFullYear());
    } catch (error) {
      console.error('Error loading ciclos:', error);
      setAnio((prev) => prev || new Date().getFullYear());
    }
  }, []);

  useEffect(() => {
    loadCiclos();
  }, [loadCiclos]);

  const loadData = useCallback(async () => {
    if (!anio) return;
    setLoading(true);
    try {
      const statsParams = { anio };
      if (dateFrom) statsParams.desde = dateFrom;
      if (dateTo) statsParams.hasta = dateTo;
      const [statsRes, participantsRes] = await Promise.all([
        axios.get(`${API}/admin/stats`, { params: statsParams }),
        axios.get(`${API}/admin/participants`, { params: { anio, incluir_archivados: verArchivados } }),
      ]);
      setStats(statsRes.data);
      setParticipants(participantsRes.data);
      setErrorCarga(false);
    } catch (error) {
      console.error('Error loading data:', error);
      setErrorCarga(true);
    } finally {
      setLoading(false);
    }
  }, [anio, dateFrom, dateTo, verArchivados]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const cicloActual = ciclos.find((c) => c.actual)?.anio;
  const viendoAnterior = cicloActual && anio && anio !== cicloActual;

  const buscados = useMemo(() => {
    const q = searchQuery.toLowerCase();
    return participants.filter((p) =>
      p.nombre.toLowerCase().includes(q) || (p.cedula || '').includes(searchQuery) || (p.codigo || '').toLowerCase().includes(q));
  }, [participants, searchQuery]);

  const conteos = useMemo(() => {
    const c = {};
    FILTROS.forEach(({ id }) => { c[id] = buscados.filter((p) => cumpleFiltro(p, id)).length; });
    return c;
  }, [buscados]);

  const lista = useMemo(
    () => buscados.filter((p) => cumpleFiltro(p, filtro)).sort(ORDENES[orden].fn),
    [buscados, filtro, orden],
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
  const aEntregar = stats?.total_a_entregar || 0;
  const entregado = stats?.total_entregado || 0;
  const avance = aEntregar > 0 ? Math.min(100, (entregado / aEntregar) * 100) : 0;

  if (loading && !stats) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-[#F9F8F6]">
        <div className="text-lg font-medium text-[#5B6B84]">Cargando...</div>
      </div>
    );
  }

  // Sin datos no se muestra el panel en 0: parecería que se borró todo
  if (!stats) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-[#F9F8F6] p-6">
        <div data-testid="error-carga" className="bg-white border border-[#E5E3DB] rounded-2xl p-6 max-w-sm text-center">
          <p className="font-bold text-[#16213A] mb-2">No se pudieron cargar los datos</p>
          <p className="text-sm text-[#5B6B84] mb-4">Tu información está guardada. Revisa tu internet e intenta de nuevo.</p>
          <button onClick={() => { loadCiclos(); loadData(); }} className="bg-[#13294B] text-white rounded-xl px-6 py-3 font-bold">Reintentar</button>
        </div>
      </div>
    );
  }

  const itemMenu = 'w-full text-left px-3 py-2 hover:bg-[#F9F8F6] rounded-lg flex items-center gap-2 text-[#16213A]';

  return (
    <div className="min-h-screen bg-[#F9F8F6] p-4 md:p-8" style={{ fontFamily: 'Manrope, sans-serif' }}>
      <div className="max-w-7xl mx-auto">
        <div className="flex flex-col md:flex-row justify-between items-start md:items-center mb-6 gap-4">
          <div className="flex items-center gap-4">
            <Sello size={56} className="hidden sm:block shrink-0" />
            <div>
              <p className="text-sm italic text-[#9C7A2E]" style={{ fontFamily: 'Georgia, serif' }}>Fondo de Ahorro</p>
              <h1 className="text-3xl md:text-4xl font-bold text-[#13294B] mb-1" style={{ fontFamily: 'Georgia, serif' }}>
                Panel de Control
              </h1>
              <p className="text-sm font-medium text-[#5B6B84]">{user?.name} - {esAdmin ? 'Administrador' : 'Encargado'}</p>
            </div>
          </div>
          <div className="flex gap-2 relative flex-wrap">
            <label className="flex items-center gap-2 bg-[#13294B] text-white rounded-xl pl-3 pr-2 py-2 font-bold">
              <CalendarDays className="w-4 h-4" />
              <span className="text-sm">Ciclo</span>
              <select
                data-testid="selector-anio"
                value={anio || ''}
                onChange={(e) => { setAnio(parseInt(e.target.value, 10)); setFiltro('todos'); }}
                className="bg-[#13294B] text-white font-bold focus:outline-none cursor-pointer"
              >
                {ciclos.map((c) => (
                  <option key={c.anio} value={c.anio}>{c.anio}{c.actual ? ' (actual)' : ''}</option>
                ))}
              </select>
            </label>
            <button
              data-testid="settings-button"
              onClick={() => setShowMenu(!showMenu)}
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

            {showMenu && (
              <div className="absolute right-0 top-12 bg-white border border-[#E5E3DB] rounded-xl shadow-lg p-2 z-40 min-w-[240px]">
                <button data-testid="menu-change-password" onClick={() => { setShowChangePassword(true); setShowMenu(false); }} className={itemMenu}>
                  <Key className="w-4 h-4" /> Cambiar mi contraseña
                </button>
                <button data-testid="menu-atrasados" onClick={() => { setShowAtrasados(true); setShowMenu(false); }} className={itemMenu}>
                  <AlertTriangle className="w-4 h-4" /> Lista de Atrasados
                </button>
                <button data-testid="menu-report" onClick={() => { setShowReport(true); setShowMenu(false); }} className={itemMenu}>
                  <FileText className="w-4 h-4" /> Reporte Mensual
                </button>
                <button data-testid="menu-export" onClick={() => { setShowExport(true); setShowMenu(false); }} className={itemMenu}>
                  <FileSpreadsheet className="w-4 h-4" /> Exportar a PDF
                </button>
                <div className="border-t border-[#E5E3DB] my-1" />
                <button data-testid="menu-configuration" onClick={() => { setShowConfig(true); setShowMenu(false); }} className={itemMenu}>
                  <Settings className="w-4 h-4" /> Tasa y ciclo {anio}
                </button>
                <button data-testid="menu-nuevo-ciclo" onClick={() => { setShowConfig('nuevo'); setShowMenu(false); }} className={itemMenu}>
                  <CalendarPlus className="w-4 h-4" /> Iniciar nuevo ciclo
                </button>
                {/* Solo el administrador: manejo del staff y auditoría */}
                {esAdmin && (
                  <>
                    <button data-testid="menu-manage-staff" onClick={() => { setShowStaffManagement(true); setShowMenu(false); }} className={itemMenu}>
                      <Users className="w-4 h-4" /> Gestionar Staff
                    </button>
                    <button data-testid="menu-audit" onClick={() => { setShowAudit(true); setShowMenu(false); }} className={itemMenu}>
                      <ScrollText className="w-4 h-4" /> Auditoría
                    </button>
                  </>
                )}
              </div>
            )}
          </div>
        </div>

        {errorCarga && (
          <div data-testid="aviso-error-carga" className="bg-[#FBEAE9] border border-[#9C3838]/40 text-[#9C3838] rounded-2xl px-4 py-3 mb-6 text-sm flex flex-wrap items-center justify-between gap-2">
            <span>No se pudo actualizar: las cifras que ves pueden no estar al día.</span>
            <button onClick={loadData} className="font-bold underline">Reintentar</button>
          </div>
        )}

        {viendoAnterior && (
          <div data-testid="aviso-anio-anterior" className="bg-[#FBF3E0] border border-[#8A6A1F]/40 rounded-2xl px-4 py-3 mb-6 flex flex-col sm:flex-row sm:items-center justify-between gap-2">
            <p className="text-sm text-[#16213A]">
              Estás viendo el <strong>ciclo {anio}</strong> (anterior). Aquí ves lo que quedó pendiente de ese año. El ciclo actual es {cicloActual}.
            </p>
            <button onClick={() => setAnio(cicloActual)} className="text-sm font-bold text-[#13294B] underline">Ir a {cicloActual}</button>
          </div>
        )}

        {/* Filtro de fechas */}
        <div className="bg-white border border-[#E5E3DB] rounded-2xl p-4 mb-6">
          <div className="flex flex-col md:flex-row items-start md:items-center justify-between gap-3">
            <button data-testid="toggle-filters" onClick={() => setShowFilters(!showFilters)} className="flex items-center gap-2 text-[#13294B] font-bold">
              <Filter className="w-4 h-4" />
              Filtrar por rango de fechas
              {hasFilter && <span className="bg-[#13294B] text-white text-xs px-2 py-1 rounded-full">Activo</span>}
            </button>
            {hasFilter && (
              <button data-testid="clear-filter" onClick={clearDateFilter} className="text-sm text-[#9C3838] font-medium flex items-center gap-1">
                <XIcon className="w-4 h-4" /> Limpiar filtro
              </button>
            )}
          </div>
          {showFilters && (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3 mt-4">
              <div>
                <label className="block text-xs font-bold uppercase tracking-wider text-[#5B6B84] mb-2">Desde</label>
                <input data-testid="filter-date-from" type="date" value={dateFrom} onChange={(e) => setDateFrom(e.target.value)}
                  className="bg-[#F9F8F6] border border-[#E5E3DB] text-[#16213A] rounded-xl px-4 py-3 w-full focus:outline-none focus:ring-2 focus:ring-[#13294B]/20 focus:border-[#13294B] transition-all" />
              </div>
              <div>
                <label className="block text-xs font-bold uppercase tracking-wider text-[#5B6B84] mb-2">Hasta</label>
                <input data-testid="filter-date-to" type="date" value={dateTo} onChange={(e) => setDateTo(e.target.value)}
                  className="bg-[#F9F8F6] border border-[#E5E3DB] text-[#16213A] rounded-xl px-4 py-3 w-full focus:outline-none focus:ring-2 focus:ring-[#13294B]/20 focus:border-[#13294B] transition-all" />
              </div>
            </div>
          )}
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-5 gap-4 mb-8">
          <div className="bg-white border border-[#E5E3DB] rounded-2xl p-5">
            <div className="flex items-center gap-3 mb-3">
              <div className="bg-[#E9EEF6] p-3 rounded-xl"><Users className="w-6 h-6 text-[#24508A]" /></div>
              <p className="text-xs font-bold uppercase tracking-wider text-[#5B6B84]">Participantes</p>
            </div>
            <p data-testid="stat-participants" className="text-3xl font-extrabold text-[#13294B]">{stats?.total_participantes || 0}</p>
            <p className="text-xs text-[#5B6B84] mt-1">
              {[
                stats?.participantes_atrasados > 0 && `${stats.participantes_atrasados} atrasado${stats.participantes_atrasados > 1 ? 's' : ''}`,
                stats?.participantes_congelados > 0 && `${stats.participantes_congelados} congelado${stats.participantes_congelados > 1 ? 's' : ''}`,
              ].filter(Boolean).join(' · ') || `Ciclo ${anio}`}
            </p>
          </div>

          <div className="bg-white border border-[#E5E3DB] rounded-2xl p-5">
            <div className="flex items-center gap-3 mb-3">
              <div className="bg-[#E9EEF6] p-3 rounded-xl"><DollarSign className="w-6 h-6 text-[#24508A]" /></div>
              <p className="text-xs font-bold uppercase tracking-wider text-[#5B6B84]">{hasFilter ? 'Recaudado (filtrado)' : 'Total Recaudado'}</p>
            </div>
            <p data-testid="stat-recaudado" className="text-2xl font-extrabold text-[#13294B]">{formatCOP(stats?.total_recaudado || 0)}</p>
          </div>

          <div className="bg-white border border-[#E5E3DB] rounded-2xl p-5">
            <div className="flex items-center gap-3 mb-3">
              <div className="bg-[#FBF3E0] p-3 rounded-xl"><TrendingUp className="w-6 h-6 text-[#8A6A1F]" /></div>
              <p className="text-xs font-bold uppercase tracking-wider text-[#5B6B84]">
                Ganancia ({formatPct(stats?.interes_rate)}{stats?.participantes_congelados > 0 ? ` y ${formatPct(stats?.tasa_congelado)} congelados` : ''})
              </p>
            </div>
            <p data-testid="stat-ganancia" className="text-2xl font-extrabold text-[#8A6A1F]">{formatCOP(stats?.ganancia_total || 0)}</p>
          </div>

          <div className="bg-white border border-[#E5E3DB] rounded-2xl p-5">
            <div className="flex items-center gap-3 mb-3">
              <div className="bg-[#FBF3E0] p-3 rounded-xl"><Receipt className="w-6 h-6 text-[#8A6A1F]" /></div>
              <p className="text-xs font-bold uppercase tracking-wider text-[#5B6B84]">Total a Entregar</p>
            </div>
            <p data-testid="stat-entregar" className="text-2xl font-extrabold text-[#9C7A2E]">{formatCOP(aEntregar)}</p>
          </div>

          <div data-testid="tarjeta-entregado" className="bg-white border border-[#CFE6D7] rounded-2xl p-5">
            <div className="flex items-center gap-3 mb-3">
              <div className="bg-[#E4F2E8] p-3 rounded-xl"><HandCoins className="w-6 h-6 text-[#2E6B45]" /></div>
              <p className="text-xs font-bold uppercase tracking-wider text-[#5B6B84]">Entregado</p>
            </div>
            <p data-testid="stat-entregado" className="text-2xl font-extrabold text-[#2E6B45]">{formatCOP(entregado)}</p>
            <div className="h-2 bg-[#EEF0F3] rounded-full mt-3 overflow-hidden">
              <div className="h-full bg-[#2E6B45] rounded-full transition-all" style={{ width: `${avance}%` }} />
            </div>
            <p data-testid="stat-falta" className="text-xs text-[#5B6B84] mt-2">
              {stats?.participantes_entregados || 0} entregado{stats?.participantes_entregados === 1 ? '' : 's'} ·
              {' '}Faltan <strong className="text-[#16213A]">{formatCOP(stats?.pendiente_por_entregar || 0)}</strong>
            </p>
          </div>
        </div>

        <div className="flex flex-wrap gap-3 mb-6">
          <button data-testid="btn-registrar-pago" onClick={() => setShowCreatePayment(true)}
            className="bg-[#13294B] text-white hover:bg-[#1E3A66] rounded-xl px-6 py-3 font-bold transition-all active:scale-[0.98] flex items-center gap-2">
            <Plus className="w-5 h-5" /> Registrar Pago
          </button>
          <button data-testid="btn-nuevo-participante" onClick={() => setShowCreateParticipant(true)}
            className="bg-[#F9F8F6] text-[#13294B] border border-[#E5E3DB] hover:bg-[#E5E3DB] rounded-xl px-6 py-3 font-bold transition-all active:scale-[0.98] flex items-center gap-2">
            <UserPlus className="w-5 h-5" /> Nuevo Participante
          </button>
          {esAdmin && (
            <button data-testid="btn-crear-staff" onClick={() => setShowCreateStaff(true)}
              className="bg-[#F9F8F6] text-[#13294B] border border-[#E5E3DB] hover:bg-[#E5E3DB] rounded-xl px-6 py-3 font-bold transition-all active:scale-[0.98] flex items-center gap-2">
              <UserPlus className="w-5 h-5" /> Nuevo Staff
            </button>
          )}
        </div>

        <div className="bg-white border border-[#E5E3DB] rounded-2xl p-6">
          <div className="flex flex-col md:flex-row justify-between items-start md:items-center gap-4 mb-4">
            <div className="flex items-center gap-4 flex-wrap">
              <h3 className="text-xl font-bold text-[#16213A]" style={{ fontFamily: 'Georgia, serif' }}>
                Participantes {anio}
              </h3>
              <label className="flex items-center gap-2 text-sm text-[#5B6B84] cursor-pointer select-none">
                <input data-testid="toggle-archivados" type="checkbox" checked={verArchivados} onChange={(e) => setVerArchivados(e.target.checked)} className="w-4 h-4 accent-[#13294B]" />
                Ver archivados y no inscritos
              </label>
            </div>
            <div className="flex flex-col sm:flex-row gap-2 w-full md:w-auto">
              <select data-testid="orden-lista" value={orden} onChange={(e) => setOrden(e.target.value)}
                className="bg-[#F9F8F6] border border-[#E5E3DB] text-[#16213A] rounded-xl px-3 py-3 font-medium focus:outline-none focus:ring-2 focus:ring-[#13294B]/20">
                {Object.entries(ORDENES).map(([id, o]) => <option key={id} value={id}>{o.label}</option>)}
              </select>
              <div className="relative w-full md:w-72">
                <Search className="absolute left-3 top-1/2 transform -translate-y-1/2 w-5 h-5 text-[#5B6B84]" />
                <input data-testid="search-participants" type="text" value={searchQuery} onChange={(e) => setSearchQuery(e.target.value)}
                  placeholder="Buscar por nombre o cédula..."
                  className="w-full bg-[#F9F8F6] border border-[#E5E3DB] text-[#16213A] rounded-xl pl-11 pr-4 py-3 focus:outline-none focus:ring-2 focus:ring-[#13294B]/20 focus:border-[#13294B] transition-all" />
              </div>
            </div>
          </div>

          <div className="flex flex-wrap gap-2 mb-5" data-testid="filtros-estado">
            {FILTROS.map(({ id, label }) => (
              <button
                key={id}
                data-testid={`filtro-${id}`}
                onClick={() => setFiltro(id)}
                className={`px-3 py-1.5 rounded-full text-sm font-bold border transition-all ${
                  filtro === id ? 'bg-[#13294B] text-white border-[#13294B]' : 'bg-white text-[#13294B] border-[#E5E3DB] hover:bg-[#F9F8F6]'
                } ${conteos[id] === 0 && filtro !== id ? 'opacity-50' : ''}`}
              >
                {label} <span className={filtro === id ? 'text-white/80' : 'text-[#5B6B84]'}>{conteos[id]}</span>
              </button>
            ))}
          </div>

          <div className="space-y-3">
            {lista.length > 0 ? (
              lista.map((participant) => {
                const estado = participant.estado || 'activo';
                const grupo = grupoDe(participant);
                const semanasAtraso = participant.semanas_atrasado || 0;
                const semanasCongelar = stats?.semanas_congelar || 4;
                const yaEntregado = grupo === 'entregado';
                return (
                  <div
                    key={participant._id}
                    data-testid={`participant-item-${participant._id}`}
                    data-grupo={grupo}
                    onClick={() => setSelectedParticipant(participant._id)}
                    className={`flex flex-col md:flex-row justify-between items-start md:items-center p-4 border rounded-xl hover:shadow-[0_8px_30px_rgba(28,36,32,0.06)] transition-all cursor-pointer gap-3 ${ESTILO_FILA[grupo]}`}
                  >
                    <div className="flex-1">
                      <p className="font-bold text-[#16213A]">{participant.nombre}</p>
                      <p className="text-sm text-[#5B6B84]">
                        Código: {participant.codigo || '—'}
                        {participant.cedula ? ` · Cédula: ${participant.cedula}` : ' · Sin cédula'}
                        {participant.cuota_semanal > 0 && ` · ${formatCOP(participant.cuota_semanal)}/sem`}
                      </p>
                    </div>
                    <div className="flex flex-wrap items-center gap-3">
                      <div className="text-right">
                        <p className="text-xs text-[#5B6B84]">Pagado</p>
                        <p className="font-bold text-[#16213A]">{formatCOP(participant.total_pagado || 0)}</p>
                      </div>
                      <div className="text-right">
                        <p className="text-xs text-[#5B6B84]">{yaEntregado ? 'Recibió' : 'A Recibir'}</p>
                        <p className={`font-bold ${yaEntregado ? 'text-[#2E6B45]' : 'text-[#24508A]'}`}>{formatCOP(participant.total_a_recibir || 0)}</p>
                      </div>
                      {estado !== 'activo' ? (
                        <EstadoBadge estado={estado} />
                      ) : grupo === 'pagado' ? (
                        <span className="px-3 py-1 rounded-full text-xs font-bold bg-[#13294B] text-white">Pagó completo</span>
                      ) : (
                        <span className={`px-3 py-1 rounded-full text-xs font-bold ${
                          grupo === 'al_dia' ? 'bg-[#E9EEF6] text-[#24508A]'
                            : semanasAtraso >= semanasCongelar ? 'bg-[#9C3838] text-white' : 'bg-[#FBEAE9] text-[#9C3838]'
                        }`}>
                          {grupo === 'al_dia' ? 'Al día' : semanasAtraso >= semanasCongelar ? `Muy atrasado · ${semanasAtraso} sem` : `Atrasado · ${semanasAtraso} sem`}
                        </span>
                      )}
                    </div>
                  </div>
                );
              })
            ) : (
              <p className="text-center text-[#5B6B84] py-8">
                {participants.length === 0 ? `No hay participantes en el ciclo ${anio}` : 'No hay participantes con ese filtro'}
              </p>
            )}
          </div>
        </div>
      </div>

      {showCreateParticipant && (
        <CreateParticipantModal anio={anio} onClose={() => setShowCreateParticipant(false)} onSuccess={loadData} />
      )}

      {showCreatePayment && (
        <CreatePaymentModal anio={anio} onClose={() => setShowCreatePayment(false)} onSuccess={loadData} participants={participants} />
      )}

      {showCreateStaff && <CreateStaffModal onClose={() => setShowCreateStaff(false)} />}
      {showStaffManagement && <StaffManagementModal onClose={() => setShowStaffManagement(false)} />}
      {showChangePassword && <ChangeMyPasswordModal onClose={() => setShowChangePassword(false)} />}

      {selectedParticipant && (
        <ParticipantDetailModal
          participantId={selectedParticipant}
          anio={anio}
          onClose={() => setSelectedParticipant(null)}
          onUpdate={loadData}
        />
      )}

      {showConfig && (
        <SettingsModal
          anio={anio}
          modoNuevo={showConfig === 'nuevo'}
          onClose={() => { setShowConfig(false); loadCiclos(); loadData(); }}
          onCicloCreado={(nuevo) => { setShowConfig(false); setFiltro('todos'); loadCiclos(nuevo); }}
        />
      )}
      {showAudit && <AuditLogsModal onClose={() => setShowAudit(false)} />}
      {showAtrasados && <LatePaymentsModal anio={anio} onClose={() => setShowAtrasados(false)} />}
      {showReport && <MonthlyReportModal onClose={() => setShowReport(false)} />}
      {showExport && <ExportModal anio={anio} onClose={() => setShowExport(false)} />}
    </div>
  );
};

export default AdminDashboard;
