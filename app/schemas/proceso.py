from pydantic import BaseModel, condecimal
from typing import Optional
from datetime import datetime

class ProcesoBase(BaseModel):
    id_vacante: int
    id_candidato: int

    # Fase 1: Atracción
    estado_atraccion: Optional[str] = None
    observacion_atraccion: Optional[str] = None
    solicitud_documentos: Optional[bool] = False
    policia: Optional[bool] = False
    procuraduria: Optional[bool] = False
    contraloria: Optional[bool] = False
    compliance: Optional[float] = None # Mapeado de Numeric(20,2) a float para Pydantic 
    referido_nuevo: Optional[str] = "Nuevo"

    # Condiciones Económicas
    salario: Optional[float] = 0
    auxilio_transporte: Optional[float] = 0
    periodo_pago: Optional[str] = None
    horas_semanales: Optional[int] = None
    jornada: Optional[str] = None
    rodamiento: Optional[float] = 0
    auxilio_extralegal: Optional[float] = 0
    valor_variable: Optional[float] = 0
    observacion_economica: Optional[str] = None

    # Fase 2: Selección
    estado_seleccion: Optional[str] = None
    observacion_seleccion: Optional[str] = None
    cita_examenes_medicos: Optional[bool] = False
    resultado_examen: Optional[str] = None
    informe_entrevista: Optional[bool] = False
    pruebas_etikos: Optional[float] = None
    pruebas_disc: Optional[float] = None
    prueba_escritura: Optional[bool] = False
    prueba_hospitalaria: Optional[bool] = False

    # Fase 3: Contratación
    estado_proceso: Optional[str] = None
    contratado: Optional[str] = None
    fecha_ingreso: Optional[datetime] = None
    fecha_firma: Optional[datetime] = None
    observacion_contratacion: Optional[str] = None
    documentos_completos_contratacion: Optional[bool] = False
    eps: Optional[str] = None
    radicado_eps: Optional[int] = None
    fondo_pension: Optional[str] = None
    radicado_afp: Optional[str] = None
    caja_compensacion_familiar: Optional[str] = None
    radicado_caja: Optional[str] = None
    carnet: Optional[bool] = False
    cuenta_bancaria: Optional[bool] = False
    banco: Optional[str] = None
    numero_cuenta: Optional[str] = None
    ciudad_servicio: Optional[str] = None
    id_ciudad_servicio: Optional[int] = None
    induccion_sst: Optional[bool] = False
    induccion_bienestar: Optional[bool] = False

    # Certificados/Cursos Extra
    curso_manipulacion_alimentos: Optional[bool] = False
    fecha_curso_manipulacion: Optional[datetime] = None
    curso_alturas: Optional[bool] = False
    fecha_curso_alturas: Optional[datetime] = None
    curso_etiqueta_y_protocolo: Optional[bool] = False
    sagrilaf: Optional[bool] = False
    vacunas: Optional[str] = None
    vacunas_tetanos: Optional[int] = None
    vacunas_hepatitis_b: Optional[int] = None
    vacunas_covid: Optional[int] = None
    valor_descuento_vacunas: Optional[float] = None
    descripcion_vacunas: Optional[str] = None

    # Varios
    estado_de_propuesta: Optional[str] = None
    estado_documento: Optional[str] = None
    documento_firmar: Optional[str] = None
    documento_firmado: Optional[str] = None
    token: Optional[str] = None
    validacion_documentos: Optional[bool] = False
    semanas_cotizadas: Optional[int] = None
    madre_cabeza: Optional[bool] = False
    extrajuicio: Optional[bool] = False
    fecha_fin: Optional[datetime] = None
    firma: Optional[str] = None
    creado_por: Optional[str] = None
    modificado_por: Optional[str] = None
    no_es_inicio: Optional[bool] = None

class ProcesoCreate(ProcesoBase):
    pass

class ProcesoUpdate(ProcesoBase):
    pass

# Tipos Parciales para Actualizaciones por Fases (Wizard)
class ProcesoUpdateAtraccion(BaseModel):
    estado_atraccion: Optional[str] = None
    observacion_atraccion: Optional[str] = None
    solicitud_documentos: Optional[bool] = False
    policia: Optional[bool] = False
    procuraduria: Optional[bool] = False
    contraloria: Optional[bool] = False
    compliance: Optional[float] = None
    referido_nuevo: Optional[str] = None

class ProcesoUpdateSeleccion(BaseModel):
    estado_seleccion: Optional[str] = None
    observacion_seleccion: Optional[str] = None
    cita_examenes_medicos: Optional[bool] = False
    resultado_examen: Optional[str] = None
    informe_entrevista: Optional[bool] = False
    pruebas_etikos: Optional[float] = None
    pruebas_disc: Optional[float] = None
    prueba_escritura: Optional[bool] = False
    prueba_hospitalaria: Optional[bool] = False

class ProcesoUpdateContratacion(BaseModel):
    estado_proceso: Optional[str] = None
    contratado: Optional[str] = None
    fecha_ingreso: Optional[datetime] = None
    fecha_firma: Optional[datetime] = None
    observacion_contratacion: Optional[str] = None
    documentos_completos_contratacion: Optional[bool] = False
    eps: Optional[str] = None
    radicado_eps: Optional[int] = None
    fondo_pension: Optional[str] = None
    radicado_afp: Optional[str] = None
    caja_compensacion_familiar: Optional[str] = None
    radicado_caja: Optional[str] = None
    carnet: Optional[bool] = False
    cuenta_bancaria: Optional[bool] = False
    banco: Optional[str] = None
    numero_cuenta: Optional[str] = None
    ciudad_servicio: Optional[str] = None
    id_ciudad_servicio: Optional[int] = None
    # Add other Contratacion specific fields if needed

class Proceso(ProcesoBase):
    id: int
    fecha_creacion: datetime
    fecha_edicion: datetime

    class Config:
        from_attributes = True
