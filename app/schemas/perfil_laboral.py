from pydantic import BaseModel
from typing import Optional

class PerfilLaboralBase(BaseModel):
    perfil: Optional[str] = None
    fk_cargo: int
    fk_riesgo_arl: Optional[int] = None
    fk_contrato: int
    descripcion_perfil: Optional[str] = None
    num_perfil: Optional[int] = None

class PerfilLaboralCreate(PerfilLaboralBase):
    pass

class PerfilLaboral(PerfilLaboralBase):
    id: int

    class Config:
        from_attributes = True
