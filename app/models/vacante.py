from sqlalchemy import Column, Integer, String, Boolean, DateTime, ForeignKey
from sqlalchemy.orm import relationship
from app.db.session import Base
from app.models.requisicion_personal import RequisicionPersonal

class Vacante(Base):
    __tablename__ = "slc_vacantes"

    id = Column(Integer, primary_key=True, index=True)
    id_req_personal = Column(Integer, ForeignKey("contratos_requisicion_personal.id"), nullable=True)
    nombre_vacante = Column(String(255), nullable=True)
    fecha_limite = Column(DateTime, nullable=False)
    inicio_contrato = Column(Boolean, default=True)
    estado_vacante = Column(Boolean, default=True)

    # Relaciones
    requisicion = relationship("RequisicionPersonal", backref="vacantes")
