from uuid import uuid4

import pytest
from cryptography.fernet import Fernet, InvalidToken

from conftest import _conexion_admin, _definiciones_tablas, TEST_SCHEMA
from scripts.respaldo import copiar, restaurar


def test_a08_recuperacion_independiente(client, negocio, fecha_futura, sql, tmp_path):
    from test_bloque5 import reserva
    n = negocio["id"]
    client.post("/publico/" + negocio["slug"] + "/agendar", json=reserva(negocio, fecha_futura)).raise_for_status()
    sql("INSERT INTO cita_extras (negocio_id,cita_id,nombre,precio) SELECT negocio_id,id,'Extra',1 FROM citas WHERE negocio_id=%s", (n,))
    sql("INSERT INTO imagenes (negocio_id,tipo,mime,datos) VALUES (%s,'logo','image/png',%s)", (n, b"\x00\xfflogo"))
    destino = "recuperacion_agenda_" + uuid4().hex
    archivo = tmp_path / "copia.aybackup"
    clave = Fernet.generate_key()
    with _conexion_admin() as con, con.cursor() as cur:
        definiciones = _definiciones_tablas(cur)
        con.database = TEST_SCHEMA
        con.rollback()
        total = copiar(con, archivo, clave)
        original = archivo.read_bytes()
        assert negocio["slug"].encode() not in original
        with pytest.raises(ValueError, match="independiente"):
            restaurar(con, archivo, clave)
        cur.execute(f"CREATE DATABASE {destino} CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci")
        try:
            con.database = destino
            cur.execute("SET FOREIGN_KEY_CHECKS=0")
            for sentencia in definiciones:
                cur.execute(sentencia)
            cur.execute("SET FOREIGN_KEY_CHECKS=1")
            with pytest.raises(InvalidToken):
                restaurar(con, archivo, Fernet.generate_key())
            archivo.write_bytes(b"\n".join(original.splitlines()[:-1]))
            with pytest.raises(ValueError, match="incompleta"):
                restaurar(con, archivo, clave)
            archivo.write_bytes(original)
            assert restaurar(con, archivo, clave)["filas"] == total
            with pytest.raises(ValueError, match="vacío"):
                restaurar(con, archivo, clave)
            cur.execute("""SELECT c.cliente_nombre,e.nombre,i.datos FROM citas c JOIN cita_extras e
                ON e.cita_id=c.id JOIN imagenes i ON i.negocio_id=c.negocio_id WHERE c.negocio_id=%s""", (n,))
            assert cur.fetchall() == [("Ana", "Extra", b"\x00\xfflogo")]
        finally:
            cur.execute(f"DROP DATABASE {destino}")


def test_a08_revision_local_detecta_falta_antiguedad_y_truncamiento(tmp_path, monkeypatch):
    import json
    from scripts import respaldo
    clave = Fernet.generate_key()
    cifrado = Fernet(clave)
    monkeypatch.setattr(respaldo.time, "time", lambda: 4_000_000)
    assert respaldo.revisar(tmp_path, clave)["respaldo"] == "fallo"
    for edad in (0, 18 * 3600, 30 * 86400):
        copia = tmp_path / "ensayo.aybackup"
        partes = [["lote", 0, ["version", 4_000_000 - edad]], ["lote", 1, "fin"]]
        copia.write_bytes(b"\n".join(cifrado.encrypt(json.dumps(p).encode()) for p in partes))
        informe = respaldo.revisar(tmp_path, clave)
        assert informe["respaldo"] == ("ok" if not edad else "fallo")
        assert informe["revisar_30_dias"] == int(edad == 30 * 86400)
        assert copia.exists()
    copia.write_bytes(copia.read_bytes().splitlines()[0])
    assert respaldo.revisar(tmp_path, clave)["invalidas"] == 1
