import { useState, useEffect, useCallback } from 'react';
import { listarPrestadores, crearPrestador, editarPrestador, plantillasNTActivas } from '../../api/admin';
// Departamentos y municipios del catálogo ÚNICO del sistema (sin consultas a internet)
import useGeo from '../../hooks/useGeo';
import TotalFilas from '../../components/TotalFilas';
// Filtro Departamento + Municipio (dependiente) con el catálogo único del sistema
import FiltroGeo from '../../components/FiltroGeo';
// Zona del prestador: TODAS / RURAL / URBANA (normaliza los anteriores Rural / Urbano / AMBAS)
import { OPCIONES_ZONA_PRESTADOR, ZONA_TODAS, zonaPrestadorSelect } from '../../utils/zona';

// 'nivel_atencion' se elimina del formulario (ya no se solicita ni se envía).
// 'zona' (TODAS / RURAL / URBANA) se incluye en el formulario.
const vacio = { codigo_habilitacion: '', razon_social: '', nit: '',
  tipo: '', departamento: '', municipio: '', codigo_dane: '', direccion: '', telefono: '', email: '', zona: ZONA_TODAS, id_plantilla: '', activo: true };
// Plantilla Excel de NT del prestador (prestadores.id_plantilla → plantillas_nt, Administración ›
// Control plantillas): la que se usa al «Descargar NT-RCCVM (Excel)» de sus NT. Sin elegir → la predeterminada.

// CÓDIGO DANE del municipio del prestador: 5 dígitos como texto (conserva el cero, «05001»). Va en el
// nombre de los Excel de sus NT (NT-RCCVM-20270001-52356.xlsx). En el REPS son los 5 primeros dígitos
// del código de habilitación: se sugieren al escribirlo y se pueden corregir.
const sugerirDane = (codHab) => (/^\d{5}/.test(String(codHab || '').trim()) ? String(codHab).trim().slice(0, 5) : '');
const daneValido = (v) => /^\d{5}$/.test(v || '');

