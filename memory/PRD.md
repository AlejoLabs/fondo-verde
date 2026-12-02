# PRD - Fondo Verde

## Problema Original
Sistema de gestión de fondo de ahorro semanal donde:
- Participantes aportan cuota semanal personalizada
- Al final del año reciben su dinero + 12% de ganancia
- Administrador y encargados recogen pagos (a veces parciales)
- Participantes consultan su ahorro con cédula
- Admin gestiona participantes, pagos, encargados y entrega final

## Arquitectura
- Backend: FastAPI + MongoDB (motor async)
- Frontend: React + Tailwind + Lucide icons
- Auth: JWT con httpOnly cookies + localStorage fallback (para iframes)
- Diseño: "Organic & Earthy" (verde oscuro #1E3B2D, mobile-first)

## Usuarios
1. **Administrador**: Acceso total. Crea usuarios staff, gestiona todo, marca entregas.
2. **Encargado (Staff)**: Registra participantes y pagos. No puede crear staff ni marcar entregas.
3. **Participante**: Solo ve su info ingresando con cédula. Sin password.

## Implementado (2026-05-27)
- ✅ Login dual: Participante (cédula) y Admin/Staff (email+password)
- ✅ Dashboard Admin con 4 KPIs (Participantes, Total Recaudado, Ganancia 12%, Total a Entregar)
- ✅ CRUD de participantes con cuota semanal personalizada
- ✅ Registro de pagos parciales (semana, monto, encargado, nota)
- ✅ Vista detalle de participante con historial y eliminación de pagos
- ✅ Marcar como "Entregado" al final del año (solo admin)
- ✅ Crear usuarios staff (solo admin)
- ✅ Búsqueda de participantes por nombre/cédula
- ✅ Dashboard Participante: ahorro actual, ganancia 12%, total a recibir, historial
- ✅ Diseño responsive mobile-first
- ✅ JWT auth con fallback a Authorization header (resuelve issue de iframe)
- ✅ Tests backend: 24/24 pasados

## Implementado (2026-02 - sesión actual)
- ✅ Audit logs, edit/delete pagos, configuración de tasa y semanas (sesiones previas)
- ✅ Exportes en PDF (reportlab) reemplazando CSV
- ✅ Gestión de ciclos: archivar año, mantener historial, reset balances
- ✅ Atribución "recibido por" en pagos
- ✅ Formato COP en moneda
- ✅ **Pagos Atrasados - nueva lógica (2026-02)**: Cálculo basado en fecha de inicio del ciclo global configurable, no en fecha de registro individual. Todos los participantes deben desde el inicio del ciclo (matching "lo normal"). Si el ciclo aún no comienza, no hay atrasados.
- ✅ **Setting `fecha_inicio_ciclo`** (configurable en modal de Configuración, formato YYYY-MM-DD)

## Credenciales por Defecto
- Admin: se crea con las variables de entorno ADMIN_EMAIL y ADMIN_PASSWORD (no hay contraseña por defecto).

## Backlog / Próximas Mejoras
### P1
- Editar pagos (actualmente solo se eliminan)
- Exportar reportes a PDF/Excel
- Reset password para usuarios staff

### P2
- Notificaciones por WhatsApp/SMS de pagos
- Dashboard con gráficos de evolución
- Configurar tasa de interés diferente al 12%
- Multi-fondo (varios fondos paralelos)

### P3
- Auditoría de cambios (quién modificó qué)
- Roles más granulares
- Auto-cálculo de semana actual
