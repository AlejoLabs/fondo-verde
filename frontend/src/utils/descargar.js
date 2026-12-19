import axios from 'axios';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

// Descarga un PDF del backend (con la sesión del usuario) y lo guarda con el nombre dado.
export const descargarPDF = async (ruta, nombre, params = {}) => {
  const response = await axios.get(`${API}${ruta}`, { params, responseType: 'blob' });
  const blob = new Blob([response.data], { type: 'application/pdf' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = nombre;
  a.click();
  URL.revokeObjectURL(url);
};

// Mensaje de error legible a partir de una respuesta del backend
export const errorDe = async (err, porDefecto) => {
  let detail = err?.response?.data?.detail;
  // Las descargas piden un blob: el error también llega como blob
  if (!detail && err?.response?.data instanceof Blob) {
    try {
      detail = JSON.parse(await err.response.data.text()).detail;
    } catch (e) {
      detail = null;
    }
  }
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail)) return detail.map((d) => d.msg || JSON.stringify(d)).join(' ');
  return porDefecto;
};
