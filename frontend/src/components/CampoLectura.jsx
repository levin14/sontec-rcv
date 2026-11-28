/**
 * Campo de SOLO LECTURA: etiqueta arriba y el valor como TEXTO (no como <input>).
 * Se usa para los datos que el usuario consulta pero no edita (prestador, NIT, contrato…),
 * junto a los controles editables (select) en la misma cuadrícula: mide lo mismo de alto que un
 * form-select-sm, así etiquetas y valores quedan alineados.
 *
 *  - etiqueta:  texto de la etiqueta (mismo estilo que .form-label)
 *  - valor:     dato a mostrar; si viene vacío se muestra `vacio` en gris claro
 *  - vacio:     texto para el valor vacío (por defecto «—»)
 *  - title:     tooltip (por defecto el valor completo, útil si se recorta con «…»)
 *  - requerido: muestra el asterisco rojo de campo obligatorio
 *  - centrado:  centra el valor (p. ej. Régimen S / C)
 */
export default function CampoLectura({ etiqueta, valor, vacio = '—', title, requerido = false, centrado = false }) {
  const hay = valor !== null && valor !== undefined && String(valor).trim() !== '';
  return (
    <div className="campo-lectura">
      <span className="form-label">
        {etiqueta}{requerido && <span className="text-danger"> *</span>}
      </span>
      <div className={`campo-lectura-val${hay ? '' : ' vacio'}${centrado ? ' text-center justify-content-center' : ''}`}
           title={title ?? (hay ? String(valor) : undefined)}>
        <span className="campo-lectura-txt">{hay ? valor : vacio}</span>
      </div>
    </div>
  );
}
