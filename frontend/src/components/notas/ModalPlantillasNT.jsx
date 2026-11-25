import { useEffect, useState } from 'react';
import { listarPlantillasNT, descargarPlantillaNT } from '../../api/notas';

const fmtFecha = (iso) => {
  const d = new Date(iso);
  return isNaN(d) ? '—' : d.toLocaleString('es-CO', {
    year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit',
  });
};

// Modal con las plantillas Excel de nota técnica y su fecha de última modificación.
export default function ModalPlantillasNT({ onClose }) {
  const [filas, setFilas] = useState([]);
  const [cargando, setCargando] = useState(true);
  const [error, setError] = useState('');
  const [bajando, setBajando] = useState('');

  useEffect(() => {
    listarPlantillasNT()
      .then(r => r.success ? setFilas(r.data || []) : setError(r.message))
      .catch(e => setError(e.response?.data?.message || e.message))
      .finally(() => setCargando(false));
  }, []);

  async function descargar(nombre) {
    setBajando(nombre); setError('');
    try {
      const resp = await descargarPlantillaNT(nombre);
      const url = URL.createObjectURL(resp.data);
      const a = document.createElement('a');
      a.href = url; a.download = nombre;
      document.body.appendChild(a); a.click(); a.remove();
      URL.revokeObjectURL(url);
    } catch (e) { setError('No se pudo descargar la plantilla: ' + (e.message || '')); }
    finally { setBajando(''); }
  }

  return (
    <div className="modal-backdrop-sontec" onClick={onClose}>
      <div className="modal-sontec" onClick={e => e.stopPropagation()}>
        <div className="modal-sontec-head">
          <strong><i className="fas fa-file-excel me-2 text-success"></i>Plantillas de Nota Técnica</strong>
          <button className="btn-close" onClick={onClose}></button>
        </div>
        <div className="modal-sontec-body">
          {error && <div className="alert alert-warning py-2" style={{ fontSize: '.8rem' }}>{error}</div>}
          <div className="tbl-scroll">
            <table className="table table-hover s-tbl mb-0">
              <thead><tr>
                <th>#</th><th>Plantilla</th><th>Última modificación</th><th className="text-end">Tamaño</th><th>Acción</th>
              </tr></thead>
              <tbody>
                {cargando && <tr><td colSpan={5} className="text-center py-3 text-muted">Cargando…</td></tr>}
                {!cargando && filas.length === 0 && (
                  <tr><td colSpan={5} className="text-center py-4 text-muted">No hay plantillas disponibles.</td></tr>)}
                {filas.map((p, i) => (
                  <tr key={p.nombre}>
                    <td>{i + 1}</td>
                    <td><i className="fas fa-file-excel me-1 text-success"></i>{p.nombre}</td>
                    <td>{fmtFecha(p.fecha_modificacion)}</td>
                    <td className="text-end">{p.tamano_kb} KB</td>
                    <td>
                      <button className="btn btn-xs btn-outline-success" disabled={bajando === p.nombre}
                              onClick={() => descargar(p.nombre)}>
                        <i className={`fas ${bajando === p.nombre ? 'fa-spinner fa-spin' : 'fa-download'} me-1`}></i>Descargar
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </div>
  );
}
