import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import { AuthProvider } from './context/AuthContext';
import ProtectedRoute, { Inicio, SinAcceso } from './components/ProtectedRoute';
import Layout from './components/Layout';
import ControlSesion from './components/ControlSesion';
import Login from './pages/Login';
import Dashboard from './pages/Dashboard';
import PrestadorHome from './pages/PrestadorHome';
import ListaNotas from './pages/notas/ListaNotas';
import FormNota from './pages/notas/FormNota';
import ListaConcertacion from './pages/concertacion/ListaConcertacion';
import RevisarNT from './pages/prestador/RevisarNT';
import Catalogos from './pages/catalogos/Catalogos';
import Usuarios from './pages/admin/Usuarios';
import Prestadores from './pages/admin/Prestadores';
import AdminBases from './pages/admin/AdminBases';
import ControlPlantillas from './pages/admin/ControlPlantillas';
import ConsultaPoblacion from './pages/consulta/ConsultaPoblacion';
import GraficasPoblacion from './pages/consulta/GraficasPoblacion';
import ListaEvaluacion from './pages/evaluacion/ListaEvaluacion';
import EvaluacionDetalle from './pages/evaluacion/EvaluacionDetalle';
import ListaNtEvaluadas from './pages/evaluacion/ListaNtEvaluadas';
import SeguimientoNT from './pages/seguimiento/SeguimientoNT';

// Enrutamiento: /login pública; el resto protegido por sesión.
export default function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        {/* Cierre de sesión por inactividad y por token vencido: activo en TODOS los módulos */}
        <ControlSesion />
        <Routes>
          <Route path="/login" element={<Login />} />
          <Route element={<ProtectedRoute><Layout /></ProtectedRoute>}>
            {/* Cada ruta exige el permiso "ver" (o la acción indicada) del módulo que la habilita */}
            <Route path="/dashboard" element={<ProtectedRoute tipo="EPS" modulo="dashboard"><Dashboard /></ProtectedRoute>} />
            <Route path="/prestador" element={<ProtectedRoute tipo="IPS" modulo="evaluacion"><RevisarNT /></ProtectedRoute>} />
            {/* Módulo NT-RCCVM (Fase 2) */}
            <Route path="/notas" element={<ProtectedRoute tipo="EPS" modulo="nt_cv"><ListaNotas /></ProtectedRoute>} />
            {/* key: al volver desde una NT guardada (/notas/:id) el formulario se monta LIMPIO,
                sin arrastrar el estado de la NT anterior */}
            <Route path="/notas/nueva" element={<ProtectedRoute key="nt-nueva" tipo="EPS" modulo="nt_cv" accion="crear"><FormNota /></ProtectedRoute>} />
            {/* Ver una NT: también desde Concertación (botón Revisar) */}
            <Route path="/notas/:id" element={<ProtectedRoute tipo="EPS" modulo={['nt_cv', 'concertacion']}><FormNota /></ProtectedRoute>} />
            {/* Concertación (Fase 3) */}
            <Route path="/concertacion" element={<ProtectedRoute tipo="EPS" modulo="concertacion"><ListaConcertacion /></ProtectedRoute>} />
            {/* Evaluación NT — submódulo 1: REALIZAR la evaluación (programado vs ejecutado RIPS; módulo evaluacion_nt) */}
            <Route path="/evaluacion" element={<ProtectedRoute tipo="EPS" modulo="evaluacion_nt"><ListaEvaluacion /></ProtectedRoute>} />
            <Route path="/evaluacion/:id" element={<ProtectedRoute tipo="EPS" modulo="evaluacion_nt"><EvaluacionDetalle /></ProtectedRoute>} />
            {/* Evaluación NT — submódulo 2: NT Evaluadas, CONSULTA en solo lectura (módulo nt_evaluadas).
                La ruta fija /evaluacion/evaluadas tiene prioridad sobre /evaluacion/:id. */}
            <Route path="/evaluacion/evaluadas" element={<ProtectedRoute tipo="EPS" modulo="nt_evaluadas"><ListaNtEvaluadas /></ProtectedRoute>} />
            <Route path="/evaluacion/evaluadas/:id" element={<ProtectedRoute tipo="EPS" modulo="nt_evaluadas"><EvaluacionDetalle consulta /></ProtectedRoute>} />
            {/* Seguimiento NT (módulo seguimiento_nt) */}
            <Route path="/seguimiento" element={<ProtectedRoute tipo="EPS" modulo="seguimiento_nt"><SeguimientoNT /></ProtectedRoute>} />
            {/* Catálogos de tecnologías (Fase 4) */}
            <Route path="/tecnologias" element={<ProtectedRoute tipo="EPS" modulo="modificar_tecnologias"><Catalogos /></ProtectedRoute>} />
            {/* Administración (Fase 6) */}
            <Route path="/admin/usuarios" element={<ProtectedRoute tipo="EPS" modulo="admin_usuarios"><Usuarios /></ProtectedRoute>} />
            <Route path="/admin/prestadores" element={<ProtectedRoute tipo="EPS" modulo="admin_prestadores"><Prestadores /></ProtectedRoute>} />
            <Route path="/admin/bases" element={<ProtectedRoute tipo="EPS" modulo="admin_bases"><AdminBases /></ProtectedRoute>} />
            {/* Control plantillas: plantillas Excel de NT (solo Administrador; el backend también lo valida) */}
            <Route path="/admin/plantillas" element={<ProtectedRoute tipo="EPS" modulo="control_plantillas"><ControlPlantillas /></ProtectedRoute>} />
            {/* Consulta Población */}
            <Route path="/consulta" element={<ProtectedRoute tipo="EPS" modulo="consulta_poblacion"><ConsultaPoblacion /></ProtectedRoute>} />
            <Route path="/consulta/graficas" element={<ProtectedRoute tipo="EPS" modulo="graficas_poblacion"><GraficasPoblacion /></ProtectedRoute>} />
            <Route path="/sin-acceso" element={<SinAcceso />} />
          </Route>
          <Route path="/" element={<Inicio />} />
          <Route path="*" element={<Navigate to="/login" replace />} />
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  );
}
