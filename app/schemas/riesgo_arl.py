from pydantic import BaseModel
from typing import Optional

class RiesgoARLBase(BaseModel):
    valor: float
    clase: str

class RiesgoARLCreate(RiesgoARLBase):
    pass

class RiesgoARLUpdate(BaseModel):
    valor: Optional[float] = None
    clase: Optional[str] = None

class RiesgoARL(RiesgoARLBase):
    id: int

    class Config:
        from_attributes = True
