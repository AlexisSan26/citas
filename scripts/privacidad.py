"""Operación manual local al operador. Nunca se ejecuta al vencer ni desde la API."""
import argparse
import csv
from datetime import datetime, timezone
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import re
from uuid import uuid4
from zipfile import ZipFile, ZIP_DEFLATED

from disponibilidad import ahora_mx
from esquema import verificar
from scripts.respaldo import conectar
from suscripciones import sumar_meses
from zonas import local


def datos(cur, negocio, alcance, ids):
    cur.execute("""SELECT id,nombre,slug,whatsapp,direccion,zona_horaria,vence_el,plan,activo
                   FROM negocios WHERE id=%s FOR UPDATE""", (negocio,))
    n = cur.fetchone()
    if not n or alcance not in ("cliente", "historial", "negocio"):
        raise ValueError("Revisar negocio y alcance")
    filtro, args = "negocio_id=%s", [negocio]
    if alcance == "cliente":
        if not ids or len(ids) != len(set(ids)):
            raise ValueError("Especificar las citas verificadas")
        filtro += " AND id IN (" + ",".join(["%s"] * len(ids)) + ")"
        args.extend(ids)
    elif ids:
        raise ValueError("No mezclar alcances")
    if alcance == "historial":
        filtro += " AND fecha<=%s"
        args.append(sumar_meses(local(ahora_mx(), n["zona_horaria"]).date(), -24))
    cur.execute("""SELECT id,cliente_nombre,cliente_telefono,fecha,hora_inicio,hora_fin,estado,
                          servicio_nombre,prestador_nombre,precio,servicio_id,prestador_id
                   FROM citas WHERE """ + filtro + " ORDER BY id FOR UPDATE", args)
    citas = cur.fetchall()
    if alcance == "cliente" and (len(citas) != len(ids) or len({(c["cliente_nombre"], c["cliente_telefono"])
                                                             for c in citas}) != 1):
        raise ValueError("Las citas no pertenecen al mismo cliente y negocio")
    resultado = {"citas": citas}
    for tabla, columnas in (("cita_extras", "cita_id,nombre,precio,duracion_min"),
                            ("movimientos_cita", "cita_id,fecha_anterior,hora_anterior,fecha_nueva,hora_nueva,origen")):
        cur.execute(f"""SELECT {columnas} FROM {tabla} WHERE negocio_id=%s
                        AND cita_id IN (SELECT id FROM citas WHERE {filtro}) ORDER BY id FOR UPDATE""",
                    [negocio, *args])
        resultado[tabla] = cur.fetchall()
    if alcance == "negocio":
        resultado["negocio"] = [{k: v for k, v in n.items() if k != "activo"}]
        for tabla, campos, orden in [
                ("usuarios", "id,email,rol", "id"), ("prestadores", "id,nombre,activo", "id"),
                ("servicios", "id,padre_id,nombre,precio,duracion_min,activo", "id"),
                ("prestador_servicios", "prestador_id,servicio_id", "prestador_id,servicio_id"),
                ("servicio_extras", "id,servicio_id,nombre,precio,duracion_min,activo", "id"),
                ("telefonos_bloqueados", "telefono,motivo", "id"),
                ("cobros", "nivel,importe,meses,desde,hasta,fecha_pago,metodo", "id")]:
            cur.execute(f"SELECT {campos} FROM {tabla} WHERE negocio_id=%s ORDER BY {orden} FOR UPDATE", (negocio,))
            resultado[tabla] = cur.fetchall()
        for tabla in ("horarios", "bloqueos"):
            cur.execute(f"""SELECT h.* FROM {tabla} h JOIN prestadores p ON p.id=h.prestador_id
                            WHERE p.negocio_id=%s ORDER BY h.id FOR UPDATE""", (negocio,))
            resultado[tabla] = cur.fetchall()
    # Las imágenes y restricciones no se entregan al cliente. Incluir su estado
    # en la revisión para que un cambio invalide la autorización pendiente.
    if alcance == "negocio":
        cur.execute("SELECT tipo,SHA2(datos,256) AS huella FROM imagenes WHERE negocio_id=%s ORDER BY tipo FOR UPDATE",
                    (negocio,))
        n["imagenes"] = cur.fetchall()
    elif alcance == "cliente":
        cur.execute("SELECT id,motivo FROM telefonos_bloqueados WHERE negocio_id=%s AND telefono=%s FOR UPDATE",
                    (negocio, citas[0]["cliente_telefono"]))
        n["bloqueo"] = cur.fetchone()
    return n, resultado


def celda(valor):
    texto = "" if valor is None else str(valor)
    return "'" + texto if texto.lstrip().startswith(("=", "+", "-", "@")) or texto.startswith(("\t", "\r", "\n")) else texto


def exportar(archivo, contenido, registros):
    with archivo.open("xb") as salida, ZipFile(salida, "w", ZIP_DEFLATED) as zipfile:
        zipfile.writestr("datos.json", contenido)
        for nombre, filas in registros.items():
            if not filas:
                continue
            tabla = io.StringIO(newline="")
            csv_salida = csv.writer(tabla)
            csv_salida.writerow(filas[0].keys())
            csv_salida.writerows([celda(v) for v in fila.values()] for fila in filas)
            zipfile.writestr(nombre + ".csv", tabla.getvalue().encode("utf-8-sig"))


