import { useState, useEffect } from 'react';
import { cambiarPassword } from '../api/auth';

// Reglas de la contraseña (las mismas que valida el backend)
const reglas = (p) => [
  ['8+ caracteres', p.length >= 8], ['1 mayúscula', /[A-Z]/.test(p)], ['1 número', /[0-9]/.test(p)],
];

// Campo de contraseña con botón mostrar / ocultar
function CampoClave({ id, etiqueta, valor, onCambio, autoFocus, invalido, onEnter }) {
  const [ver, setVer] = useState(false);
  return (
    <div className="mb-3">
      <label className="form-label-xs" htmlFor={id}>{etiqueta}</label>
      <div className="login-pwd">
        <input id={id} type={ver ? 'text' : 'password'} className={`form-control form-control-sm${invalido ? ' is-invalid' : ''}`}
               value={valor} onChange={e => onCambio(e.target.value)} autoFocus={autoFocus}
               autoComplete={id === 'pwd-actual' ? 'current-password' : 'new-password'}
               onKeyDown={e => { if (e.key === 'Enter') onEnter?.(); }} />
        <button type="button" className="login-pwd-ver" onClick={() => setVer(v => !v)} tabIndex={-1}
                aria-label={ver ? 'Ocultar contraseña' : 'Mostrar contraseña'}>
          <i className={`fas ${ver ? 'fa-eye-slash' : 'fa-eye'}`}></i>
        </button>
      </div>
    </div>
  );
}

/**
 * Modal "Cambiar contraseña" del menú de usuario.
 * Pide la contraseña actual, la nueva y su confirmación; muestra las reglas en vivo.
 * No se cierra al hacer clic afuera (para no perder lo escrito); Esc o Cancelar lo cierran.
 */
export default function ModalCambiarPassword({ onCerrar }) {
  const [actual, setActual] = useState('');
  const [nueva, setNueva] = useState('');
  const [confirma, setConfirma] = useState('');
  const [error, setError] = useState('');
  const [guardando, setGuardando] = useState(false);
  const [listo, setListo] = useState(false);

  useEffect(() => {
    const esc = (e) => { if (e.key === 'Escape') onCerrar(); };
    document.addEventListener('keydown', esc);
    return () => document.removeEventListener('keydown', esc);
  }, [onCerrar]);

  const cumple = reglas(nueva).every(([, ok]) => ok);
  const coincide = confirma !== '' && confirma === nueva;
  const valido = actual !== '' && cumple && coincide && nueva !== actual;

  async function guardar() {
    if (!valido || guardando) return;
    setGuardando(true); setError('');
    try {
      const r = await cambiarPassword(actual, nueva);
      if (r.success) setListo(true); else setError(r.message);
    } catch (e) { setError(e.response?.data?.message || e.message); }
    finally { setGuardando(false); }
  }

  return (
    <div className="modal-backdrop-sontec">
      <div className="modal-sontec" style={{ maxWidth: 440 }} role="dialog" aria-modal="true" aria-labelledby="titulo-pwd">
        <div className="modal-sontec-head">
          <div>
            <strong id="titulo-pwd"><i className="fas fa-key me-2"></i>Cambiar contraseña</strong>
            <div className="text-muted mt-1" style={{ fontSize: '.78rem' }}>Para su seguridad, confirme primero su contraseña actual.</div>
          </div>
          <button className="btn-close" onClick={onCerrar} aria-label="Cerrar"></button>
        </div>

        {listo ? (
          <>
            <div className="modal-sontec-body">
              <div className="alert alert-success mb-0">
                <i className="fas fa-circle-check me-2"></i>Contraseña actualizada. Úsela la próxima vez que inicie sesión.
              </div>
            </div>
            <div className="modal-sontec-foot">
              <button className="btn btn-sm btn-primary" onClick={onCerrar} autoFocus>Listo</button>
            </div>
          </>
        ) : (
          <>
            <div className="modal-sontec-body">
              {error && <div className="alert alert-danger py-2"><i className="fas fa-triangle-exclamation me-2"></i>{error}</div>}
              <CampoClave id="pwd-actual" etiqueta="Contraseña actual *" valor={actual} onCambio={setActual} autoFocus onEnter={guardar} />
              <CampoClave id="pwd-nueva" etiqueta="Nueva contraseña *" valor={nueva} onCambio={setNueva} onEnter={guardar}
                          invalido={nueva !== '' && actual !== '' && nueva === actual} />
              {/* Reglas en vivo */}
              <div className="d-flex gap-3 mb-3" style={{ fontSize: '.72rem', marginTop: -8 }}>
                {reglas(nueva).map(([t, ok]) => (
                  <span key={t} className={ok ? 'text-success' : 'text-muted'}>
                    <i className={`fas ${ok ? 'fa-check' : 'fa-circle'} me-1`} style={ok ? undefined : { fontSize: '.4rem', verticalAlign: 'middle' }}></i>{t}
                  </span>))}
                {nueva !== '' && actual !== '' && nueva === actual && <span className="text-danger">Debe ser distinta de la actual</span>}
              </div>
              <CampoClave id="pwd-confirma" etiqueta="Confirmar nueva contraseña *" valor={confirma} onCambio={setConfirma} onEnter={guardar}
                          invalido={confirma !== '' && !coincide} />
              {confirma !== '' && !coincide && (
                <div className="text-danger" style={{ fontSize: '.72rem', marginTop: -10 }}>Las contraseñas no coinciden.</div>)}
            </div>
            <div className="modal-sontec-foot">
              <button className="btn btn-sm btn-secondary" onClick={onCerrar}>Cancelar</button>
              <button className="btn btn-sm btn-primary" onClick={guardar} disabled={!valido || guardando}>
                <i className={`fas ${guardando ? 'fa-spinner fa-spin' : 'fa-floppy-disk'} me-1`}></i>Guardar contraseña
              </button>
            </div>
          </>
        )}
      </div>
    </div>
  );
}
