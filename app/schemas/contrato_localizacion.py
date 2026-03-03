from pydantic import BaseModel
from typing import Optional

class ContratoLocalizacionBase(BaseModel):
    fk_contrato: int
    parent_id: Optional[int] = None
    name: str
    status: Optional[bool] = True
    direccion: Optional[str] = None
    fk_municipio: Optional[int] = None
    level: Optional[int] = 0
    complete_name: Optional[str] = None

class ContratoLocalizacionCreate(ContratoLocalizacionBase):
    pass

class ContratoLocalizacionUpdate(BaseModel):
    fk_contrato: Optional[int] = None
    parent_id: Optional[int] = None
    name: Optional[str] = None
    status: Optional[bool] = None
    direccion: Optional[str] = None
    fk_municipio: Optional[int] = None
    level: Optional[int] = None
    complete_name: Optional[str] = None

class ContratoLocalizacion(ContratoLocalizacionBase):
    id: int

    class Config:
        from_attributes = True
