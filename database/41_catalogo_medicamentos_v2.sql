-- ============================================================================
-- SONTEC · Catálogo de medicamentos de la Plantilla Nota Tecnica 2027 V2
-- ----------------------------------------------------------------------------
-- GENERADO con backend/scripts/generar_sql_catalogo_medicamentos.py el 2026-12-09: no lo edite
-- a mano; regenérelo si cambia la plantilla.
-- Origen: Plantilla Nota Tecnica 2027 V2.xlsx, hoja NT_RCV, bloque «CODIGO CUMS»:
--         91 medicamentos, suma de COSTO UNITARIO 628785.8075.
-- Cada medicamento se identifica por CODIGO CUMS + CONCENTRACION (sin espacios y en mayúsculas):
-- la plantilla repite algunos CUMS con concentraciones distintas. Este script:
--   · ACTUALIZA los medicamentos del catálogo que ya existen con esa clave (mismo id: las NT que los
--     usan siguen apuntando a ellos) y los deja activos; INSERTA los nuevos.
--   · Medicamentos del catálogo que no están en la plantilla: si alguna NT los usa quedan INACTIVOS
--     (la NT los conserva con su costo); si ninguna los usa se BORRAN.
-- No modifica las NT existentes (población, frecuencia y costo unitario de cada NT quedan igual).
-- Requiere 40_medicamentos_plantilla_v2.sql (columna codigo_atc y columnas NUMERIC).
-- Es idempotente: se puede ejecutar más de una vez.
-- ============================================================================

BEGIN;

-- Requiere el script 40 (si falta, se detiene sin cambiar nada)
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                    WHERE table_schema = 'public' AND table_name = 'nt_cv_catalogo_medicamentos'
                      AND column_name = 'codigo_atc') THEN
        RAISE EXCEPTION 'Ejecute primero 40_medicamentos_plantilla_v2.sql (falta la columna codigo_atc).';
    END IF;
END $$;

CREATE TEMP TABLE catalogo_med_v2 (
    codigo_cum                VARCHAR(30),
    codigo_atc                VARCHAR(10),
    nombre                    VARCHAR(250),
    principio_activo          VARCHAR(250),
    forma_farmaceutica        VARCHAR(100),
    concentracion             VARCHAR(60),
    via_administracion        VARCHAR(60),
    frec_diaria               NUMERIC(10,4),
    frec_mensual              NUMERIC(10,4),
    costo_unitario_referencia NUMERIC(14,4)
) ON COMMIT DROP;

