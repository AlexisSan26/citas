import os
import re
import logging
from contextlib import asynccontextmanager
from time import perf_counter, time
from urllib.parse import urlsplit
from uuid import uuid4
from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.routing import Match
from mysql.connector.errors import PoolError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from dotenv import load_dotenv
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

from auth import register_auth_routes, register_google_route, register_yo_route, limiter, limite_general
from cotizaciones import validar_configuracion_cotizaciones
from database import conectar_bd
from esquema import VERSION, verificar_arranque
from routers import publico, panel, admin, registro, recuperacion

load_dotenv()

ENV = os.getenv("ENV", "production")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)


@asynccontextmanager
async def preparar_api(app):
    if "*" in os.getenv("FORWARDED_ALLOW_IPS", "").split(","):
        logging.getLogger("seguridad").warning("Proxy sin restricción de origen. Revisar FORWARDED_ALLOW_IPS.")
    if ENV != "development":
        validar_configuracion_cotizaciones()
        with conectar_bd() as conexion:
            evidencia = verificar_arranque(conexion)
        app.state.version_detectada = evidencia["version"]
        logging.getLogger("esquema").info("Esquema verificado %s", evidencia)
    yield


app = FastAPI(
    lifespan=preparar_api,
    dependencies=[Depends(limite_general)],
    title="Citas SaaS API",
    docs_url="/docs" if ENV == "development" else None,
    redoc_url="/redoc" if ENV == "development" else None,
    openapi_url="/openapi.json" if ENV == "development" else None,
)

app.state.limiter = limiter


@app.exception_handler(RateLimitExceeded)
def limite_intentos(request: Request, exc: RateLimitExceeded):
    respuesta = _rate_limit_exceeded_handler(request, exc)
    if request.url.path.startswith("/publico/"):
        diario = exc.limit.limit.get_expiry() == 86400
        respuesta.headers["X-Codigo-Reserva"] = "LIMITE_DIARIO" if diario else "LIMITE_INTENTOS"
    return respuesta


@app.exception_handler(RequestValidationError)
async def errores_de_entrada(request: Request, exc: RequestValidationError):
    # "input" puede contener todo el cuerpo, incluso al faltar un solo campo.
    detalle = [{k: error[k] for k in ("loc", "msg", "type")} for error in exc.errors()]
    return JSONResponse(status_code=422, content={"detail": detalle})


class _RedactarTokenAccessLog(logging.Filter):
    """Evita que Uvicorn registre tokens bearer incluidos en la URL."""
    def filter(self, record: logging.LogRecord) -> bool:
        args = record.args
        if isinstance(args, tuple) and len(args) >= 3 and isinstance(args[2], str):
            ruta = args[2]
            ruta = re.sub(r"(/cita/)[^/?#\s]+", r"\1[TOKEN]", ruta)
            ruta = re.sub(r"([?&](?:t|cotizacion)=)[^&\s]+", r"\1[TOKEN]", ruta)
            record.args = (*args[:2], ruta, *args[3:])
        return True


# Uvicorn registra método y URL mediante este logger antes de que Render
# recoja la salida estándar. Se redactan tokens de cita y de cotización.
logging.getLogger("uvicorn.access").addFilter(_RedactarTokenAccessLog())


def _ruta_segura_para_log(path: str) -> str:
    """Oculta credenciales bearer incluidas en las rutas públicas de citas."""
    segmentos = path.split("/")
    if len(segmentos) > 2 and segmentos[1] == "cita" and segmentos[2]:
        segmentos[2] = "[TOKEN]"
    return "/".join(segmentos)


@app.exception_handler(PoolError)
def manejar_pool_agotado(request: Request, exc: PoolError):
    """Responde con indisponibilidad temporal sin registrar tokens de acceso."""
    ruta = _ruta_segura_para_log(request.url.path)
    logging.getLogger("database").warning("Pool MySQL agotado al atender %s %s", request.method, ruta)
    return JSONResponse(
        status_code=503,
        content={"detail": "Servicio temporalmente saturado. Intenta de nuevo en unos segundos."},
        headers={"Retry-After": "2"},
    )


