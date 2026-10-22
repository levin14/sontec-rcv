-- ============================================================================
-- SONTEC-RCV · Seed del catálogo de referencia CUM/IUM (PostgreSQL)
-- Convertido desde el dump MySQL cum_ium_catalogo.sql (21 filas).
-- Alimenta la búsqueda de medicamentos por código CUM/IUM. No recrea la tabla.
-- Ejecutar una vez. Descomenta el TRUNCATE si quieres reemplazar lo existente.
-- ============================================================================

-- TRUNCATE TABLE cum_ium_catalogo RESTART IDENTITY CASCADE;

INSERT INTO cum_ium_catalogo (id, codigo, tipo, nombre_generico, concentracion, forma_farmaceutica, via_administracion, activo) VALUES
(1, '19854321', 'CUM', 'ENALAPRIL', '10 MG', 'TABLETA', 'ORAL', TRUE),
(2, '19854322', 'CUM', 'ENALAPRIL', '20 MG', 'TABLETA', 'ORAL', TRUE),
(3, '19854323', 'CUM', 'LOSARTAN POTASICO', '50 MG', 'TABLETA', 'ORAL', TRUE),
(4, '19854324', 'CUM', 'LOSARTAN POTASICO', '100 MG', 'TABLETA', 'ORAL', TRUE),
(5, '19854325', 'CUM', 'AMLODIPINO', '5 MG', 'TABLETA', 'ORAL', TRUE),
(6, '19854326', 'CUM', 'AMLODIPINO', '10 MG', 'TABLETA', 'ORAL', TRUE),
(7, '19854327', 'CUM', 'HIDROCLOROTIAZIDA', '25 MG', 'TABLETA', 'ORAL', TRUE),
(8, '19854328', 'CUM', 'ATENOLOL', '50 MG', 'TABLETA', 'ORAL', TRUE),
(9, '19854329', 'CUM', 'CARVEDILOL', '6.25 MG', 'TABLETA', 'ORAL', TRUE),
(10, '19854330', 'CUM', 'METOPROLOL TARTRATO', '100 MG', 'TABLETA', 'ORAL', TRUE),
(11, '19854331', 'CUM', 'VALSARTAN', '80 MG', 'TABLETA', 'ORAL', TRUE),
(12, '19927063', 'CUM', 'METFORMINA CLORHIDRATO', '850 MG', 'TABLETA', 'ORAL', TRUE),
(13, '19932854', 'CUM', 'METFORMINA CLORHIDRATO', '500 MG', 'TABLETA', 'ORAL', TRUE),
(14, '38294000', 'CUM', 'INSULINA NPH HUMANA', '100 UI/ML', 'SOLUCION INYECTABLE', 'SUBCUTANEA', TRUE),
(15, '22403000', 'CUM', 'INSULINA LISPRO', '100 UI/ML', 'SOLUCION INYECTABLE', 'SUBCUTANEA', TRUE),
(16, '19854340', 'CUM', 'GLIBENCLAMIDA', '5 MG', 'TABLETA', 'ORAL', TRUE),
(17, '19854341', 'CUM', 'SITAGLIPTINA', '100 MG', 'TABLETA', 'ORAL', TRUE),
(18, '19854350', 'CUM', 'ATORVASTATINA', '20 MG', 'TABLETA', 'ORAL', TRUE),
(19, '19854351', 'CUM', 'ATORVASTATINA', '40 MG', 'TABLETA', 'ORAL', TRUE),
(20, '19854352', 'CUM', 'SIMVASTATINA', '20 MG', 'TABLETA', 'ORAL', TRUE),
(21, '19854360', 'CUM', 'ACIDO ACETILSALICILICO', '100 MG', 'TABLETA', 'ORAL', TRUE)
ON CONFLICT (id) DO NOTHING;

SELECT setval(pg_get_serial_sequence('cum_ium_catalogo', 'id'),
              (SELECT COALESCE(MAX(id), 1) FROM cum_ium_catalogo));

SELECT COUNT(*) AS total_cum, COUNT(*) FILTER (WHERE activo) AS activos FROM cum_ium_catalogo;
