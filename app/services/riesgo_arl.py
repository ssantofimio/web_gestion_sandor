from sqlalchemy.orm import Session
from app.models.auxiliar import RiesgoARL
from app.schemas.riesgo_arl import RiesgoARLCreate, RiesgoARLUpdate
from typing import List, Optional

def get_riesgos_arl(db: Session, skip: int = 0, limit: int = 100, search: Optional[str] = None):
    query = db.query(RiesgoARL)
    if search:
        query = query.filter(RiesgoARL.clase.ilike(f"%{search}%"))
    return query.offset(skip).limit(limit).all()

def count_riesgos_arl(db: Session, search: Optional[str] = None):
    query = db.query(RiesgoARL)
    if search:
        query = query.filter(RiesgoARL.clase.ilike(f"%{search}%"))
    return query.count()

def create_riesgo_arl(db: Session, riesgo: RiesgoARLCreate):
    db_riesgo = RiesgoARL(**riesgo.model_dump())
    db.add(db_riesgo)
    db.commit()
    db.refresh(db_riesgo)
    return db_riesgo

def update_riesgo_arl(db: Session, riesgo_id: int, riesgo: RiesgoARLUpdate):
    db_riesgo = db.query(RiesgoARL).filter(RiesgoARL.id == riesgo_id).first()
    if db_riesgo:
        update_data = riesgo.model_dump(exclude_unset=True)
        for key, value in update_data.items():
            setattr(db_riesgo, key, value)
        db.commit()
        db.refresh(db_riesgo)
    return db_riesgo

def delete_riesgo_arl(db: Session, riesgo_id: int):
    db_riesgo = db.query(RiesgoARL).filter(RiesgoARL.id == riesgo_id).first()
    if db_riesgo:
        db.delete(db_riesgo)
        db.commit()
    return db_riesgo
