from pydantic import BaseModel
from typing import Optional
from datetime import datetime

class VacanteBase(BaseModel):
    id_req_personal: Optional[int] = None
    nombre_vacante: Optional[str] = None
    fecha_limite: datetime
    inicio_contrato: Optional[bool] = True
    estado_vacante: Optional[bool] = True

class VacanteCreate(VacanteBase):
    pass

class VacanteUpdate(VacanteBase):
    pass

class Vacante(VacanteBase):
    id: int

    class Config:
        from_attributes = True
