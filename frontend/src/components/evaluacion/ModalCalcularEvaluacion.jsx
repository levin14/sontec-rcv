import { useEffect, useMemo, useState } from 'react';
import { calcularEvaluacion } from '../../api/evaluacion';

// Meses de cada trimestre (iguales a los del motor del backend / EvaluarNT)
export const TRIMESTRES = {
  1: ['ENERO', 'FEBRERO', 'MARZO'],
  2: ['ABRIL', 'MAYO', 'JUNIO'],
  3: ['JULIO', 'AGOSTO', 'SEPTIEMBRE'],
  4: ['OCTUBRE', 'NOVIEMBRE', 'DICIEMBRE'],
};
const capital = (m) => m.charAt(0) + m.slice(1).toLowerCase();
const iso = (d) => d.toISOString().slice(0, 10);

/**
 * Ventana para calcular (o recalcular) la evaluación de una NT — equivale a los pasos
 * «1. Archivos» y «2. Filtros y periodo» de EvaluarNT:
 *   año + trimestre, meses a evaluar, rango opcional de fecha de prestación y el Excel de RIPS.
 * Si ya hay un BORRADOR de ese periodo se recalcula (se conservan las observaciones por actividad);
 * si está CERRADA, el backend lo impide y aquí se avisa antes.
 * Solo se cierra con Cancelar, la X o Esc (no al hacer clic fuera, para no perder lo diligenciado).
 */