INSERT INTO catalogo_med_v2 (codigo_cum, codigo_atc, nombre, principio_activo, forma_farmaceutica, concentracion, via_administracion, frec_diaria, frec_mensual, costo_unitario_referencia) VALUES
('19936296-11', 'N02BA01', 'ACIDO ACETIL SALICÍLICO', 'ACIDO ACETIL SALICÍLICO', 'TABLETA', '100 MG', 'ORAL', 1, 30, 28),
('20146386-1', 'C10AB11', 'ACIDO FENOFIBRICO', 'ACIDO FENOFIBRICO', 'CAPSULA DURA', '135 MG', 'ORAL', 1, 30, 7782),
('20109639-1', 'C10AB51', 'ACIDO FENOFIBRICO / ROSUVASTATINA', 'ACIDO FENOFIBRICO / ROSUVASTATINA', 'CAPSULA BLANDA', '135 / 10 MG', 'ORAL', 1, 30, 2760),
('19931778-18', 'N04BB01', 'ALFAMETILDOPA', 'ALFAMETILDOPA', 'CAPSULA DURA', '100 MG', 'ORAL', 1, 30, 1200),
('45047-2', 'C02AB01', 'ALFAMETILDOPA', 'ALFAMETILDOPA', 'TABLETA', '250 MG', 'ORAL', 1, 30, 2350),
('19977789-3', 'C09DB01', 'AMLODIPINO / VALSARTAN', 'AMLODIPINO / VALSARTAN', 'TABLETA RECUBIERTA', '5MG/160 MG', 'ORAL', 1, 30, 1990),
('19977790-3', 'C09DB01', 'AMLODIPINO / VALSARTAN', 'AMLODIPINO / VALSARTAN', 'TABLETA RECUBIERTA', '5 MG/80MG', 'ORAL', 1, 30, 900),
('20015775-8', 'C09DX01', 'AMLODIPINO / VALSARTAN', 'AMLODIPINO / VALSARTAN', 'TABLETA RECUBIERTA', '10MG/160 MG', 'ORAL', 1, 30, 2015),
('20015778-3', 'C09DX01', 'AMLODIPINO /HIDROCLOROTIAZIDA/VALSARTAN', 'AMLODIPINO /HIDROCLOROTIAZIDA/VALSARTAN', 'TABLETA CUBIERTA CON PELICULA', '10 MG/12,5MG/160 MG', 'ORAL', 1, 30, 2016),
('20015777-6', 'C09DX01', 'AMLODIPINO /HIDROCLOROTIAZIDA/VALSARTAN', 'AMLODIPINO /HIDROCLOROTIAZIDA/VALSARTAN', 'TABLETA CUBIERTA CON PELICULA', '10 MG/25MG/320 MG', 'ORAL', 1, 30, 326),
('55895-6', 'C08CA01', 'AMLODIPINO BESILATO', 'AMLODIPINO BESILATO', 'TABLETA', '5 MG', 'ORAL', 1, 30, 43),
('55894-14', 'C08CA01', 'AMLODIPINO BESILATO', 'AMLODIPINO BESILATO', 'TABLETA', '10 MG', 'ORAL', 1, 30, 49),
('19959380-2', 'C10AA05', 'ATORVASTATINA CALCICA', 'ATORVASTATINA CALCICA', 'TABLETA RECUBIERTA', '40 MG', 'ORAL', 1, 30, 193),
('19963352-13', 'C10AA05', 'ATORVASTATINA CALCICA', 'ATORVASTATINA CALCICA', 'TABLETA RECUBIERTA', '20 MG', 'ORAL', 1, 30, 90),
('19913753-1', 'C10AA05', 'ATORVASTATINA CALCICA', 'ATORVASTATINA CALCICA', 'TABLETA RECUBIERTA', '10 MG', 'ORAL', 1, 30, 564),
('20141920-9', 'C10AA05', 'ATORVASTATINA CALCICA', 'ATORVASTATINA CALCICA', 'TABLETA RECUBIERTA', '80 mg', 'ORAL', 1, 30, 1600),
('19993409-9', 'C10BA05', 'ATORVASTATINA/ EZETIMIBE', 'ATORVASTATINA/ EZETIMIBE', 'TABLETA CUBIERTA CON PELICULA', '10MG /10MG', 'ORAL', 1, 30, 2550),
('19993410-3', 'C10BA05', 'ATORVASTATINA/ EZETIMIBE', 'ATORVASTATINA/ EZETIMIBE', 'TABLETA', '20 MG/ 10 MG', 'ORAL', 1, 30, 5100),
('19934690-1', 'A11CC04', 'CALCITRIOL', 'CALCITRIOL', 'CAPSULA BLANDA', '0.25 MCG', 'ORAL', 1, 30, 175),
('19942545-1', 'A11CC04', 'CALCITRIOL', 'CALCITRIOL', 'CAPSULA BLANDA', '0.5 MCG', 'ORAL', 1, 30, 175),
('54972-7', 'C09AA01', 'CAPTOPRIL', 'CAPTOPRIL', 'TABLETA', '25 MG', 'ORAL', 1, 30, 92),
('54973-7', 'C09AA01', 'CAPTOPRIL', 'CAPTOPRIL', 'TABLETA', '50 MG', 'ORAL', 1, 30, 93),
('20005748-6', 'C07AG02', 'CARVEDILOL', 'CARVEDILOL', 'TABLETA', '6.25 MG', 'ORAL', 1, 30, 294),
('20005109-7', 'C07AG02', 'CARVEDILOL', 'CARVEDILOL', 'TABLETA', '12.5 MG', 'ORAL', 1, 30, 589),
('19972152-1', 'C07AG02', 'CARVEDILOL', 'CARVEDILOL', 'TABLETA', '25 MG', 'ORAL', 1, 30, 1114),
('19995299-6', 'C02AC01', 'CLONIDINA CLORHIDRATO', 'CLONIDINA CLORHIDRATO', 'TABLETA', '0.15 M', 'ORAL', 1, 30, 56),
('20067183-3', 'A10BK01', 'DAPAGLIFLOZINA', 'DAPAGLIFLOZINA', 'TABLETA RECUBIERTA', '10 MG', 'ORAL', 1, 30, 4990),
('20082695-1', 'A10BD15', 'DAPAGLIFLOZINA / METFORMINA', 'DAPAGLIFLOZINA / METFORMINA', 'TABLETA DE LIBERACION PROLONGADA', '5 MG /500 MG', 'ORAL', 1, 30, 2790),
('20093349-3', 'A10BD15', 'DAPAGLIFLOZINA / METFORMINA', 'DAPAGLIFLOZINA / METFORMINA', 'TABLETA DE LIBERACION PROLONGADA', '10 MG/1000 MG', 'ORAL', 1, 30, 5579),
('20061998-3', 'A10BK03', 'EMPAGLIFLOZINA', 'EMPAGLIFLOZINA', 'TABLETA RECUBIERTA', '25 MG', 'ORAL', 1, 30, 9148),
('20073367-3', 'A10BK03', 'EMPAGLIFLOZINA', 'EMPAGLIFLOZINA', 'TABLETA RECUBIERTA', '10 MG', 'ORAL', 1, 30, 3659),
('20101182-6', 'A10BD20', 'EMPAGLIFOZINA /METFORMINA', 'EMPAGLIFOZINA /METFORMINA', 'TABLETA CON RECUBRIMIENTO ENTÉRICO', '5MG/1000 MG', 'ORAL', 1, 30, 3106),
('36124-3', 'C09AA02', 'ENALAPRIL MALEATO', 'ENALAPRIL MALEATO', 'TABLETA', '5 MG', 'ORAL', 1, 30, 74),
('207110-1', 'A02AC01', 'ENALAPRIL MALEATO', 'ENALAPRIL MALEATO', 'TABLETA', '20 MG', 'ORAL', 1, 30, 127),
('19973061-5', 'C03DA01', 'ESPIRONOLACTONA', 'ESPIRONOLACTONA', 'TABLETA', '25 MG', 'ORAL', 2, 60, 162),
('19942429-2', 'C03DA01', 'ESPIRONOLACTONA', 'ESPIRONOLACTONA', 'TABLETA RECUBIERTA', '100 MG', 'ORAL', 1, 30, 437),
('20043340-5', 'C10BA06', 'EZETIMIBA /ROSUVASTATINA', 'EZETIMIBA /ROSUVASTATINA', 'TABLETA RECUBIERTA', '10 MG', 'ORAL', 1, 30, 2550),
('42216-2', 'C03CA01', 'FUROSEMIDA', 'FUROSEMIDA', 'TABLETA', '40 MG', 'ORAL', 1, 30, 48),
('58060-1', 'C10AB04', 'GEMFIBROZILO', 'GEMFIBROZILO', 'TABLETA CUBIERTA CON PELICULA', '600 MG', 'ORAL', 1, 30, 166),
('20069305-7', 'A10BB01', 'GLIBENCLAMIDA', 'GLIBENCLAMIDA', 'TABLETA', '5 MG', 'ORAL', 1, 30, 41),
('212764-6', 'C03AA03', 'HIDROCLOROTIAZIDA', 'HIDROCLOROTIAZIDA', 'TABLETA', '25 MG', 'ORAL', 1, 30, 38),
('20062635-6', 'C03AA03', 'HIDROCLOROTIAZIDA', 'HIDROCLOROTIAZIDA', 'TABLETA', '12.5 MG', 'ORAL', 1, 30, 134),
('19910693-5', 'A10AB05', 'INSULINA ASPARTA 100 UI', 'INSULINA ASPARTA 100 UI', 'SOLUCION INYECTABLE', '100 U.I.mL/ 3', 'SUBCUTANEA', 10, 3, 24200),
('20059262-1', 'A10AE06', 'INSULINA DEGLUDEC', 'INSULINA DEGLUDEC', 'SOLUCION INYECTABLE', '100 UI', 'SUBCUTANEA', 10, 3, 50000),
('19972118-11', 'A10AE05', 'INSULINA DETEMIR', 'INSULINA DETEMIR', 'SOLUCION INYECTABLE', '100 U.I.mL/ 3', 'SUBCUTANEA', 10, 3, 35954),
('19914312-20', 'A10AE04', 'INSULINA GLARGINA', 'INSULINA GLARGINA', 'SOLUCION INYECTABLE', '1000 UI', 'SUBCUTANEA', 10, 3, 37958),
('20082633-1', 'A10AE04', 'INSULINA GLARGINA', 'INSULINA GLARGINA', 'SOLUCION INYECTABLE', '300 UI', 'SUBCUTANEA', 10, 1, 57500),
('20128168-1', 'A10AE54', 'INSULINA GLARGINA / LIXISENATIDA', 'INSULINA GLARGINA / LIXISENATIDA', 'SOLUCION INYECTABLE', '100 UI', 'SUBCUTANEA', 10, 3, 112947),
('19950479-2', 'A10AB06', 'INSULINA GLULISINA', 'INSULINA GLULISINA', 'SOLUCION INYECTABLE', '100 UI', 'SUBCUTANEA', 10, 3, 23833),
('19950479-1', 'A10AB06', 'INSULINA GLULISINA', 'INSULINA GLULISINA', 'SOLUCION INYECTABLE', '100 UI', 'SUBCUTANEA', 10, 3, 23831),
('20013207-1', 'A10AB01', 'INSULINA HUMANA REGULAR', 'INSULINA HUMANA REGULAR', 'SOLUCION INYECTABLE', '100 UI', 'SUBCUTANEA', 10, 3, 11256),
('1I1000131000108', '#N/A', 'INSULINA LISPRO', 'INSULINA LISPRO', 'SOLUCION INYECTABLE', '200 UI', 'SUBCUTANEA', 1, 30, 21392),
('224030-6', 'A10AB04', 'INSULINA LISPRO', 'INSULINA LISPRO', 'SOLUCION INYECTABLE', '100 UI', 'SUBCUTANEA', 10, 3, 21392),
('226033-4', 'C09CA04', 'IRBESARTAN', 'IRBESARTAN', 'TABLETA', '300 MG', 'ORAL', 1, 30, 1472),
('19949126-5', 'C09DA04', 'IRBESARTAN / HIDROCLOROTIAZIDA', 'IRBESARTAN / HIDROCLOROTIAZIDA', 'TABLETA', '12.5 MG', 'ORAL', 1, 30, 267),
('20044944-8', 'A10BD11', 'LINAGLIPTINA', 'LINAGLIPTINA', 'LINAGLIPTINA / METFORMINA', '2.5 MG', 'ORAL', 1, 30, 2872),
('20032566-6', 'C09CA01', 'LOSARTAN POTASICO', 'LOSARTAN POTASICO', 'TABLETA RECUBIERTA', '100 MG', 'ORAL', 1, 30, 148),
('19900484-2', 'C09DA01', 'LOSARTAN POTASICO', 'LOSARTAN POTASICO', 'TABLETA', '50 MG/12.5 MG', 'ORAL', 1, 30, 151),
('19977867-2', 'C09DA01', 'LOSARTAN POTASICO', 'LOSARTAN POTASICO', 'TABLETA RECUBIERTA', '100 MG/12.5 MG', 'ORAL', 1, 30, 160),
('19965499-11', 'C09CA01', 'LOSARTAN POTÁSICO', 'LOSARTAN POTÁSICO', 'TABLETA RECUBIERTA', '50 M', 'ORAL', 2, 60, 95),
('19977867-2', 'C09DA01', 'LOSARTAN POTASICO / HIDROCLOROTIAZIDA', 'LOSARTAN POTASICO / HIDROCLOROTIAZIDA', 'TABLETA RECUBIERTA', '100 MG /25 MG', 'ORAL', 2, 60, 38),
('19927064-3', 'C10AA02', 'LOVASTATINA', 'LOVASTATINA', 'TABLETA', '20 MG', 'ORAL', 1, 30, 98),
('19980565-2', 'A10BD07', 'METFORMINA / SITAGLIPTINA', 'METFORMINA / SITAGLIPTINA', 'TABLETA RECUBIERTA', '50 MG', 'ORAL', 1, 30, 1788),
('19905554-13', 'A10BA02', 'METFORMINA CLORHIDRATO', 'METFORMINA CLORHIDRATO', 'TABLETA RECUBIERTA', '850 MG', 'ORAL', 1, 30, 100),
('19988017-1', 'A10BA02', 'METFORMINA CLORHIDRATO', 'METFORMINA CLORHIDRATO', 'TABLETA CUBIERTA CON PELICULA', '1000 MG', 'ORAL', 1, 30, 70650),
('19993385-5', 'A10BA02', 'METFORMINA CLORHIDRATO', 'METFORMINA CLORHIDRATO', 'TABLETA RECUBIERTA', '500 MG', 'ORAL', 1, 30, 199),
('19976470-3', 'C07AB02', 'METOPROLOL TARTRATO', 'METOPROLOL TARTRATO', 'TABLETA', '50 MG', 'ORAL', 1, 30, 56),
('20025310-3', 'C08CA05', 'NIFEDIPINO', 'NIFEDIPINO', 'CAPSULA DE LIBERACION PROLONGADA', '30 MG', 'ORAL', 1, 30, 255),
('20025310-9', 'C08CA05', 'NIFEDIPINO', 'NIFEDIPINO', 'CAPSULA DE LIBERACION PROLONGADA', '30 MG', 'ORAL', 1, 30, 308),
('19966420-6', 'C08CA06', 'NIMODIPINO', 'NIMODIPINO', 'TABLETA RECUBIERTA', '30 MG', 'ORAL', 1, 30, 144),
('20014493-9', 'C02CA01', 'PRAZOSINA', 'PRAZOSINA', 'TABLETA', '1 MG', 'ORAL', 1, 30, 51.8075),
('35618-1', 'C07AA05', 'PROPRANOLOL CLORHIDRATO', 'PROPRANOLOL CLORHIDRATO', 'TABLETA', '40 MG', 'ORAL', 1, 30, 73),
('20078974-33', 'C10AA07', 'ROSUVASTATINA CÁLCICA', 'ROSUVASTATINA CÁLCICA', 'TABLETA RECUBIERTA', '20 MG', 'ORAL', 1, 30, 364),
('20016428-1', 'C10AA07', 'ROSUVASTATINA CÁLCICA', 'ROSUVASTATINA CÁLCICA', 'TABLETA RECUBIERTA', '10MG', 'ORAL', 1, 30, 345),
('20103600-7', 'C10AA07', 'ROSUVASTATINA CÁLCICA', 'ROSUVASTATINA CÁLCICA', 'TABLETA RECUBIERTA', '40 Mg', 'ORAL', 1, 30, 382),
('20088574-1', 'C09DX04', 'SACUBITRILO/VALSARTAN', 'SACUBITRILO/VALSARTAN', 'TABLETA CUBIERTA CON PELICULA', '50 MG', 'ORAL', 1, 30, 3990),
('20171148-1', 'A10BJ06', 'SEMAGLUTIDA', 'SEMAGLUTIDA', 'TABLETA', '3 MG', 'ORAL', 1, 30, 15077),
('20204361-1', 'A10BJ06', 'SEMAGLUTIDA', 'SEMAGLUTIDA', 'TABLETA', '7 MG', 'ORAL', 1, 30, 13246),
('19975048-1', 'A10BH01', 'SITAGLIPTINA', 'SITAGLIPTINA', 'TABLETA RECUBIERTA', '100 MG', 'ORAL', 1, 30, 5016),
('19975068-2', 'A10BH01', 'SITAGLIPTINA', 'SITAGLIPTINA', 'TABLETA RECUBIERTA', '50 MG', 'ORAL', 1, 30, 2081),
('19980565-2', 'A10BD07', 'SITAGLIPTINA/METFORMINA', 'SITAGLIPTINA/METFORMINA', 'TABLETA RECUBIERTA', '50/100', 'ORAL', 1, 30, 2260),
('19992192-1', 'A10BD02', 'SITAGLIPTINA/METFORMINA', 'SITAGLIPTINA/METFORMINA', 'TABLETA RECUBIERTA', '50/850', 'ORAL', 1, 30, 2084),
('19942323-2', 'C09CA03', 'VALSARTAN', 'VALSARTAN', 'TABLETA CON RECUBRIMIENTO ENTÉRICO', '320 MG', 'ORAL', 1, 30, 3161),
('19975971-1', 'C09CA03', 'VALSARTAN', 'VALSARTAN', 'TABLETA RECUBIERTA', '80 MG', 'ORAL', 1, 30, 790),
('19930412-1', 'C09CA03', 'VALSARTAN', 'VALSARTAN', 'CAPSULA DURA', '160 MG', 'ORAL', 1, 30, 726),
('19980966-3', 'C09DA03', 'VALSARTAN / HIDROCLOROTIAZIDA', 'VALSARTAN / HIDROCLOROTIAZIDA', 'TABLETA RECUBIERTA', '80 MG /12.5 MG', 'ORAL', 1, 30, 5209),
('19981831-1', 'C03AX01', 'VALSARTAN / HIDROCLOROTIAZIDA', 'VALSARTAN / HIDROCLOROTIAZIDA', 'TABLETA RECUBIERTA', '160 MG/25 MG', 'ORAL', 1, 30, 2612),
('20002048-6', 'A07AA11', 'VERAPAMILO CLORHIDRATO', 'VERAPAMILO CLORHIDRATO', 'TABLETA RECUBIERTA', '80 MG', 'ORAL', 1, 30, 202),
('37897-4', 'C08DA01', 'VERAPAMILO CLORHIDRATO', 'VERAPAMILO CLORHIDRATO', 'TABLETA RECUBIERTA', '120 MG', 'ORAL', 1, 30, 265),
('19988550-5', 'A10BH02', 'VILDAGLIPTINA', 'VILDAGLIPTINA', 'TABLETA', '50 M', 'ORAL', 1, 30, 2063),
('19998394-4', 'A10BD08', 'VILDAGLIPTINA + METFORMINA', 'VILDAGLIPTINA + METFORMINA', 'TABLETA CUBIERTA CON PELICULA', '50 MG', 'ORAL', 1, 30, 2531);

