# Tests del sistema de citas

Corren contra tu **MySQL local** (nunca contra Aiven: si el host es de Aiven, se niegan a correr).

## Una sola vez
1. En tu MySQL local (Workbench) ejecuta `db/fase1_citas.sql` y luego las migraciones de `db/migraciones/` en orden.
2. Instala las dependencias de pruebas:
   ```
   pip install -r requirements-dev.txt
   ```
3. Agrega a tu `.env` los datos del MySQL local (no cambian los de Aiven que usa la app):
   ```
   TEST_DB_HOST=localhost
   TEST_DB_PORT=3306
   TEST_DB_USER=root
   TEST_DB_PASSWORD=tu_password_local
   ```

## Correr
```
pytest tests/ -v
```
Se crea el schema `citas_test` con la estructura de `citas` (sin datos), cada test arma su propio
negocio de prueba y al final se borra. Para revisarlo en Workbench después: `KEEP_TEST_DB=1 pytest tests/ -v`
(en PowerShell: `$env:KEEP_TEST_DB=1; pytest tests/ -v`).

## Si un test de concurrencia falla
Significa que dos clientes pudieron reservar horas que se enciman. Es el bug más grave del sistema:
corrígelo antes de cualquier otra cosa.
