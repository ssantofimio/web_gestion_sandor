from sqlalchemy.orm import Session
from sqlalchemy import or_
from datetime import datetime
from app.models.user import AuthUser
from app.core.security import get_password_hash

from app.models.user import AuthUser, Group

def get_all_usuarios(db: Session, search: str = None, sort_by: str = "id", order: str = "asc", skip: int = 0, limit: int = 10):
    query = db.query(AuthUser).outerjoin(AuthUser.groups)
    
    # Filtro de grupos: Administradores, Gestion Sandor o Superusuario
    query = query.filter(
        or_(
            AuthUser.is_superuser == True,
            Group.name.in_(["Administradores", "Gestion Sandor"])
        )
    )

    if search:
        query = query.filter(
            or_(
                AuthUser.username.ilike(f"%{search}%"),
                AuthUser.first_name.ilike(f"%{search}%"),
                AuthUser.last_name.ilike(f"%{search}%"),
                AuthUser.email.ilike(f"%{search}%"),
            )
        )
    
    # Asegurar que no haya duplicados por el join con grupos
    query = query.distinct()
    
    col = getattr(AuthUser, sort_by, AuthUser.id)
    query = query.order_by(col.desc() if order == "desc" else col.asc())
    return query.offset(skip).limit(limit).all()

def count_usuarios(db: Session, search: str = None):
    query = db.query(AuthUser).outerjoin(AuthUser.groups)
    
    # Filtro de grupos
    query = query.filter(
        or_(
            AuthUser.is_superuser == True,
            Group.name.in_(["Administradores", "Gestion Sandor"])
        )
    )

    if search:
        query = query.filter(
            or_(
                AuthUser.username.ilike(f"%{search}%"),
                AuthUser.first_name.ilike(f"%{search}%"),
                AuthUser.last_name.ilike(f"%{search}%"),
                AuthUser.email.ilike(f"%{search}%"),
            )
        )
    return query.distinct().count()

def get_usuario_by_id(db: Session, user_id: int):
    return db.query(AuthUser).filter(AuthUser.id == user_id).first()

def exists_username(db: Session, username: str, exclude_id: int = None):
    q = db.query(AuthUser).filter(AuthUser.username == username)
    if exclude_id:
        q = q.filter(AuthUser.id != exclude_id)
    return q.first() is not None

from app.models.user import AuthUser, Group

def create_usuario(db: Session, data):
    now = datetime.now()
    user = AuthUser(
        username=data.username,
        first_name=data.first_name,
        last_name=data.last_name,
        email=data.email,
        password=get_password_hash(data.password),
        is_staff=data.is_staff,
        is_superuser=data.is_superuser,
        is_active=True,
        date_joined=now,
    )
    
    # Asignar grupo "Gestion Sandor" (ID 13 o por nombre)
    group = db.query(Group).filter(Group.name == "Gestion Sandor").first()
    if group:
        user.groups.append(group)
        
    db.add(user)
    db.commit()
    db.refresh(user)
    return user

def update_usuario(db: Session, user_id: int, data):
    user = get_usuario_by_id(db, user_id)
    if not user:
        return None
    user.first_name = data.first_name
    user.last_name = data.last_name
    user.email = data.email
    user.is_staff = data.is_staff
    user.is_superuser = data.is_superuser
    user.is_active = data.is_active
    db.commit()
    db.refresh(user)
    return user

def change_password(db: Session, user_id: int, new_password: str):
    user = get_usuario_by_id(db, user_id)
    if not user:
        return None
    user.password = get_password_hash(new_password)
    db.commit()
    return user

def delete_usuario(db: Session, user_id: int):
    user = get_usuario_by_id(db, user_id)
    if user:
        db.delete(user)
        db.commit()
    return user