-- Existentes (misma clave CUMS + concentración): se actualizan con los datos de la plantilla
UPDATE nt_cv_catalogo_medicamentos c
   SET codigo_cum = v.codigo_cum,
       codigo_atc = v.codigo_atc,
       nombre = v.nombre,
       principio_activo = v.principio_activo,
       forma_farmaceutica = v.forma_farmaceutica,
       concentracion = v.concentracion,
       via_administracion = v.via_administracion,
       frec_diaria = v.frec_diaria,
       frec_mensual = v.frec_mensual,
       costo_unitario_referencia = v.costo_unitario_referencia,
       activo = TRUE
  FROM catalogo_med_v2 v
 WHERE (UPPER(REGEXP_REPLACE(COALESCE(c.codigo_cum, ''), '\s', '', 'g')), UPPER(REGEXP_REPLACE(COALESCE(c.concentracion, ''), '\s', '', 'g'))) = (UPPER(REGEXP_REPLACE(COALESCE(v.codigo_cum, ''), '\s', '', 'g')), UPPER(REGEXP_REPLACE(COALESCE(v.concentracion, ''), '\s', '', 'g')));

-- Nuevos: se insertan
INSERT INTO nt_cv_catalogo_medicamentos (codigo_cum, codigo_atc, nombre, principio_activo, forma_farmaceutica, concentracion, via_administracion, frec_diaria, frec_mensual, costo_unitario_referencia, activo)
SELECT v.codigo_cum, v.codigo_atc, v.nombre, v.principio_activo, v.forma_farmaceutica, v.concentracion, v.via_administracion, v.frec_diaria, v.frec_mensual, v.costo_unitario_referencia, TRUE
  FROM catalogo_med_v2 v
 WHERE NOT EXISTS (SELECT 1 FROM nt_cv_catalogo_medicamentos c
                    WHERE (UPPER(REGEXP_REPLACE(COALESCE(c.codigo_cum, ''), '\s', '', 'g')), UPPER(REGEXP_REPLACE(COALESCE(c.concentracion, ''), '\s', '', 'g'))) = (UPPER(REGEXP_REPLACE(COALESCE(v.codigo_cum, ''), '\s', '', 'g')), UPPER(REGEXP_REPLACE(COALESCE(v.concentracion, ''), '\s', '', 'g'))));

