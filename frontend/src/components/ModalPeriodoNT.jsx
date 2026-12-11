import { useEffect, useState } from 'react';
import { obtenerPeriodoNT, fijarPeriodoNT } from '../api/periodoNT';
import { useAuth } from '../context/AuthContext';

const fmtFecha = (s) => (s ? new Date(s).toLocaleString('es-CO', { day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit' }) : '—');

/**
 * Ventana modal «Fijar período NT» (Administración → debajo de Carga de Bases).
 * Fija el AÑO con el que se genera el Código NT (NT-RCCVM-{año}{consecutivo}) en lugar del año
 * del servidor. Configuración del sistema (aplica a todos los usuarios); el consecutivo es por
 * año: al fijar un año nuevo, su numeración empieza en 0001.
 * Antes de guardar pide confirmación dentro de la misma ventana. Se cierra con «Cerrar»,
 * la X o Esc (no al hacer clic fuera).
 */
export default function ModalPeriodoNT({ onCerrar }) {
  const { puede } = useAuth();
  const puedeEditar = puede('periodo_nt', 'editar');
  const [datos, setDatos] = useState(null);
  const [anio, setAnio] = useState('');
  const [msg, setMsg] = useState('');
  const [aviso, setAviso] = useState('');
  const [confirmar, setConfirmar] = useState(false);
  const [guardando, setGuardando] = useState(false);

  useEffect(() => {
    obtenerPeriodoNT()
      .then(r => { if (r.success) { setDatos(r.data); setAnio(String(r.data.anio)); } else setMsg(r.message); })
      .catch(e => setMsg(e.response?.data?.message || e.message));
  }, []);
  useEffect(() => {
    const esc = (e) => { if (e.key === 'Escape' && !guardando) onCerrar(); };
    document.addEventListener('keydown', esc);
    return () => document.removeEventListener('keydown', esc);
  }, [onCerrar, guardando]);

  async function guardar() {
    setConfirmar(false); setGuardando(true); setMsg(''); setAviso('');
    try {
      const r = await fijarPeriodoNT(Number(anio));
      if (r.success) { setDatos(r.data); setAnio(String(r.data.anio)); setAviso(r.message); }
      else setMsg(r.message);
    } catch (e) { setMsg(e.response?.data?.message || e.message); }
    finally { setGuardando(false); }
  }

  const cambio = datos && Number(anio) !== datos.anio;

  return (
    <div className="modal-backdrop-sontec">
      <div className="modal-sontec" style={{ maxWidth: 560 }} role="dialog" aria-modal="true" aria-labelledby="periodo-titulo">
        <div className="modal-sontec-head">
          <div>
            <strong id="periodo-titulo"><i className="fas fa-calendar-check me-2"></i>Fijar período NT</strong>
            <div className="small text-muted mt-1">Año con el que se genera el Código NT de las nuevas notas técnicas.</div>
          </div>
          <button className="btn-close" onClick={onCerrar} disabled={guardando} aria-label="Cerrar"></button>
        </div>

        <div className="modal-sontec-body">
          {msg && <div className="alert alert-warning py-2 small"><i className="fas fa-triangle-exclamation me-2"></i>{msg}</div>}
          {aviso && <div className="alert alert-success py-2 small"><i className="fas fa-circle-check me-2"></i>{aviso}</div>}
          {!datos && !msg && <div className="small text-muted"><span className="spinner-border spinner-border-sm me-1"></span>Cargando período…</div>}

          {datos && (<>
            {/* Año fijado actualmente (visible y destacado) */}
            <div className="periodo-actual mb-3">
              <div>
                <div className="periodo-lbl">Período fijado</div>
                <div className="periodo-anio">{datos.anio}</div>
              </div>
              <div className="periodo-det">
                <div>Próximo código: <code>{datos.proximo_codigo}</code></div>
                <div>Año del servidor: {datos.anio_servidor}
                  {datos.anio !== datos.anio_servidor && <span className="badge bg-warning-subtle text-dark border border-warning-subtle ms-2">Distinto al año actual</span>}</div>
                <div className="text-muted">Última modificación: {datos.actualizado_por ? `${datos.actualizado_por} · ` : ''}{fmtFecha(datos.actualizado_en)}</div>
              </div>
            </div>

            {/* Cambio de año (solo con permiso de edición) */}
            <div className="row g-2 align-items-end">
              <div className="col-5">
                <label className="form-label-xs" htmlFor="periodo-anio">Año para el Código NT</label>
                <select id="periodo-anio" className="form-select form-select-sm" value={anio} disabled={!puedeEditar || confirmar}
                        onChange={e => { setAnio(e.target.value); setAviso(''); }}>
                  {datos.anios.map(a => <option key={a} value={a}>{a}</option>)}
                </select>
              </div>
              <div className="col-7 small text-muted pb-1">Los nuevos códigos serán <code>NT-RCCVM-{anio}xxxx</code></div>
            </div>
            <div className="small text-muted mt-2">
              <i className="fas fa-circle-info me-1"></i>Cada año tiene su propia numeración (empieza en 0001). Las NT ya creadas conservan su código.
            </div>

            {/* Confirmación dentro de la misma ventana */}
            {confirmar && (
              <div className="alert alert-warning py-2 small mt-3 mb-0">
                <i className="fas fa-triangle-exclamation me-1"></i>
                ¿Fijar el período en <strong>{anio}</strong>? Las nuevas notas técnicas se generarán como
                {' '}<code>NT-RCCVM-{anio}xxxx</code> en lugar de {datos.anio}.
              </div>)}
          </>)}
        </div>

        <div className="modal-sontec-foot">
          {confirmar ? (<>
            <button className="btn btn-sm btn-secondary" onClick={() => setConfirmar(false)}>Cancelar</button>
            <button className="btn btn-sm btn-primary" onClick={guardar}><i className="fas fa-check me-1"></i>Sí, fijar {anio}</button>
          </>) : (<>
            <button className="btn btn-sm btn-secondary" onClick={onCerrar} disabled={guardando}>Cerrar</button>
            {puedeEditar && datos && (
              <button className="btn btn-sm btn-primary" disabled={!cambio || guardando} onClick={() => setConfirmar(true)}>
                <i className="fas fa-floppy-disk me-1"></i>{guardando ? 'Guardando…' : 'Guardar'}</button>)}
          </>)}
        </div>
      </div>
    </div>
  );
}
