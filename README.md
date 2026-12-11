# SONTEC (FastAPI + React + PostgreSQL)

Reconstrucción desacoplada de SONTEC enfocada **solo** en la Nota Técnica
**NT-RCCVM (Riesgo Cerebro Cardiovascular)**. Esta es la **Fase 1: fundación**
(conexión a la BD existente, autenticación JWT/RBAC y frontend con login + layout).
Los modelos **mapean tablas que YA existen**: no se crean ni se recrean tablas.

> **Nombre del proyecto:** el proyecto se llamaba `sontec-rcv` y ahora se llama **SONTEC**
> (carpeta, títulos, `package.json` y textos). La **base de datos** también se renombró:
> antes era `sontec_rcv` y ahora es **`sontec`** (`ALTER DATABASE sontec_rcv RENAME TO sontec`).
> La Nota Técnica se llama **"NT-RCCVM"** (antes "NT-RCV"), que también es el prefijo de sus
> códigos: NT-RCCVM-20270001. Los códigos anteriores se convierten con `database/45_prefijo_codigo_nt_rccvm.sql`.

## Arquitectura (3 capas desacopladas)
```
React SPA  ──HTTP/JSON (JWT)──►  API FastAPI  ──SQLAlchemy──►  PostgreSQL (existente)
(frontend)  ◄──{success,data,…}──  (backend)                   (tablas ya creadas)
```
Backend en capas: `routers → services → repositories → models (SQLAlchemy) → BD`.
Respuestas estándar `{ success, data, message, code }` y errores centralizados.

## Requisitos
- **Python 3.11+** (probado con 3.10/3.11)
- **Node.js 18+** (trae npm)
- **PostgreSQL** ya instalado y con la base `sontec` y sus tablas **ya creadas**.

## Estructura
```
SONTEC/
├── backend/
│   ├── app/
│   │   ├── core/        config.py, security.py (bcrypt+JWT), deps.py (RBAC), responses.py
│   │   ├── db/          session.py (engine + SessionLocal + Base, SIN create_all)
│   │   ├── models/      SQLAlchemy mapeados a tablas EXISTENTES (seguridad, prestador,
│   │   │                nota_tecnica, catalogos, poblacion, auditoria)
│   │   ├── schemas/     Pydantic (auth)
│   │   ├── repositories/ usuario_repository.py
│   │   ├── services/    auth_service.py
│   │   ├── routers/     auth.py, health.py
│   │   └── main.py      FastAPI + CORS + manejo de errores + routers
│   ├── requirements.txt
│   └── .env.example
└── frontend/            React + Vite (axios con JWT, Context, login, layout SONTEC)
```

## 1) Backend (API FastAPI)
```bash
cd backend
python -mvenv .venv 
# Windows:
.venv\Scripts\activate
# Linux/Mac:
# source .venv/bin/activate

pip install -r requirements.txt
copy .env.example .env         # (Windows)  ·  cp .env.example .env (Linux/Mac)
```
Edita `.env` con los datos de tu **BD existente** (`DB_HOST`, `DB_PORT`, `DB_NAME`,
`DB_USER`, `DB_PASS`) y un `JWT_SECRET` largo.

Arranca la API:
```bash
uvicorn app.main:app --reload --port 8000
```
- Swagger: **http://localhost:8000/docs**
- Verificar conexión a la BD (lee roles reales): **GET http://localhost:8000/api/health/db**

## 2) Frontend (React)
```bash
cd frontend
copy .env.example .env         # VITE_API_URL=http://localhost:8000/api
npm install
npm run dev                    # http://localhost:5173
```
Login con un usuario **real existente** en tu tabla `usuarios` (login por
`nombre_usuario`; contraseñas bcrypt ya almacenadas). Redirige EPS→`/dashboard`,
IPS→`/prestador`.

## Endpoints (Fase 1)
| Método | Ruta | Protegido | Descripción |
|--------|------|-----------|-------------|
| GET  | `/api/health`     | No       | Estado de la API |
| GET  | `/api/health/db`  | No       | Verifica conexión y lee roles reales |
| POST | `/api/auth/login` | No       | Login; devuelve JWT + usuario + destino |
| GET  | `/api/auth/me`    | Sí (JWT) | Usuario en sesión (rol, tipo EPS/IPS) |

## Notas de mapeo a la BD existente
- `identificacion` es **String/VARCHAR** (alfanumérica, ej. `91798I2932`).
- `base_pob_suceptible.user_asignado` marca la población ya asignada a una NT
  (NULL/'' = pendiente). **Si en tu BD la columna se llama `userAsignado`
  (camelCase)**, cambia en `app/models/poblacion.py` el nombre real de la columna:
  `Column("userAsignado", String(30))`. Igual en `base_pob_objeto`.
