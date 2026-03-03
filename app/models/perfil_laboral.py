from sqlalchemy import Column, Integer, String, ForeignKey
from sqlalchemy.orm import relationship
from app.db.session import Base

class PerfilLaboral(Base):
    __tablename__ = "contratos_perfiles"

    id = Column(Integer, primary_key=True, index=True)
    perfil = Column(String(256), nullable=True)
    fk_cargo = Column(Integer, ForeignKey("conf_cargos.id"), nullable=False)
    fk_riesgo_arl = Column(Integer, ForeignKey("conf_riesgos_arl.id"), nullable=True)
    fk_contrato = Column(Integer, ForeignKey("contratos.id"), nullable=False)
    descripcion_perfil = Column(String(256), nullable=True)
    num_perfil = Column(Integer, nullable=True)

    # Relaciones
    cargo = relationship("Cargo", backref="perfiles")
    contrato = relationship("Contrato", backref="perfiles")
    riesgo_arl = relationship("RiesgoARL", backref="perfiles")
