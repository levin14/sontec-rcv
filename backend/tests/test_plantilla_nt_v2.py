"""Excel de la NT con la disposición de la Plantilla 2027 V2 (sin BD): etiquetas de datos básicos
V1 / V2 y fórmula de FRECUENCIA DE USO igual a la función única."""
import math
import re

import pytest

from app.services import plantilla_nt_excel as pe
from app.services.calculo_servicio import DIVISOR_MESES, frecuencia_uso


@pytest.mark.parametrize("etiqueta, clave", [
    # Disposición V1 (plantillas 1–4 por prestador)
    ("ID", "codigo_nt"), ("NIT", "nit"), ("CODIGO DE HABILITACION (12 digitos)", "codigo_habilitacion"),
    ("N° DE CONTRATO", "numero_contrato"), ("PERIODO CONTRATACIÓN  (Meses) ", "periodo_meses"),
    ("VALOR NOTA TECNICA", "valor_nt"), ("MODALIDAD DE PAGO", "modalidad_pago"),
    ("FECHA INCIO CONTRATO", "fecha_inicio"), ("FECHA FINAL CONTRATO", "fecha_fin"),
    # Disposición V2
    ("Id", "codigo_nt"), ("NIT:", "nit"), ("Cod. De habilitación", "codigo_habilitacion"),
    ("Numero de contrato", "numero_contrato"), ("Fecha de inicio", "fecha_inicio"),
    ("Fecha de terminación", "fecha_fin"), ("Periodo contractual", "periodo_meses"),
    ("Valor contratado", "valor_nt"), ("Modalidad de contrato", "modalidad_pago"),
    # No son datos básicos
    ("DATOS BÁSICOS DEL PRESTADOR", None), ("IDENTIFICACION", None), ("", None),
])
def test_etiquetas_de_datos_basicos_v1_y_v2(etiqueta, clave):
    assert pe._clave_basico(pe._etiqueta_norm(etiqueta)) == clave


def _evaluar_k(formula: str, periodicidad: str, periodo: int) -> int:
    """Evalúa la fórmula K generada (IF anidados) para una periodicidad, como lo haría Excel."""
    divisor = 12
    for texto, meses in re.findall(r'IF\(J\d+="([^"]+)",(\d+),', formula):
        if periodicidad == texto:
            divisor = int(meses)
            break
    return min(periodo, math.ceil(periodo / divisor))


@pytest.mark.parametrize("periodicidad", list(DIVISOR_MESES) + ["A LOS 3 MESES DE LA PRIMERA", "OTRA"])
@pytest.mark.parametrize("periodo", [1, 5, 6, 7, 12, 18, 30])
def test_formula_k_del_excel_igual_a_la_funcion_unica(periodicidad, periodo):
    f = pe.formula_frecuencia_uso(28, "$C$14")
    assert f.startswith("MIN($C$14,ROUNDUP($C$14/") and "_xlfn" not in f
    assert _evaluar_k(f, periodicidad, periodo) == frecuencia_uso(periodicidad, periodo)


def test_celda_con_formula_guarda_resultado():
    xml = pe._celda("O28", pe.Formula("N28*L28", 720000.0), "5")
    assert xml == '<c r="O28" s="5"><f>N28*L28</f><v>720000</v></c>'
    assert pe._celda("K28", pe.Formula('IF(J28="ANUAL",1,2)', 1), None) == '<c r="K28"><f>IF(J28="ANUAL",1,2)</f><v>1</v></c>'
    assert pe._celda("M28", pe.Formula("L28<1", None), None) == '<c r="M28"><f>L28&lt;1</f></c>'    # se escapa el XML


@pytest.mark.parametrize("nombre, plantilla", [
    ("Plantilla Nota Tecnica 2027 V2.xlsx", "PLANTILLA 1"),     # archivo oficial V2 = PLANTILLA 1
    ("plantilla nota tecnica 2027  v2.XLSX", "PLANTILLA 1"),    # sin distinguir mayúsculas ni espacios dobles
    ("1. NT RCV 2027 Nariño y Putumayo.xlsx", "PLANTILLA 1"),   # convención «N.»
    ("2. Otra.xlsx", "PLANTILLA 2"),
    ("~$Plantilla Nota Tecnica 2027 V2.xlsx", None),            # temporal de Excel abierto
    ("Plantilla Nota Tecnica 2027 V2.xls", None),               # solo .xlsx
    ("plantilla_NT-RCV.xlsx", None),
])
def test_archivo_de_cada_plantilla(nombre, plantilla):
    from app.services.plantilla_nt_service import plantilla_de_archivo
    assert plantilla_de_archivo(nombre) == plantilla


# ───────── Hoja FILTROS (tabla dinámica) y plantilla obsoleta ─────────
def _plantilla_1_o_skip():
    from app.services.plantilla_nt_service import archivo_de_plantilla
    if archivo_de_plantilla("PLANTILLA 1") is None:
        pytest.skip("El archivo de la PLANTILLA 1 no está en app/data/plantillas_nt (se versiona en el repositorio)")


