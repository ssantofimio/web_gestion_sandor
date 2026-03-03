import sys
import os

# Añadir la raíz del proyecto al path
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from app.db.session import SessionLocal, Base
from app.models.perfil_permiso import Perfil, PerfilPermiso, UsuarioPerfil
from app.models.user import AuthUser

def seed_permisos():
    # 0. Asegurar que las tablas existan
    from app.db.session import engine
    print("Creando tablas si no existen...")
    Base.metadata.create_all(bind=engine)

    db = SessionLocal()
    try:
        # 1. Crear Perfil Administrador si no existe
        admin_perfil = db.query(Perfil).filter(Perfil.nombre == "Administrador").first()
        if not admin_perfil:
            admin_perfil = Perfil(
                nombre="Administrador",
                descripcion="Acceso total a todos los módulos y configuraciones.",
                activo=True
            )
            db.add(admin_perfil)
            db.commit()
            db.refresh(admin_perfil)
            print("Perfil 'Administrador' creado.")
        else:
            print("El perfil 'Administrador' ya existe.")

        # 2. Definir módulos del sistema
        modulos = [
            "configuracion",  # Empresas, Contratos, etc.
            "gestion_humana", # Requisiciones, Vacantes, Procesos, Candidatos
            "administracion", # Usuarios, Cargos, Riesgos, Localizaciones
            "dashboard"      # Dashboard principal
        ]

        # 3. Asignar todos los permisos al perfil Administrador
        for modulo_slug in modulos:
            permiso = db.query(PerfilPermiso).filter(
                PerfilPermiso.fk_perfil == admin_perfil.id,
                PerfilPermiso.modulo == modulo_slug
            ).first()
            
            if not permiso:
                permiso = PerfilPermiso(
                    fk_perfil=admin_perfil.id,
                    modulo=modulo_slug,
                    can_ver=True,
                    can_crear=True,
                    can_editar=True,
                    can_borrar=True
                )
                db.add(permiso)
                print(f"Permiso total otorgado para el módulo: {modulo_slug}")
            else:
                permiso.can_ver = True
                permiso.can_crear = True
                permiso.can_editar = True
                permiso.can_borrar = True
                print(f"Permiso actualizado para el módulo: {modulo_slug}")

        db.commit()

        # 4. Asignar perfil Administrador a todos los superusuarios actuales
        superusuarios = db.query(AuthUser).filter(AuthUser.is_superuser == True).all()
        for user in superusuarios:
            user_perfil = db.query(UsuarioPerfil).filter(UsuarioPerfil.fk_user == user.id).first()
            if not user_perfil:
                user_perfil = UsuarioPerfil(
                    fk_user=user.id,
                    fk_perfil=admin_perfil.id
                )
                db.add(user_perfil)
                print(f"Perfil Administrador asignado al superusuario: {user.username}")

        db.commit()
        print("Seed completado exitosamente.")

    except Exception as e:
        db.rollback()
        print(f"Error durante el seed: {e}")
    finally:
        db.close()

if __name__ == "__main__":
    seed_permisos()