- El nombre de tabla `base_pob_suceptible` conserva la grafía original.
- `nt_cv_servicios_nt.costo_total` y `nt_cv_medicamentos_nt.costo_anual` se asumen
  columnas **generadas** en la BD (se mapean solo-lectura).
- Login por `nombre_usuario`; tipos de usuario `EPS`/`IPS`.
- RBAC: el rol 1 (Administrador) puede todo; el resto según la tabla `permisos`
  (réplica de la función `puede()` del sistema original).

Si alguna columna real difiere, ajusta el modelo correspondiente (o refléjalo con
`sqlalchemy` autoload) — no se ejecuta `create_all`, así que los modelos nunca
modifican la BD.

## Plan de fases siguientes (NT-RCCVM)
- **Fase 2 — Catálogos y bases:** repos/servicios y endpoints de catálogo de
  servicios, medicamentos, CUPS/CUM y carga de población.
- **Fase 3 — Gestión de la NT:** crear/actualizar NT y tablas hijas en transacción
  (equivalente a `btnGenerar` / `btnActualizar`).
- **Fase 4 — Filtros y selección de población:** `PoblacionRepository` con el WHERE
  único (cod_habilitación, depto, municipio, régimen, id_carga, `user_asignado`),
  contador por estado **pendiente / asignada / concertada**.
- **Fase 5 — Concertación:** guardar contrato, marcar `user_asignado`, auditoría;
  pantallas EPS e IPS.
- **Fase 6 — Dashboard y gráficas** (Recharts).

Cada fase: rama/commit, pruebas y validación antes de continuar.

## Seguridad
SQLAlchemy con consultas parametrizadas, contraseñas bcrypt (passlib), JWT (HS256),
dependencias de autenticación + RBAC por rol/módulo, CORS restringido al origen
del frontend. `.env` fuera de Git.

---

## FASE 2 — Módulo NT-RCCVM (crear / actualizar)

### Endpoints nuevos (backend)
| Método | Ruta | Permiso | Descripción |
|--------|------|---------|-------------|
| GET  | `/api/notas` | nt_cv:ver | Listado con filtros (codigo, estado, depto, mun) |
| GET  | `/api/notas/{id}` | nt_cv:ver | Detalle completo (datos básicos, curso vida, estadios, servicios, medicamentos) |
| GET  | `/api/notas/prestador/{cod}` | nt_cv:ver | Autocompletado del prestador desde la población |
| POST | `/api/notas/generar` | nt_cv:crear | **Generar NT nueva** (población, sexo y costos) |
| POST | `/api/notas/{id}/actualizar` | nt_cv:editar | **Actualizar** acumulativo (agrega solo nuevos, sin duplicar) |
| GET  | `/api/poblacion/departamentos` | nt_cv:ver | Departamentos disponibles |
| GET  | `/api/poblacion/municipios?departamento=` | nt_cv:ver | Municipios por departamento |
| GET  | `/api/poblacion/prestadores?departamento=&municipio=` | nt_cv:ver | Prestadores (razón social + cód.) |
| GET  | `/api/poblacion/cargas?cod=` | nt_cv:ver | Cargas (id_carga) |
| GET  | `/api/poblacion/conteos?...` | nt_cv:ver | Metric-cards: pendiente / asignada / total |

### Reglas de negocio implementadas
- **Generar y actualizar son funciones separadas.**
- La **población** se toma de `base_pob_suceptible` solo **pendiente por asignar**
  (`user_asignado` nulo/vacío); los conteos y la generación lo respetan.
- La construcción del WHERE de filtros vive en **un solo lugar**
  (`PoblacionRepository._where`), reutilizada por conteos, generación y actualización.
- **Actualizar** compara por `identificacion`, agrega solo los nuevos, recalcula
  agregados y costos, y está acotado **exclusivamente** a la NT actual (su `id`).
- **Sexo** F/M se calcula desde el campo `genero`.
- **Costos**: servicios = Σ(poblacion_esperada × frec_anual × tarifa) (columna generada
  `costo_total`); medicamentos = Σ `costo_anual`; total = servicios + medicamentos.
- **Trazabilidad**: `auditoria_log` registra `CREATE` y `ACTUALIZAR_POB` con codigo_nt,
  usuario, fecha y (en actualización) cuántos registros se agregaron.

