import { useState, useEffect, useCallback, useRef } from 'react';
import {
  listarPlantillasNT, cargarPlantillaNT, descargarArchivoPlantillaNT,
  predeterminadaPlantillaNT, estadoPlantillaNT, eliminarPlantillaNT,
} from '../../api/admin';
import TotalFilas from '../../components/TotalFilas';

// Control plantillas (Administración, debajo de «Fijar período NT»): carga y administración de las
// plantillas Excel de Nota Técnica. La plantilla asignada a cada prestador (o la predeterminada) es
// la que usa «Descargar NT-RCCVM (Excel)». El backend valida el archivo y los permisos.
const MAX_MB = 20;
const vacio = { nombre: '', descripcion: '' };

const fmtFecha = (iso) => {
  const d = new Date(iso);
  return isNaN(d) ? '—' : d.toLocaleString('es-CO', {
    year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit',
  });
};
const num = (n) => Number(n || 0).toLocaleString('es-CO');
const mensajeDe = (e) => e.response?.data?.message || e.message || 'No se pudo completar la acción.';

export default function ControlPlantillas() {
  const [lista, setLista] = useState([]);
  const [cargandoLista, setCargandoLista] = useState(true);
  const [form, setForm] = useState(vacio);
  const [file, setFile] = useState(null);
  const inputArchivo = useRef(null);
  const [subiendo, setSubiendo] = useState(false);
  const [msg, setMsg] = useState(null);          // { tipo: 'success' | 'warning', texto }
  const [ocupado, setOcupado] = useState(null);  // id de la plantilla con una acción en curso

  const cargar = useCallback(() => {
    setCargandoLista(true);
    return listarPlantillasNT()
      .then(r => (r.success ? setLista(r.data || []) : setMsg({ tipo: 'warning', texto: r.message })))
      .catch(e => setMsg({ tipo: 'warning', texto: mensajeDe(e) }))
      .finally(() => setCargandoLista(false));
  }, []);
  useEffect(() => { cargar(); }, [cargar]);

  // «Cargar»: validaciones rápidas aquí; la validación completa (hojas y fila 27) la hace el backend
  async function subir() {
    setMsg(null);
    if (!form.nombre.trim()) { setMsg({ tipo: 'warning', texto: 'Escriba el nombre de la plantilla.' }); return; }
    if (!file) { setMsg({ tipo: 'warning', texto: 'Seleccione el archivo Excel (.xlsx) de la plantilla.' }); return; }
    if (!file.name.toLowerCase().endsWith('.xlsx')) { setMsg({ tipo: 'warning', texto: 'Solo se permiten archivos .xlsx.' }); return; }
    if (file.size > MAX_MB * 1024 * 1024) { setMsg({ tipo: 'warning', texto: `El archivo supera el tamaño máximo de ${MAX_MB} MB.` }); return; }
    setSubiendo(true);
    try {
      const r = await cargarPlantillaNT(form.nombre.trim(), form.descripcion.trim(), file);
      if (r.success) {
        setMsg({ tipo: 'success', texto: r.message });
        setForm(vacio); setFile(null);
        if (inputArchivo.current) inputArchivo.current.value = '';
        cargar();
      } else setMsg({ tipo: 'warning', texto: r.message });
    } catch (e) { setMsg({ tipo: 'warning', texto: mensajeDe(e) }); }
    finally { setSubiendo(false); }
  }

  // Acciones de la tabla: muestran el mensaje del backend (p. ej. «está asignada a 3 prestadores»)
  async function accion(p, fn) {
    setMsg(null); setOcupado(p.id);
    try {
      const r = await fn();
      setMsg({ tipo: r.success ? 'success' : 'warning', texto: r.message });
      if (r.success) await cargar();
    } catch (e) { setMsg({ tipo: 'warning', texto: mensajeDe(e) }); }
    finally { setOcupado(null); }
  }

  async function descargar(p) {
    setMsg(null); setOcupado(p.id);
    try {
      const resp = await descargarArchivoPlantillaNT(p.id);
      const url = URL.createObjectURL(resp.data);
      const a = document.createElement('a');
      a.href = url; a.download = p.nombre_archivo;
      document.body.appendChild(a); a.click(); a.remove();
      URL.revokeObjectURL(url);
    } catch (e) {
      // La respuesta de error llega como blob: se lee su JSON para mostrar el motivo real
      let texto = mensajeDe(e);
      try { texto = JSON.parse(await e.response.data.text()).message || texto; } catch { /* sin JSON */ }
      setMsg({ tipo: 'warning', texto });
    } finally { setOcupado(null); }
  }

  const eliminar = (p) => {
    if (!window.confirm(`¿Eliminar la plantilla «${p.nombre}»? Se borra también su archivo y no se puede deshacer.`)) return;
    accion(p, () => eliminarPlantillaNT(p.id));
  };

  return (
    <div>
      {/* Formulario de carga (mismo estilo de Carga de Bases) */}
      <div className="card p-3 mb-2">
        <h5 className="fw-bold mb-2"><i className="fas fa-folder-open me-2 text-secondary"></i>Control plantillas</h5>
        {msg && <div className={`alert alert-${msg.tipo} py-2`} style={{ fontSize: '.8rem' }}>{msg.texto}</div>}
        <div className="d-flex gap-2 flex-wrap align-items-end">
          <div><label className="form-label-xs">Nombre *</label>
            <input className="form-control form-control-sm" style={{ width: 240 }} maxLength={120} disabled={subiendo}
                   value={form.nombre} onChange={e => setForm(f => ({ ...f, nombre: e.target.value }))} /></div>
          <div><label className="form-label-xs">Descripción</label>
            <input className="form-control form-control-sm" style={{ width: 300 }} maxLength={500} disabled={subiendo}
                   value={form.descripcion} onChange={e => setForm(f => ({ ...f, descripcion: e.target.value }))} /></div>
          <div><label className="form-label-xs">Archivo Excel (.xlsx) *</label>
            <input ref={inputArchivo} type="file" accept=".xlsx" className="form-control form-control-sm" style={{ width: 300 }}
                   disabled={subiendo} onChange={e => setFile(e.target.files[0] || null)} /></div>
          <button className="btn btn-sm btn-success" onClick={subir} disabled={subiendo}>
            {subiendo ? <span className="spinner-border spinner-border-sm me-1"></span> : <i className="fas fa-upload me-1"></i>}
            {subiendo ? 'Cargando…' : 'Cargar'}</button>
        </div>
        <div className="mt-2 small text-muted">
          <i className="fas fa-circle-info me-1"></i>
          Archivo <strong>.xlsx</strong> de máximo {MAX_MB} MB con las hojas <strong>NT_RCV</strong>,{' '}
          <strong>BASE POBLACION SUCEPTIBLE</strong>, <strong>BASE POBLACÓN OBJETO</strong>, <strong>FILTROS</strong>,{' '}
          DEFINICION DE VARIABLES, GUIAS DE PRACTICAS CLINCIAS, ANEXO 1 INDICADORES DE RESULTAD y FICHA TECNICA DE
          INDICADORES, y en la fila 27 de NT_RCV los encabezados de servicios (PATOLOGIA … VALOR TOTAL). Si algo
          falta, no se guarda nada. Los prestadores sin plantilla asignada usan la <strong>predeterminada</strong>.
        </div>
      </div>

      {/* Tabla de plantillas: alto fijo del 80 % de la pantalla, encabezado fijo y scroll interno */}
      <div className="card p-3">
        <div className="d-flex align-items-center mb-2">
          <h6 className="fw-bold mb-0">Plantillas de Nota Técnica</h6>
          <TotalFilas total={lista.length} cargando={cargandoLista} />
        </div>
        <div className="tbl-scroll tabla-scroll alto-80">
          <table className="table table-hover s-tbl" style={{ minWidth: 1000 }}>
            <thead><tr>
              <th>Nombre</th><th>Descripción</th><th>Fecha de carga</th><th>Cargada por</th>
              <th className="text-end">N° prestadores</th><th>Estado</th><th>Predeterminada</th><th>Acción</th>
            </tr></thead>
            <tbody>
              {lista.map(p => (
                <tr key={p.id}>
                  <td>
                    <i className="fas fa-file-excel me-1 text-success"></i>{p.nombre}
                    {/* Aviso si el archivo no está en la carpeta de plantillas del servidor */}
                    {!p.archivo_disponible && (
                      <span className="badge bg-danger-subtle text-danger border border-danger-subtle ms-2"
                            title="El archivo no está en la carpeta de plantillas: vuelva a cargarla">Sin archivo</span>)}
                  </td>
                  <td style={{ maxWidth: 260, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}
                      title={p.descripcion || ''}>{p.descripcion || '—'}</td>
                  <td>{fmtFecha(p.created_at)}</td>
                  <td>{p.cargado_por_nombre || <span className="text-muted">Sistema</span>}</td>
                  <td className="text-end">
                    {num(p.prestadores)}
                    {/* La predeterminada también la usan los prestadores sin plantilla asignada */}
                    {p.predeterminada && p.prestadores_sin_asignar > 0 && (
                      <span className="text-muted" title="Prestadores sin plantilla asignada (usan la predeterminada)">
                        {' '}+ {num(p.prestadores_sin_asignar)} sin asignar</span>)}
                  </td>
                  <td>{p.activa ? <span className="badge bg-success">Activa</span> : <span className="badge bg-secondary">Inactiva</span>}</td>
                  <td>{p.predeterminada
                    ? <span className="badge bg-primary"><i className="fas fa-star me-1"></i>Predeterminada</span>
                    : <span className="text-muted">—</span>}</td>
                  <td className="text-nowrap">
                    <button className="btn btn-xs btn-outline-success me-1" title="Descargar el archivo original"
                            disabled={ocupado === p.id} onClick={() => descargar(p)}>
                      <i className={`fas ${ocupado === p.id ? 'fa-spinner fa-spin' : 'fa-download'}`}></i></button>
                    {!p.predeterminada && (
                      <button className="btn btn-xs btn-outline-primary me-1" title="Marcar como predeterminada"
                              disabled={ocupado === p.id || !p.activa}
                              onClick={() => accion(p, () => predeterminadaPlantillaNT(p.id))}>
                        <i className="fas fa-star"></i></button>)}
                    <button className={`btn btn-xs me-1 ${p.activa ? 'btn-outline-warning' : 'btn-outline-success'}`}
                            title={p.activa ? 'Inactivar' : 'Activar'} disabled={ocupado === p.id}
                            onClick={() => accion(p, () => estadoPlantillaNT(p.id, !p.activa))}>
                      <i className={`fas ${p.activa ? 'fa-toggle-off' : 'fa-toggle-on'}`}></i></button>
                    <button className="btn btn-xs btn-outline-danger" title="Eliminar"
                            disabled={ocupado === p.id} onClick={() => eliminar(p)}>
                      <i className="fas fa-trash"></i></button>
                  </td>
                </tr>
              ))}
              {!cargandoLista && lista.length === 0 && (
                <tr><td colSpan={8} className="text-center py-4 text-muted">No hay plantillas cargadas.</td></tr>)}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
