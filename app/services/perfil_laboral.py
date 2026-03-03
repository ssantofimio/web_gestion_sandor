from sqlalchemy.orm import Session
from app.models.perfil_laboral import PerfilLaboral
from sqlalchemy import or_
from app.schemas.perfil_laboral import PerfilLaboralCreate

def get_all_perfiles(db: Session, search: str = None, limit: int = 10, offset: int = 0, sort_by: str = "id", order: str = "desc"):
    query = db.query(PerfilLaboral)
    
    if search:
        # Búsqueda por nombre del perfil o descripción
        query = query.filter(
            or_(
                PerfilLaboral.perfil.ilike(f"%{search}%"),
                PerfilLaboral.descripcion_perfil.ilike(f"%{search}%")
            )
        )
    
    total = query.count()
    
    if hasattr(PerfilLaboral, sort_by):
        col = getattr(PerfilLaboral, sort_by)
        if order == "desc":
            query = query.order_by(col.desc())
        else:
            query = query.order_by(col.asc())
    else:
        query = query.order_by(PerfilLaboral.id.desc())
    
    perfiles = query.offset(offset).limit(limit).all()
    return perfiles, total

def get_perfil_by_id(db: Session, perfil_id: int):
    return db.query(PerfilLaboral).filter(PerfilLaboral.id == perfil_id).first()

def create_perfil(db: Session, perfil_in: PerfilLaboralCreate):
    db_perfil = PerfilLaboral(
        perfil=perfil_in.perfil,
        fk_cargo=perfil_in.fk_cargo,
        fk_riesgo_arl=perfil_in.fk_riesgo_arl,
        fk_contrato=perfil_in.fk_contrato,
        descripcion_perfil=perfil_in.descripcion_perfil,
        num_perfil=perfil_in.num_perfil
    )
    db.add(db_perfil)
    db.commit()
    db.refresh(db_perfil)
    return db_perfil

def update_perfil(db: Session, perfil_id: int, perfil_in: PerfilLaboralCreate):
    db_perfil = get_perfil_by_id(db, perfil_id)
    if db_perfil:
        db_perfil.perfil = perfil_in.perfil
        db_perfil.fk_cargo = perfil_in.fk_cargo
        db_perfil.fk_riesgo_arl = perfil_in.fk_riesgo_arl
        db_perfil.fk_contrato = perfil_in.fk_contrato
        db_perfil.descripcion_perfil = perfil_in.descripcion_perfil
        db_perfil.num_perfil = perfil_in.num_perfil
        db.commit()
        db.refresh(db_perfil)
    return db_perfil

def delete_perfil(db: Session, perfil_id: int):
    db_perfil = get_perfil_by_id(db, perfil_id)
    if db_perfil:
        db.delete(db_perfil)
        db.commit()
        return True
    return False
