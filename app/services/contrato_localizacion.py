from sqlalchemy.orm import Session, joinedload
from app.models.contrato_localizacion import ContratoLocalizacion
from app.models.auxiliar import Municipio
from app.schemas.contrato_localizacion import ContratoLocalizacionCreate, ContratoLocalizacionUpdate

def _update_hierarchy_recursive(db: Session, loc: ContratoLocalizacion):
    """
    Actualiza recursivamente el complete_name y level de una sede y sus descendientes.
    """
    if loc.parent:
        loc.level = loc.parent.level + 1
        loc.complete_name = f"{loc.parent.complete_name} > {loc.name}"
    else:
        loc.level = 0
        loc.complete_name = loc.name
    
    db.add(loc)
    
    # Actualizar hijos
    for child in loc.children:
        _update_hierarchy_recursive(db, child)

def get_all_localizaciones(db: Session, search: str = None, limit: int = 10, offset: int = 0, sort_by: str = "complete_name", order: str = "asc"):
    query = db.query(ContratoLocalizacion).options(
        joinedload(ContratoLocalizacion.contrato),
        joinedload(ContratoLocalizacion.parent),
        joinedload(ContratoLocalizacion.municipio)
    )
    
    if search:
        query = query.filter(
            (ContratoLocalizacion.name.ilike(f"%{search}%")) | 
            (ContratoLocalizacion.complete_name.ilike(f"%{search}%"))
        )
    
    total = query.count()
    
    # Ordenamiento dinámico
    if order == "desc":
        query = query.order_by(getattr(ContratoLocalizacion, sort_by).desc())
    else:
        query = query.order_by(getattr(ContratoLocalizacion, sort_by).asc())
        
    localizaciones = query.limit(limit).offset(offset).all()
    return localizaciones, total

def get_localizacion_by_id(db: Session, localizacion_id: int):
    return db.query(ContratoLocalizacion).filter(ContratoLocalizacion.id == localizacion_id).first()

def create_localizacion(db: Session, localizacion_in: ContratoLocalizacionCreate):
    db_localizacion = ContratoLocalizacion(**localizacion_in.dict())
    
    # Lógica de jerarquía inicial
    if db_localizacion.parent_id:
        parent = get_localizacion_by_id(db, db_localizacion.parent_id)
        if parent:
            db_localizacion.level = parent.level + 1
            db_localizacion.complete_name = f"{parent.complete_name} > {db_localizacion.name}"
    else:
        db_localizacion.level = 0
        db_localizacion.complete_name = db_localizacion.name
        
    db.add(db_localizacion)
    db.commit()
    db.refresh(db_localizacion)
    return db_localizacion

def update_localizacion(db: Session, localizacion_id: int, localizacion_in: ContratoLocalizacionUpdate):
    db_localizacion = get_localizacion_by_id(db, localizacion_id)
    if not db_localizacion:
        return None
    
    update_data = localizacion_in.dict(exclude_unset=True)
    for key, value in update_data.items():
        setattr(db_localizacion, key, value)
    
    # Recalcular jerarquía de este nodo y sus hijos
    _update_hierarchy_recursive(db, db_localizacion)
    
    db.commit()
    db.refresh(db_localizacion)
    return db_localizacion

def delete_localizacion(db: Session, localizacion_id: int):
    db_localizacion = get_localizacion_by_id(db, localizacion_id)
    if db_localizacion:
        db.delete(db_localizacion)
        db.commit()
        return True
    return False
