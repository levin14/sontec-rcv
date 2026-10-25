import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';

// Pantalla de login conectada a la API; redirige según tipo de usuario.
export default function Login() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const [nombreUsuario, setNombreUsuario] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [enviando, setEnviando] = useState(false);

  async function onSubmit(e) {
    e.preventDefault();
    setError(''); setEnviando(true);
    try {
      const destino = await login(nombreUsuario.trim(), password);
      navigate(destino, { replace: true });
    } catch (err) {
      setError(err.response?.data?.message || err.message || 'Error al iniciar sesión');
    } finally { setEnviando(false); }
  }

  return (
    <div className="login-wrap">
      <div className="login-card">
        <div className="login-brand">
          <h1>SONTEC</h1>
          <p>Sistema organizacional de nota técnica</p>
        </div>
        {error && (
          <div className="alert alert-danger py-2" style={{ fontSize: '.8rem' }}>
            <i className="fas fa-exclamation-triangle me-1"></i>{error}
          </div>
        )}
        <form onSubmit={onSubmit} autoComplete="on">
          <div className="mb-3">
            <label className="form-label" style={{ fontSize: '.74rem', fontWeight: 600 }}>Nombre de usuario</label>
            <input type="text" className="form-control" value={nombreUsuario}
                   onChange={(e) => setNombreUsuario(e.target.value)} autoFocus required />
          </div>
          <div className="mb-4">
            <label className="form-label" style={{ fontSize: '.74rem', fontWeight: 600 }}>Contraseña</label>
            <input type="password" className="form-control" value={password}
                   onChange={(e) => setPassword(e.target.value)} required />
          </div>
          <button type="submit" className="btn btn-login" disabled={enviando}>
            {enviando
              ? <><span className="spinner-border spinner-border-sm me-2"></span>Ingresando…</>
              : <><i className="fas fa-right-to-bracket me-2"></i>Ingresar al sistema</>}
          </button>
        </form>
      </div>
      {/* Footer discreto en la parte inferior del login */}
      <div className="login-footer">Desarrollado por: Osman Yamith Pastás</div>
    </div>
  );
}
