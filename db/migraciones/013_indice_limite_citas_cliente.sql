-- Agenda Ya — migración 013
-- Acelera el límite de citas próximas por WhatsApp y negocio.
-- Ejecutar una sola vez después de 012.
--
-- La consulta filtra primero por negocio, teléfono y estado, y luego por
-- fecha/hora. El índice evita recorrer citas del mismo teléfono en otros
-- negocios y permite buscar el rango temporal sin aplicar TIMESTAMP() a
-- las columnas indexadas.

ALTER TABLE citas
  ADD KEY idx_citas_negocio_telefono_estado_fecha_hora
    (negocio_id, cliente_telefono, estado, fecha, hora_inicio);
