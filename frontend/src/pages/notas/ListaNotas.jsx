import { useState, useEffect, useCallback } from 'react';
import { useNavigate } from 'react-router-dom';
import { listarNotas } from '../../api/notas';
// Confirmación del envío a concertación con el detalle de la NT (reemplaza el confirm nativo)
import ModalEnviarConcertacion from '../../components/notas/ModalEnviarConcertacion';
import ModalDevoluciones from '../../components/notas/ModalDevoluciones';
import Regimen from '../../components/Regimen';
import TotalFilas from '../../components/TotalFilas';
import FiltroAnio, { ANIO_INICIAL } from '../../components/FiltroAnio';
import FiltroGeo from '../../components/FiltroGeo';
import CeldaPrestador from '../../components/CeldaPrestador';
import EstadoNT from '../../components/ciclo/EstadoNT';
import FiltroEstadoNT from '../../components/ciclo/FiltroEstadoNT';
import { EDITABLE_EN } from '../../utils/cicloNT';
import { useAuth } from '../../context/AuthContext';

const fmtCOP = (n) => '$' + Math.round(n || 0).toLocaleString('es-CO');
// Etiquetas, etapas y estados editables vienen del ciclo de vida compartido (utils/cicloNT)
// Estados en los que la NT es EDITABLE y puede enviarse a concertación (① Proyección)
const EDITABLES = EDITABLE_EN.PROYECCION;

