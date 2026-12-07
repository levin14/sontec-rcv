import { useState } from 'react';
import { useNavigate, useLocation } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { MOTIVOS_CIERRE } from '../utils/sesion';

// Pantalla de login conectada a la API; redirige según tipo de usuario.
// Diseño en dos paneles: a la izquierda la marca SONTEC con el significado de la sigla
// (Sistema Organizacional de Nota Técnica); a la derecha el formulario de acceso.
// En pantallas angostas los paneles se apilan (marca compacta arriba).
// Solo cambia la presentación: la lógica de inicio de sesión es la misma.
export default function Login() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  // Por qué se cerró la sesión anterior (inactividad, token vencido…): lo envía ControlSesion
  const [avisoCierre, setAvisoCierre] = useState(MOTIVOS_CIERRE[location.state?.motivo] || '');
  const [nombreUsuario, setNombreUsuario] = useState('');
  const [password, setPassword] = useState('');
  const [verPwd, setVerPwd] = useState(false);       // mostrar / ocultar contraseña
  const [error, setError] = useState('');
  const [enviando, setEnviando] = useState(false);

  async function onSubmit(e) {
    e.preventDefault();
    setError(''); setAvisoCierre(''); setEnviando(true);
    try {
      const destino = await login(nombreUsuario.trim(), password);
      navigate(destino, { replace: true });
    } catch (err) {
      setError(err.response?.data?.message || err.message || 'Error al iniciar sesión');
    } finally { setEnviando(false); }
  }

  return (
    <div className="login-wrap">
      <div className="login-panel">
        {/* ── Panel de marca: SONTEC = Sistema Organizacional de Nota Técnica ── */}
        {/* Solo la sigla y su significado (se quitaron el ícono, la lista de funciones y el pie) */}
        <aside className="login-marca">
          <div className="login-sigla">
            <h2 className="login-sigla-nombre">SONTEC</h2>
            {/* Significado de la sigla: todo el texto con el mismo tipo de letra (sin iniciales resaltadas) */}
            <p className="login-sigla-significado">Sistema Organizacional de Nota Técnica</p>
          </div>
        </aside>

        {/* ── Panel del formulario ── */}
        <section className="login-card" aria-labelledby="titulo-login">
          <div className="login-brand">
            <h1 id="titulo-login">Iniciar sesión</h1>
            <p>Ingrese sus credenciales para acceder a SONTEC</p>
          </div>
          {avisoCierre && (
            <div className="alert alert-warning py-2" role="status">
              <i className="fas fa-clock me-2"></i>{avisoCierre}
            </div>
          )}
          {error && (
            <div className="alert alert-danger py-2" role="alert">
              <i className="fas fa-circle-xmark me-2"></i>{error}
            </div>
          )}
          <form onSubmit={onSubmit} autoComplete="on">
            <div className="mb-3">
              <label className="form-label" htmlFor="login-usuario">Nombre de usuario</label>
              {/* Campo con ícono a la izquierda */}
              <div className="login-campo">
                <i className="fas fa-user login-campo-icono" aria-hidden="true"></i>
                <input id="login-usuario" type="text" className="form-control" value={nombreUsuario}
                       onChange={(e) => setNombreUsuario(e.target.value)} autoComplete="username"
                       placeholder="Su usuario" autoFocus required />
              </div>
            </div>
            <div className="mb-4">
              <label className="form-label" htmlFor="login-password">Contraseña</label>
              <div className="login-campo login-pwd">
                <i className="fas fa-lock login-campo-icono" aria-hidden="true"></i>
                <input id="login-password" type={verPwd ? 'text' : 'password'} className="form-control" value={password}
                       onChange={(e) => setPassword(e.target.value)} autoComplete="current-password"
                       placeholder="Su contraseña" required />
                <button type="button" className="login-pwd-ver" onClick={() => setVerPwd(v => !v)}
                        aria-label={verPwd ? 'Ocultar contraseña' : 'Mostrar contraseña'}>
                  <i className={`fas ${verPwd ? 'fa-eye-slash' : 'fa-eye'}`}></i>
                </button>
              </div>
            </div>
            <button type="submit" className="btn btn-login" disabled={enviando}>
              {enviando
                ? <><span className="spinner-border spinner-border-sm"></span>Ingresando…</>
                : <><i className="fas fa-right-to-bracket"></i>Ingresar al sistema</>}
            </button>
          </form>
          <p className="login-pie">Desarrollado por: Osman Yamith Pastás
            {/* Versión de SONTEC debajo del autor (la de package.json, que Vite inyecta como __APP_VERSION__) */}
            <span className="login-version">Versión {__APP_VERSION__}</span></p>
        </section>
      </div>
    </div>
  );
}
