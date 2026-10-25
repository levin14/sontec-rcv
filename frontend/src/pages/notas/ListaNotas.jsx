import { useState, useEffect, useCallback } from 'react';
import { useNavigate } from 'react-router-dom';
import { listarNotas, enviarConcertacion } from '../../api/notas';
import ModalVersionNT from '../../components/notas/ModalVersionNT';

const fmtCOP = (n) => '$' + Math.round(n || 0).toLocaleString('es-CO');
// Etiquetas visibles de estado (el valor real que viaja al backend no cambia)
const ESTADO_LABEL = {
  EN_CREACION: 'CREACION', REVISION_PSS: 'CONCERTACIÓN', DEVUELTA: 'DEVUELTA',
  CONCERTADA: 'CONCERTADA', CONTRATO_ASIGNADO: 'CONTRATO ASIGNADO',
  ENVIADO_IPS: 'ENVIADA', EN_EVALUACION: 'EN_EVALUACION', LIQUIDADA: 'LIQUIDADA', ANULADA: 'ANULADA',
};
// Estados en los que la NT es EDITABLE y puede enviarse a concertación
const EDITABLES = ['EN_CREACION', 'DEVUELTA'];

// Muestra el código de la NT SIN el prefijo "NT-CV-" y sin guiones (solo visual).
// El identificador real (n.id) y el código real (n.codigo_nt) no se modifican.
const numCodigo = (c) => String(c || '').replace(/^NT-CV-/i, '').replace(/-/g, '');
const ESTADOS = Object.keys(ESTADO_LABEL);

const badgeRegimen = (r) => {
  const s = (r || '').toUpperCase();
  if (s.startsWith('S')) return <span className="badge bg-info text-dark">S</span>;
  if (s.startsWith('C')) return <span className="badge bg-warning text-dark">C</span>;
  return <span className="badge bg-secondary">—</span>;
};

