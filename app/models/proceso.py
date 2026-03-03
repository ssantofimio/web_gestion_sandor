from sqlalchemy import Column, Integer, String, Boolean, DateTime, Numeric, ForeignKey, text, TIMESTAMP
from sqlalchemy.orm import relationship
from app.db.session import Base
from app.models.vacante import Vacante
from app.models.candidato import Candidato

class Proceso(Base):
    __tablename__ = "slc_procesos"

    id = Column(Integer, primary_key=True, index=True)
    id_vacante = Column(Integer, ForeignKey("slc_vacantes.id"), nullable=False)
    id_candidato = Column(Integer, ForeignKey("slc_candidatos.id"), nullable=False)
    
    # FASE 1: Atracción
    estado_atraccion = Column(String(50), nullable=True)
    observacion_atraccion = Column(String(255), nullable=True)
    solicitud_documentos = Column(Boolean, default=False)
    policia = Column(Boolean, default=False)
    procuraduria = Column(Boolean, default=False)
    contraloria = Column(Boolean, default=False)
    compliance = Column(Numeric(20, 2), nullable=True)
    referido_nuevo = Column(String(50), default="Nuevo", nullable=True)
    
    # Condiciones Económicas (Nuevos campos según requerimiento visual)
    salario = Column(Numeric(20, 2), default=0)
    auxilio_transporte = Column(Numeric(20, 2), default=0)
    periodo_pago = Column(String(50), nullable=True)
    horas_semanales = Column(Integer, nullable=True)
    jornada = Column(String(50), nullable=True)
    rodamiento = Column(Numeric(20, 2), default=0)
    auxilio_extralegal = Column(Numeric(20, 2), default=0)
    valor_variable = Column(Numeric(20, 2), default=0)
    observacion_economica = Column(String(512), nullable=True)

    # FASE 2: Selección
    estado_seleccion = Column(String(50), nullable=True)
    observacion_seleccion = Column(String(255), nullable=True)
    cita_examenes_medicos = Column(Boolean, default=False)
    resultado_examen = Column(String(255), nullable=True)
    informe_entrevista = Column(Boolean, default=False)
    pruebas_etikos = Column(Numeric(20, 2), nullable=True)
    pruebas_disc = Column(Numeric(20, 2), nullable=True)
    prueba_escritura = Column(Boolean, default=False)
    prueba_hospitalaria = Column(Boolean, default=False)

    # FASE 3: Contratación
    estado_proceso = Column(String(50), nullable=True)
    contratado = Column(String(2), default="No", nullable=True)
    fecha_ingreso = Column(DateTime, nullable=True)
    fecha_firma = Column(DateTime, nullable=True)
    observacion_contratacion = Column(String(255), nullable=True)
    documentos_completos_contratacion = Column(Boolean, default=False)
    eps = Column(String(255), nullable=True)
    radicado_eps = Column(Integer, nullable=True)
    fondo_pension = Column(String(255), nullable=True)
    radicado_afp = Column(String(255), nullable=True)
    caja_compensacion_familiar = Column(String(255), nullable=True)
    radicado_caja = Column(String(255), nullable=True)
    carnet = Column(Boolean, default=False)
    cuenta_bancaria = Column(Boolean, default=False)
    banco = Column(String(128), nullable=True)
    numero_cuenta = Column(String(50), nullable=True)
    ciudad_servicio = Column(String(50), nullable=True)
    id_ciudad_servicio = Column(Integer, nullable=True)
    induccion_sst = Column(Boolean, default=False, nullable=False)
    induccion_bienestar = Column(Boolean, default=False, nullable=False)

    # Certificados / Cursos Extra
    curso_manipulacion_alimentos = Column(Boolean, default=False)
    fecha_curso_manipulacion = Column(DateTime, nullable=True)
    curso_alturas = Column(Boolean, default=False)
    fecha_curso_alturas = Column(DateTime, nullable=True)
    curso_etiqueta_y_protocolo = Column(Boolean, default=False)
    sagrilaf = Column(Boolean, default=False)
    vacunas = Column(String(255), nullable=True)
    vacunas_tetanos = Column(Integer, nullable=True)
    vacunas_hepatitis_b = Column(Integer, nullable=True)
    vacunas_covid = Column(Integer, nullable=True)
    valor_descuento_vacunas = Column(Numeric(20, 3), nullable=True)
    descripcion_vacunas = Column(String(255), nullable=True)

    # Otros y Documentos
    estado_de_propuesta = Column(String(50), nullable=True)
    estado_documento = Column(String(256), nullable=True)
    documento_firmar = Column(String(256), nullable=True)
    documento_firmado = Column(String(256), nullable=True)
    token = Column(String(256), nullable=True)
    validacion_documentos = Column(Boolean, default=False)
    semanas_cotizadas = Column(Integer, nullable=True)
    madre_cabeza = Column(Boolean, default=False)
    extrajuicio = Column(Boolean, default=False)
    fecha_fin = Column(DateTime, nullable=True)
    firma = Column(String(50), nullable=True)
    creado_por = Column(String(256), nullable=True)
    modificado_por = Column(String(256), nullable=True)
    fecha_creacion = Column(TIMESTAMP, server_default=text("CURRENT_TIMESTAMP"), nullable=False)
    fecha_edicion = Column(TIMESTAMP, server_default=text("CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP"), nullable=False)
    no_es_inicio = Column(Boolean, nullable=True)

    # Relaciones
    vacante = relationship("Vacante", backref="procesos")
    candidato = relationship("Candidato", backref="procesos")
