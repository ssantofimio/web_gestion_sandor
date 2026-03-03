from pydantic import BaseModel
from typing import Optional, List

class RequisicionPersonalBase(BaseModel):
    fk_perfil: int
    cantidad_requerida: Optional[int] = None
    salario: Optional[int] = 0
    jornada: Optional[str] = None
    horas_semanales: Optional[int] = None
    tipo_contrato: Optional[str] = None
    forma_pago: Optional[str] = None
    auxilio_transporte: Optional[int] = 0
    rodamiento: Optional[int] = 0
    auxilio_extralegal: Optional[int] = 0
    valor_variable: Optional[int] = 0
    estado_requision: Optional[int] = 1
    observacion: Optional[str] = None
    fk_ciudad_servicio: Optional[int] = None
    requisicion_completa: Optional[str] = None
    localizaciones: List[int] = []

class RequisicionPersonalCreate(RequisicionPersonalBase):
    pass

class RequisicionPersonalUpdate(BaseModel):
    fk_perfil: Optional[int] = None
    cantidad_requerida: Optional[int] = None
    salario: Optional[int] = None
    jornada: Optional[str] = None
    horas_semanales: Optional[int] = None
    tipo_contrato: Optional[str] = None
    forma_pago: Optional[str] = None
    auxilio_transporte: Optional[int] = None
    rodamiento: Optional[int] = None
    auxilio_extralegal: Optional[int] = None
    valor_variable: Optional[int] = None
    estado_requision: Optional[int] = None
    observacion: Optional[str] = None
    fk_ciudad_servicio: Optional[int] = None
    requisicion_completa: Optional[str] = None
    localizaciones: Optional[List[int]] = None

class RequisicionPersonal(RequisicionPersonalBase):
    id: int

    class Config:
        from_attributes = True
