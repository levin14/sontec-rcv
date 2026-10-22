import { Outlet, useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';

// Layout principal: navbar superior con logo, menús y menú de usuario.
export default function Layout() {
  const { usuario, logout } = useAuth();
  const navigate = useNavigate();
  const inicial = (usuario?.nombre || '?').charAt(0).toUpperCase();

  function salir() { logout(); navigate('/login', { replace: true }); }

  return (
    <div>
      <nav className="nb">
        <div className="nb-brand">
          <span className="nb-brand-icon"><i className="fas fa-heart-pulse"></i></span>
          <span className="nb-brand-title">SONTEC-RCV</span>
        </div>
        <div className="d-flex align-items-center gap-1 ms-3">
          <button className="nb-link" onClick={() => navigate('/dashboard')}><i className="fas fa-gauge-high me-1"></i>Dashboard</button>
          {usuario?.tipo_usuario === 'EPS' && (
            <>
              <button className="nb-link" onClick={() => navigate('/notas')}>
                <i className="fas fa-heart-pulse me-1"></i>Notas Técnicas
              </button>
              <button className="nb-link" onClick={() => navigate('/concertacion')}>
                <i className="fas fa-handshake me-1"></i>Concertación
              </button>
              <button className="nb-link" onClick={() => navigate('/consulta')}>
                <i className="fas fa-users me-1"></i>Consulta Población
              </button>
              <button className="nb-link" onClick={() => navigate('/tecnologias')}>
                <i className="fas fa-screwdriver-wrench me-1"></i>Tecnologías
              </button>
              <div className="dropdown">
                <button className="nb-link dropdown-toggle" data-bs-toggle="dropdown">
                  <i className="fas fa-gears me-1"></i>Administración
                </button>
                <ul className="dropdown-menu">
                  <li><button className="dropdown-item" onClick={() => navigate('/admin/usuarios')}><i className="fas fa-users-gear me-2"></i>Usuarios y Roles</button></li>
                  <li><button className="dropdown-item" onClick={() => navigate('/admin/prestadores')}><i className="fas fa-hospital me-2"></i>Prestadores</button></li>
                  <li><button className="dropdown-item" onClick={() => navigate('/admin/bases')}><i className="fas fa-database me-2"></i>Carga de Bases</button></li>
                </ul>
              </div>
            </>
          )}
          {usuario?.tipo_usuario === 'IPS' && (
            <button className="nb-link" onClick={() => navigate('/prestador')}>
              <i className="fas fa-hospital me-1"></i>Revisar NT
            </button>
          )}
        </div>
        <div className="ms-auto d-flex align-items-center gap-2">
          <span className="text-muted" style={{ fontSize: '.72rem' }}>
            {usuario?.nombre} {usuario?.apellido} · {usuario?.rol_nombre}
          </span>
          <div className="dropdown">
            <button className="nb-user" data-bs-toggle="dropdown">{inicial}</button>
            <ul className="dropdown-menu dropdown-menu-end">
              <li><button className="dropdown-item" onClick={salir}>
                <i className="fas fa-right-from-bracket me-2"></i>Cerrar sesión
              </button></li>
            </ul>
          </div>
        </div>
      </nav>
      <main className="sontec-main"><Outlet /></main>
    </div>
  );
}