export default function Prestadores() {
  const [lista, setLista] = useState([]);
  const [q, setQ] = useState('');
  // Filtro de ubicación del listado ('' = Todos)
  const [geo, setGeo] = useState({ depto: '', mun: '' });
  const [modal, setModal] = useState(null);
  const [msg, setMsg] = useState('');
  const [aviso, setAviso] = useState('');   // advertencias del último «Guardar» (fuera del modal)
  // Plantillas ACTIVAS para el select PLANTILLA (la predeterminada va primero)
  const [plantillas, setPlantillas] = useState([]);
  useEffect(() => { plantillasNTActivas().then(r => r.success && setPlantillas(r.data)).catch(() => {}); }, []);
  const predeterminada = plantillas.find(p => p.predeterminada);

  // Departamentos y municipios del catálogo único (los mismos con que el backend valida al guardar).
  // El municipio depende del departamento elegido en el modal (comparación sin tildes ni mayúsculas).
  const { departamentos: deptos, municipiosDe, codigoDaneDe } = useGeo();
  const muns = municipiosDe(modal?.departamento);
  // Código DANE: obligatorio en Nuevo; exactamente 5 dígitos. Advertencia (no bloquea) si los 2 primeros
  // dígitos no son los del departamento elegido (el backend valida y advierte igual).
  const dane = modal?.codigo_dane || '';
  const errorDane = !dane ? (modal?.id ? '' : 'El código DANE es obligatorio (5 dígitos).')
    : (!daneValido(dane) ? 'Debe tener exactamente 5 dígitos.' : '');
  const daneDepto = codigoDaneDe(modal?.departamento);
  const avisoDane = daneValido(dane) && daneDepto && dane.slice(0, 2) !== daneDepto
    ? `Los 2 primeros dígitos (${dane.slice(0, 2)}) no corresponden al departamento ${modal.departamento} (${daneDepto}).` : '';

  // Se recarga al cambiar la búsqueda o el departamento / municipio (filtrado en el backend)
  const cargar = useCallback(() => {
    listarPrestadores(q, geo.depto, geo.mun).then(r => r.success && setLista(r.data));
  }, [q, geo.depto, geo.mun]);
  useEffect(() => { cargar(); }, [cargar]);

  async function guardar() {
    setMsg(''); setAviso('');
    if (errorDane) { setMsg(`Código DANE: ${errorDane}`); return; }
    try {
      const datos = { ...modal, codigo_dane: dane || null,
                      id_plantilla: modal.id_plantilla ? Number(modal.id_plantilla) : null };
      const r = modal.id ? await editarPrestador(modal.id, datos) : await crearPrestador(datos);
      if (r.success) {
        setModal(null); cargar();
        const adv = r.data?.advertencias || [];
        if (adv.length) setAviso(`${r.message} ${adv.join(' ')}`);
      } else setMsg(r.message);
    } catch (e) { setMsg(e.response?.data?.message || e.message); }
  }
  const set = (k, v) => setModal(m => ({ ...m, [k]: v }));
  // Al escribir el código de habilitación se sugiere el código DANE (5 primeros dígitos), salvo que el
  // usuario ya lo haya corregido a mano (si sigue vacío o igual a la sugerencia anterior, se actualiza)
  const setCodHab = (v) => setModal(m => {
    const sigue = !m.codigo_dane || m.codigo_dane === sugerirDane(m.codigo_habilitacion);
    return { ...m, codigo_habilitacion: v, codigo_dane: sigue ? sugerirDane(v) : m.codigo_dane };
  });
  // Cambiar departamento limpia el municipio seleccionado (relación dependiente)
  const setDepto = (v) => setModal(m => ({ ...m, departamento: v, municipio: '' }));

  return (
    // card-tabla: tarjeta de alto parejo; la tabla ocupa el espacio que deja la búsqueda
    <div className="card p-3 card-tabla">
      <div className="d-flex align-items-center mb-2">
        {/* Texto del módulo: "Prestadores" (antes "Prestadores (PSS)") */}
        <h5 className="fw-bold mb-0"><i className="fas fa-hospital me-2 text-secondary"></i>Prestadores</h5>
        <button className="btn btn-sm btn-success ms-auto" onClick={() => { setMsg(''); setModal({ ...vacio }); }}>
          <i className="fas fa-plus me-1"></i>Nuevo Prestador</button>
      </div>
      {/* Barra: búsqueda y filtros a la izquierda y total de filas a la derecha (como en las demás tablas).
          flex-wrap: en pantallas angostas los filtros bajan de línea en vez de desbordar */}
      <div className="d-flex align-items-center gap-2 mb-2 flex-wrap">
        <input className="form-control form-control-sm" style={{ maxWidth: 300 }}
               placeholder="🔍 Buscar por razón social, código o NIT…" value={q} onChange={e => setQ(e.target.value)} />
        {/* Departamento y Municipio (dependiente) del prestador: catálogo único del sistema */}
        <FiltroGeo depto={geo.depto} mun={geo.mun} onChange={(depto, mun) => setGeo({ depto, mun })} />
        {(geo.depto || q) && (
          <button className="btn btn-sm btn-outline-secondary" title="Limpiar filtros"
                  onClick={() => { setQ(''); setGeo({ depto: '', mun: '' }); }}>
            <i className="fas fa-eraser me-1"></i>Limpiar</button>)}
        {/* Total de prestadores mostrados (la lista ya llega filtrada por la búsqueda) */}
        <TotalFilas total={lista.length} />
      </div>
      {aviso && (
        <div className="alert alert-warning py-2 d-flex align-items-center" style={{ fontSize: '.8rem' }}>
          <i className="fas fa-triangle-exclamation me-2"></i>{aviso}
          <button className="btn-close ms-auto" style={{ fontSize: '.6rem' }} onClick={() => setAviso('')} aria-label="Cerrar"></button>
        </div>)}
      {/* Alto FIJO (tabla-scroll): no depende del número de prestadores; scroll vertical interno y
          encabezado fijo. Ancho y scroll horizontal sin cambios. */}
      <div className="tbl-scroll tabla-scroll">
        <table className="table table-hover s-tbl" style={{ minWidth: 1150 }}>
          <thead><tr><th>Cód. Hab.</th><th>Razón Social</th><th>NIT</th><th>Departamento</th><th>Municipio</th><th>Código DANE</th><th>Plantilla</th><th>Estado</th><th></th></tr></thead>
          <tbody>
            {lista.map(p => (
              <tr key={p.id}>
                <td><code>{p.codigo_habilitacion}</code></td>
                <td style={{ maxWidth: 280, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{p.razon_social}</td>
                <td>{p.nit || '—'}</td><td>{p.departamento || '—'}</td><td>{p.municipio || '—'}</td>
                {/* Código DANE del municipio (nombre de los Excel de sus NT); sin código → a registrar */}
                <td>{p.codigo_dane ? <code>{p.codigo_dane}</code>
                  : <span className="text-warning" title="Sin código DANE: los Excel de sus NT se descargan sin el sufijo">
                      <i className="fas fa-triangle-exclamation me-1"></i>Sin código</span>}</td>
                {/* Plantilla asignada; sin asignar → usa la predeterminada */}
                <td>{p.plantilla_nombre
                  || <span className="text-muted" title="Sin plantilla asignada: usa la predeterminada">
                       Predeterminada{predeterminada ? ` (${predeterminada.nombre})` : ''}</span>}</td>
                <td>{p.activo ? <span className="badge bg-success">Activo</span> : <span className="badge bg-secondary">Inactivo</span>}</td>
                {/* Editar: abre el modal de edición en la MISMA pestaña */}
                <td><button className="btn btn-xs btn-outline-primary" title="Editar"
                            onClick={() => { setMsg(''); setModal({ ...p, codigo_dane: p.codigo_dane || '' }); }}>
                  <i className="fas fa-pen"></i></button></td>
              </tr>
            ))}
            {lista.length === 0 && <tr><td colSpan={9} className="text-center py-4 text-muted">Sin prestadores</td></tr>}
          </tbody>
        </table>
      </div>

      {modal && (
        <div className="modal-backdrop-sontec" onClick={() => setModal(null)}>
          <div className="modal-sontec" onClick={e => e.stopPropagation()}>
            <div className="modal-sontec-head"><strong>{modal.id ? 'Editar' : 'Nuevo'} Prestador</strong>
              <button className="btn-close" onClick={() => setModal(null)}></button></div>
            <div className="modal-sontec-body">
              {msg && <div className="alert alert-warning py-2" style={{ fontSize: '.8rem' }}>{msg}</div>}
              <div className="row g-2">
                <div className="col-md-4"><label className="form-label-xs">Cód. Habilitación *</label>
                  <input className="form-control form-control-sm" value={modal.codigo_habilitacion} onChange={e => setCodHab(e.target.value)} /></div>
                <div className="col-md-8"><label className="form-label-xs">Razón Social *</label>
                  <input className="form-control form-control-sm" value={modal.razon_social} onChange={e => set('razon_social', e.target.value)} /></div>
                <div className="col-md-3"><label className="form-label-xs">NIT</label>
                  <input className="form-control form-control-sm" value={modal.nit || ''} onChange={e => set('nit', e.target.value)} /></div>
                <div className="col-md-3"><label className="form-label-xs">Departamento</label>
                  {/* Departamentos del catálogo único (useGeo) */}
                  <select className="form-select form-select-sm" value={modal.departamento || ''} onChange={e => setDepto(e.target.value)}>
                    <option value="">— Seleccionar —</option>
                    {/* Conservar el valor actual aunque no esté en la lista (ej. al editar) */}
                    {modal.departamento && !deptos.includes(modal.departamento) && <option value={modal.departamento}>{modal.departamento}</option>}
                    {deptos.map(d => <option key={d} value={d}>{d}</option>)}
                  </select></div>
                <div className="col-md-4"><label className="form-label-xs">Municipio</label>
                  {/* Municipios del departamento seleccionado (catálogo único, dependiente) */}
                  <select className="form-select form-select-sm" value={modal.municipio || ''} onChange={e => set('municipio', e.target.value)}
                          disabled={!modal.departamento}>
                    <option value="">{modal.departamento ? '— Seleccionar —' : '— Elija departamento —'}</option>
                    {modal.municipio && !muns.includes(modal.municipio) && <option value={modal.municipio}>{modal.municipio}</option>}
                    {muns.map(m => <option key={m} value={m}>{m}</option>)}
                  </select></div>
                {/* Código DANE del municipio: 5 dígitos (texto, conserva el cero). Se sugiere desde el código
                    de habilitación y se puede corregir. Obligatorio en Nuevo Prestador. */}
                <div className="col-md-2"><label className="form-label-xs">Código DANE{modal.id ? '' : ' *'}</label>
                  <input className={`form-control form-control-sm${dane && errorDane ? ' is-invalid' : ''}`}
                         value={dane} maxLength={5} inputMode="numeric" placeholder="52356"
                         title="Código DANE del municipio (5 dígitos). Va en el nombre de los Excel de sus NT."
                         onChange={e => set('codigo_dane', e.target.value.replace(/\D/g, '').slice(0, 5))} />
                  {dane && errorDane && <div className="invalid-feedback">{errorDane}</div>}</div>
                {avisoDane && (
                  <div className="col-12">
                    <div className="alert alert-warning py-1 px-2 mb-0" style={{ fontSize: '.76rem' }}>
                      <i className="fas fa-triangle-exclamation me-1"></i>{avisoDane}</div></div>)}
                <div className="col-md-6"><label className="form-label-xs">Dirección</label>
                  <input className="form-control form-control-sm" value={modal.direccion || ''} onChange={e => set('direccion', e.target.value)} /></div>
                <div className="col-md-3"><label className="form-label-xs">Teléfono</label>
                  <input className="form-control form-control-sm" value={modal.telefono || ''} onChange={e => set('telefono', e.target.value)} /></div>
                {/* Campo ZONA: TODAS / RURAL / URBANA (mismo modal para Nuevo y Editar Prestador).
                    Por defecto TODAS; es la zona con que se precarga el filtro «Zona» de Nueva NT RCV. */}
                <div className="col-md-3"><label className="form-label-xs">Zona</label>
                  <select className="form-select form-select-sm" value={zonaPrestadorSelect(modal.zona)}
                          onChange={e => set('zona', e.target.value)}>
                    {OPCIONES_ZONA_PRESTADOR.map(z => <option key={z} value={z}>{z}</option>)}
                  </select></div>
                {/* Plantilla Excel asignada (se precarga al editar porque el modal copia el prestador).
                    Lista las plantillas ACTIVAS de Control plantillas; sin elegir → la predeterminada. */}
                <div className="col-md-3"><label className="form-label-xs">Plantilla</label>
                  <select className="form-select form-select-sm" value={modal.id_plantilla || ''} onChange={e => set('id_plantilla', e.target.value)}
                          title="Plantilla Excel que se usa al descargar las NT de este prestador">
                    <option value="">— Predeterminada{predeterminada ? ` (${predeterminada.nombre})` : ''} —</option>
                    {/* Conservar la asignada aunque ya no esté activa (al editar) */}
                    {modal.id_plantilla && !plantillas.some(p => String(p.id) === String(modal.id_plantilla)) && (
                      <option value={modal.id_plantilla}>{modal.plantilla_nombre || `Plantilla ${modal.id_plantilla}`}</option>)}
                    {plantillas.map(p => <option key={p.id} value={p.id}>{p.nombre}</option>)}
                  </select></div>
                <div className="col-md-3"><label className="form-label-xs">Estado</label>
                  <select className="form-select form-select-sm" value={modal.activo ? '1' : '0'} onChange={e => set('activo', e.target.value === '1')}>
                    <option value="1">Activo</option><option value="0">Inactivo</option></select></div>
              </div>
            </div>
            <div className="modal-sontec-foot">
              <button className="btn btn-sm btn-secondary" onClick={() => setModal(null)}>Cancelar</button>
              <button className="btn btn-sm btn-success" onClick={guardar}>Guardar</button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
