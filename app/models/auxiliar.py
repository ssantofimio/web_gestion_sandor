from sqlalchemy import Column, Integer, String, Text, ForeignKey, BigInteger, Float
from app.db.session import Base
from sqlalchemy.orm import relationship

class TipoIdentificacion(Base):
    __tablename__ = "conf_tipo_identificacion"

    id = Column(BigInteger, primary_key=True, index=True)
    tipo_identificacion = Column(Text)
    codigo = Column(Text)

class Pais(Base):
    __tablename__ = "conf_paises"

    id = Column(Integer, primary_key=True, index=True)
    pais = Column(String(256))
    code = Column(String(10))
    codigo = Column(String(10))
    nacionalidad = Column(String(256))
    latitud = Column(Float, nullable=True)
    longitud = Column(Float, nullable=True)
    prefijo = Column(String(10), nullable=True)

class Departamento(Base):
    __tablename__ = "conf_departamentos"

    id = Column(String(2), primary_key=True, index=True)
    departamento = Column(String(256))
    zona = Column(String(256))
    fk_pais = Column(Integer, ForeignKey("conf_paises.id"))

    # Relación con Pais
    pais_rel = relationship("Pais", lazy="joined")

class Municipio(Base):
    __tablename__ = "conf_municipios"

    id = Column(Integer, primary_key=True, index=True)
    municipio = Column(String(256))
    fk_departamento = Column(String(2), ForeignKey("conf_departamentos.id"))
    codigo = Column(String(3))
    nombre_completo = Column(Text)

    # Relación con Departamento
    departamento_rel = relationship("Departamento", lazy="joined")

    @property
    def label_municipio(self):
        dept_name = self.departamento_rel.departamento if self.departamento_rel else "Desconocido"
        return f"{self.municipio} ({dept_name})"

class Cargo(Base):
    __tablename__ = "conf_cargos"

    id = Column(Integer, primary_key=True, index=True)
    cargo = Column(Text)

class RiesgoARL(Base):
    __tablename__ = "conf_riesgos_arl"

    id = Column(Integer, primary_key=True, index=True)
    valor = Column(Float)
    clase = Column(Text)

