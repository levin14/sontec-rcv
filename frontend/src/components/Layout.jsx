import { useState, useEffect } from 'react';
import { Outlet, useNavigate, useLocation } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import ModalPlantillasNT from './notas/ModalPlantillasNT';
import Logo from './Logo';
import ModalCambiarPassword from './ModalCambiarPassword';
import ModalPeriodoNT from './ModalPeriodoNT';

// Layout principal (estructura de CICLOS): barra superior blanca con logo, menú de
// texto gris (el activo en índigo subrayado) y menú de usuario a la derecha.
export default function Layout() {
  const { usuario, logout, puede } = useAuth();
  const navigate = useNavigate();
  const { pathname, search } = useLocation();
  const [verPlantillas, setVerPlantillas] = useState(false);
  const [verPassword, setVerPassword] = useState(false);   // modal "Cambiar contraseña"
  const [verPeriodo, setVerPeriodo] = useState(false);     // modal "Fijar período NT"

  // Ruta "lógica" para marcar el menú activo: la NT abierta desde Concertación
  // (/notas/:id?origen=concertacion) pertenece al menú Concertación.
  const rutaActual = new URLSearchParams(search).get('origen') === 'concertacion' ? '/concertacion' : pathname;
  const esActivo = (rutas) => rutas.some(r => rutaActual === r || rutaActual.startsWith(r + '/'));

  function salir() { logout(); navigate('/login', { replace: true }); }

  // ── Menús desplegables controlados por React (como en CICLOS) ──
  // Antes los abría el JS de Bootstrap; al navegar, React redibujaba el botón y le quitaba
  // la marca "show" que Bootstrap usa para saber que el menú está abierto, y el menú ya no
  // se cerraba al hacer clic por fuera. Ahora el estado vive aquí: solo un menú abierto a la vez,
  // y se cierra al hacer clic fuera, con Esc, al elegir una opción o al cambiar de página.
  const [abierto, setAbierto] = useState(null);          // título del menú abierto (o 'usuario')
  const alternar = (clave) => setAbierto(a => (a === clave ? null : clave));
  useEffect(() => { setAbierto(null); }, [pathname, search]);
  useEffect(() => {
    if (!abierto) return;
    const fuera = (e) => { if (!e.target.closest('[data-desplegable]')) setAbierto(null); };
    const esc = (e) => { if (e.key === 'Escape') setAbierto(null); };
    document.addEventListener('mousedown', fuera);
    document.addEventListener('keydown', esc);
    return () => { document.removeEventListener('mousedown', fuera); document.removeEventListener('keydown', esc); };
  }, [abierto]);
  // Ejecuta la opción elegida y cierra el menú
  const elegir = (accion) => () => { setAbierto(null); accion(); };

  // El menú muestra SOLO lo que el rol del usuario puede ver (permiso "Ver" de cada módulo,
  // asignado en Administración → Usuarios y Roles → Roles y permisos).
  const eps = usuario?.tipo_usuario === 'EPS';
  const ir = (ruta) => () => navigate(ruta);
  // `ruta` de cada opción: sirve para marcar el menú activo (Descargar plantilla es un modal, sin ruta)
  const MENU = [
    { titulo: 'Dashboard', icono: 'fa-gauge-high', items: [
      { modulo: 'dashboard', ruta: '/dashboard', accion: ir('/dashboard') }] },
    // Título del menú: «Generar» (etapa ① del ciclo); las opciones internas conservan sus nombres
    { titulo: 'Generar', icono: 'fa-heart-pulse', items: [
      { modulo: 'nt_cv', ruta: '/notas', texto: 'Notas Técnicas RCV', icono: 'fa-heart-pulse', accion: ir('/notas') },
      { modulo: 'plantillas_nt', texto: 'Descargar plantilla', icono: 'fa-file-excel', accion: () => setVerPlantillas(true) }] },
    { titulo: 'Concertación', icono: 'fa-handshake', items: [
      { modulo: 'concertacion', ruta: '/concertacion', accion: ir('/concertacion') }] },
    // Evaluación (título del menú): a la derecha de Concertación (etapa ③). Desplegable con DOS submódulos, cada uno
    // con su permiso (se muestran solo los que el rol puede ver; el servidor valida lo mismo):
    //   · Evaluación NT → realizar la evaluación (evaluacion_nt: rol Evaluación + Administrador)
    //   · NT Evaluadas  → consulta en solo lectura (nt_evaluadas: rol Supervisión + Administrador)
    { titulo: 'Evaluación', icono: 'fa-clipboard-list', items: [
      { modulo: 'evaluacion_nt', ruta: '/evaluacion', texto: 'Evaluación NT', icono: 'fa-clipboard-check', accion: ir('/evaluacion') },
      { modulo: 'nt_evaluadas', ruta: '/evaluacion/evaluadas', texto: 'NT Evaluadas', icono: 'fa-clipboard-list', accion: ir('/evaluacion/evaluadas') }] },
    // Seguimiento (título del menú): a la derecha de Evaluación (módulo seguimiento_nt)
    { titulo: 'Seguimiento', icono: 'fa-chart-line', items: [
      { modulo: 'seguimiento_nt', ruta: '/seguimiento', accion: ir('/seguimiento') }] },
    // Título corto del menú (las opciones internas conservan sus nombres)
    { titulo: 'Población', icono: 'fa-users', items: [
      { modulo: 'consulta_poblacion', ruta: '/consulta', texto: 'Consulta Población', icono: 'fa-users', accion: ir('/consulta') },
      { modulo: 'graficas_poblacion', ruta: '/consulta/graficas', texto: 'Gráficas de población', icono: 'fa-chart-column', accion: ir('/consulta/graficas') }] },
    { titulo: 'Administración', icono: 'fa-gears', items: [
      { modulo: 'admin_usuarios', ruta: '/admin/usuarios', texto: 'Usuarios y Roles', icono: 'fa-users-gear', accion: ir('/admin/usuarios') },
      { modulo: 'admin_prestadores', ruta: '/admin/prestadores', texto: 'Prestadores', icono: 'fa-hospital', accion: ir('/admin/prestadores') },
      // Tecnologías: antes era una opción propia del menú; ahora va aquí, debajo de Prestadores
      { modulo: 'modificar_tecnologias', ruta: '/tecnologias', texto: 'Tecnologías', icono: 'fa-screwdriver-wrench', accion: ir('/tecnologias') },
      { modulo: 'admin_bases', ruta: '/admin/bases', texto: 'Carga de Bases', icono: 'fa-database', accion: ir('/admin/bases') },
      // Fijar período NT: año del Código NT (debajo de Carga de Bases). Es una ventana modal, sin ruta.
      { modulo: 'periodo_nt', texto: 'Fijar período NT', icono: 'fa-calendar-check', accion: () => setVerPeriodo(true) },
      // Control plantillas: plantillas Excel de NT (debajo de Fijar período NT; solo Administrador)
      { modulo: 'control_plantillas', ruta: '/admin/plantillas', texto: 'Control plantillas', icono: 'fa-folder-open', accion: ir('/admin/plantillas') }] },
  ];

  return (
    <div>
      <nav className="nb" aria-label="Navegación principal">
        {/* Logo de SONTEC (identidad CICLOS); clic → pantalla de inicio */}
        <button type="button" className="nb-brand" onClick={() => navigate('/')} title="Inicio">
          <Logo />
        </button>
        <div className="d-flex align-items-center gap-1 ms-4">
          {eps && MENU.map(m => {
            const items = m.items.filter(it => puede(it.modulo));
            if (items.length === 0) return null;
            const activo = esActivo(m.items.filter(it => it.ruta).map(it => it.ruta));
            // Menús con una sola opción en su definición → botón directo; con varias → desplegable
            if (m.items.length === 1) {
              return (
                <button key={m.titulo} className={`nb-link${activo ? ' nb-link-activo' : ''}`} onClick={items[0].accion}
                        aria-current={activo ? 'page' : undefined}>
                  <i className={`fas ${m.icono}`}></i>{m.titulo}
                </button>);
            }
            const abiertoEste = abierto === m.titulo;
            return (
              <div className="dropdown" key={m.titulo} data-desplegable>
                <button type="button" className={`nb-link dropdown-toggle${activo ? ' nb-link-activo' : ''}`}
                        aria-expanded={abiertoEste} aria-haspopup="menu" onClick={() => alternar(m.titulo)}>
                  <i className={`fas ${m.icono}`}></i>{m.titulo}
                </button>
                <ul className={`dropdown-menu${abiertoEste ? ' show' : ''}`} role="menu">
                  {items.map(it => (
                    <li key={it.modulo}><button role="menuitem" className={`dropdown-item${it.ruta && esActivo([it.ruta]) ? ' active' : ''}`}
                                                onClick={elegir(it.accion)}>
                      <i className={`fas ${it.icono}`}></i>{it.texto}</button></li>))}
                </ul>
              </div>);
          })}
          {usuario?.tipo_usuario === 'IPS' && puede('evaluacion') && (
            <button className={`nb-link${esActivo(['/prestador']) ? ' nb-link-activo' : ''}`} onClick={() => navigate('/prestador')}>
              <i className="fas fa-hospital"></i>Revisar NT
            </button>
          )}
        </div>
        {/* Menú de usuario (como CICLOS): ícono, nombre y rol, flecha; al abrir: usuario,
            Cambiar contraseña y Cerrar sesión */}
        <div className="ms-auto dropdown" data-desplegable>
          <button type="button" className="nb-usuario" aria-expanded={abierto === 'usuario'} aria-haspopup="menu"
                  onClick={() => alternar('usuario')}>
            <i className="fas fa-circle-user nb-usuario-icono"></i>
            <span className="nb-usuario-texto">
              {/* Nombre y apellido (el apellido es opcional: sin espacio sobrante si no hay) */}
              <span className="nb-usuario-nombre">{[usuario?.nombre, usuario?.apellido].filter(Boolean).join(' ')}</span>
              <span className="nb-usuario-rol">{usuario?.rol_nombre}</span>
            </span>
            <i className="fas fa-chevron-down nb-usuario-flecha"></i>
          </button>
          <ul className={`dropdown-menu dropdown-menu-end${abierto === 'usuario' ? ' show' : ''}`} role="menu">
            <li className="nb-usuario-cuenta">@{usuario?.nombre_usuario}</li>
            <li><button role="menuitem" className="dropdown-item" onClick={elegir(() => setVerPassword(true))}>
              <i className="fas fa-key"></i>Cambiar contraseña
            </button></li>
            <li><hr className="dropdown-divider" /></li>
            <li><button role="menuitem" className="dropdown-item dropdown-item-peligro" onClick={elegir(salir)}>
              <i className="fas fa-right-from-bracket"></i>Cerrar sesión
            </button></li>
          </ul>
        </div>
      </nav>
      <main className="sontec-main"><Outlet /></main>
      {verPlantillas && <ModalPlantillasNT onClose={() => setVerPlantillas(false)} />}
      {verPassword && <ModalCambiarPassword onCerrar={() => setVerPassword(false)} />}
      {verPeriodo && <ModalPeriodoNT onCerrar={() => setVerPeriodo(false)} />}
    </div>
  );
}
