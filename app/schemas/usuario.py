from pydantic import BaseModel, EmailStr
from typing import Optional

class UsuarioCreate(BaseModel):
    username: str
    first_name: str
    last_name: str
    email: str
    password: str
    is_staff: bool = False
    is_superuser: bool = False

class UsuarioUpdate(BaseModel):
    first_name: str
    last_name: str
    email: str
    is_staff: bool = False
    is_superuser: bool = False
    is_active: bool = True

class UsuarioChangePassword(BaseModel):
    new_password: str
    confirm_password: str