def _fila_sus(i: int) -> list:
    """Fila de BASE POBLACION SUCEPTIBLE (A..X) de prueba."""
    return [f"QA-SIRIS-{i}", "CC", f"QA-ID-{i}", f"PACIENTE QA {i}", "F", None, 60, "Vejez", "U1", "GENERAL",
            "3000000000", "900", "522240091401", "IPS QA", "NARIÑO", "PASTO", None, "SUBSIDIADO", "ACTIVO",
            "HTA", None, None, None, 1]


def test_excel_conserva_filtros_con_su_tabla_dinamica_sin_datos_de_ejemplo():
    """El Excel descargado conserva TODAS las hojas de la V2 (FILTROS…). La tabla dinámica de
    FILTROS sigue apuntando a la Tabla «filtroEstadi» de BASE POBLACION SUCEPTIBLE, cuyo rango = filas de la
    NT; se actualiza al abrir y no lleva los registros de ejemplo de la plantilla."""
    import io
    import zipfile

    from openpyxl import load_workbook

    from app.services.plantilla_nt_service import archivo_de_plantilla
    _plantilla_1_o_skip()
    filas = [_fila_sus(i) for i in range(5)]
    contenido = pe.generar(filas, [], "PLANTILLA 1", {"codigo_nt": "NT-QA", "periodo_meses": 12}, [], [])
    # Mismas hojas, en el mismo orden, que la plantilla
    original = load_workbook(archivo_de_plantilla("PLANTILLA 1"), read_only=True).sheetnames
    assert load_workbook(io.BytesIO(contenido), read_only=True).sheetnames == original and "FILTROS" in original
    assert "TARI" not in original and "ANEXO 2" not in original     # la V2 vigente ya no las trae

    z = zipfile.ZipFile(io.BytesIO(contenido))
    wb = z.read("xl/workbook.xml").decode()
    assert "<pivotCaches>" in wb and "slicerCache" in z.read("xl/_rels/workbook.xml.rels").decode()
    tabla = z.read("xl/tables/table1.xml").decode()
    assert 'name="filtroEstadi"' in tabla and 'ref="A1:X6"' in tabla                 # encabezado + 5 filas
    cache = z.read("xl/pivotCache/pivotCacheDefinition1.xml").decode()
    assert '<worksheetSource name="filtroEstadi"/>' in cache
    assert 'refreshOnLoad="1"' in cache and 'saveData="0"' in cache
    assert not any("pivotCacheRecords" in n for n in z.namelist())
    # La hoja FILTROS conserva su tabla dinámica, segmentaciones y dibujo
    hoja = next(h for h in re.findall(r"<sheet\b[^>]*/>", wb) if 'name="FILTROS"' in h)
    rid = re.search(r'r:id="([^"]+)"', hoja).group(1)
    destino = re.search(rf'Id="{rid}"[^>]*Target="([^"]+)"|Target="([^"]+)"[^>]*Id="{rid}"',
                        z.read("xl/_rels/workbook.xml.rels").decode())
    ruta = "xl/" + (destino.group(1) or destino.group(2))
    rels = z.read(ruta.replace("worksheets/", "worksheets/_rels/") + ".rels").decode()
    assert all(t in rels for t in ("/pivotTable", "/slicer", "/drawing"))
    # Sin registros guardados en la dinámica: la caché no trae valores de los campos de datos de pacientes
    # y la hoja FILTROS no tiene filas de datos (desde la fila 5); se llenan al actualizar con los de la NT
    for campo in ("CODIGO SIRIS", "IDENTIFICACION", "NOMBRE COMPLETO", "TELEFONO"):
        assert re.search(rf'<cacheField name="{campo}"[^>]*>\s*<sharedItems/>', cache), campo
    xml_filtros = z.read(ruta).decode()
    assert not [f for f in re.findall(r'<row r="(\d+)"', xml_filtros) if int(f) >= 5]
    assert "QA-ID-0" not in xml_filtros and "QA-ID-0" in z.read("xl/worksheets/sheet2.xml").decode()


def test_plantilla_versionada_no_trae_datos_de_pacientes():
    """La Plantilla 2027 V2 que se versiona en el repositorio es la copia LIMPIA: las hojas BASE solo con
    el encabezado (y la fila 2 vacía con su formato) y la tabla dinámica de FILTROS sin registros."""
    import zipfile

    from openpyxl import load_workbook

    from app.services.plantilla_nt_service import archivo_de_plantilla
    _plantilla_1_o_skip()
    ruta = archivo_de_plantilla("PLANTILLA 1")
    wb = load_workbook(ruta, read_only=True)
    for hoja in (pe.HOJA_SUSCEPTIBLE, pe.HOJA_OBJETO, "FILTROS"):
        desde = 5 if hoja == "FILTROS" else 2
        con_datos = [r for r in wb[hoja].iter_rows(min_row=desde, values_only=True) if any(v not in (None, "") for v in r)]
        assert not con_datos, f"{hoja}: {len(con_datos)} fila(s) con datos"
    z = zipfile.ZipFile(ruta)
    assert not any("pivotCacheRecords" in n for n in z.namelist())
    cache = z.read("xl/pivotCache/pivotCacheDefinition1.xml").decode()
    assert re.search(r'<cacheField name="IDENTIFICACION"[^>]*>\s*<sharedItems/>', cache)


