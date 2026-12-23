# Pruebas de Agenda Ya

## API y MySQL

Usa MySQL 8 local y una cuenta con permiso para crear y borrar esquemas de pruebas.
Instala las dependencias con `python -m pip install -r requirements-dev.txt`.
Puedes configurar la conexión local en `.env` o con variables de entorno.

```dotenv
TEST_DB_HOST=127.0.0.1
TEST_DB_PORT=3306
TEST_DB_USER=root
TEST_DB_PASSWORD=tu_password_local
```

```bash
python -m pytest tests/ -q
```

La suite crea un esquema con nombre único `citas_test_*` a partir de
`tests/fixtures/esquema_mysql.sql`, inserta datos sintéticos y lo borra al
terminar. El archivo contiene las definiciones finales de tablas. Actualízalo
cuando cambie el esquema. Para conservar el esquema de una corrida, establece
`KEEP_TEST_DB=1` y asigna un nombre libre en `TEST_DB_NAME`. La suite rechaza
hosts externos y nombres que no correspondan a esquemas de prueba.

`TEST_SOURCE_SCHEMA` permite copiar las definiciones de un esquema de referencia
existente en el mismo MySQL local. GitHub Actions usa esta opción para verificar
la estructura generada por su paso habitual de migraciones en el servicio MySQL
desechable del workflow. La suite copia solo las definiciones de tablas, incluidas
sus llaves foráneas y restricciones. El flujo local predeterminado prescinde de
ese paso.

## JavaScript

```bash
node --test tests/*.mjs
```

## Navegador

Instala Playwright y Chromium y guarda una copia local de la misma hoja de
Bootstrap que carga el panel.

```bash
python -m pip install playwright
python -m playwright install chromium
curl -fsS https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/css/bootstrap.min.css -o /tmp/agenda-bootstrap.min.css
python tests/navegador.py --bootstrap-css /tmp/agenda-bootstrap.min.css
```

El recorrido usa la interfaz del repositorio y simula la API. Comprueba la
reserva con variante y extra, la reprogramación, la consulta de disponibilidad
desde la agenda y la cancelación tanto en escritorio como en un teléfono
emulado. Durante el recorrido el navegador sirve los archivos locales y bloquea
el resto del tráfico. La entrega real de notificaciones push requiere pruebas
en dispositivos físicos.
