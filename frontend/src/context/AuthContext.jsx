import { createContext, useContext, useState, useEffect } from 'react';
import api from '../api/client';

// Contexto de autenticación: usuario + token, con login/logout.
const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [usuario, setUsuario] = useState(null);
  const [cargando, setCargando] = useState(true);

  // Al montar: si hay token, valida contra /auth/me y restaura sesión.
  useEffect(() => {
    const token = localStorage.getItem('sontec_token');
    if (!token) { setCargando(false); return; }
    api.get('/auth/me')
      .then((r) => { if (r.data.success) setUsuario(r.data.data); })
      .catch(() => localStorage.removeItem('sontec_token'))
      .finally(() => setCargando(false));
  }, []);

  async function login(nombre_usuario, password) {
    const r = await api.post('/auth/login', { nombre_usuario, password });
    if (!r.data.success) throw new Error(r.data.message || 'Error de autenticación');
    const { usuario, token, destino } = r.data.data;
    localStorage.setItem('sontec_token', token);
    localStorage.setItem('sontec_user', JSON.stringify(usuario));
    setUsuario(usuario);
    return destino;
  }

  function logout() {
    localStorage.removeItem('sontec_token');
    localStorage.removeItem('sontec_user');
    setUsuario(null);
  }

  return (
    <AuthContext.Provider value={{ usuario, cargando, login, logout }}>
      {children}
    </AuthContext.Provider>
  );
}

export const useAuth = () => useContext(AuthContext);
