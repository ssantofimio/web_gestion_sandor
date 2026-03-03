from sqlalchemy import Column, Integer, String, Boolean, Date, ForeignKey
from sqlalchemy.orm import relationship
from app.db.session import Base

class Contrato(Base):
    __tablename__ = "contratos"

    id = Column(Integer, primary_key=True, index=True)
    contrato = Column(String(256), nullable=True)
    fk_empresa = Column(Integer, ForeignKey("empresas.id"), nullable=True)
    nombre_corto = Column(String(256), nullable=True)
    nombre_completo = Column(String(256), nullable=True)
    direccion = Column(String(256), nullable=True)
    fecha_iniciacion_contrato = Column(Date, nullable=True)
    fecha_terminacion_contrato = Column(Date, nullable=True)
    sector_economico = Column(String(50), nullable=True)
    estado = Column(Boolean, default=True)
    fk_coordinador = Column(Integer, nullable=True)

    # Relaciones
    empresa = relationship("Empresa", backref="contratos")
