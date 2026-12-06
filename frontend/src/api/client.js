import axios from 'axios';
import { registrarActividad, avisarSesionExpirada, guardarMotivoCierre } from '../utils/sesion';
// Cliente HTTP centralizado para consumir la API FastAPI.
const api = axios.create({
  baseURL: import.meta.env.VITE_API_URL || 'http://localhost:8000/api',
});
// Adjunta el token JWT (si existe) en cada petición.
// Cada petición cuenta como ACTIVIDAD del usuario (reinicia el contador de inactividad), salvo
// las automáticas marcadas con { sinActividad: true } (p. ej. validar la sesión al volver a la
// pestaña): si contaran, la sesión nunca se cerraría por inactividad.
api.interceptors.request.use((config) => {
  const token = localStorage.getItem('sontec_token');
  if (token) config.headers.Authorization = `Bearer ${token}`;
  if (token && !config.sinActividad) registrarActividad();
  return config;
});
// Si el token expira o ya no es válido (401), limpia la sesión local y avisa a la aplicación,
// que vuelve al login con el mensaje «Su sesión expiró…». No aplica al propio login (usuario o
// contraseña incorrectos también responden 401, pero esa petición no lleva token).
api.interceptors.response.use(
  (res) => res,
  (err) => {
    if (err.response && err.response.status === 401) {
      const conToken = !!err.config?.headers?.Authorization;
      if (conToken) guardarMotivoCierre('expirada');   // antes de borrar el token: lo leen las otras pestañas
      localStorage.removeItem('sontec_token');
      localStorage.removeItem('sontec_user');
      if (conToken) avisarSesionExpirada();
    }
    return Promise.reject(err);
  }
);
export default api;
