from sqlalchemy.orm import Session
from sqlalchemy import or_
from app.models.candidato import Candidato
from app.schemas.candidato import CandidatoCreate

def get_all_candidatos(db: Session, search: str = None, limit: int = 10, offset: int = 0, sort_by: str = "id", order: str = "desc"):
    query = db.query(Candidato)
    if search:
        query = query.filter(
            or_(
                Candidato.nombre_completo.ilike(f"%{search}%"),
                Candidato.identificacion.ilike(f"%{search}%"),
                Candidato.correo.ilike(f"%{search}%")
            )
        )
    
    total = query.count()
    
    # Ordenamiento dinámico
    if hasattr(Candidato, sort_by):
        col = getattr(Candidato, sort_by)
        if order == "desc":
            query = query.order_by(col.desc())
        else:
            query = query.order_by(col.asc())
    else:
        query = query.order_by(Candidato.id.desc())

    candidatos = query.offset(offset).limit(limit).all()
    return candidatos, total

def get_candidato_by_id(db: Session, candidato_id: int):
    return db.query(Candidato).filter(Candidato.id == candidato_id).first()

def create_candidato(db: Session, candidato_in: CandidatoCreate):
    db_candidato = Candidato(**candidato_in.dict())
    db.add(db_candidato)
    db.commit()
    db.refresh(db_candidato)
    return db_candidato

def update_candidato(db: Session, candidato_id: int, candidato_in: CandidatoCreate):
    db_candidato = get_candidato_by_id(db, candidato_id)
    if db_candidato:
        update_data = candidato_in.dict(exclude_unset=True)
        for key, value in update_data.items():
            setattr(db_candidato, key, value)
        db.commit()
        db.refresh(db_candidato)
    return db_candidato

def delete_candidato(db: Session, candidato_id: int):
    db_candidato = get_candidato_by_id(db, candidato_id)
    if db_candidato:
        db.delete(db_candidato)
        db.commit()
        return True
    return False
