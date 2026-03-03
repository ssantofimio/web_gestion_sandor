from sqlalchemy.orm import Session, joinedload
from sqlalchemy import desc
from app.models.proceso import Proceso
from app.models.candidato import Candidato
from app.models.vacante import Vacante
from app.models.requisicion_personal import RequisicionPersonal, RequisicionLocalizacion
from app.models.perfil_laboral import PerfilLaboral
from app.models.contrato import Contrato
from app.models.auxiliar import Cargo
from typing import Optional

def get_procesos(db: Session, skip: int = 0, limit: int = 100, search: Optional[str] = None, sort_by: Optional[str] = "id", order: Optional[str] = "desc"):
    query = db.query(Proceso).options(
        joinedload(Proceso.vacante).joinedload(Vacante.requisicion).joinedload(RequisicionPersonal.localizaciones).joinedload(RequisicionLocalizacion.sede),
        joinedload(Proceso.candidato)
    )
    
    # Asegurar joins para ordenamiento si es necesario
    if sort_by in ["candidato", "vacante"] or search:
        query = query.outerjoin(Proceso.candidato).outerjoin(Proceso.vacante)

    if search:
        query = query.filter(
            (Candidato.first_name.ilike(f"%{search}%")) |
            (Candidato.last_name.ilike(f"%{search}%")) |
            (Candidato.identificacion.ilike(f"%{search}%")) |
            (Vacante.nombre_vacante.ilike(f"%{search}%"))
        )

    # Lógica de ordenamiento
    sort_column = Proceso.id
    if sort_by == "candidato":
        sort_column = Candidato.first_name
    elif sort_by == "vacante":
        sort_column = Vacante.nombre_vacante
    elif sort_by == "estado_proceso":
        sort_column = Proceso.estado_proceso
    elif sort_by == "id":
        sort_column = Proceso.id

    if order == "desc":
        query = query.order_by(desc(sort_column))
    else:
        query = query.order_by(sort_column)

    return query.offset(skip).limit(limit).all()

def count_procesos(db: Session, search: Optional[str] = None):
    query = db.query(Proceso)
    if search:
        query = query.join(Candidato).join(Vacante).filter(
            (Candidato.first_name.ilike(f"%{search}%")) |
            (Candidato.last_name.ilike(f"%{search}%")) |
            (Candidato.identificacion.ilike(f"%{search}%")) |
            (Vacante.nombre_vacante.ilike(f"%{search}%"))
        )
    return query.count()

def get_proceso_by_id(db: Session, proceso_id: int):
    return db.query(Proceso).options(
        joinedload(Proceso.vacante).joinedload(Vacante.requisicion).joinedload(RequisicionPersonal.perfil).joinedload(PerfilLaboral.cargo),
        joinedload(Proceso.vacante).joinedload(Vacante.requisicion).joinedload(RequisicionPersonal.perfil).joinedload(PerfilLaboral.contrato),
        joinedload(Proceso.candidato)
    ).filter(Proceso.id == proceso_id).first()

def get_procesos_by_vacante(db: Session, vacante_id: int):
    return db.query(Proceso).options(joinedload(Proceso.candidato)).filter(Proceso.id_vacante == vacante_id).all()