// Página de listado de NT-RCCVM con filtros y acciones.
export default function ListaNotas() {
  const navigate = useNavigate();
  const { puede } = useAuth();
  const [notas, setNotas] = useState([]);
  // Año por defecto: 2027 (año del código NT); '' = «Todos»
  const [f, setF] = useState({ codigo: '', estado: '', depto: '', mun: '', anio: ANIO_INICIAL });
  const [cargando, setCargando] = useState(false);
  const [msg, setMsg] = useState('');
  const [verDevolucion, setVerDevolucion] = useState(null);   // NT cuyas observaciones de devolución se muestran
  const [enviar, setEnviar] = useState(null);                 // NT a enviar a concertación (modal abierto)
  const [aviso, setAviso] = useState('');                     // confirmación de envío (en la página, no alert)

  // Envía la NT a Concertación (pide confirmación). Solo desde EN_CREACION o DEVUELTA.
  // Enviar a concertación: abre el MODAL con el detalle de la NT (antes: confirm nativo del navegador)
  function onEnviar(n) { setMsg(''); setAviso(''); setEnviar(n); }
  function onEnviada(n) {
    setEnviar(null);
    setAviso(`NT ${n.codigo_nt} enviada a Concertación: queda bloqueada para edición.`);
    cargar();
  }

  const cargar = useCallback(() => {
    setCargando(true);
    const params = { ...f }; Object.keys(params).forEach(k => params[k] === '' && delete params[k]);
    listarNotas(params).then(r => r.success && setNotas(r.data)).finally(() => setCargando(false));
  }, [f]);
  useEffect(() => { cargar(); }, [f.anio]); // carga inicial y al cambiar el año
  // (Las opciones de los filtros ya no salen de los datos: años fijos 2027–2035 en FiltroAnio y
  //  departamento/municipio del catálogo único en FiltroGeo)

  return (
    // card-tabla: tarjeta de alto parejo; la tabla ocupa el espacio que dejan los filtros
    <div className="card p-3 card-tabla">
      <div className="d-flex align-items-center mb-2">
        <h5 className="fw-bold mb-0"><i className="fas fa-heart-pulse me-2 text-danger"></i>Notas Técnicas RCV</h5>
        {/* Total de filas mostradas (la lista ya llega filtrada por año, código, depto., municipio y estado) */}
        <TotalFilas total={notas.length} cargando={cargando} />
      </div>

      {msg && <div className="alert alert-warning py-2" style={{ fontSize: '.8rem' }}>{msg}</div>}
      {aviso && (
        <div className="alert alert-success py-2 d-flex align-items-center" role="status" style={{ fontSize: '.8rem' }}>
          <i className="fas fa-circle-check me-2"></i>{aviso}
          <button className="btn-close ms-auto" style={{ fontSize: '.6rem' }} onClick={() => setAviso('')} aria-label="Cerrar"></button>
        </div>)}

      {/* Barra de filtros: TODOS los controles en UNA SOLA FILA, centrados verticalmente
          y con espaciado uniforme (gap-2). Responsive: en pantallas pequeñas los
          elementos se envuelven a la siguiente línea con flex-wrap sin desbordarse.
          Orden: [Año] [Buscar código] [Departamento] [Municipio] [Estado] [Filtrar] [Nueva NT] */}
      <div className="d-flex flex-wrap align-items-center gap-2 mb-2">
        {/* Filtro por año (2027–2035 + Todos; por defecto 2027): al cambiarlo se recarga la lista */}
        <FiltroAnio valor={f.anio} onChange={a => setF({ ...f, anio: a })} />
        {/* Búsqueda por código de NT (ancho fijo; NO usa flex-grow para no ocupar toda la fila) */}
        <input type="text" className="form-control form-control-sm" style={{ width: 200 }}
               value={f.codigo}
               placeholder="🔍 Buscar código de NT…"
               onChange={e => setF({ ...f, codigo: e.target.value })}
               onKeyDown={e => e.key === 'Enter' && cargar()} />
        {/* Departamento + Municipio (dependiente) del catálogo único del sistema */}
        <FiltroGeo depto={f.depto} mun={f.mun} onChange={(depto, mun) => setF({ ...f, depto, mun })} />
        {/* Estado: filtro único del sistema (lista canónica, todos los estados del ciclo) */}
        <FiltroEstadoNT modulo="notas" valor={f.estado} onChange={v => setF({ ...f, estado: v })} />
        {/* Botón Filtrar (azul) */}
        <button className="btn btn-sm btn-primary" onClick={cargar} title="Filtrar">
          <i className="fas fa-filter"></i></button>
        {/* Botón Nueva NT (verde) */}
        <button className="btn btn-sm btn-success" onClick={() => navigate('/notas/nueva')}>
          <i className="fas fa-plus me-1"></i>Nueva NT</button>
      </div>

      {/* tabla-scroll dentro de card-tabla: ocupa el resto del alto de la tarjeta (flexible);
          scroll vertical interno y encabezado fijo.
          Scroll HORIZONTAL: el contenedor (.tbl-scroll) tiene overflow-x:auto y la tabla un ancho
          mínimo (minWidth) para que las columnas Departamento/Municipio no compriman el resto;
          tbl-scroll-x hace visible la barra horizontal.
          tabla-acciones-fija: la última columna (acciones) queda fija a la derecha al desplazar. */}
      <div className="tbl-scroll tabla-scroll tbl-scroll-x">
        <table className="table table-hover s-tbl tabla-acciones-fija" style={{ minWidth: 1540 }}>
          <thead><tr>
            {/* Departamento y Municipio del prestador, a la derecha de «Prestador» */}
            <th>Código NT</th><th>Prestador</th><th>Departamento</th><th>Municipio</th><th>Período</th>
            <th>Pob. Susc.</th><th>Rég.</th><th>Modalidad</th><th>N.º Contrato</th>
            {/* «Creada por» (usuario de login que creó la NT) a la derecha de «Estado», y «Creada» (fecha) a su derecha */}
            <th>Fecha inicio</th><th>Fecha fin</th><th>Costo Total</th><th>Estado</th><th>Creada por</th><th>Creada</th><th></th>
          </tr></thead>
          <tbody>
            {/* colSpan = total de columnas (16) */}
            {cargando && <tr><td colSpan={16} className="text-center py-3 text-muted">Cargando…</td></tr>}
            {!cargando && notas.length === 0 && (
              <tr><td colSpan={16} className="text-center py-4 text-muted">
                <i className="fas fa-folder-open fa-2x d-block mb-2 opacity-25"></i>Sin notas técnicas.</td></tr>
            )}
            {notas.map(n => (
              <tr key={n.id}>
                <td><code>{n.codigo_nt}</code></td>
                {/* Prestador: nombre y, debajo, su código de habilitación (texto pequeño y gris) */}
                <CeldaPrestador nombre={n.prestador} codigo={n.codigo_habilitacion} ancho={220} />
                {/* Ubicación del prestador de la NT (la devuelve GET /notas: p.departamento, p.municipio) */}
                <td className="text-nowrap">{n.departamento || '—'}</td>
                <td title={n.municipio || ''} style={{ maxWidth: 180, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                  {n.municipio || '—'}</td>
                <td className="text-center">{n.periodo_meses || '—'} m</td>
                <td className="text-center">{(n.pob_susceptible || 0).toLocaleString('es-CO')}</td>
                <td className="text-center"><Regimen valor={n.regimen} /></td>
                <td>{n.modalidad_pago || '—'}</td>
                {/* N.º de contrato asignado; "Sin asignar" si aún no tiene */}
                <td>{n.numero_contrato
                  ? <span className="badge bg-success-subtle text-success border border-success-subtle">{n.numero_contrato}</span>
                  : <span className="text-muted">Sin asignar</span>}</td>
                {/* Vigencia del contrato ("—" si aún no tiene contrato) */}
                <td className="text-nowrap">{n.fecha_inicio ? String(n.fecha_inicio).slice(0, 10) : '—'}</td>
                <td className="text-nowrap">{n.fecha_fin ? String(n.fecha_fin).slice(0, 10) : '—'}</td>
                <td className="text-end">{fmtCOP(n.costo_total)}</td>
                {/* Estado (la etapa del ciclo queda oculta; se ve al pasar el mouse) */}
                <td className="text-nowrap"><EstadoNT estado={n.estado} /></td>
                {/* Creada por: usuario de login (GET /notas: creado_por); el nombre completo, al pasar el mouse */}
                <td className="text-nowrap" title={n.creado_por_nombre || undefined}>
                  {n.creado_por || <span className="text-muted">—</span>}</td>
                {/* Creada: fecha de creación de la NT, a la derecha de «Creada por» */}
                <td className="text-nowrap">{n.created_at ? String(n.created_at).substring(0, 10) : '—'}</td>
                <td className="text-center text-nowrap">
                  {/* UN solo botón según el estado (misma pantalla FormNota, distinto modo):
                      · En proyección / Devuelta (y con permiso de editar) → «Editar NT» (lápiz)
                      · Cualquier otro estado → «Ver NT» en SOLO LECTURA (?ver=1)
                      El backend rechaza cualquier cambio fuera de ① Proyección. */}
                  {EDITABLES.includes(n.estado) && puede('nt_cv', 'editar') ? (
                    <button className="btn btn-xs btn-outline-primary me-1" title="Editar NT"
                            onClick={() => navigate(`/notas/${n.id}`)}>
                      <i className="fas fa-pen"></i>
                    </button>
                  ) : (
                    <button className="btn btn-xs btn-outline-success me-1"
                            title={n.numero_contrato ? 'Ver NT contratada (solo lectura)' : 'Ver NT (solo lectura)'}
                            onClick={() => navigate(`/notas/${n.id}?ver=1`)}>
                      <i className="fas fa-file-contract"></i>
                    </button>
                  )}
                  {/* Enviar a concertación: solo si es editable (EN_CREACION/DEVUELTA);
                      deshabilitado cuando ya fue enviada o aprobada */}
                  {EDITABLES.includes(n.estado) ? (
                    <button className="btn btn-xs btn-success" title="Enviar a concertación"
                            onClick={() => onEnviar(n)}>
                      <i className="fas fa-paper-plane"></i>
                    </button>
                  ) : (
                    <button className="btn btn-xs btn-outline-secondary" title="Ya enviada a Concertación" disabled>
                      <i className="fas fa-paper-plane"></i>
                    </button>
                  )}
                  {/* Observaciones de devolución: SOLO si la NT tiene devoluciones registradas por
                      Concertación. Resaltado (rojo relleno) si está DEVUELTA ahora; si ya se reenvió,
                      queda en contorno para consultar el historial. El número indica cuántas tiene. */}
                  {n.devoluciones > 0 && (
                    <button className={`btn btn-xs ms-1 ${n.estado === 'DEVUELTA' ? 'btn-danger' : 'btn-outline-danger'}`}
                            title={`Ver observaciones de devolución (${n.devoluciones})`
                              + (n.devolucion_observacion ? `\nÚltima: ${n.devolucion_observacion}` : '')}
                            aria-label={`Ver observaciones de devolución de ${n.codigo_nt}`}
                            onClick={() => setVerDevolucion(n)}>
                      <i className="fas fa-comment-dots"></i>
                      {n.devoluciones > 1 && <span className="ms-1">{n.devoluciones}</span>}
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {/* Observaciones de devolución desde Concertación (solo lectura) */}
      {verDevolucion && <ModalDevoluciones nota={verDevolucion} onCerrar={() => setVerDevolucion(null)} />}
      {/* Enviar a concertación: ÚNICO punto de envío (ya no está en Editar NT) */}
      {enviar && <ModalEnviarConcertacion nota={enviar} onCerrar={() => setEnviar(null)}
                                          onEnviada={() => onEnviada(enviar)} />}
    </div>
  );
}