### Frontend (rutas nuevas)
- `/notas` — listado con filtros, badges de régimen S/C, botón "Nueva NT" y editar.
- `/notas/nueva` — formulario **creación**: botón "Selec. Población" (modal con
  metric-cards y filtros), régimen bloqueado, período 1–12, botón **"Generar NT"**.
- `/notas/:id` — formulario **edición**: datos precargados, filtros de selección
  ocultos, contador visible, panel Resumen NT (Servicios / Medicamentos / TOTAL),
  botón **"Actualizar datos"** (verifica → confirma → aplica, con resumen).

### Nota de validación
Los cálculos de población por servicio usan el mapeo de estadios
(`1y2→[1,2]`, `3A→[3A]`, …) sobre `estadio_erc`. Si tu catálogo usa otros códigos de
estadio, ajusta `ESTADIO_MAP` en `app/repositories/poblacion_repository.py`.

---

## FASE 3 — Concertación y flujo de estados

### Flujo de la NT
```
EN_CREACION ──enviar-concertacion──► REVISION_PSS ──concertar──► CONCERTADA
    │                                                               │
    │                                        guardar contrato ──────┤ (marca user_asignado)
    │                                                               │
    └───────────────────────────────── enviar-ips ──────────► ENVIADO_IPS ──► (revisión IPS)
```

### Endpoints nuevos (backend)
| Método | Ruta | Permiso | Descripción |
|--------|------|---------|-------------|
| POST | `/api/notas/{id}/enviar-concertacion` | nt_cv:editar | EN_CREACION → REVISION_PSS |
| POST | `/api/notas/{id}/concertar` | concertacion:editar | REVISION_PSS → CONCERTADA |
| POST | `/api/notas/{id}/contrato` | concertacion:crear | Guarda nº contrato y **marca `user_asignado`** en la población de la NT |
| POST | `/api/notas/{id}/enviar-ips` | concertacion:editar | CONCERTADA → ENVIADO_IPS |
| GET  | `/api/concertacion` | concertacion:ver | Panel EPS: NTs fuera de creación |
| GET  | `/api/prestador/notas` | (IPS) | NTs ENVIADO_IPS del prestador del usuario |

### Reglas implementadas
- Cada transición **valida el estado actual** (p. ej. solo se concerta desde REVISION_PSS)
  y responde 409 si no corresponde.
- **Guardar contrato marca la población** (`user_asignado = codigo_nt`) solo sobre los
  registros de ESA NT (vía el snapshot `nt_cv_base_susceptible`) y solo si están
  pendientes → esa población deja de estar disponible para otras NT.
- Cada acción registra **bitácora** en `nt_concertacion` y **auditoría** en `auditoria_log`.
- El listado IPS se filtra por el `id_prestador` del usuario autenticado.

### Frontend (rutas/menú nuevos)
- `/concertacion` (EPS) — panel con acciones contextuales por estado:
  **Concertar** (REVISION_PSS), **Contrato** y **Enviar IPS** (CONCERTADA).
- `/prestador` (IPS) — "Revisar NT": lista de NTs enviadas a su institución.
- En el formulario de edición aparece **"Enviar a concertación"** cuando la NT está
  en EN_CREACION; el título muestra el estado actual.
- Navbar: EPS ve "Notas Técnicas" + "Concertación"; IPS ve "Revisar NT".

---

## FASE 4 — Catálogos de Tecnologías (Modificar Tecnologías)

### Endpoints (backend) — permiso `modificar_tecnologias`
| Método | Ruta | Acción | Descripción |
|--------|------|--------|-------------|
| GET    | `/api/catalogos/servicios`      | ver     | Listado paginado + filtros (q, patología, estadio, activo) |
| POST   | `/api/catalogos/servicios`      | crear   | Crear servicio |
| PUT    | `/api/catalogos/servicios/{id}` | editar  | Editar servicio |
| GET    | `/api/catalogos/medicamentos`      | ver    | Listado paginado + filtros (q, vía, activo) |
| POST   | `/api/catalogos/medicamentos`      | crear  | Crear medicamento |
| PUT    | `/api/catalogos/medicamentos/{id}` | editar | Editar medicamento |
| DELETE | `/api/catalogos/{tipo}/{id}`    | eliminar| Eliminar (lógico si está en uso) |
| GET    | `/api/catalogos/cups?q=`        | ver     | Búsqueda CUPS para el selector |
| GET    | `/api/catalogos/cum?q=`         | ver     | Búsqueda CUM/IUM para el selector |

