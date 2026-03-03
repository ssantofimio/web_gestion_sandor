from datetime import date
from pydantic import BaseModel
from typing import Optional

class ContratoBase(BaseModel):
    contrato: Optional[str] = None
    fk_empresa: Optional[int] = None
    nombre_corto: Optional[str] = None
    nombre_completo: Optional[str] = None
    direccion: Optional[str] = None
    fecha_iniciacion_contrato: Optional[date] = None
    fecha_terminacion_contrato: Optional[date] = None
    sector_economico: Optional[str] = None
    estado: Optional[bool] = True
    fk_coordinador: Optional[int] = None

class ContratoCreate(ContratoBase):
    pass

class ContratoUpdate(ContratoBase):
    pass

class Contrato(ContratoBase):
    id: int

    class Config:
        from_attributes = True
