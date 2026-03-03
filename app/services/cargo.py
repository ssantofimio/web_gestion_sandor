from sqlalchemy.orm import Session
from app.models.auxiliar import Cargo
from app.schemas.cargo import CargoCreate

def get_all_cargos(db: Session, search: str = None, offset: int = 0, limit: int = 10, sort_by: str = "cargo", order: str = "asc"):
    query = db.query(Cargo)
    if search:
        query = query.filter(Cargo.cargo.ilike(f"%{search}%"))
    
    total = query.count()
    
    # Ordenamiento dinámico
    if hasattr(Cargo, sort_by):
        col = getattr(Cargo, sort_by)
        if order == "desc":
            query = query.order_by(col.desc())
        else:
            query = query.order_by(col.asc())
    else:
        query = query.order_by(Cargo.id.desc())

    cargos = query.offset(offset).limit(limit).all()
    return cargos, total

def get_cargo_by_id(db: Session, cargo_id: int):
    return db.query(Cargo).filter(Cargo.id == cargo_id).first()

def create_cargo(db: Session, cargo_in: CargoCreate):
    db_cargo = Cargo(**cargo_in.dict())
    db.add(db_cargo)
    db.commit()
    db.refresh(db_cargo)
    return db_cargo

def update_cargo(db: Session, cargo_id: int, cargo_in: CargoCreate):
    db_cargo = get_cargo_by_id(db, cargo_id)
    if db_cargo:
        db_cargo.cargo = cargo_in.cargo
        db.commit()
        db.refresh(db_cargo)
    return db_cargo

def delete_cargo(db: Session, cargo_id: int):
    db_cargo = get_cargo_by_id(db, cargo_id)
    if db_cargo:
        db.delete(db_cargo)
        db.commit()
        return True
    return False
