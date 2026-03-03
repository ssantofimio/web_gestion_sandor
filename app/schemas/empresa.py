from pydantic import BaseModel, Field
from typing import Optional

class EmpresaBase(BaseModel):
    empresa: str = Field(..., max_length=256)
    nit: Optional[str] = Field(None, max_length=20)
    nombre_corto: Optional[str] = Field(None, max_length=50)
    estado: Optional[bool] = True

class EmpresaCreate(EmpresaBase):
    pass

class EmpresaUpdate(EmpresaBase):
    empresa: Optional[str] = None

class EmpresaInDB(EmpresaBase):
    id: int

    class Config:
        from_attributes = True
