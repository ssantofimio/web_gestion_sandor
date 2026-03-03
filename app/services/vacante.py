from sqlalchemy.orm import Session, joinedload
from sqlalchemy import desc
from app.models.vacante import Vacante
from app.models.requisicion_personal import RequisicionPersonal
from typing import Optional

def get_vacantes(db: Session, skip: int = 0, limit: int = 100, search: Optional[str] = None):
    query = db.query(Vacante).options(joinedload(Vacante.requisicion))
    if search:
        query = query.filter(
            (Vacante.nombre_vacante.ilike(f"%{search}%")) |
            (Vacante.requisicion.has(RequisicionPersonal.observacion.ilike(f"%{search}%")))
        )
    return query.order_by(desc(Vacante.id)).offset(skip).limit(limit).all()

def count_vacantes(db: Session, search: Optional[str] = None):
    query = db.query(Vacante)
    if search:
        query = query.filter(
            (Vacante.nombre_vacante.ilike(f"%{search}%")) |
            (Vacante.requisicion.has(RequisicionPersonal.observacion.ilike(f"%{search}%")))
        )
    return query.count()

def get_vacante_by_id(db: Session, vacante_id: int):
    return db.query(Vacante).options(joinedload(Vacante.requisicion)).filter(Vacante.id == vacante_id).first()