// Página de listado de NT-RCV con filtros y acciones.
export default function ListaNotas() {
  const navigate = useNavigate();
  const [notas, setNotas] = useState([]);
  const [f, setF] = useState({ codigo: '', estado: '', depto: '', mun: '', anio: '' });
  const [cargando, setCargando] = useState(false);
  const [opciones, setOpciones] = useState({ codigos: [], deptos: [], muns: [], anios: [] });
  const [msg, setMsg] = useState('');
  const [verVersion, setVerVersion] = useState(null);   // { idNt, tipo } para el visor

  // Envía la NT a Concertación (pide confirmación). Solo desde EN_CREACION o DEVUELTA.
  async function onEnviar(n) {
    if (!window.confirm(`¿Enviar la NT ${n.codigo_nt} a concertación?\n`
      + 'Quedará bloqueada para edición mientras esté en concertación.')) return;
    setMsg('');
    try {
      const r = await enviarConcertacion(n.id);
      if (r.success) { alert(`✅ NT ${n.codigo_nt} enviada a concertación.`); cargar(); }
      else setMsg(r.message);
    } catch (e) { setMsg(e.response?.data?.message || e.message); }
  }

  const cargar = useCallback(() => {
    setCargando(true);
    const params = { ...f }; Object.keys(params).forEach(k => params[k] === '' && delete params[k]);
    listarNotas(params).then(r => r.success && setNotas(r.data)).finally(() => setCargando(false));
  }, [f]);
  useEffect(() => { cargar(); }, [f.anio]); // carga inicial y al cambiar el año
  // Opciones de los filtros tipo <select>, tomadas de la lista completa (sin filtrar)
  useEffect(() => {
    listarNotas({}).then(r => {
      if (!r.success) return;
      const uniq = (arr) => [...new Set(arr.filter(Boolean))].sort();
      // Años disponibles tomados de la fecha de creación de las NT (desc)
      const anios = [...new Set(r.data.map(n => n.created_at ? String(n.created_at).slice(0, 4) : null).filter(Boolean))]
        .sort((a, b) => b.localeCompare(a));
      setOpciones({
        codigos: uniq(r.data.map(n => n.codigo_nt)),
        deptos: uniq(r.data.map(n => n.departamento)),
        muns: uniq(r.data.map(n => n.municipio)),
        anios,
      });
    });
  }, []);

  return (
    <div className="card p-3">
      <div className="d-flex align-items-center mb-2">
        <h5 className="fw-bold mb-0"><i className="fas fa-heart-pulse me-2 text-danger"></i>Notas Técnicas RCV</h5>
      </div>

      {msg && <div className="alert alert-warning py-2" style={{ fontSize: '.8rem' }}>{msg}</div>}

      {/* Barra de filtros: TODOS los controles en UNA SOLA FILA, centrados verticalmente
          y con espaciado uniforme (gap-2). Responsive: en pantallas pequeñas los
          elementos se envuelven a la siguiente línea con flex-wrap sin desbordarse.
          Orden: [Año] [Buscar código] [Departamento] [Municipio] [Estado] [Filtrar] [Nueva NT] */}
      <div className="d-flex flex-wrap align-items-center gap-2 mb-2">
        {/* Filtro por año */}
        <select className="form-select form-select-sm" style={{ width: 110 }}
                value={f.anio} onChange={e => setF({ ...f, anio: e.target.value })}>
          <option value="">Año: todos</option>
          {opciones.anios.map(a => <option key={a} value={a}>{a}</option>)}
        </select>
        {/* Búsqueda por código de NT (ancho fijo; NO usa flex-grow para no ocupar toda la fila) */}
        <input type="text" className="form-control form-control-sm" style={{ width: 200 }}
               value={f.codigo}
               placeholder="🔍 Buscar código de NT…"
               onChange={e => setF({ ...f, codigo: e.target.value })}
               onKeyDown={e => e.key === 'Enter' && cargar()} />
        {/* Departamento */}
        <select className="form-select form-select-sm" style={{ width: 170 }}
                value={f.depto} onChange={e => setF({ ...f, depto: e.target.value })}>
          <option value="">Todos los departamentos</option>
          {opciones.deptos.map(d => <option key={d} value={d}>{d}</option>)}
        </select>
        {/* Municipio */}
        <select className="form-select form-select-sm" style={{ width: 160 }}
                value={f.mun} onChange={e => setF({ ...f, mun: e.target.value })}>
          <option value="">Todos los municipios</option>
          {opciones.muns.map(m => <option key={m} value={m}>{m}</option>)}
        </select>
        {/* Estado */}
        <select className="form-select form-select-sm" style={{ width: 150 }}
                value={f.estado} onChange={e => setF({ ...f, estado: e.target.value })}>
          <option value="">Todos los estados</option>
          {ESTADOS.map(e => <option key={e} value={e}>{ESTADO_LABEL[e]}</option>)}
        </select>
        {/* Botón Filtrar (azul) */}
        <button className="btn btn-sm btn-primary" onClick={cargar} title="Filtrar">
          <i className="fas fa-filter"></i></button>
        {/* Botón Nueva NT (verde) */}
        <button className="btn btn-sm btn-success" onClick={() => navigate('/notas/nueva')}>
          <i className="fas fa-plus me-1"></i>Nueva NT</button>
      </div>

      <div className="tbl-scroll">
        <table className="table table-hover s-tbl" style={{ minWidth: 980 }}>
          <thead><tr>
            <th>Código NT</th><th>Prestador</th><th>Creada</th><th>Período</th>
            <th>Pob. Susc.</th><th>Rég.</th><th>Modalidad</th><th>N.º Contrato</th><th>Costo Total</th><th>Estado</th><th></th>
          </tr></thead>
          <tbody>
            {cargando && <tr><td colSpan={11} className="text-center py-3 text-muted">Cargando…</td></tr>}
            {!cargando && notas.length === 0 && (
              <tr><td colSpan={11} className="text-center py-4 text-muted">
                <i className="fas fa-folder-open fa-2x d-block mb-2 opacity-25"></i>Sin notas técnicas.</td></tr>
            )}
            {notas.map(n => (
              <tr key={n.id}>
                {/* Solo visual: se oculta el prefijo NT-CV-; el código real no cambia */}
                <td><code title={n.codigo_nt}>{numCodigo(n.codigo_nt)}</code></td>
                <td title={n.prestador} style={{ maxWidth: 220, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{n.prestador}</td>
                <td>{n.created_at ? String(n.created_at).substring(0, 10) : '—'}</td>
                <td className="text-center">{n.periodo_meses || '—'} m</td>
                <td className="text-center">{(n.pob_susceptible || 0).toLocaleString('es-CO')}</td>
                <td className="text-center">{badgeRegimen(n.regimen)}</td>
                <td>{n.modalidad_pago || '—'}</td>
                {/* N.º de contrato asignado; "Sin asignar" si aún no tiene */}
                <td>{n.numero_contrato
                  ? <span className="badge bg-success-subtle text-success border border-success-subtle">{n.numero_contrato}</span>
                  : <span className="text-muted">Sin asignar</span>}</td>
                <td className="text-end">{fmtCOP(n.costo_total)}</td>
                <td><span className="badge bg-light text-dark border">{ESTADO_LABEL[n.estado] || n.estado}</span></td>
                <td className="text-center text-nowrap">
                  {/* Ver / Editar: si es editable abre el editor; si ya salió de creación,
                      muestra la versión ENVIADA (solo lectura) */}
                  <button className="btn btn-xs btn-outline-primary me-1"
                          title={EDITABLES.includes(n.estado) ? 'Ver / Editar' : 'Ver NT enviada'}
                          onClick={() => EDITABLES.includes(n.estado)
                            ? navigate(`/notas/${n.id}`)
                            : setVerVersion({ idNt: n.id, tipo: 'enviada' })}>
                    <i className="fas fa-pen"></i>
                  </button>
                  {/* Ver NT contratada: SIEMPRE visible (con contrato o sin asignar).
                      Abre la NT en pantalla completa en modo SOLO LECTURA (?ver=1). */}
                  <button className="btn btn-xs btn-outline-success me-1"
                          title={n.numero_contrato ? 'Ver NT contratada (con ajustes)' : 'Ver NT (sin asignar)'}
                          onClick={() => navigate(`/notas/${n.id}?ver=1`)}>
                    <i className="fas fa-file-contract"></i>
                  </button>
                  {/* Enviar a concertación: solo si es editable (EN_CREACION/DEVUELTA);
                      deshabilitado cuando ya fue enviada o aprobada */}
                  {EDITABLES.includes(n.estado) ? (
                    <button className="btn btn-xs btn-success" title="Enviar a concertación"
                            onClick={() => onEnviar(n)}>
                      <i className="fas fa-paper-plane"></i>
                    </button>
                  ) : (
                    <button className="btn btn-xs btn-outline-secondary" title="Ya enviada a concertación" disabled>
                      <i className="fas fa-paper-plane"></i>
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {/* Visor de versión (enviada / contratada), solo lectura */}
      {verVersion && (
        <ModalVersionNT idNt={verVersion.idNt} tipo={verVersion.tipo}
                        onCerrar={() => setVerVersion(null)} />
      )}
    </div>
  );
}
