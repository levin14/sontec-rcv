import { Navigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';

// Ruta protegida: requiere sesión; opcionalmente filtra por tipo (EPS/IPS) y por
// permiso sobre un módulo (`modulo` puede ser una lista: basta con uno; `accion` por defecto 'ver').
export default function ProtectedRoute({ children, tipo, modulo, accion = 'ver' }) {
  const { usuario, cargando, puede, inicio } = useAuth();
  if (cargando) return <div className="p-4 text-muted">Cargando…</div>;
  if (!usuario) return <Navigate to="/login" replace />;
  if (tipo && usuario.tipo_usuario !== tipo) return <Navigate to={inicio() || '/sin-acceso'} replace />;
  if (modulo && !puede(modulo, accion)) {
    const destino = inicio();
    return <Navigate to={destino && destino !== window.location.pathname ? destino : '/sin-acceso'} replace />;
  }
  return children;
}

// Pantalla de inicio: lleva a la primera pantalla permitida del usuario
export function Inicio() {
  const { usuario, cargando, inicio } = useAuth();
  if (cargando) return <div className="p-4 text-muted">Cargando…</div>;
  if (!usuario) return <Navigate to="/login" replace />;
  return <Navigate to={inicio() || '/sin-acceso'} replace />;
}

// Usuario sin ningún módulo habilitado
export function SinAcceso() {
  return (
    <div className="card p-4 text-center">
      <i className="fas fa-lock fa-2x text-secondary mb-2"></i>
      <h6 className="fw-bold">Sin acceso</h6>
      <p className="text-muted mb-0" style={{ fontSize: '.85rem' }}>
        Tu rol no tiene permisos para esta sección. Solicita acceso al administrador del sistema.</p>
    </div>
  );
}
