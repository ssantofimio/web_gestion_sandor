UPDATE nbkbkizx_sandor.slc_procesos p
SET p.estado_proceso = CASE
    WHEN p.estado_documento = 'signed' THEN 'Contrato Firmado'
    WHEN p.estado_atraccion = 'Aplica' AND p.estado_seleccion = 'Aplica' AND p.contratado = 'Si' THEN 'Contratado'
    WHEN p.estado_atraccion = 'Aplica' AND p.estado_seleccion = 'Aplica' THEN 'Seleccionado'
    WHEN p.estado_atraccion = 'Aplica' THEN 'Preseleccionado'
    ELSE 'Candidato'
END;
