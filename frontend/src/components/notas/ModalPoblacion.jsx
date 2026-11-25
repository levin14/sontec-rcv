import { useState, useEffect, useCallback } from 'react';
import {
  getDepartamentos, getMunicipios, getPrestadores, getCargas, getConteos,
} from '../../api/notas';
import { regimenCorto } from '../../utils/regimen';

/**
 * Modal "Selec. Población" — rediseño amigable e intuitivo.
 *
 * Mejoras de usabilidad:
 *  - Filtros agrupados en dos bloques (Ubicación / Clasificación) en cuadrícula limpia.
 *  - Etiquetas claras y descriptivas.
 *  - Filtros dependientes fluidos (depto → municipios, prestador → cargas) con
 *    indicadores de carga (spinner) mientras se consultan los datos.
 *  - Métricas visibles de Pendiente / Asignada / Registros, con spinner al recalcular.
 *  - Botón "Limpiar" para restablecer todos los filtros.
 *  - Resumen (chips) de los filtros aplicados.
 *  - Estado vacío amigable cuando no hay registros para los filtros.
 *
 * Al aplicar, entrega al padre los filtros elegidos y los conteos (onAplicar),
 * conservando la selección.
 */

const ESTADO_INICIAL = { depto: '', mun: '', cod: '', regimen: '', id_carga: '', identificacion: '' };

