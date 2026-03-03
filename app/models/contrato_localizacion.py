from sqlalchemy import Column, Integer, String, Boolean, ForeignKey
from sqlalchemy.orm import relationship
from app.db.session import Base
from app.models.auxiliar import Municipio

class ContratoLocalizacion(Base):
    __tablename__ = "contratos_localizaciones"

    id = Column(Integer, primary_key=True, index=True)
    fk_contrato = Column(Integer, ForeignKey("contratos.id"), nullable=False)
    parent_id = Column(Integer, ForeignKey("contratos_localizaciones.id"), nullable=True)
    name = Column(String(255), nullable=True)
    complete_name = Column(String(255), nullable=True)
    status = Column(Boolean, default=True)
    level = Column(Integer, default=0)
    direccion = Column(String(255), nullable=True)
    fk_municipio = Column(Integer, nullable=True)
    centro_costos = Column(Integer, nullable=True)

    # Relaciones
    contrato = relationship("Contrato", backref="localizaciones")
    parent = relationship("ContratoLocalizacion", remote_side=[id], backref="children")
    municipio = relationship("Municipio", foreign_keys=[fk_municipio], primaryjoin="ContratoLocalizacion.fk_municipio == Municipio.id")
