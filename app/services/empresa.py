from sqlalchemy.orm import Session
from app.models.empresa import Empresa

from sqlalchemy import or_

from app.schemas.empresa import EmpresaCreate

def get_all_empresas(db: Session, search: str = None, limit: int = 10, offset: int = 0, sort_by: str = "id", order: str = "desc"):
    query = db.query(Empresa)
    if search:
        query = query.filter(
            or_(
                Empresa.empresa.ilike(f"%{search}%"),
                Empresa.nit.ilike(f"%{search}%"),
                Empresa.nombre_corto.ilike(f"%{search}%")
            )
        )
    
    total = query.count()
    
    # Ordenamiento dinámico
    if hasattr(Empresa, sort_by):
        col = getattr(Empresa, sort_by)
        if order == "desc":
            query = query.order_by(col.desc())
        else:
            query = query.order_by(col.asc())
    else:
        query = query.order_by(Empresa.id.desc())

    empresas = query.offset(offset).limit(limit).all()
    return empresas, total

def create_empresa(db: Session, empresa_in: EmpresaCreate):
    db_empresa = Empresa(
        empresa=empresa_in.empresa,
        nit=empresa_in.nit,
        nombre_corto=empresa_in.nombre_corto,
        estado=empresa_in.estado
    )
    db.add(db_empresa)
    db.commit()
    db.refresh(db_empresa)
    return db_empresa

def update_empresa(db: Session, empresa_id: int, empresa_in: EmpresaCreate):
    db_empresa = db.query(Empresa).filter(Empresa.id == empresa_id).first()
    if db_empresa:
        db_empresa.empresa = empresa_in.empresa
        db_empresa.nit = empresa_in.nit
        db_empresa.nombre_corto = empresa_in.nombre_corto
        db_empresa.estado = empresa_in.estado
        db.commit()
        db.refresh(db_empresa)
    return db_empresa

def has_dependencies(db: Session, empresa_id: int):
    # Tablas identificadas con dependencias
    # 1. contratos.fk_empresa
    # 2. slc_firma_zapsing.empresa (Asumiendo que es el nombre o ID, si es ID validamos)
    # 3. gh_ingresos.fk_empresa
    
    from sqlalchemy import text
    
    queries = [
        "SELECT 1 FROM contratos WHERE fk_empresa = :id LIMIT 1",
        "SELECT 1 FROM gh_ingresos WHERE fk_empresa = :id LIMIT 1"
    ]
    
    for query in queries:
        try:
            result = db.execute(text(query), {"id": empresa_id}).fetchone()
            if result:
                return True
        except:
            # Si la tabla no existe en este ambiente, la ignoramos
            continue
            
    return False

def delete_empresa(db: Session, empresa_id: int):
    db_empresa = db.query(Empresa).filter(Empresa.id == empresa_id).first()
    if db_empresa:
        db.delete(db_empresa)
        db.commit()
        return True
    return False

def get_empresa_by_id(db: Session, empresa_id: int):
    return db.query(Empresa).filter(Empresa.id == empresa_id).first()
