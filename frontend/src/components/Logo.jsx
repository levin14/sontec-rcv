// Logo de SONTEC (Sistema Organizacional de Nota Técnica).
// Ícono: imagen del proyecto public/logo-sontec.png (hexágono gris con la «S»), la misma del favicon.
// Reemplaza al ícono SVG anterior (cuadro oscuro con «S» de línea).
// Props: compacto → solo el ícono; claro → texto en blanco para fondos oscuros.
export default function Logo({ compacto = false, claro = false, className = '' }) {
  return (
    <div className={`logo ${className}`}>
      {/* Decorativa: el nombre SONTEC va en texto al lado (alt vacío para lectores de pantalla) */}
      <img src="/logo-sontec.png" alt="" className="logo-icono" aria-hidden="true" />
      {!compacto && (
        <div className="logo-texto">
          <span className={`logo-titulo${claro ? ' claro' : ''}`}>SONTEC</span>
          <span className={`logo-sub${claro ? ' claro' : ''}`}>Nota Técnica · Riesgo Cardiovascular</span>
        </div>
      )}
    </div>
  );
}