export default function ModalCalcularEvaluacion({ nota, inicial, onCerrar, onHecho }) {
  const hoy = new Date();
  const [anio, setAnio] = useState(inicial?.anio || hoy.getFullYear());
  const [trimestre, setTrimestre] = useState(inicial?.trimestre || Math.floor(hoy.getMonth() / 3) + 1);
  const [meses, setMeses] = useState(() => new Set(inicial?.meses || TRIMESTRES[inicial?.trimestre || Math.floor(hoy.getMonth() / 3) + 1]));
  const [usarFechas, setUsarFechas] = useState(!!(inicial?.desde || inicial?.hasta));
  const [desde, setDesde] = useState(inicial?.desde || '');
  const [hasta, setHasta] = useState(inicial?.hasta || '');
  const [archivo, setArchivo] = useState(null);
  const [procesando, setProcesando] = useState(false);
  const [error, setError] = useState('');

  // Al cambiar de trimestre se marcan sus tres meses (como en EvaluarNT)
  const cambiarTrimestre = (t) => { setTrimestre(t); setMeses(new Set(TRIMESTRES[t])); };
  const alternarMes = (m) => setMeses(s => { const n = new Set(s); n.has(m) ? n.delete(m) : n.add(m); return n; });
  // Atajo: rango de fechas = trimestre seleccionado
  const ajustarAlTrimestre = () => {
    setDesde(iso(new Date(Date.UTC(anio, (trimestre - 1) * 3, 1))));
    setHasta(iso(new Date(Date.UTC(anio, trimestre * 3, 0))));
  };

  // ¿Ya existe una evaluación de ese periodo?
  const existente = useMemo(() => (nota.evaluaciones || []).find(e => e.anio === Number(anio) && e.trimestre === Number(trimestre)),
    [nota, anio, trimestre]);
  const cerrada = existente?.estado === 'CERRADA';
  const anios = [hoy.getFullYear() - 1, hoy.getFullYear(), hoy.getFullYear() + 1];

  const fechasMal = usarFechas && desde && hasta && hasta < desde;
  const listo = archivo && meses.size > 0 && !cerrada && !fechasMal && !procesando;

  useEffect(() => {
    const esc = (e) => { if (e.key === 'Escape' && !procesando) onCerrar(); };
    document.addEventListener('keydown', esc);
    return () => document.removeEventListener('keydown', esc);
  }, [onCerrar, procesando]);

  async function calcular() {
    setProcesando(true); setError('');
    try {
      const r = await calcularEvaluacion({
        id_nt: nota.id, anio, trimestre,
        meses: TRIMESTRES[trimestre].filter(m => meses.has(m)),   // en el orden del trimestre
        desde: usarFechas ? desde : null, hasta: usarFechas ? hasta : null, archivo,
      });
      if (r.success) onHecho(r.data, r.message);
      else setError(r.message);
    } catch (e) {
      setError(e.response?.data?.message || e.message);
    } finally { setProcesando(false); }
  }

  return (
    <div className="modal-backdrop-sontec">
      <div className="modal-sontec" style={{ maxWidth: 620 }} role="dialog" aria-modal="true" aria-labelledby="calc-titulo">
        <div className="modal-sontec-head">
          <div>
            <strong id="calc-titulo"><i className="fas fa-calculator me-2"></i>{existente ? 'Recalcular evaluación' : 'Nueva evaluación'}</strong>
            <div className="small text-muted mt-1">NT <code>{nota.codigo_nt}</code> · {nota.prestador}</div>
          </div>
          <button className="btn-close" onClick={onCerrar} disabled={procesando} aria-label="Cerrar"></button>
        </div>

        <div className="modal-sontec-body">
          {error && <div className="alert alert-danger py-2"><i className="fas fa-circle-xmark me-2"></i>{error}</div>}

          {/* 1. Periodo */}
          <div className="row g-2 mb-2">
            <div className="col-4">
              <label className="form-label-xs" htmlFor="calc-anio">Año</label>
              <select id="calc-anio" className="form-select form-select-sm" value={anio} onChange={e => setAnio(Number(e.target.value))}>
                {anios.map(a => <option key={a} value={a}>{a}</option>)}
              </select>
            </div>
            <div className="col-8">
              <label className="form-label-xs" htmlFor="calc-trim">Trimestre</label>
              <select id="calc-trim" className="form-select form-select-sm" value={trimestre} onChange={e => cambiarTrimestre(Number(e.target.value))}>
                {Object.entries(TRIMESTRES).map(([t, ms]) => <option key={t} value={t}>Trimestre {t} ({ms.map(capital).join(', ')})</option>)}
              </select>
            </div>
          </div>
          {existente && (
            <div className={`alert py-2 small ${cerrada ? 'alert-danger' : 'alert-warning'}`}>
              <i className={`fas ${cerrada ? 'fa-lock' : 'fa-rotate'} me-1`}></i>
              {cerrada ? 'La evaluación de este trimestre ya está cerrada: no se puede recalcular.'
                       : 'Ya existe un borrador de este trimestre: se recalculará con el archivo que cargue (las observaciones por actividad se conservan).'}
            </div>)}

          {/* 2. Meses a evaluar (cada uno corresponde a un bloque Ejecutado / Cumplimiento) */}
          <label className="form-label-xs">Meses a evaluar</label>
          <div className="d-flex gap-3 mb-3">
            {TRIMESTRES[trimestre].map((m, i) => (
              <div className="form-check" key={m}>
                <input className="form-check-input" type="checkbox" id={`calc-mes-${i}`} checked={meses.has(m)} onChange={() => alternarMes(m)} />
                <label className="form-check-label small" htmlFor={`calc-mes-${i}`}>{capital(m)}</label>
              </div>))}
          </div>

          {/* 3. Rango opcional de fecha de prestación (Ajustes → Ajustes fechas en EvaluarNT) */}
          <div className="form-check mb-1">
            <input className="form-check-input" type="checkbox" id="calc-usar-fechas" checked={usarFechas} onChange={e => setUsarFechas(e.target.checked)} />
            <label className="form-check-label small" htmlFor="calc-usar-fechas">Limitar por fecha de prestación (si el archivo trae esa columna)</label>
          </div>
          {usarFechas && (
            <div className="row g-2 align-items-end mb-3">
              <div className="col-5"><label className="form-label-xs" htmlFor="calc-desde">Desde</label>
                <input id="calc-desde" type="date" className="form-control form-control-sm" value={desde} max={hasta || undefined} onChange={e => setDesde(e.target.value)} /></div>
              <div className="col-5"><label className="form-label-xs" htmlFor="calc-hasta">Hasta</label>
                <input id="calc-hasta" type="date" className={`form-control form-control-sm${fechasMal ? ' is-invalid' : ''}`} value={hasta} min={desde || undefined} onChange={e => setHasta(e.target.value)} /></div>
              <div className="col-2"><button type="button" className="btn btn-sm btn-outline-secondary w-100" title="Ajustar al trimestre seleccionado" onClick={ajustarAlTrimestre}>
                <i className="fas fa-calendar-check"></i></button></div>
            </div>)}

          {/* 4. Archivo de RIPS */}
          <label className="form-label-xs" htmlFor="calc-archivo">Archivo de RIPS (.xlsx, hoja «RIPS CUPS»)</label>
          <input id="calc-archivo" type="file" accept=".xlsx" className="form-control form-control-sm" onChange={e => setArchivo(e.target.files[0] || null)} />
          <div className="small text-muted mt-2">
            <i className="fas fa-circle-info me-1"></i>
            Se cuentan los registros del prestador de esta NT (por número de contrato o, si el archivo no lo trae,
            por NIT y municipio) que coinciden con cada actividad en patología, estadio, CUPS y mes.
          </div>
        </div>

        <div className="modal-sontec-foot">
          <button className="btn btn-sm btn-secondary" onClick={onCerrar} disabled={procesando}>Cancelar</button>
          <button className="btn btn-sm btn-primary" onClick={calcular} disabled={!listo}>
            {procesando ? <><span className="spinner-border spinner-border-sm me-1"></span>Procesando RIPS…</>
                        : <><i className="fas fa-calculator me-1"></i>Calcular</>}
          </button>
        </div>
      </div>
    </div>
  );
}
