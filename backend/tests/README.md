# Pruebas automatizadas del backend (pytest)

Pruebas de integración de los flujos críticos de SONTEC contra la API real (FastAPI + PostgreSQL).

## Cómo ejecutarlas

```powershell
cd backend
.venv\Scripts\python -m pip install -r requirements-dev.txt   # solo la primera vez
.venv\Scripts\python -m pytest                                 # todas
.venv\Scripts\python -m pytest tests/test_ciclo_nt.py -v       # un módulo, con detalle
.venv\Scripts\python -m pytest -k "carga and obligatorio"      # por nombre
```

## Aislamiento: no dejan datos

Cada prueba corre dentro de **una transacción que se revierte** al terminar (ver `conftest.py`):
los usuarios, cargas, NT y cambios de estado que crean las pruebas **no quedan en la base**.
Aun así, ejecútelas contra la base de **desarrollo**, nunca contra producción.

Necesitan la base de desarrollo configurada en `backend/.env`, con las migraciones aplicadas y
los datos de ejemplo (prestadores, catálogo de servicios y NT de ejemplo). Las pruebas que
dependen de datos que no existan (p. ej. una NT «En evaluación» o los archivos de las PLANTILLAS 2–4,
que no se versionan) se omiten con `SKIPPED` y el motivo. La PLANTILLA 1 («Plantilla Nota Tecnica 2027
V2.xlsx») sí se versiona, en su copia LIMPIA (sin pacientes): ver `scripts/limpiar_plantilla_nt.py`.

## Archivos

| Archivo | Qué prueba |
|---|---|
| `test_auth_permisos.py` | Login JWT, token, usuario desactivado, cambio de contraseña, RBAC por rol |
| `test_usuarios_prestadores.py` | Usuarios y roles (duplicados, contraseña), prestadores (catálogo geo, plantilla, filtros) |
| `test_carga_bases.py` | Carga de población susceptible y objeto: obligatorios, REGIMEN S/C, GENERO, ZONA, fechas, geo, duplicados, todo o nada |
| `test_ciclo_nt.py` | Nueva NT → Concertación (tarifa CUPS, ajustes, devolver, contrato con fechas, userAsignado) → Evaluación |
| `test_evaluacion_excel.py` | Evaluación NT con RIPS, cierre y finalización, NT Evaluadas, Seguimiento, Excel por plantilla |
| `test_carga_medicamentos.py` | Carga de la Base de Medicamentos: plantilla de 20 columnas, CODIGO CUMS y CODIGO ATC obligatorios sin formato (se normalizan), cruces con los catálogos como advertencias que no bloquean, duplicados |
| `test_poblacion_medicamentos.py` | POBLACION de medicamentos de la NT desde la Base de Medicamentos: conteo por CUMS para código, departamento, municipio y modalidad (sin mayúsculas, tildes ni espacios), CUMS fuera del catálogo o repetidos, «Recalcular» solo en Proyección (congelada al enviar o concertar), no editable a mano, pantalla = Excel |
| `test_filtros_objeto_medicamentos.py` | Filtro de «Generar NT» para Población Objeto y Base de Medicamentos (como la susceptible): código, razón social, departamento, municipio, régimen, zona y modalidad de pago (otra modalidad no cuenta); Objeto sin los asignados a otra NT; vista previa = Guardar = Editar NT = Excel |
| `test_codigo_nt_rccvm.py` | Código NT con prefijo NT-RCCVM: NT nueva con la numeración del año (también la de las NT aún con NT-RCV), filtro por año con los dos prefijos, script 45 (convierte código, versión enviada, población asignada y auditoría; conserva contrato y evaluación; idempotente; se detiene ante un código repetido), nombres de los Excel y ningún «NT-RCV» visible |
| `test_medicamentos_v2.py` | Medicamentos como la Plantilla 2027 V2: fórmulas iguales a Excel (3 medicamentos reales), decimales, catálogo de la plantilla (script 41), NT y Excel con los mismos totales que la pantalla |

## Fallos conocidos (`XFAIL`)

Las pruebas marcadas `@pytest.mark.xfail(strict=True)` describen **fallos reales aún sin corregir**.
Aparecen como `XFAIL` (esperado). Cuando se corrija el fallo, la prueba pasará y pytest lo
reportará como `XPASS(strict)` → **error**: en ese momento se quita el marcador `xfail`.
