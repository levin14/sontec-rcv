import { useState, useEffect, useCallback } from 'react';
import { poblacionSusceptibleNT, poblacionObjetoNT } from '../../api/notas';
import Regimen from '../Regimen';

const num = (n) => Number(n || 0).toLocaleString('es-CO');

/**
 * Tabla de población de una NT. tipo = 'sus' (susceptible, con filtros por
 * patología/estadio) | 'obj' (objeto). Trae paginación y conteos (total, F, M),
 * que informa al padre vía onConteos para el Resumen NT.
 */
export default function TablaPoblacionNT({ idNt, tipo = 'sus', onConteos }) {
  const esSus = tipo === 'sus';
  const [data, setData] = useState({ data: [], total: 0, pagina: 1, paginas: 1 });
  const [conteos, setConteos] = useState({ total: 0, femenino: 0, masculino: 0 });
  const [filtrosDisp, setFiltrosDisp] = useState({ patologias: [], estadios: [] });
  const [f, setF] = useState({ patologia: '', estadio: '', q: '' });
  const [pagina, setPagina] = useState(1);
  const [cargando, setCargando] = useState(false);
  const [error, setError] = useState('');

  const cargar = useCallback(() => {
    setCargando(true); setError('');
    const params = { pagina, por_pagina: 25 };
    if (esSus) { ['patologia', 'estadio', 'q'].forEach(k => { if (f[k]) params[k] = f[k]; }); }
    const fn = esSus ? poblacionSusceptibleNT : poblacionObjetoNT;
    fn(idNt, params).then(r => {
      if (r.success) {
        setData(r.data);
        setConteos(r.data.conteos);
        onConteos?.(r.data.conteos);
        if (esSus && r.data.filtros) setFiltrosDisp(r.data.filtros);
      } else setError(r.message || 'No se pudo cargar la población.');
    }).catch(e => setError(e.response?.data?.message || e.message))
      .finally(() => setCargando(false));
  }, [idNt, esSus, pagina, f, onConteos]);
  useEffect(() => { cargar(); }, [cargar]);

  return (
    <div>
      {/* Conteos */}
      <div className="d-flex gap-2 py-2 flex-wrap align-items-center">
        <span className="badge bg-secondary">Total: {num(conteos.total)}</span>
        <span className="badge" style={{ background: '#d63384' }}>F: {num(conteos.femenino)}</span>
        <span className="badge bg-primary">M: {num(conteos.masculino)}</span>

        {esSus && (
          <>
            <select className="form-select form-select-sm w-auto ms-2" value={f.patologia}
                    onChange={e => { setPagina(1); setF({ ...f, patologia: e.target.value }); }}>
              <option value="">Todas las patologías</option>
              {filtrosDisp.patologias.map(p => <option key={p} value={p}>{p}</option>)}
            </select>
            <select className="form-select form-select-sm w-auto" value={f.estadio}
                    onChange={e => { setPagina(1); setF({ ...f, estadio: e.target.value }); }}>
              <option value="">Todos los estadios</option>
              {filtrosDisp.estadios.map(es => <option key={es} value={es}>{es}</option>)}
            </select>
            <input className="form-control form-control-sm" placeholder="🔍 ID, nombre, municipio…"
                   style={{ maxWidth: 220 }} value={f.q}
                   onChange={e => { setPagina(1); setF({ ...f, q: e.target.value }); }} />
            <button className="btn btn-xs btn-outline-secondary"
                    onClick={() => { setPagina(1); setF({ patologia: '', estadio: '', q: '' }); }}>Limpiar</button>
          </>)}
        <span className="ms-auto small text-muted">{num(data.total)} registros</span>
      </div>

      {error && <div className="alert alert-danger py-1 px-2" style={{ fontSize: '.76rem' }}>
        <i className="fas fa-circle-exclamation me-1"></i>{error}</div>}

      <div className="tbl-scroll">
        <table className="table table-hover s-tbl mb-0" style={{ minWidth: esSus ? 1180 : 900 }}>
          <thead><tr>
            <th>Tipo</th><th>Identificación</th><th>Sexo</th><th>Fec. Nac.</th><th>Nombre</th>
            <th>Cód. Hab.</th><th>IPS Primaria</th><th>Depto.</th><th>Munici.</th><th>Régimen</th>
            {esSus
              ? <><th>Patología</th><th>Res. Creatinina</th><th>Fec. Creatinina</th><th>TFG</th><th>Estadio</th></>
              : <th>Estado</th>}
          </tr></thead>
          <tbody>
            {cargando && <tr><td colSpan={esSus ? 15 : 11} className="text-center py-3 text-muted">Cargando…</td></tr>}
            {!cargando && data.data.length === 0 && (
              <tr><td colSpan={esSus ? 15 : 11} className="text-center py-4 text-muted">Sin registros.</td></tr>)}
            {data.data.map(r => (
              <tr key={r.id}>
                <td>{r.tipo_documento || '—'}</td>
                <td><code>{r.identificacion}</code></td>
                <td className="text-center">{r.sexo || '—'}</td>
                <td>{String(r.fecha_nacimiento || '').slice(0, 10) || '—'}</td>
                <td title={r.nombre} style={{ maxWidth: 180, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{r.nombre || '—'}</td>
                <td>{r.codigo_habilitacion || '—'}</td>
                <td title={r.ips_primaria} style={{ maxWidth: 170, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{r.ips_primaria || '—'}</td>
                <td>{r.departamento || '—'}</td>
                <td>{r.municipio || '—'}</td>
                <td className="text-center"><Regimen valor={r.regimen} /></td>
                {esSus ? (
                  <>
                    <td>{r.patologia || '—'}</td>
                    <td className="text-center">{r.resultado_creatinina ?? '—'}</td>
                    <td>{String(r.fecha_creatinina || '').slice(0, 10) || '—'}</td>
                    <td className="text-center">{r.tasa_filtracion ?? '—'}</td>
                    <td className="text-center">{r.estadio || '—'}</td>
                  </>
                ) : (<td>{r.estado || '—'}</td>)}
              </tr>))}
          </tbody>
        </table>
      </div>

      <div className="d-flex gap-1 mt-2 justify-content-end">
        <button className="btn btn-xs btn-outline-secondary" disabled={pagina <= 1} onClick={() => setPagina(p => p - 1)}>«</button>
        <span className="small align-self-center px-2">Pág. {data.pagina} / {data.paginas}</span>
        <button className="btn btn-xs btn-outline-secondary" disabled={pagina >= data.paginas} onClick={() => setPagina(p => p + 1)}>»</button>
      </div>
    </div>
  );
}
