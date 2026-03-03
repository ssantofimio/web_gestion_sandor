from sqlalchemy import Column, Integer, String, Boolean, ForeignKey
from sqlalchemy.orm import relationship
from app.db.session import Base
from app.models.user import AuthUser

class Perfil(Base):
    __tablename__ = "conf_perfiles"

    id = Column(Integer, primary_key=True, index=True)
    nombre = Column(String(100), unique=True, nullable=False)
    descripcion = Column(String(255), nullable=True)
    activo = Column(Boolean, default=True)

    # Relaciones
    permisos = relationship("PerfilPermiso", back_populates="perfil", cascade="all, delete-orphan")
    usuarios = relationship("UsuarioPerfil", back_populates="perfil")

class PerfilPermiso(Base):
    __tablename__ = "conf_perfiles_permisos"

    id = Column(Integer, primary_key=True, index=True)
    fk_perfil = Column(Integer, ForeignKey("conf_perfiles.id"), nullable=False)
    modulo = Column(String(100), nullable=False)  # identificador del modulo (ej. 'requisiciones', 'procesos')
    
    # Permisos granulares
    can_ver = Column(Boolean, default=False)
    can_crear = Column(Boolean, default=False)
    can_editar = Column(Boolean, default=False)
    can_borrar = Column(Boolean, default=False)

    # Relación
    perfil = relationship("Perfil", back_populates="permisos")

class UsuarioPerfil(Base):
    __tablename__ = "conf_usuario_perfil"

    id = Column(Integer, primary_key=True, index=True)
    fk_user = Column(Integer, ForeignKey("auth_user.id"), unique=True, nullable=False)
    fk_perfil = Column(Integer, ForeignKey("conf_perfiles.id"), nullable=False)

    # Relaciones
    perfil = relationship("Perfil", back_populates="usuarios")
    usuario = relationship("AuthUser", backref="perfil_asignado")
