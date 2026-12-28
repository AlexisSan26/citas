"""
Avisos push al celular del dueño (Web Push con llaves VAPID).

Se llama DESPUÉS de guardar la cita, en segundo plano: si el aviso falla, la cita ya
quedó guardada y el cliente no se entera. Nunca lanza excepciones.

Variables de entorno (en Render y en tu .env). Si faltan, los avisos quedan apagados:
  VAPID_PUBLIC_KEY   llave pública  (la usa el navegador para suscribirse)
  VAPID_PRIVATE_KEY  llave privada  (firma los avisos; no se comparte)
  VAPID_SUBJECT      mailto:tu@correo.com  (Apple lo exige para aceptar los avisos)
Se generan una sola vez con: python generar_vapid.py
"""
import os
import json
import logging
import requests
from models import validar_endpoint_push
from pywebpush import webpush, WebPushException
from database import conectar_bd, cerrar_recursos
from disponibilidad import ahora_mx
from zonas import CENTRO, local

logger = logging.getLogger(__name__)

DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]


def clave_publica() -> str | None:
    return os.getenv("VAPID_PUBLIC_KEY") or None


def _configurado() -> bool:
    return bool(os.getenv("VAPID_PUBLIC_KEY") and os.getenv("VAPID_PRIVATE_KEY"))


def _asunto() -> str:
    """Correo de contacto para los servicios de avisos. Debe empezar con mailto: (si falta, se agrega)."""
    asunto = (os.getenv("VAPID_SUBJECT") or "mailto:admin@example.com").strip()
    return asunto if asunto.startswith(("mailto:", "https:")) else f"mailto:{asunto}"


def _hora12(td) -> str:
    minutos = int(td.total_seconds() // 60)
    h, m = divmod(minutos, 60)
    return f"{(h % 12) or 12}:{m:02d} {'am' if h < 12 else 'pm'}"


def _cuando(fecha, hora_inicio, zona=CENTRO) -> str:
    hoy = local(ahora_mx(), zona).date()
    if fecha == hoy:
        dia = "hoy"
    elif (fecha - hoy).days == 1:
        dia = "mañana"
    else:
        dia = f"{DIAS[fecha.weekday()]} {fecha.day} {MESES[fecha.month - 1]}"
    return f"{dia}, {_hora12(hora_inicio)}"


def _detalle(cita: dict) -> str:
    nombres = [cita["servicio"], *(extra["nombre"] for extra in cita.get("extras", []))]
    texto = " + ".join(nombres)
    # Dejar espacio para las horas y el cifrado incluso con 20 extras y emojis.
    datos = texto.encode("utf-8")
    return texto if len(datos) <= 3000 else datos[:2997].decode("utf-8", errors="ignore") + "…"


def avisar_nueva_cita(negocio_id: int, cita: dict):
    """Aviso de «cita nueva» para todos los dispositivos del negocio."""
    avisar_negocio(
        negocio_id,
        titulo="Nueva cita",
        cuerpo=f"{_cuando(cita['fecha'], cita['hora_inicio'], cita.get('zona_horaria', CENTRO))} · {_detalle(cita)}",
        url=f"/{cita['slug']}",
    )


def avisar_cita_cancelada(negocio_id: int, cita: dict):
    """Aviso de «cita cancelada» (cuando es el cliente quien cancela)."""
    avisar_negocio(
        negocio_id,
        titulo="Cita cancelada",
        cuerpo=f"Era {_cuando(cita['fecha'], cita['hora_inicio'], cita.get('zona_horaria', CENTRO))} · {_detalle(cita)}",
        url=f"/{cita['slug']}",
    )


def avisar_cita_reprogramada(negocio_id: int, cita: dict, antes: tuple):
    """Aviso de «cita reprogramada». `antes` es (fecha, hora_inicio) de la cita antes del cambio."""
    avisar_negocio(
        negocio_id,
        titulo="Cita reprogramada",
        cuerpo=(f"De {_cuando(*antes, cita.get('zona_horaria', CENTRO))} "
                f"a {_cuando(cita['fecha'], cita['hora_inicio'], cita.get('zona_horaria', CENTRO))} · {_detalle(cita)}"),
        url=f"/{cita['slug']}",
    )


def _suscripciones(negocio_id: int) -> list:
    """Lee los dispositivos del negocio y suelta la conexión de inmediato."""
    conexion = conectar_bd()
    cursor = None
    try:
        cursor = conexion.cursor(dictionary=True)
        cursor.execute("""
            SELECT s.id, s.endpoint, s.p256dh, s.auth
            FROM push_suscripciones s
            JOIN usuarios u ON u.id = s.usuario_id AND u.negocio_id = s.negocio_id
            JOIN negocios n ON n.id = s.negocio_id
            WHERE s.negocio_id = %s AND u.activo = 1 AND u.rol = 'dueno' AND n.activo = 1
              AND (n.vence_el IS NULL OR n.vence_el >= CURRENT_DATE)
        """, (negocio_id,))
        return cursor.fetchall()
    finally:
        cerrar_recursos(cursor, conexion)


def _borrar_suscripciones(ids: list):
    """Quita los dispositivos caducados con una conexión nueva y breve."""
    conexion = conectar_bd()
    cursor = None
    try:
        cursor = conexion.cursor()
        cursor.execute(f"DELETE FROM push_suscripciones WHERE id IN ({','.join(['%s'] * len(ids))})", ids)
        conexion.commit()
    finally:
        cerrar_recursos(cursor, conexion)


class _TransportePush:
    """También comprueba los endpoints históricos justo antes de enviar."""
    @staticmethod
    def post(url, **kwargs):
        return requests.post(validar_endpoint_push(url), allow_redirects=False, **kwargs)


def avisar_negocio(negocio_id: int, titulo: str, cuerpo: str, url: str = "/negocio"):
    if not _configurado():
        return
    try:
        dispositivos = _suscripciones(negocio_id)
        if not dispositivos:
            return

        mensaje = json.dumps({"titulo": titulo, "cuerpo": cuerpo, "url": url}, ensure_ascii=False)
        caducadas = []
        for d in dispositivos:
            try:
                webpush(
                    subscription_info={"endpoint": d["endpoint"], "keys": {"p256dh": d["p256dh"], "auth": d["auth"]}},
                    data=mensaje,
                    requests_session=_TransportePush(),
                    vapid_private_key=os.getenv("VAPID_PRIVATE_KEY"),
                    # Diccionario nuevo en cada envío: pywebpush le agrega campos y no se puede reusar
                    vapid_claims={"sub": _asunto()},
                    ttl=86400,                      # si el celular está apagado, el aviso espera hasta 1 día
                    headers={"Urgency": "high"},    # que Android lo entregue aunque esté en reposo
                    timeout=10,
                )
            except WebPushException as e:
                codigo = getattr(e.response, "status_code", None)
                if codigo in (404, 410):            # el dueño quitó el permiso o desinstaló: ya no sirve
                    caducadas.append(d["id"])
                else:
                    logger.warning("Aviso push rechazado (negocio %s, código %s)", negocio_id, codigo)
            except Exception:
                # Una excepción de transporte puede incluir la URL privada completa.
                logger.warning("Error al enviar aviso push (negocio %s)", negocio_id)

        if caducadas:
            _borrar_suscripciones(caducadas)
    except Exception:
        logger.exception("Error en avisos push (negocio %s)", negocio_id)