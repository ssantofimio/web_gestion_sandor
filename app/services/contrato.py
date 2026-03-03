from sqlalchemy.orm import Session, joinedload
from app.models.contrato import Contrato
from sqlalchemy import or_
from app.schemas.contrato import ContratoCreate

def get_all_contratos(db: Session, search: str = None, limit: int = 10, offset: int = 0, sort_by: str = "id", order: str = "desc"):
    query = db.query(Contrato).options(joinedload(Contrato.empresa))
    if search:
        query = query.filter(
            or_(
                Contrato.contrato.ilike(f"%{search}%"),
                Contrato.nombre_completo.ilike(f"%{search}%"),
                Contrato.nombre_corto.ilike(f"%{search}%")
            )
        )
    
    total = query.count()
    
    if hasattr(Contrato, sort_by):
        col = getattr(Contrato, sort_by)
        if order == "desc":
            query = query.order_by(col.desc())
        else:
            query = query.order_by(col.asc())
    else:
        query = query.order_by(Contrato.id.desc())

    contratos = query.offset(offset).limit(limit).all()
    return contratos, total

def create_contrato(db: Session, contrato_in: ContratoCreate):
    db_contrato = Contrato(
        contrato=contrato_in.contrato,
        fk_empresa=contrato_in.fk_empresa,
        nombre_corto=contrato_in.nombre_corto,
        nombre_completo=contrato_in.nombre_completo,
        direccion=contrato_in.direccion,
        fecha_iniciacion_contrato=contrato_in.fecha_iniciacion_contrato,
        fecha_terminacion_contrato=contrato_in.fecha_terminacion_contrato,
        sector_economico=contrato_in.sector_economico,
        estado=contrato_in.estado,
        fk_coordinador=contrato_in.fk_coordinador
    )
    db.add(db_contrato)
    db.commit()
    db.refresh(db_contrato)
    return db_contrato

def update_contrato(db: Session, contrato_id: int, contrato_in: ContratoCreate):
    db_contrato = db.query(Contrato).filter(Contrato.id == contrato_id).first()
    if db_contrato:
        db_contrato.contrato = contrato_in.contrato
        db_contrato.fk_empresa = contrato_in.fk_empresa
        db_contrato.nombre_corto = contrato_in.nombre_corto
        db_contrato.nombre_completo = contrato_in.nombre_completo
        db_contrato.direccion = contrato_in.direccion
        db_contrato.fecha_iniciacion_contrato = contrato_in.fecha_iniciacion_contrato
        db_contrato.fecha_terminacion_contrato = contrato_in.fecha_terminacion_contrato
        db_contrato.sector_economico = contrato_in.sector_economico
        db_contrato.estado = contrato_in.estado
        db_contrato.fk_coordinador = contrato_in.fk_coordinador
        db.commit()
        db.refresh(db_contrato)
    return db_contrato

def delete_contrato(db: Session, contrato_id: int):
    db_contrato = db.query(Contrato).filter(Contrato.id == contrato_id).first()
    if db_contrato:
        db.delete(db_contrato)
        db.commit()
        return True
    return False

def get_contrato_by_id(db: Session, contrato_id: int):
    return db.query(Contrato).filter(Contrato.id == contrato_id).first()
