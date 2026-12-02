// Colombian Peso formatter
export const formatCOP = (amount) => {
  const num = Number(amount) || 0;
  return new Intl.NumberFormat('es-CO', {
    style: 'currency',
    currency: 'COP',
    minimumFractionDigits: 0,
    maximumFractionDigits: 0
  }).format(num);
};

// Format date in Colombian format
export const formatDate = (dateStr) => {
  if (!dateStr) return '';
  const d = new Date(dateStr);
  return d.toLocaleDateString('es-CO', {
    year: 'numeric',
    month: 'long',
    day: 'numeric'
  });
};

export const formatDateShort = (dateStr) => {
  if (!dateStr) return '';
  const d = new Date(dateStr);
  return d.toLocaleDateString('es-CO');
};

// Fecha local (hora del dispositivo, Colombia) en formato YYYY-MM-DD para <input type="date">.
// No usar toISOString(): devuelve la fecha en UTC y después de las 7 p. m. da el día siguiente.
export const toInputDate = (value) => {
  const d = value ? new Date(value) : new Date();
  const pad = (n) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
};

// Tasa (0.12) como porcentaje legible ("12%", "3%", "0%")
export const formatPct = (rate) => {
  const n = (Number(rate) || 0) * 100;
  return `${Number.isInteger(n) ? n : n.toFixed(1)}%`;
};