export default function ModalPoblacion({ abierto, onCerrar, onAplicar }) {
  const [deptos, setDeptos] = useState([]);
  const [muns, setMuns] = useState([]);
  const [prestadores, setPrestadores] = useState([]);
  const [cargas, setCargas] = useState([]);
  const [f, setF] = useState(ESTADO_INICIAL);
  const [conteos, setConteos] = useState({ pendiente: 0, asignada: 0, total: 0 });

  // Indicadores de carga por sección
  const [cargando, setCargando] = useState({ mun: false, pss: false, cargas: false, conteos: false });
  const setLoad = (k, v) => setCargando(prev => ({ ...prev, [k]: v }));

  // Departamentos al abrir
  useEffect(() => {
    if (abierto) getDepartamentos().then(r => r.success && setDeptos(r.data));
  }, [abierto]);

  // Municipios dependientes del departamento
  useEffect(() => {
    if (!f.depto) { setMuns([]); return; }
    setLoad('mun', true);
    getMunicipios(f.depto)
      .then(r => r.success && setMuns(r.data))
      .finally(() => setLoad('mun', false));
  }, [f.depto]);

  // Prestadores dependientes de depto/municipio
  useEffect(() => {
    if (!abierto) return;
    setLoad('pss', true);
    getPrestadores(f.depto, f.mun)
      .then(r => r.success && setPrestadores(r.data))
      .finally(() => setLoad('pss', false));
  }, [abierto, f.depto, f.mun]);

  // Cargas dependientes del prestador
  useEffect(() => {
    if (!f.cod) { setCargas([]); return; }
    setLoad('cargas', true);
    getCargas(f.cod)
      .then(r => r.success && setCargas(r.data))
      .finally(() => setLoad('cargas', false));
  }, [f.cod]);

  // Recalcular conteos (metric-cards) cada vez que cambian los filtros
  const refrescarConteos = useCallback(() => {
    const params = { ...f };
    Object.keys(params).forEach(k => params[k] === '' && delete params[k]);
    setLoad('conteos', true);
    getConteos(params)
      .then(r => r.success && setConteos(r.data))
      .finally(() => setLoad('conteos', false));
  }, [f]);
  useEffect(() => { if (abierto) refrescarConteos(); }, [abierto, refrescarConteos]);

  // Al elegir prestador, fija el código y reinicia la carga
  // (el régimen es un filtro manual: Subsidiado / Contributivo)
  function onPrestador(cod) {
    setF(prev => ({ ...prev, cod, id_carga: '' }));
  }

  function limpiar() { setF(ESTADO_INICIAL); }

  function aplicar() {
    const p = { ...f };
    Object.keys(p).forEach(k => p[k] === '' && delete p[k]);
    onAplicar(p, conteos);
  }

  if (!abierto) return null;

  // Nombre del prestador seleccionado (para el chip de resumen)
  const pssSel = prestadores.find(p => p.cod_habilitacion === f.cod);
  // Chips de filtros aplicados (resumen de un vistazo)
  const chips = [
    f.depto && { k: 'depto', txt: f.depto },
    f.mun && { k: 'mun', txt: f.mun },
    f.regimen && { k: 'regimen', txt: `Régimen ${regimenCorto(f.regimen)}` },
    f.cod && { k: 'cod', txt: `PSS ${f.cod}${pssSel ? ' · ' + pssSel.razon_social : ''}` },
    f.id_carga && { k: 'id_carga', txt: `Carga #${f.id_carga}` },
  ].filter(Boolean);

  const sinResultados = !cargando.conteos && conteos.total === 0;
  const spinner = <span className="spinner-border spinner-border-sm ms-1" style={{ width: 11, height: 11, borderWidth: 2 }} />;

  return (
    <div className="modal-backdrop-sontec" onClick={onCerrar}>
      <div className="modal-sontec" onClick={(e) => e.stopPropagation()} style={{ maxWidth: 940 }}>
        <div className="modal-sontec-head">
          <strong><i className="fas fa-users me-2"></i>Selec. Población</strong>
          <button className="btn-close" onClick={onCerrar}></button>
        </div>

        <div className="modal-sontec-body">
          {/* ── Métricas (conteo visible en todo momento) ── */}
          <div className="d-flex gap-2 mb-3 flex-wrap">
            <div className="metric-card">
              <div className="metric-val text-success">
                {conteos.pendiente.toLocaleString('es-CO')}{cargando.conteos && spinner}
              </div>
              <div className="metric-lbl">Pendiente por asignar</div>
            </div>
            <div className="metric-card">
              <div className="metric-val text-danger">{conteos.asignada.toLocaleString('es-CO')}</div>
              <div className="metric-lbl">Asignada</div>
            </div>
            <div className="metric-card">
              <div className="metric-val" style={{ color: '#3d4a5c' }}>{conteos.total.toLocaleString('es-CO')}</div>
              <div className="metric-lbl">Registros</div>
            </div>
          </div>

          {/* ── Bloque 1: Ubicación geográfica ── */}
          <div className="sec-label">
            <i className="fas fa-map-location-dot me-1"></i>Ubicación geográfica
          </div>
          <div className="row g-2 align-items-end mb-2">
            <div className="col-md-6">
              <label className="form-label-xs">Departamento</label>
              <select className="form-select form-select-sm" value={f.depto}
                      onChange={e => setF({ ...f, depto: e.target.value, mun: '', cod: '' })}>
                <option value="">— Todos los departamentos —</option>
                {deptos.map(d => <option key={d} value={d}>{d}</option>)}
              </select>
            </div>
            <div className="col-md-6">
              <label className="form-label-xs">
                Municipio {cargando.mun && spinner}
              </label>
              <select className="form-select form-select-sm" value={f.mun} disabled={!f.depto || cargando.mun}
                      onChange={e => setF({ ...f, mun: e.target.value, cod: '' })}>
                <option value="">{f.depto ? '— Todos los municipios —' : 'Seleccione un departamento'}</option>
                {muns.map(m => <option key={m} value={m}>{m}</option>)}
              </select>
            </div>
          </div>

          {/* ── Bloque 2: Clasificación de la población ── */}
          <div className="sec-label">
            <i className="fas fa-filter me-1"></i>Clasificación de la población
          </div>
          <div className="row g-2 align-items-end">
            {/* Régimen S / C: columna angosta (2/12); el espacio liberado pasa a "Prestador (PSS)" */}
            <div className="col-md-2">
              <label className="form-label-xs">Régimen</label>
              <select className="form-select form-select-sm" value={f.regimen}
                      onChange={e => setF({ ...f, regimen: e.target.value })}>
                <option value="">Todos</option>
                {/* Se muestra S / C; el valor enviado al backend no cambia */}
                <option value="Subsidiado">S</option>
                <option value="Contributivo">C</option>
              </select>
            </div>
            <div className="col-md-7">
              <label className="form-label-xs">
                Prestador (PSS) {cargando.pss && spinner}
              </label>
              {/* Cada opción muestra "código de habilitación - razón social" */}
              <select className="form-select form-select-sm" value={f.cod} disabled={cargando.pss}
                      onChange={e => onPrestador(e.target.value)}>
                <option value="">— Seleccionar prestador —</option>
                {prestadores.map(p => (
                  <option key={p.cod_habilitacion} value={p.cod_habilitacion}>
                    {p.cod_habilitacion} - {p.razon_social} ({Number(p.total).toLocaleString('es-CO')})
                  </option>
                ))}
              </select>
            </div>
            <div className="col-md-3">
              <label className="form-label-xs">
                Carga {cargando.cargas && spinner}
              </label>
              <select className="form-select form-select-sm" value={f.id_carga} disabled={!f.cod || cargando.cargas}
                      onChange={e => setF({ ...f, id_carga: e.target.value })}>
                <option value="">{f.cod ? '— Todas las cargas —' : 'Seleccione un prestador'}</option>
                {cargas.map(c => (
                  <option key={c.id_carga} value={c.id_carga}>
                    #{c.id_carga} ({Number(c.total).toLocaleString('es-CO')})
                  </option>
                ))}
              </select>
            </div>
          </div>

          {/* ── Resumen de filtros aplicados (chips) ── */}
          <div className="mt-3">
            <span className="form-label-xs">Filtros aplicados</span>
            <div className="d-flex gap-2 flex-wrap mt-1">
              {chips.length === 0
                ? <span className="text-muted" style={{ fontSize: '.72rem' }}>Ninguno — se incluirá toda la población pendiente.</span>
                : chips.map(c => (
                    <span key={c.k} className="badge bg-success-subtle text-success border border-success-subtle px-2 py-1"
                          style={{ fontSize: '.7rem', fontWeight: 500 }}>
                      {c.txt}
                    </span>
                  ))}
            </div>
          </div>

          {/* ── Estado vacío amigable ── */}
          {sinResultados && (
            <div className="alert alert-light border mt-3 mb-0 text-center py-3" style={{ fontSize: '.78rem' }}>
              <i className="fas fa-circle-info me-1 text-secondary"></i>
              No hay registros para los filtros seleccionados. Ajuste o limpie los filtros para ver población disponible.
            </div>
          )}
        </div>

        <div className="modal-sontec-foot">
          <button className="btn btn-sm btn-outline-secondary me-auto" onClick={limpiar}>
            <i className="fas fa-eraser me-1"></i>Limpiar filtros
          </button>
          <button className="btn btn-sm btn-secondary" onClick={onCerrar}>Cancelar</button>
          <button className="btn btn-sm btn-success" onClick={aplicar}>
            <i className="fas fa-check me-1"></i>Aplicar ({conteos.pendiente.toLocaleString('es-CO')})
          </button>
        </div>
      </div>
    </div>
  );
}
