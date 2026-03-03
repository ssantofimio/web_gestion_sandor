from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from app.models.requisicion_personal import RequisicionPersonal, RequisicionLocalizacion
from app.schemas.requisicion_personal import RequisicionPersonalCreate, RequisicionPersonalUpdate
from typing import List, Optional

def get_requisiciones(db: Session, skip: int = 0, limit: int = 100, search: Optional[str] = None, sort_by: str = "id", order: str = "desc"):
    query = db.query(RequisicionPersonal)
    if search:
        # Búsqueda simple por observación o requisicion_completa
        query = query.filter(
            (RequisicionPersonal.observacion.ilike(f"%{search}%")) |
            (RequisicionPersonal.requisicion_completa.ilike(f"%{search}%"))
        )
        
    if sort_by == "cantidad":
        sort_column = RequisicionPersonal.cantidad_requerida
    elif sort_by == "salario":
        sort_column = RequisicionPersonal.salario
    elif sort_by == "fecha":
        sort_column = RequisicionPersonal.fecha_apertura
    else:
        sort_column = RequisicionPersonal.id

    if order == "asc":
        query = query.order_by(sort_column.asc())
    else:
        query = query.order_by(sort_column.desc())

    return query.offset(skip).limit(limit).all()

def count_requisiciones(db: Session, search: Optional[str] = None):
    query = db.query(RequisicionPersonal)
    if search:
        query = query.filter(
            (RequisicionPersonal.observacion.ilike(f"%{search}%")) |
            (RequisicionPersonal.requisicion_completa.ilike(f"%{search}%"))
        )
    return query.count()

def create_requisicion(db: Session, requisicion_in: RequisicionPersonalCreate):
    obj_data = requisicion_in.model_dump(exclude={"localizaciones"})
    db_obj = RequisicionPersonal(**obj_data)
    db.add(db_obj)
    db.commit()
    db.refresh(db_obj)
    
    # Obtener el contrato del perfil para las líneas
    perfil = db_obj.perfil
    contrato_id = perfil.fk_contrato if perfil else None
    
    # Agregar localizaciones
    for loc_id in requisicion_in.localizaciones:
        db_loc = RequisicionLocalizacion(
            id_req_personal=db_obj.id, 
            id_localizacion=loc_id
        )
        db.add(db_loc)
    db.commit()
    
    return db_obj

def update_requisicion(db: Session, db_obj: RequisicionPersonal, requisicion_in: RequisicionPersonalUpdate):
    update_data = requisicion_in.model_dump(exclude_unset=True, exclude={"localizaciones"})
    for field, value in update_data.items():
        setattr(db_obj, field, value)
    db.add(db_obj)
    db.commit()
    db.refresh(db_obj)

    # Sincronizar localizaciones si se proporcionan
    if requisicion_in.localizaciones is not None:
        # Obtener el contrato del perfil (actualizado o existente)
        perfil = db_obj.perfil
        contrato_id = perfil.fk_contrato if perfil else None

        # Eliminar anteriores
        db.query(RequisicionLocalizacion).filter(RequisicionLocalizacion.id_req_personal == db_obj.id).delete()
        # Agregar nuevas
        for loc_id in requisicion_in.localizaciones:
            db_loc = RequisicionLocalizacion(
                id_req_personal=db_obj.id, 
                id_localizacion=loc_id
            )
            db.add(db_loc)
    
    db.commit()
    db.refresh(db_obj)
    return db_obj

def delete_requisicion(db: Session, id: int):
    db_obj = db.query(RequisicionPersonal).filter(RequisicionPersonal.id == id).first()
    if db_obj:
        # Eliminar relaciones hijas (sedes) primero para permitir el borrado en cascada
        db.query(RequisicionLocalizacion).filter(RequisicionLocalizacion.id_req_personal == db_obj.id).delete()
        
        try:
            db.delete(db_obj)
            db.commit()
        except IntegrityError:
            db.rollback()
            # Eliminacion restrictiva controlada por la Base de Datos para otras dependencias (procesos, vacantes, etc)
            raise ValueError("No se puede eliminar la requisición porque tiene otros movimientos asociados.")
            
    return db_obj
