import { ESTADOS, ETAPAS, etapaDe, etiquetaEstado } from '../../utils/cicloNT';

/**
 * Estado de la NT para las tablas: [Enviada a concertación]
 * La etapa del ciclo (① Proyección, ② Concertación, ③ Evaluación) está OCULTA por defecto en los
 * listados (a pedido del usuario); sigue disponible al pasar el mouse (title) y con `conEtapa`
 * se vuelve a mostrar el círculo numerado.
 */
export function EstadoNT({ estado, conEtapa = false }) {
  const et = etapaDe(estado);
  const info = ETAPAS[et];
  return (
    <span className="estado-nt" title={info ? `Etapa ${info.orden} · ${info.nombre} (${info.modulo})` : 'Fuera del ciclo'}>
      {conEtapa && info && <span className={`etapa-num etapa-${info.orden}`} aria-hidden="true">{info.orden}</span>}
      <span className={`badge badge-corta ${ESTADOS[estado]?.clase || 'bg-light text-dark border'}`}>{etiquetaEstado(estado)}</span>
    </span>
  );
}

/**
 * Indicador del avance del ciclo (stepper): Proyección → Concertación → Evaluación → Seguimiento.
 * Las etapas anteriores quedan «completadas» (✓), la actual resaltada con el estado de la NT.
 * Una NT «Evaluada» completa Evaluación; Seguimiento queda como el paso siguiente.
 */
export function CicloNT({ estado }) {
  const actual = ETAPAS[etapaDe(estado)]?.orden || 0;
  const completo = estado === 'EVALUADA';
  return (
    <ol className="ciclo-nt" aria-label="Ciclo de vida de la nota técnica">
      {Object.entries(ETAPAS).map(([clave, e]) => {
        const hecho = e.orden < actual || (completo && e.orden === actual);
        const enCurso = e.orden === actual && !completo;
        return (
          <li key={clave} className={`ciclo-paso${hecho ? ' hecho' : ''}${enCurso ? ' actual' : ''}`}
              aria-current={enCurso ? 'step' : undefined}>
            <span className="ciclo-num">{hecho ? <i className="fas fa-check"></i> : e.orden}</span>
            <span className="ciclo-txt">
              <strong>{e.nombre}</strong>
              <small>{e.orden === actual ? etiquetaEstado(estado) : e.modulo}</small>
            </span>
          </li>);
      })}
    </ol>
  );
}

export default EstadoNT;
