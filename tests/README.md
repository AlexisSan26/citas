# Pruebas de Agenda Ya

## API y MySQL

Usa MySQL 8.4 local y una cuenta con permiso para crear y borrar esquemas de pruebas.
Instala las dependencias con `python -m pip install --require-hashes -r requirements-dev.txt`.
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
ese paso. En cada push, PR y ejecución manual, GitHub Actions configura una
CA efímera, ejecuta la suite con el fixture, aplica todas las migraciones a
una base nueva y repite la suite con ese esquema. Para exigir este resultado
antes de integrar, marca el job `pruebas` como obligatorio en la regla de
protección de `main`.

## JavaScript

```bash
node --test tests/*.mjs
```

## Arranque en modo producción con TLS

Usa un MySQL 8.4 local configurado con TLS. El certificado de servidor debe estar
firmado por una CA de prueba y su nombre o IP debe coincidir con `TEST_DB_HOST`.
Con las variables locales de arriba y la ruta de esa CA, ejecuta:

```bash
TEST_DB_SSL_CA=/ruta/local/ca.pem python -m pytest tests/test_arranque_produccion.py -q
```

La prueba reutiliza el esquema desechable, arranca Uvicorn en loopback en un
puerto libre y comprueba la respuesta HTTP real, la salud de MySQL, CORS y que
Swagger, ReDoc y OpenAPI estén desactivados. Sin `TEST_DB_SSL_CA` este caso se
omite. Para ejecutar toda la suite con el ensayo habilitado, exporta esa variable
y corre `python -m pytest tests/ -q`.

## Navegador

Instala Playwright y Chromium y guarda una copia local de la misma hoja de
Bootstrap que carga el panel.

```bash
python -m playwright install chromium
curl -fsS https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/css/bootstrap.min.css -o /tmp/agenda-bootstrap.min.css
curl -fsS https://cdn.jsdelivr.net/npm/bootstrap-icons@1.11.3/font/bootstrap-icons.min.css -o /tmp/agenda-icons.min.css
python tests/navegador.py --bootstrap-css /tmp/agenda-bootstrap.min.css
```

El recorrido usa la interfaz del repositorio y simula la API. Comprueba la
reserva con variante y extra, la reprogramación, la consulta de disponibilidad
desde la agenda y la cancelación tanto en escritorio como en un teléfono
emulado. Durante el recorrido el navegador sirve los archivos locales y bloquea
el resto del tráfico. La entrega real de notificaciones push requiere pruebas
en dispositivos físicos.

Para probar además la reconfirmación de precios en ambas agendas y el editor
de horarios del superadmin, ejecuta lo siguiente con el mismo MySQL local
de pruebas. El navegador dirige las solicitudes al TestClient de FastAPI y
bloquea conexiones externas. Si guardaste Bootstrap en otra ruta, define
`TEST_BOOTSTRAP_CSS` con la ruta del archivo.

```bash
python -m pytest tests/navegador_api.py -q
```

## Dependencias y avisos

Los archivos `.in` declaran las dependencias directas. Los dos `.txt` incluyen las transitivas y sus hashes para Python 3.12. El archivo de desarrollo incluye Colorama 0.4.6 con el marcador `sys_platform == "win32"` que requiere pytest en Windows. CI comprueba la instalación con hashes y `pip check` en Linux y Windows. Regenerar en un entorno aislado con pip-tools 7.7.0 y revisar el diff de ambos archivos, también en las propuestas de Dependabot.

```bash
for grupo in requirements requirements-dev; do
  pip-compile --allow-unsafe --generate-hashes --strip-extras --no-annotate --no-header --no-emit-index-url --output-file "$grupo.txt" "$grupo.in"
done
python -m pip install --require-hashes -r requirements-dev.txt
python -m pip check
python -m scripts.auditar_dependencias
```

pip-compile filtra según el sistema donde se ejecuta. Si al regenerar en Linux se omite Colorama, conservar su entrada condicionada con los hashes de PyPI verificados y validar ambos sistemas en CI.