def suprimir(cur, n, alcance, citas):
    negocio = n["id"]
    if any(c["estado"] == "activa" for c in citas):
        raise ValueError("Resolver las citas activas antes de la supresión")
    if alcance == "negocio" and n["activo"]:
        raise ValueError("La cuenta debe estar bloqueada")
    for c in citas:
        cur.execute("DELETE FROM cita_extras WHERE negocio_id=%s AND cita_id=%s", (negocio, c["id"]))
        # Movimientos e intentos se eliminan por las claves foráneas de la cita.
        cur.execute("DELETE FROM citas WHERE negocio_id=%s AND id=%s", (negocio, c["id"]))
    if alcance == "cliente":
        telefono = citas[0]["cliente_telefono"]
        cur.execute("""DELETE FROM telefonos_bloqueados WHERE negocio_id=%s AND telefono=%s
                       AND NOT EXISTS (SELECT 1 FROM citas WHERE negocio_id=%s AND cliente_telefono=%s)""",
                    (negocio, telefono, negocio, telefono))
    if alcance != "negocio":
        return
    for tabla in ["telefonos_bloqueados", "imagenes", "prestador_servicios", "prestadores",
                  "servicio_extras", "usuarios", "primeras_reservas"]:
        cur.execute(f"DELETE FROM {tabla} WHERE negocio_id=%s", (negocio,))
    cur.execute("DELETE FROM servicios WHERE negocio_id=%s AND padre_id IS NOT NULL", (negocio,))
    cur.execute("DELETE FROM servicios WHERE negocio_id=%s", (negocio,))
    # Conservar el historial contable y no reasignar lugares de fundador.
    cur.execute("""UPDATE negocios SET nombre='Baja',slug=%s,whatsapp=NULL,logo_url=NULL,portada_url=NULL,
                   mensaje_bienvenida=NULL,instagram=NULL,direccion=NULL,publicado=0,vence_el=NULL
                   WHERE id=%s AND activo=0""", ("baja-" + uuid4().hex, negocio))
    cur.execute("UPDATE fundadores SET perdido=1 WHERE negocio_id=%s", (negocio,))


def tramitar(con, carpeta, folio, negocio, alcance, ids=(), *, verificado=False, aprobacion=None, entregado=False):
    if not verificado or not re.fullmatch(r"[A-Za-z0-9_-]{4,48}", folio):
        raise ValueError("Verificar identidad y folio")
    if carpeta.stat().st_mode & 0o077:
        raise ValueError("El directorio debe ser privado")
    archivo = carpeta / (folio + ".zip")
    registro = carpeta / (folio + ".jsonl")
    con.start_transaction(isolation_level="SERIALIZABLE")
    try:
        with con.cursor(dictionary=True) as cur:
            n, filas = datos(cur, negocio, alcance, ids)
            contenido = json.dumps(filas, ensure_ascii=False, default=str, sort_keys=True).encode()
            control = json.dumps([folio, negocio, alcance, n.get("imagenes"), n.get("bloqueo")], sort_keys=True)
            resumen = sha256(control.encode() + contenido).hexdigest()
            caso = dict(folio=folio, negocio=negocio, alcance=alcance, huella=resumen, citas=len(filas["citas"]))
            def anotar(estado, modo="a"):
                with registro.open(modo, encoding="utf8") as f:
                    f.write(json.dumps(dict(caso, estado=estado, utc=datetime.now(timezone.utc).isoformat())) + "\n")
                    f.flush()
                    os.fsync(f.fileno())
            if aprobacion is None:
                if registro.exists():
                    raise ValueError("Folio ya utilizado")
                exportar(archivo, contenido, filas)
                anotar("exportado", "x")
                con.rollback()
                return caso
            anterior = json.loads(registro.read_text(encoding="utf8").splitlines()[-1])
            if (not entregado or aprobacion != resumen or anterior["estado"] != "exportado"
                    or any(anterior[k] != v for k, v in caso.items())):
                raise ValueError("Falta entrega, aprobación o cambió el caso")
            with ZipFile(archivo) as z:
                if z.read("datos.json") != contenido:
                    raise ValueError("Exportación distinta")
            suprimir(cur, n, alcance, filas["citas"])
            anotar("aprobado, verificar resultado")
            con.commit()
            anotar("supresión confirmada")
            return caso
    except Exception:
        con.rollback()
        raise


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("base")
    p.add_argument("directorio", type=Path)
    p.add_argument("folio")
    p.add_argument("negocio", type=int)
    p.add_argument("alcance", choices=["cliente", "negocio", "historial"])
    p.add_argument("--cita", type=int, action="append", default=[])
    p.add_argument("--identidad-verificada", action="store_true", required=True)
    p.add_argument("--entrega-confirmada", action="store_true")
    p.add_argument("--aprobar-supresion")
    a = p.parse_args()
    os.umask(0o077)
    try:
        with conectar("PRIVACIDAD", a.base) as con:
            verificar(con)
            con.rollback()
            print(json.dumps(tramitar(con, a.directorio, a.folio, a.negocio, a.alcance, a.cita,
                                      verificado=a.identidad_verificada, aprobacion=a.aprobar_supresion,
                                      entregado=a.entrega_confirmada)))
    except Exception:
        raise SystemExit("Operación no confirmada. Revisar el expediente y la base antes de volver a actuar.") from None
