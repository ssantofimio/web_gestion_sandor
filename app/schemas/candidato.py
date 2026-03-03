from pydantic import BaseModel, Field, EmailStr
from typing import Optional
from datetime import date, datetime

class CandidatoBase(BaseModel):
    nombre_completo: Optional[str] = Field(None, max_length=255)
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    identificacion: str = Field(..., max_length=50)
    fk_tipo_documento: Optional[int] = None
    fecha_expedicion: Optional[date] = None
    fk_lugar_expedicion: Optional[int] = None
    genero: Optional[str] = Field(None, max_length=20)
    correo: Optional[EmailStr] = None
    numero_contacto: Optional[str] = Field(None, max_length=255)
    numero_contacto2: Optional[str] = Field(None, max_length=255)
    fecha_nacimiento: Optional[date] = None
    fk_lugar_nacimiento: Optional[int] = None
    direccion: Optional[str] = Field(None, max_length=255)
    barrio: Optional[str] = Field(None, max_length=255)
    fk_lugar_residencia: Optional[int] = None
    rh: Optional[str] = Field(None, max_length=5)
    estado_candidato: Optional[str] = Field("Pendiente", max_length=50)
    
    # Propiedades obsoletas a mantener en back para compatibilidad:
    tipo_documento: Optional[str] = Field(None, max_length=50)
    ciudad: Optional[str] = Field(None, max_length=50)

class CandidatoCreate(CandidatoBase):
    pass

class CandidatoUpdate(CandidatoBase):
    identificacion: Optional[str] = None

class CandidatoInDB(CandidatoBase):
    id: int
    fecha_creacion: Optional[datetime] = None

    class Config:
        from_attributes = True