-- Medicamentos que no están en la plantilla: inactivos si alguna NT los usa; si no, se borran
UPDATE nt_cv_catalogo_medicamentos c SET activo = FALSE
 WHERE NOT EXISTS (SELECT 1 FROM catalogo_med_v2 v WHERE (UPPER(REGEXP_REPLACE(COALESCE(c.codigo_cum, ''), '\s', '', 'g')), UPPER(REGEXP_REPLACE(COALESCE(c.concentracion, ''), '\s', '', 'g'))) = (UPPER(REGEXP_REPLACE(COALESCE(v.codigo_cum, ''), '\s', '', 'g')), UPPER(REGEXP_REPLACE(COALESCE(v.concentracion, ''), '\s', '', 'g'))))
   AND EXISTS (SELECT 1 FROM nt_cv_medicamentos_nt m WHERE m.id_catalogo = c.id)
   AND c.activo;

DELETE FROM nt_cv_catalogo_medicamentos c
 WHERE NOT EXISTS (SELECT 1 FROM catalogo_med_v2 v WHERE (UPPER(REGEXP_REPLACE(COALESCE(c.codigo_cum, ''), '\s', '', 'g')), UPPER(REGEXP_REPLACE(COALESCE(c.concentracion, ''), '\s', '', 'g'))) = (UPPER(REGEXP_REPLACE(COALESCE(v.codigo_cum, ''), '\s', '', 'g')), UPPER(REGEXP_REPLACE(COALESCE(v.concentracion, ''), '\s', '', 'g'))))
   AND NOT EXISTS (SELECT 1 FROM nt_cv_medicamentos_nt m WHERE m.id_catalogo = c.id);

