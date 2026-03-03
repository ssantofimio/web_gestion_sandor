import sys
import os

sys.path.append(os.getcwd())

from app.db.session import SessionLocal
from app.models.empresa import Empresa
from app.models.contrato import Contrato
from app.models.perfil_laboral import PerfilLaboral
from app.models.requisicion_personal import RequisicionPersonal, RequisicionLocalizacion
from sqlalchemy.orm import joinedload

db = SessionLocal()
try:
    print("Iniciando verificación...")
    req = db.query(RequisicionPersonal).options(
        joinedload(RequisicionPersonal.localizaciones).joinedload(RequisicionLocalizacion.sede)
    ).order_by(RequisicionPersonal.id.desc()).first()

    if req:
        print(f"Requisición ID: {req.id}")
        print(f"Número de localizaciones: {len(req.localizaciones)}")
        for l in req.localizaciones:
            name = l.sede.name if l.sede else "NONE"
            print(f"  Entry: {l.id} - Sede: {name}")
    else:
        print("No se encontraron requisiciones.")
except Exception as e:
    print(f"Ocurrió un error: {e}")
finally:
    db.close()
