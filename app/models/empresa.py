from sqlalchemy import Column, Integer, String, Boolean
from app.db.session import Base

class Empresa(Base):
    __tablename__ = "empresas"

    id = Column(Integer, primary_key=True, index=True)
    empresa = Column(String(256), nullable=False)
    nit = Column(String(20), nullable=True)
    nombre_corto = Column(String(50), nullable=True)
    estado = Column(Boolean, default=True)