### Reglas
- **Eliminación protegida:** si el servicio/medicamento está en uso en alguna NT
  (`nt_cv_servicios_nt` / `nt_cv_medicamentos_nt`), se **INACTIVA** (`activo=FALSE`)
  en vez de borrarse; si no está en uso, se elimina físicamente. Cada fila muestra
  🔗 cuando está en uso.
- Validaciones por tipo de campo (patología/estadio válidos, obligatorios, numéricos ≥ 0).
- Auditoría de CREATE / UPDATE / DELETE(_LOGICO) en `auditoria_log`.

### Frontend
- `/tecnologias` — página con dos pestañas (Servicios / Medicamentos), buscador,
  filtro de estado, paginación, modal crear/editar y eliminar con confirmación.
- Navbar (EPS): nuevo ítem **"Tecnologías"**.

---

## FASE 5 — Dashboard con indicadores y gráficas

### Endpoint (backend) — permiso `dashboard`
| Método | Ruta | Descripción |
|--------|------|-------------|
| GET | `/api/dashboard` | Resumen: totales NT, NT por estado, población asignada/pendiente, por régimen, top prestadores y NT por mes |

Respuesta (`data`): `total_nt`, `nt_concertadas`, `costo_total`, `por_estado[]`,
`poblacion{total,asignada,pendiente}`, `por_regimen[]`, `nt_por_mes[]`.

### Frontend
- `/dashboard` renovado con **Recharts**:
  - Tarjetas KPI: NT totales, concertadas+, costo total, población pendiente.
  - **Barras**: NT por estado.
  - **Torta**: población susceptible pendiente vs asignada.
  - **Tabla**: top prestadores (NT y costo).
  - **Línea**: NT creadas por mes (últimos 6 meses).
- Nueva dependencia: `recharts` (ya añadida a `package.json`). Tras actualizar,
  ejecuta `npm install` en `frontend/` para instalarla.

> El dashboard usa el permiso `dashboard` (el Administrador lo tiene; el seed se lo
> dio al Gestor EPS).

## Estado del proyecto
Fases completadas: **1** (fundación), **2** (NT crear/actualizar), **3** (concertación),
**4** (catálogos de tecnologías), **5** (dashboard). El núcleo funcional de NT-RCCVM
está cubierto de extremo a extremo.

---

## FASE 6 — Administración (Usuarios/Roles, Prestadores, Carga de Bases)

### Endpoints (backend)
| Método | Ruta | Permiso | Descripción |
|--------|------|---------|-------------|
| GET/POST/PUT | `/api/admin/usuarios[/{id}]` | admin_usuarios | Listar/crear/editar usuarios (bcrypt al crear) |
| GET | `/api/admin/roles` · `/api/admin/modulos` | admin_usuarios | Roles y módulos |
| GET/PUT | `/api/admin/roles/{id}/permisos` | admin_usuarios | Ver/editar permisos RBAC por rol |
| GET/POST/PUT | `/api/admin/prestadores[/{id}]` | admin_usuarios | Listar/crear/editar prestadores |
| GET | `/api/admin/cargas` | admin_bases | Historial de cargas |
| POST | `/api/admin/cargas` (multipart) | admin_bases | Subir Excel `.xlsx` → base_pob_suceptible / base_pob_objeto |

### Reglas
- Creación de usuarios con validaciones (usuario ≥4, correo válido, contraseña ≥8 con
  mayúscula y número, IPS requiere prestador); unicidad de `nombre_usuario` y `email`.
  La contraseña se **hashea con bcrypt** (passlib). Al editar, la contraseña es opcional.
- Editor de **permisos RBAC** por rol y módulo (ver/crear/editar/eliminar).
- Carga de Excel con **openpyxl**: detecta la columna IDENTIFICACION (VARCHAR) y mapea
  los encabezados a las columnas reales; crea un registro en `base_cargas` y reporta
  total / OK / error. Auditoría de cada operación.

### Frontend (rutas/menú)
- `/admin/usuarios` — pestañas Usuarios (CRUD) y Roles/permisos (matriz de checkboxes).
- `/admin/prestadores` — CRUD de prestadores.
- `/admin/bases` — subir Excel (susceptible/objeto) + historial de cargas.
- Navbar (EPS): nuevo dropdown **"Administración"**.

### Dependencias nuevas del backend
`openpyxl` y `python-multipart` (ya en `requirements.txt`). Tras actualizar, en `backend/`:
`pip install -r requirements.txt`.

## Estado del proyecto
Fases 1–6 completas: fundación, NT crear/actualizar, concertación, catálogos de
tecnologías, dashboard y administración (usuarios/roles, prestadores, carga de bases).
