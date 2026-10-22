import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import { AuthProvider } from './context/AuthContext';
import ProtectedRoute from './components/ProtectedRoute';
import Layout from './components/Layout';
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
import ConsultaPoblacion from './pages/consulta/ConsultaPoblacion';

// Enrutamiento: /login pública; el resto protegido por sesión.
export default function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/login" element={<Login />} />
          <Route element={<ProtectedRoute><Layout /></ProtectedRoute>}>
            <Route path="/dashboard" element={<ProtectedRoute tipo="EPS"><Dashboard /></ProtectedRoute>} />
            <Route path="/prestador" element={<ProtectedRoute tipo="IPS"><RevisarNT /></ProtectedRoute>} />
            {/* Módulo NT-RCV (Fase 2) */}
            <Route path="/notas" element={<ProtectedRoute tipo="EPS"><ListaNotas /></ProtectedRoute>} />
            <Route path="/notas/nueva" element={<ProtectedRoute tipo="EPS"><FormNota /></ProtectedRoute>} />
            <Route path="/notas/:id" element={<ProtectedRoute tipo="EPS"><FormNota /></ProtectedRoute>} />
            {/* Concertación (Fase 3) */}
            <Route path="/concertacion" element={<ProtectedRoute tipo="EPS"><ListaConcertacion /></ProtectedRoute>} />
            {/* Catálogos de tecnologías (Fase 4) */}
            <Route path="/tecnologias" element={<ProtectedRoute tipo="EPS"><Catalogos /></ProtectedRoute>} />
            {/* Administración (Fase 6) */}
            <Route path="/admin/usuarios" element={<ProtectedRoute tipo="EPS"><Usuarios /></ProtectedRoute>} />
            <Route path="/admin/prestadores" element={<ProtectedRoute tipo="EPS"><Prestadores /></ProtectedRoute>} />
            <Route path="/admin/bases" element={<ProtectedRoute tipo="EPS"><AdminBases /></ProtectedRoute>} />
            {/* Consulta Población */}
            <Route path="/consulta" element={<ProtectedRoute tipo="EPS"><ConsultaPoblacion /></ProtectedRoute>} />
          </Route>
          <Route path="/" element={<Navigate to="/dashboard" replace />} />
          <Route path="*" element={<Navigate to="/login" replace />} />
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  );
}
