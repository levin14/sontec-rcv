import axios from 'axios';
// Cliente HTTP centralizado para consumir la API FastAPI.
const api = axios.create({
  baseURL: import.meta.env.VITE_API_URL || 'http://localhost:8000/api',
});
// Adjunta el token JWT (si existe) en cada petición.
api.interceptors.request.use((config) => {
  const token = localStorage.getItem('sontec_token');
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});
// Si el token expira (401), limpia la sesión local.
api.interceptors.response.use(
  (res) => res,
  (err) => {
    if (err.response && err.response.status === 401) {
      localStorage.removeItem('sontec_token');
      localStorage.removeItem('sontec_user');
    }
    return Promise.reject(err);
  }
);
export default api;