def test_listar_plantillas_ya_no_crea_la_plantilla_obsoleta():
    """La antigua plantilla base «plantilla_NT-RCV.xlsx» ya no se genera al listar."""
    from app.services import plantilla_nt_service as ps
    nombres = [p["nombre"] for p in ps.listar_plantillas()]
    assert "plantilla_NT-RCV.xlsx" not in nombres and not (ps.CARPETA / "plantilla_NT-RCV.xlsx").exists()
    assert not hasattr(ps, "PLANTILLA_BASE") and not hasattr(ps, "plantilla_nt_bytes")


def test_script_limpiar_plantilla_quita_los_pacientes_y_conserva_la_estructura(tmp_path):
    """scripts/limpiar_plantilla_nt.py: una plantilla con pacientes en las hojas de población queda sin
    ellos, con las mismas hojas, la fila 2 con formato y la Tabla «filtroEstadi» en A1:X2."""
    import io
    import zipfile

    from openpyxl import load_workbook

    from scripts.limpiar_plantilla_nt import filas_con_datos, limpiar, main
    _plantilla_1_o_skip()
    # Plantilla «sucia»: la que genera una NT con 5 pacientes en BASE POBLACION SUCEPTIBLE
    sucia = pe.generar([_fila_sus(i) for i in range(5)], [], "PLANTILLA 1",
                       {"codigo_nt": "NT-QA", "periodo_meses": 12}, [], [])
    assert filas_con_datos(sucia)[pe.HOJA_SUSCEPTIBLE] == 5
    limpia = limpiar(sucia)
    assert not any(filas_con_datos(limpia).values())
    assert load_workbook(io.BytesIO(limpia), read_only=True).sheetnames == \
        load_workbook(io.BytesIO(sucia), read_only=True).sheetnames
    z = zipfile.ZipFile(io.BytesIO(limpia))
    assert 'ref="A1:X2"' in z.read("xl/tables/table1.xml").decode()
    assert re.search(r'<row r="2"[^>]*><c r="A2" s="\d+"/>', z.read("xl/worksheets/sheet2.xml").decode())
    assert "QA-ID-0" not in b"".join(z.read(n) for n in z.namelist()).decode("utf-8", "replace")
    assert limpiar(limpia) == limpia                                     # idempotente
    # Línea de comandos: escribe el destino y no sobrescribe el origen sin --reemplazar
    origen = tmp_path / "Plantilla QA.xlsx"
    origen.write_bytes(sucia)
    assert main([str(origen), str(tmp_path / "limpia.xlsx")]) == 0
    assert filas_con_datos((tmp_path / "limpia.xlsx").read_bytes())[pe.HOJA_SUSCEPTIBLE] == 0
    assert main([str(origen), str(origen)]) == 2 and origen.read_bytes() == sucia


# ───────── CURSO DE VIDA del Excel de la NT: fórmula sobre la EDAD (columna G) ─────────
@pytest.mark.parametrize("edad, esperado", [
    (0, "Primera infancia: 0–5 años"), (5, "Primera infancia: 0–5 años"), (6, "Infancia: 6–11 años"),
    (17, "Adolescencia: 12–17 años"), (28, "Juventud: 18–28 años"), (59, "Adultez: 29–59 años"),
    (60, "Vejez: 60 años y más"), (None, ""),
])
def test_formula_curso_vida(edad, esperado):
    f = pe.formula_curso_vida(2, edad)
    assert f.texto == ('IF(G2<>"",IF(G2<=5,"Primera infancia: 0–5 años",IF(G2<=11,"Infancia: 6–11 años",'
                       'IF(G2<=17,"Adolescencia: 12–17 años",IF(G2<=28,"Juventud: 18–28 años",'
                       'IF(G2<=59,"Adultez: 29–59 años","Vejez: 60 años y más"))))),"")')
    assert f.valor == esperado
    # En el archivo: fórmula con su resultado de texto guardado (se ve aunque Excel no recalcule)
    celda = pe._celda("H2", f, "7")
    assert celda.startswith('<c r="H2" s="7"') and "<f>IF(G2&lt;&gt;" in celda
    assert (f't="str"' in celda and f"<v>{esperado}</v>" in celda) if esperado else "<v>" not in celda
