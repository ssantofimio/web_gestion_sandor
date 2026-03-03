from pydantic import BaseModel
from typing import Optional

class CargoBase(BaseModel):
    cargo: str

class CargoCreate(CargoBase):
    pass

class Cargo(CargoBase):
    id: int

    class Config:
        from_attributes = True
