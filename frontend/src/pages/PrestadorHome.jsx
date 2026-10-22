import { useAuth } from '../context/AuthContext';
// Home del prestador IPS (vacío) — revisión de NT en fases siguientes.
export default function PrestadorHome() {
  const { usuario } = useAuth();
  return (
    <div className="card p-4">
      <h5 className="fw-bold mb-2"><i className="fas fa-hospital me-2 text-secondary"></i>Panel del Prestador</h5>
      <p className="text-muted mb-0" style={{ fontSize: '.85rem' }}>
        Hola, <strong>{usuario?.nombre}</strong>. Aquí el prestador (IPS) revisará las
        Notas Técnicas enviadas a su institución. Disponible en una fase posterior.
      </p>
    </div>
  );
}