La suite verifica que el conjunto de desarrollo incluya producción con versiones idénticas. El último paso de CI ejecuta pip-audit también cada semana. Una excepción aprobada en `docs/excepciones-dependencias.json` usa la clave `paquete==versión identificador` con los campos `motivo` y `vence` (fecha ISO, UTC). Caduca al comenzar esa fecha o cuando aparece una versión corregida. Las dependencias omitidas o una auditoría incompleta bloquean el resultado.

CI contrasta los hashes locales de Coloris y QRCode y las hojas versionadas de Bootstrap e iconos. Chromium comprueba la carga con SRI y CORS simulado. Google real requiere un ensayo autorizado.

## Pages Functions en workerd

Con Node.js 24, ejecutar `npm ci` y `npm run test:workers`. Miniflare ejecuta las Functions y HTMLRewriter en workerd, con datos sintéticos y conexiones externas bloqueadas. Se comprueban el logo Open Graph, los iconos del manifest y el rechazo de respuestas HTTP no satisfactorias sin seguir redirecciones. La prueba también impide introducir `redirect: "error"` en las Functions. Los fetch del navegador conservan sus opciones.

### Controles del bloque 8

Instalar con `python -m pip install --require-hashes -r requirements-dev.txt` y `npm ci`.
Ejecutar `python -m scripts.calidad` y `ruff check --select E9,F63,F7,F82,F811,E401,E402 --output-format=concise .`.
La revisión local de archivos versionados no verifica credenciales en red. Solo registra ruta y tipo.
La lista en `tests/secretos.json` identifica coincidencias revisadas de pruebas, hashes de integridad y ejemplos.
Investigar cada alerta nueva sin imprimir su valor. No regenerar la lista a ciegas. Si se confirma una
credencial, revocarla y retirarla del código. Los hashes de esquema y las librerías vendorizadas se
verifican por separado. Ruff comienza con errores de sintaxis, nombres, flujo e importaciones.

El recorrido M28 de `tests/navegador_api.py` ejecuta axe-core en registro, reserva y panel con Chromium
a 360 y 1440 px. La base de violaciones permitidas es cero. Complementar con teclado y lector de pantalla
en teléfono real, recorriendo los campos, los días cerrados y el resumen antes de confirmar.

### B10 · Primera carga y visita repetida

Ejecutar `python tests/medir_panel.py` desde la raíz con Chromium de Playwright. Para comparar otra revisión, usar el mismo script desde la raíz de esa copia. Sirve únicamente `web/` en loopback. La política del servidor bloquea recursos externos. Cada una de las tres muestras abre un contexto móvil limpio de 360 × 800, entra dos veces al panel sin sesión y calcula la mediana por columna. La caché conserva una hora los archivos locales y vuelve a pedir el HTML. Se simulan 80 ms de latencia y 4 Mbps de descarga. Se cuenta el cuerpo gzip del documento y de los JS y CSS locales transferidos. Se excluyen cabeceras, fuentes, imágenes, terceros, API y service worker.

| Chromium 158 local | Solicitudes | Bytes gzip | Carga hasta load |
| --- | ---: | ---: | ---: |
| Antes, fría | 34 | 91 555 | 800 ms |
| Después, fría | 32 | 79 659 | 855 ms |
| Antes, caliente | 1 | 7 718 | 294 ms |
| Después, caliente | 1 | 7 692 | 241 ms |

Al aplazar los dos scripts se ahorraron 11 896 bytes en frío. La mediana de tiempo en frío subió 55 ms en esta corrida. Tres muestras en un entorno compartido no demuestran una mejora de velocidad. El primer uso del QR o de Apariencia requiere descargar su biblioteca. El recorrido de navegador verifica que cada una se solicite una sola vez y que el enlace se pueda copiar. Medir con dispositivos y redes reales antes de proponer una compilación.
