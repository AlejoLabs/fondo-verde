// Dirección del backend.
// Publicada: la misma dirección de la página (Vercel reenvía /api a Render, ver vercel.json).
// Así la cookie de sesión es del mismo sitio; en otro dominio los celulares la bloquean.
// En desarrollo: directo a REACT_APP_BACKEND_URL.
export const API = process.env.NODE_ENV === 'production'
  ? '/api'
  : `${process.env.REACT_APP_BACKEND_URL || ''}/api`;
