import { Navigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';

// Ruta protegida: requiere sesión; opcionalmente filtra por tipo (EPS/IPS).
export default function ProtectedRoute({ children, tipo }) {
  const { usuario, cargando } = useAuth();
  if (cargando) return <div className="p-4 text-muted">Cargando…</div>;
  if (!usuario) return <Navigate to="/login" replace />;
  if (tipo && usuario.tipo_usuario !== tipo) {
    return <Navigate to={usuario.tipo_usuario === 'IPS' ? '/prestador' : '/dashboard'} replace />;
  }
  return children;
}
