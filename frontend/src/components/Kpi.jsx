// Tarjeta de indicador (KPI) compartida por Dashboard y Gráficas de población.
// Ícono y etiqueta a la izquierda, valor a la derecha en la misma fila; «ayuda» es un texto
// corto opcional bajo la etiqueta. Solo presentación: el valor llega ya calculado.
// «flex-row» es necesario porque .card de Bootstrap ya es flex en COLUMNA.
export default function Kpi({ icono, etiqueta, valor, claseValor = '', ayuda, estiloValor }) {
  return (
    <div className="card p-3 kpi-fila d-flex flex-row justify-content-between align-items-center">
      <div className="d-flex align-items-center gap-2 min-w-0">
        {icono && <span className="kpi-icono"><i className={`fas ${icono}`}></i></span>}
        <div className="min-w-0">
          <div className="metric-lbl" title={etiqueta}>{etiqueta}</div>
          {ayuda && <div className="kpi-ayuda" title={ayuda}>{ayuda}</div>}
        </div>
      </div>
      <div className={`metric-val ${claseValor}`} style={estiloValor}>{valor}</div>
    </div>
  );
}
