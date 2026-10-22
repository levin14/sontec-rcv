-- ============================================================================
-- SONTEC-RCV · Alta del prestador requerido por el archivo de población
-- ----------------------------------------------------------------------------
-- El archivo "plantilla_susceptible (4).xlsx" usa el prestador 522240091401.
-- La validación de cargue exige que ese CODHABILITA exista en 'prestadores'
-- y que su NIT y razón social coincidan; además el Departamento/Municipio se
-- validan contra prestadores ∪ base_pob_suceptible.
-- Ejecuta esto si el prestador aún no existe.
-- ============================================================================

-- 1) ¿Ya existe?
SELECT id, codigo_habilitacion, nit, razon_social, departamento, municipio, activo
  FROM prestadores
 WHERE TRIM(codigo_habilitacion) = '522240091401';

-- 2) Insertarlo solo si no existe (datos tomados del propio archivo)
INSERT INTO prestadores (codigo_habilitacion, nit, razon_social, tipo,
                         departamento, municipio, activo)
SELECT '522240091401', '814006607',
       'CENTRO DE SALUD CUASPUD-CARLOSAMA EMPRESA SOCIAL DEL ESTADO', 'IPS',
       'NARIÑO', 'CUASPUD', TRUE
WHERE NOT EXISTS (
    SELECT 1 FROM prestadores WHERE TRIM(codigo_habilitacion) = '522240091401'
);

-- 3) Verificación final
SELECT codigo_habilitacion, nit, razon_social, departamento, municipio, activo
  FROM prestadores WHERE TRIM(codigo_habilitacion) = '522240091401';