-- ── Registro en scripts_aplicados (solo si esa tabla existe) ────────────────
DO $$
DECLARE
    col TEXT;
BEGIN
    IF to_regclass('public.scripts_aplicados') IS NOT NULL THEN
        SELECT column_name INTO col
        FROM information_schema.columns
        WHERE table_schema = 'public' AND table_name = 'scripts_aplicados'
          AND column_name IN ('script', 'nombre_script', 'nombre', 'archivo')
        ORDER BY ARRAY_POSITION(ARRAY['script', 'nombre_script', 'nombre', 'archivo'], column_name::text)
        LIMIT 1;
        IF col IS NOT NULL THEN
            EXECUTE format('INSERT INTO scripts_aplicados (%1$I) SELECT $1 '
                           'WHERE NOT EXISTS (SELECT 1 FROM scripts_aplicados WHERE %1$I = $1)', col)
            USING '41_catalogo_medicamentos_v2.sql';
        END IF;
    END IF;
END $$;

COMMIT;

-- Verificación: debe coincidir con la plantilla (91 medicamentos activos; suma de COSTO UNITARIO 628785.8075)
SELECT COUNT(*) AS medicamentos_activos, SUM(costo_unitario_referencia) AS suma_costo_unitario
  FROM nt_cv_catalogo_medicamentos
 WHERE activo;

SELECT activo, COUNT(*) AS medicamentos FROM nt_cv_catalogo_medicamentos GROUP BY 1 ORDER BY 1;