MAX_CUERPO = 64 * 1024
RUTAS_IMAGEN = {"/panel/imagen/logo", "/panel/imagen/portada"}


class LimiteCuerpo:
    """Acota la entrada antes de que FastAPI analice JSON o cree archivos temporales."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        limite = MAX_CUERPO
        if scope["method"] == "PUT" and scope["path"] in RUTAS_IMAGEN:
            limite += panel.MAX_IMAGEN  # El margen cubre los campos y separadores multipart.
        rechazo = JSONResponse({"detail": "El cuerpo de la solicitud es demasiado grande."}, status_code=413)
        for nombre, valor in scope["headers"]:
            if nombre == b"content-length":
                if not valor.isdigit():
                    return await JSONResponse({"detail": "Longitud inválida."}, status_code=400)(scope, receive, send)
                longitud = valor.lstrip(b"0") or b"0"
                if len(longitud) > len(str(limite)) or int(longitud) > limite:
                    return await rechazo(scope, receive, send)

        # No confiar en Content-Length. Contar también peticiones fragmentadas sin cabecera.
        cuerpo = bytearray()
        while True:
            mensaje = await receive()
            if mensaje["type"] == "http.disconnect":
                return
            parte = mensaje.get("body", b"")
            if len(cuerpo) + len(parte) > limite:
                return await rechazo(scope, receive, send)
            cuerpo.extend(parte)
            if not mensaje.get("more_body", False):
                break

        async def recibir():
            nonlocal cuerpo
            if cuerpo is None:
                return await receive()
            datos, cuerpo = bytes(cuerpo), None
            return {"type": "http.request", "body": datos, "more_body": False}

        await self.app(scope, recibir, send)


app.add_middleware(LimiteCuerpo)


def _origenes_cors(config: str, entorno: str) -> list[str]:
    origenes = []
    esquemas = ("https", "http") if entorno == "development" else ("https",)
    for valor in config.split(","):
        if not valor.strip():
            continue
        origen = valor.strip().removesuffix("/")
        url = urlsplit(origen)
        if (url.scheme not in esquemas or not url.hostname or url.username is not None
                or "*" in origen or "\\" in origen or any(c.isspace() for c in origen)
                or origen != f"{url.scheme}://{url.netloc}" or url.port == 0):
            raise RuntimeError("ALLOWED_ORIGINS requiere orígenes exactos y HTTPS fuera de desarrollo.")
        origenes.append(origen)
    return origenes


ALLOWED_ORIGINS = _origenes_cors(os.getenv("ALLOWED_ORIGINS", ""), ENV)
if ENV == "development":
    ALLOWED_ORIGINS += ["http://localhost:63342", "http://127.0.0.1:63342", "http://localhost:5500", "http://127.0.0.1:5500"]

# Solo en desarrollo: permite abrir el frontend desde el teléfono por la IP de la red local
LAN_ORIGIN_REGEX = r"http://(192\.168|10|172\.(1[6-9]|2\d|3[01]))(\.\d{1,3}){2,3}:\d+" if ENV == "development" else None

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_origin_regex=LAN_ORIGIN_REGEX,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
    expose_headers=["X-Volumen-Reservas", "X-Request-ID", "X-Codigo-Reserva", "Retry-After"],
)
app.add_middleware(GZipMiddleware, minimum_size=1000)



@app.middleware("http")
async def agregar_cabeceras_seguridad(request: Request, call_next):
    """Cabeceras defensivas para todas las respuestas de la API, incluso errores."""
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    if request.url.scheme == "https":
        response.headers.setdefault("Strict-Transport-Security", "max-age=300")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    # Incluye login, registro, cotizaciones y reservas que emiten credenciales.
    # Se conserva el caché de recursos públicos como logos e iconos.
    if (request.method not in {"GET", "HEAD", "OPTIONS"}
            or request.url.path.startswith(("/cita/", "/panel/", "/admin/", "/yo"))
            or "authorization" in request.headers):
        response.headers["Cache-Control"] = "no-store, private"
        response.headers["Pragma"] = "no-cache"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Robots-Tag"] = "noindex, nofollow, noarchive"
    return response

@app.middleware("http")
async def registrar_peticion(request: Request, call_next):
    """Correlación y latencia de respuesta sin registrar URLs ni valores de entrada."""
    inicio = perf_counter()
    request_id = uuid4().hex
    estado = 500
    try:
        respuesta = await call_next(request)
        estado = respuesta.status_code
        respuesta.headers["X-Request-ID"] = request_id
        return respuesta
    finally:
        ruta = getattr(request.scope.get("route"), "path", None) or "sin_ruta"
        operador = getattr(request.state, "operador", None)
        if operador or ruta.startswith("/admin/"):
            logging.getLogger("seguridad").info(
                "operador=%s negocio=%s metodo=%s ruta=%s estado=%s request_id=%s",
                operador, request.path_params.get("id_negocio", getattr(request.state, "negocio_creado", None)),
                request.method, ruta, estado, request_id)
        if estado == 429 and ruta == "sin_ruta":
            # SlowAPI puede rechazar antes del enrutamiento. Nunca usar la URL real.
            for candidata in app.routes:
                if candidata.matches(request.scope)[0] == Match.FULL:
                    ruta = getattr(candidata, "path", None) or "sin_ruta"
                    break
        if estado == 429:
            logging.getLogger("limites").warning("rechazo_429 ruta=%s metodo=%s", ruta, request.method)
        logging.getLogger("api").info(
            "request_id=%s ruta=%s estado=%s duracion_ms=%.1f metodo=%s instante=%d",
            request_id, ruta, estado, (perf_counter() - inicio) * 1000, request.method, time(),
        )


# ─── Registro de rutas ────────────────────────────────────────────────────────
register_auth_routes(app)
register_google_route(app)
register_yo_route(app)

app.include_router(publico.router)
app.include_router(panel.router)
app.include_router(admin.router)
app.include_router(registro.router)
app.include_router(recuperacion.router)


# ─── Endpoints base ───────────────────────────────────────────────────────────
@app.get("/")
def inicio():
    return {"mensaje": "API del Sistema de Citas funcionando"}


@app.get("/salud")
def salud(response: Response):
    """Health check de API y conectividad MySQL sin exponer métricas comerciales."""
    conn = None
    cursor = None
    try:
        conn = conectar_bd()
        cursor = conn.cursor()
        cursor.execute("SELECT 1")
        cursor.fetchone()
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Esquema-Requerido"] = f"{VERSION:03}"
        response.headers["X-Esquema-Inicio"] = getattr(app.state, "version_detectada", None) or "desconocido"
        commit = os.getenv("RENDER_GIT_COMMIT", "")
        if re.fullmatch("[0-9a-f]{40}", commit):
            response.headers["X-Revision"] = commit
        return {"estado": "ok"}
    except Exception:
        logging.getLogger("salud").exception("Fallo al consultar la base de datos")
        raise HTTPException(status_code=503, detail="Servicio temporalmente no disponible",
                            headers={"X-Salud-Dependencia": "bd", "Cache-Control": "no-store"})
    finally:
        # Un fallo al cerrar el cursor no debe impedir devolver la conexión al pool.
        if cursor is not None:
            try:
                cursor.close()
            except Exception:
                logging.getLogger("salud").exception("No se pudo cerrar el cursor del health check")
        if conn is not None:
            try:
                conn.close()
            except Exception:
                logging.getLogger("salud").exception("No se pudo devolver la conexión del health check al pool")
