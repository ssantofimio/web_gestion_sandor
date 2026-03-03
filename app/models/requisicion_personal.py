from sqlalchemy import Column, Integer, String, ForeignKey
from sqlalchemy.orm import relationship
from app.db.session import Base
from app.models.contrato_localizacion import ContratoLocalizacion

class RequisicionPersonal(Base):
    __tablename__ = "contratos_requisicion_personal"

    id = Column(Integer, primary_key=True, index=True)
    fk_perfil = Column(Integer, ForeignKey("contratos_perfiles.id"), nullable=False)
    cantidad_requerida = Column(Integer, nullable=True)
    salario = Column(Integer, default=0)
    jornada = Column(String(50), nullable=True)
    horas_semanales = Column(Integer, nullable=True)
    tipo_contrato = Column(String(50), nullable=True)
    forma_pago = Column(String(50), nullable=True)
    auxilio_transporte = Column(Integer, default=0)
    rodamiento = Column(Integer, default=0)
    auxilio_extralegal = Column(Integer, default=0)
    valor_variable = Column(Integer, default=0)
    estado_requision = Column(Integer, default=1)
    observacion = Column(String(256), nullable=True)
    fk_ciudad_servicio = Column(Integer, ForeignKey("conf_municipios.id"), nullable=True)
    requisicion_completa = Column(String(255), nullable=True)

    # Relaciones
    perfil = relationship("PerfilLaboral", backref="requisiciones")
    municipio = relationship("Municipio", foreign_keys=[fk_ciudad_servicio], backref="requisiciones_municipio")
    localizaciones = relationship("RequisicionLocalizacion", back_populates="requisicion", cascade="all, delete-orphan")

class RequisicionLocalizacion(Base):
    __tablename__ = "contratos_requisicion_localizacion"

    id = Column(Integer, primary_key=True, index=True)
    id_req_personal = Column(Integer, ForeignKey("contratos_requisicion_personal.id"), nullable=True)
    id_localizacion = Column(Integer, ForeignKey("contratos_localizaciones.id"), nullable=True)

    # Relaciones
    requisicion = relationship("RequisicionPersonal", back_populates="localizaciones")
    sede = relationship("ContratoLocalizacion", primaryjoin="RequisicionLocalizacion.id_localizacion == foreign(ContratoLocalizacion.id)", uselist=False)
