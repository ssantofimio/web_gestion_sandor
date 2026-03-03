from typing import Optional, List
from fastapi import FastAPI, Depends, HTTPException, status, Request, Form, File, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy import text
from sqlalchemy.orm import Session, joinedload
from datetime import date, timedelta, datetime
import math
import os
import shutil

from app.core.config import settings
from app.db.session import get_db
from app.services.auth import authenticate_user, get_user_by_username
from app.services.empresa import get_all_empresas, create_empresa, update_empresa, delete_empresa, has_dependencies, get_empresa_by_id
from app.services.candidato import get_all_candidatos, get_candidato_by_id, create_candidato, update_candidato, delete_candidato
from app.services.cargo import get_all_cargos, get_cargo_by_id, create_cargo, update_cargo, delete_cargo
from app.services.contrato import get_all_contratos, get_contrato_by_id, create_contrato, update_contrato, delete_contrato
from app.services.perfil_laboral import get_all_perfiles, get_perfil_by_id, create_perfil, update_perfil, delete_perfil
from app.services.contrato_localizacion import get_all_localizaciones, get_localizacion_by_id, create_localizacion, update_localizacion, delete_localizacion
from app.services.riesgo_arl import get_riesgos_arl, count_riesgos_arl, create_riesgo_arl, update_riesgo_arl, delete_riesgo_arl
from app.services.usuario import (
    get_all_usuarios, count_usuarios, get_usuario_by_id,
    create_usuario, update_usuario, change_password, delete_usuario, exists_username
)
from app.services.requisicion_personal import get_requisiciones, count_requisiciones, create_requisicion, update_requisicion, delete_requisicion
from app.services import vacante as vacante_service
from app.services import proceso as proceso_service
from app.schemas.empresa import EmpresaCreate
from app.schemas.candidato import CandidatoCreate
from app.schemas.cargo import CargoCreate
from app.schemas.contrato import ContratoCreate
from app.schemas.perfil_laboral import PerfilLaboralCreate
from app.schemas.contrato_localizacion import ContratoLocalizacionCreate, ContratoLocalizacionUpdate
from app.schemas.riesgo_arl import RiesgoARLCreate, RiesgoARLUpdate
from app.schemas.usuario import UsuarioCreate, UsuarioUpdate, UsuarioChangePassword
from app.schemas.requisicion_personal import RequisicionPersonalCreate, RequisicionPersonalUpdate
from app.models.candidato import Candidato
from app.models.empresa import Empresa
from app.models.auxiliar import Municipio, Departamento, Pais
from app.models.contrato_localizacion import ContratoLocalizacion
from app.models.requisicion_personal import RequisicionPersonal
from app.models.user import AuthUser, Group
from app.core.security import create_access_token
from app.core.config import settings
from jose import jwt, JWTError

app = FastAPI(title=settings.PROJECT_NAME)

# Configuración de CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Montar archivos estáticos y plantillas
app.mount("/static", StaticFiles(directory="app/static"), name="static")

# Inyectar settings y estado de seguridad globalmente en las plantillas
def security_context(request: Request):
    return {
        "is_impersonating": getattr(request.state, "is_impersonating", False),
        "impersonated_user": getattr(request.state, "impersonated_user", None),
        "permisos": getattr(request.state, "permisos", {})
    }

templates = Jinja2Templates(directory="app/templates", context_processors=[security_context])

# Filtro global para evitar que los valores 'None' se muestren como texto en las plantillas
def jinja2_finalize(value):
    return "" if value is None else value

templates.env.finalize = jinja2_finalize
templates.env.globals['settings'] = settings

# Context processor: inyecta is_impersonating e impersonated_user en todos los templates
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request as StarletteRequest

# Excepción personalizada para redirecciones de seguridad
class AuthException(Exception):
    def __init__(self, url: str):
        self.url = url

@app.exception_handler(AuthException)
async def auth_exception_handler(request: Request, exc: AuthException):
    return RedirectResponse(url=exc.url, status_code=status.HTTP_303_SEE_OTHER)

class ImpersonationMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        request.state.is_impersonating = False
        request.state.impersonated_user = None
        request.state.permisos = {}  # Inicializar permisos vacíos por defecto
        response = await call_next(request)
        return response

app.add_middleware(ImpersonationMiddleware)

# templates.env.globals["make_jinja_context"] = make_jinja_context (Eliminado en favor de context_processors)

# Middleware de autenticación con soporte de impersonación y validación de grupos Django
def get_current_user_from_cookie(request: Request, db: Session = Depends(get_db)):
    token = request.cookies.get("access_token")
    if not token:
        return None
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
        username: str = payload.get("sub")
        if username is None:
            return None
        
        # Obtenemos al usuario real con sus grupos y perfil de seguridad
        from sqlalchemy.orm import joinedload
        from app.models.perfil_permiso import UsuarioPerfil, PerfilPermiso
        
        # 1. Obtener usuario real
        real_user = db.query(AuthUser).options(joinedload(AuthUser.groups)).filter(AuthUser.username == username).first()
        if real_user is None:
            return None

        # 2. Validación de grupos para el usuario real (Solo Administradores o Gestion Sandor)
        if not real_user.is_superuser:
            allowed_groups = {"Administradores", "Gestion Sandor"}
            user_groups = {g.name for g in real_user.groups}
            if not (allowed_groups & user_groups):
                return None

        # 3. Detectar Impersonación
        effective_user = real_user
        impersonate_id = request.cookies.get("impersonate_user_id")
        is_impersonating = False
        
        if impersonate_id and (real_user.is_staff or real_user.is_superuser):
            try:
                target = get_usuario_by_id(db, int(impersonate_id))
                if target:
                    effective_user = target
                    is_impersonating = True
            except (ValueError, Exception):
                pass

        # 4. Cargar Permisos para el usuario EFECTIVO
        usuario_perfil = db.query(UsuarioPerfil).filter(UsuarioPerfil.fk_user == effective_user.id).first()
        
        # SI NO ES ADMIN Y NO TIENE PERFIL -> REDIRIGIR A PÁGINA DE AVISO
        if not (effective_user.is_superuser or effective_user.is_staff):
            if not usuario_perfil:
                # Si no tiene perfil, lanzamos excepción para que el handler lo mueva a /sin-perfil
                # OJO: No podemos redirigir si ya estamos en /sin-perfil para evitar bucle
                if request.url.path not in ["/sin-perfil", "/login", "/logout", "/static"]:
                    raise AuthException(url="/sin-perfil")

        todos_los_modulos = [
            'dashboard', 'empresas', 'contratos', 'departamentos', 'municipios', 
            'config_db', 'config_identidad', 'usuarios', 'perfiles',
            'procesos', 'requisiciones', 'vacantes', 'candidatos',
            'cargos', 'riesgos_arl', 'perfiles_laborales', 'localizaciones'
        ]
        
        # Inicializar todos los módulos en False por defecto
        permisos_dict = {m: {"ver": False, "crear": False, "editar": False, "borrar": False} for m in todos_los_modulos}

        if effective_user.is_superuser or effective_user.is_staff:
            # Si el usuario que estamos viendo (real o impersonado) es admin, tiene todo
            for m in todos_los_modulos:
                permisos_dict[m] = {"ver": True, "crear": True, "editar": True, "borrar": True}
        else:
            # Cargar del perfil del usuario efectivo
            if usuario_perfil:
                permisos = db.query(PerfilPermiso).filter(PerfilPermiso.fk_perfil == usuario_perfil.fk_perfil).all()
                for p in permisos:
                    if p.modulo in permisos_dict:
                        permisos_dict[p.modulo] = {
                            "ver": p.can_ver,
                            "crear": p.can_crear,
                            "editar": p.can_editar,
                            "borrar": p.can_borrar
                        }
        
        # 5. Inyectar en el estado de la solicitud
        request.state.permisos = permisos_dict
        request.state.is_impersonating = is_impersonating
        request.state.real_user = real_user
        request.state.impersonated_user = effective_user if is_impersonating else None
        
        return effective_user
    except JWTError:
        return None
    except AuthException as e:
        raise e

# Dependencia para verificar permisos granulares
def verificar_permiso(modulo: str, accion: str = "ver"):
    async def wrapper(request: Request, user=Depends(get_current_user_from_cookie)):
        if not user:
            raise AuthException(url="/login")
        
        permisos = getattr(request.state, "permisos", {})
        p_modulo = permisos.get(modulo, {})
        
        if not p_modulo.get(accion, False):
            # Si no tiene permiso, lo mandamos al dashboard con un aviso
            raise AuthException(url="/?error=sin_permiso")
        
        return user
    return wrapper


from app.models.auxiliar import Cargo, RiesgoARL, TipoIdentificacion, Municipio
from app.models.requisicion_personal import RequisicionPersonal

# --- RUTAS DE AVISO ---
@app.get("/sin-perfil", response_class=HTMLResponse)
def page_sin_perfil(request: Request, user=Depends(get_current_user_from_cookie)):
    if not user:
        return RedirectResponse(url="/login")
    return templates.TemplateResponse("pages/sin_perfil.html", {"request": request, "user": user})

# --- HOME / DASHBOARD ---
@app.get("/", response_class=HTMLResponse)
def home(request: Request, user=Depends(verificar_permiso("dashboard", "ver")), db: Session = Depends(get_db)):
    if not user:
        return RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)
    
    # Métricas para el Dashboard de Gestión Humana
    stats = {
        "vacantes": vacante_service.count_vacantes(db),
        "procesos": proceso_service.count_procesos(db),
        "requisiciones": count_requisiciones(db),
        "usuarios": count_usuarios(db)
    }
    
    # Procesos más recientes
    recent_processes = proceso_service.get_procesos(db, limit=5)
    
    return templates.TemplateResponse("pages/dashboard.html", {
        "request": request, 
        "user": user,
        "stats": stats,
        "recent_processes": recent_processes
    })

@app.get("/empresas", response_class=HTMLResponse)
def list_empresas(
    request: Request, 
    search: str = None, 
    page: int = 1, 
    per_page: int = 10,
    sort_by: str = "id",
    order: str = "desc",
    user=Depends(verificar_permiso("empresas", "ver")), 
    db: Session = Depends(get_db)
):
    if not user:
        return RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)
    
    offset = (page - 1) * per_page
    empresas, total = get_all_empresas(db, search=search, limit=per_page, offset=offset, sort_by=sort_by, order=order)
    
    total_pages = (total + per_page - 1) // per_page
    
    return templates.TemplateResponse("pages/empresas.html", {
        "request": request, 
        "user": user, 
        "empresas": empresas, 
        "search": search,
        "page": page,
        "per_page": per_page,
        "total": total,
        "total_pages": total_pages,
        "sort_by": sort_by,
        "order": order
    })

@app.post("/empresas/create")
def process_create_empresa(
    request: Request,
    empresa: str = Form(...),
    nit: str = Form(None),
    nombre_corto: str = Form(None),
    user=Depends(get_current_user_from_cookie),
    db: Session = Depends(get_db)
):
    if not user:
        return RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)
    
    empresa_in = EmpresaCreate(empresa=empresa, nit=nit, nombre_corto=nombre_corto)
    create_empresa(db, empresa_in)
    return RedirectResponse(url="/empresas?success=created", status_code=status.HTTP_303_SEE_OTHER)

@app.post("/empresas/update/{empresa_id}")
def process_update_empresa(
    empresa_id: int,
    request: Request,
    empresa: str = Form(...),
    nit: str = Form(None),
    nombre_corto: str = Form(None),
    user=Depends(get_current_user_from_cookie),
    db: Session = Depends(get_db)
):
    if not user:
        return RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)
    
    empresa_in = EmpresaCreate(empresa=empresa, nit=nit, nombre_corto=nombre_corto)
    update_empresa(db, empresa_id, empresa_in)
    return RedirectResponse(url="/empresas?success=updated", status_code=status.HTTP_303_SEE_OTHER)

@app.get("/api/empresas/{empresa_id}")
def get_empresa_api(
    empresa_id: int,
    user=Depends(get_current_user_from_cookie),
    db: Session = Depends(get_db)
):
    if not user:
        return {"error": "Not authenticated"}
    empresa = get_empresa_by_id(db, empresa_id)
    if not empresa:
        return {"error": "Empresa not found"}
    return {
        "id": empresa.id,
        "empresa": empresa.empresa,
        "nit": empresa.nit,
        "nombre_corto": empresa.nombre_corto,
        "estado": empresa.estado
    }

# --- CARGOS ---
@app.get("/administracion/cargos", response_class=HTMLResponse)
def list_cargos(
    request: Request,
    search: str = None,
    page: int = 1,
    per_page: int = 10,
    sort_by: str = "cargo",
    order: str = "asc",
    user=Depends(verificar_permiso("cargos", "ver")),
    db: Session = Depends(get_db)
):
    if not user:
        return RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)
    
    offset = (page - 1) * per_page
    cargos, total = get_all_cargos(db, search=search, offset=offset, limit=per_page, sort_by=sort_by, order=order)
    total_pages = (total + per_page - 1) // per_page
    
    return templates.TemplateResponse("pages/cargos.html", {
        "request": request,
        "user": user,
        "cargos": cargos,
        "search": search,
        "page": page,
        "per_page": per_page,
        "total": total,
        "total_pages": total_pages,
        "sort_by": sort_by,
        "order": order
    })

@app.post("/administracion/cargos/create")
def process_create_cargo(
    request: Request,
    cargo: str = Form(...),
    user=Depends(get_current_user_from_cookie),
    db: Session = Depends(get_db)
):
    if not user:
        return RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)
    
    cargo_in = CargoCreate(cargo=cargo)
    create_cargo(db, cargo_in)
    return RedirectResponse(url="/administracion/cargos?success=created", status_code=status.HTTP_303_SEE_OTHER)

@app.post("/administracion/cargos/update/{cargo_id}")
def process_update_cargo(
    cargo_id: int,
    request: Request,
    cargo: str = Form(...),
    user=Depends(get_current_user_from_cookie),
    db: Session = Depends(get_db)
):
    if not user:
        return RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)
    
    cargo_in = CargoCreate(cargo=cargo)
    update_cargo(db, cargo_id, cargo_in)
    return RedirectResponse(url="/administracion/cargos?success=updated", status_code=status.HTTP_303_SEE_OTHER)

@app.post("/administracion/cargos/delete/{cargo_id}")
def process_delete_cargo(
    cargo_id: int,
    user=Depends(get_current_user_from_cookie),
    db: Session = Depends(get_db)
):
    if not user:
        return RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)
    
    delete_cargo(db, cargo_id)
    return RedirectResponse(url="/administracion/cargos?success=deleted", status_code=status.HTTP_303_SEE_OTHER)

# --- Riesgos ARL ---
@app.get("/administracion/riesgos_arl", response_class=HTMLResponse)
def list_riesgos_arl(
    request: Request,
    search: str = None,
    page: int = 1,
    per_page: int = 10,
    user=Depends(verificar_permiso("riesgos_arl", "ver")),
    db: Session = Depends(get_db)
):
    if not user:
        return RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)
    
    offset = (page - 1) * per_page
    riesgos = get_riesgos_arl(db, search=search, limit=per_page, skip=offset)
    total = count_riesgos_arl(db, search=search)
    total_pages = (total + per_page - 1) // per_page

    return templates.TemplateResponse("pages/riesgos_arl.html", {
        "request": request,
        "user": user,
        "riesgos": riesgos,
        "search": search,
        "page": page,
        "per_page": per_page,
        "total": total,
        "total_pages": total_pages
    })

@app.post("/administracion/riesgos_arl/create")
def process_create_riesgo_arl(
    request: Request,
    clase: str = Form(...),
    valor: float = Form(...),
    user=Depends(get_current_user_from_cookie),
    db: Session = Depends(get_db)
):
    if not user:
        return RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)
    
    riesgo_in = RiesgoARLCreate(clase=clase, valor=valor)
    create_riesgo_arl(db, riesgo_in)
    return RedirectResponse(url="/administracion/riesgos_arl?success=created", status_code=status.HTTP_303_SEE_OTHER)

@app.post("/administracion/riesgos_arl/update/{riesgo_id}")
def process_update_riesgo_arl(
    riesgo_id: int,
    clase: str = Form(...),
    valor: float = Form(...),
    user=Depends(get_current_user_from_cookie),
    db: Session = Depends(get_db)
):
    if not user:
        return RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)
    
    riesgo_in = RiesgoARLUpdate(clase=clase, valor=valor)
    update_riesgo_arl(db, riesgo_id, riesgo_in)
    return RedirectResponse(url="/administracion/riesgos_arl?success=updated", status_code=status.HTTP_303_SEE_OTHER)

@app.post("/administracion/riesgos_arl/delete/{riesgo_id}")
def process_delete_riesgo_arl(
    riesgo_id: int,
    user=Depends(get_current_user_from_cookie),
    db: Session = Depends(get_db)
):
    if not user:
        return RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)
    
    delete_riesgo_arl(db, riesgo_id)
    return RedirectResponse(url="/administracion/riesgos_arl?success=deleted", status_code=status.HTTP_303_SEE_OTHER)

# --- Requisición de Personal ---
@app.get("/gestion_humana/requisiciones", response_class=HTMLResponse)
def list_requisiciones(
    request: Request,
    search: str = None,
    page: int = 1,
    per_page: int = 10,
    sort_by: str = "id",
    order: str = "desc",
    user=Depends(verificar_permiso("requisiciones", "ver")),
    db: Session = Depends(get_db)
):
    if not user:
        return RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)
    
    offset = (page - 1) * per_page
    requisiciones = get_requisiciones(db, search=search, limit=per_page, skip=offset, sort_by=sort_by, order=order)
    total = count_requisiciones(db, search=search)
    total_pages = (total + per_page - 1) // per_page
    
    perfiles = get_all_perfiles(db, limit=1000)[0]  # Obtenemos todos los perfiles para el selector
    municipios = db.query(Municipio).all() # Para el selector de ciudad
    sedes = db.query(ContratoLocalizacion).all() # Para el selector de localizaciones

    return templates.TemplateResponse("pages/requisicion_personal.html", {
        "request": request,
        "user": user,
        "requisiciones": requisiciones,
        "perfiles": perfiles,
        "municipios": municipios,
        "sedes": sedes,
        "search": search,
        "page": page,
        "per_page": per_page,
        "total": total,
        "total_pages": total_pages,
        "sort_by": sort_by,
        "order": order
    })

@app.get("/gestion_humana/requisiciones/nueva", response_class=HTMLResponse)
def new_requisicion(
    request: Request,
    user=Depends(get_current_user_from_cookie),
    db: Session = Depends(get_db)
):
    if not user:
        return RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)
    
    perfiles = get_all_perfiles(db, limit=1000)[0]
    municipios = db.query(Municipio).all()
    sedes = db.query(ContratoLocalizacion).all()

    return templates.TemplateResponse("pages/requisicion_form.html", {
        "request": request,
        "user": user,
        "perfiles": perfiles,
        "municipios": municipios,
        "sedes": sedes,
        "requisicion": None
    })

@app.get("/gestion_humana/requisiciones/editar/{req_id}", response_class=HTMLResponse)
def edit_requisicion_page(
    request: Request,
    req_id: int,
    user=Depends(get_current_user_from_cookie),
    db: Session = Depends(get_db)
):
    if not user:
        return RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)
    
    # Forzar carga de modelos para resolver relaciones
    from app.models.empresa import Empresa
    from app.models.contrato import Contrato
    from app.models.perfil_laboral import PerfilLaboral
    from app.models.requisicion_personal import RequisicionLocalizacion

    requisicion = db.query(RequisicionPersonal).options(
        joinedload(RequisicionPersonal.localizaciones).joinedload(RequisicionLocalizacion.sede)
    ).filter(RequisicionPersonal.id == req_id).first()
    if not requisicion:
        raise HTTPException(status_code=404, detail="Requisición no encontrada")
    
    perfiles = get_all_perfiles(db, limit=1000)[0]
    municipios = db.query(Municipio).all()
    sedes = db.query(ContratoLocalizacion).all()
    selected_locs = [loc.id_localizacion for loc in requisicion.localizaciones]

    return templates.TemplateResponse("pages/requisicion_form.html", {
        "request": request,
        "user": user,
        "perfiles": perfiles,
        "municipios": municipios,
        "sedes": sedes,
        "requisicion": requisicion,
        "selected_locs": selected_locs
    })

@app.post("/gestion_humana/requisiciones/create")
def process_create_requisicion(
    request: Request,
    fk_perfil: int = Form(...),
    cantidad_requerida: int = Form(...),
    salario: int = Form(0),
    jornada: str = Form(None),
    horas_semanales: int = Form(None),
    tipo_contrato: str = Form(None),
    forma_pago: str = Form(None),
    auxilio_transporte: int = Form(0),
    rodamiento: int = Form(0),
    auxilio_extralegal: int = Form(0),
    valor_variable: int = Form(0),
    fk_ciudad_servicio: int = Form(None),
    observacion: str = Form(None),
    localizaciones: List[int] = Form([]), estado_requision: int = Form(1),
    user=Depends(get_current_user_from_cookie),
    db: Session = Depends(get_db)
):
    if not user:
        return RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)
    
    if salario <= 0:
        raise HTTPException(status_code=400, detail="El salario debe ser mayor a cero.")
    if not localizaciones or len(localizaciones) == 0:
        raise HTTPException(status_code=400, detail="Debe asociar al menos una sede a la requisición.")
    
    requisicion_in = RequisicionPersonalCreate(
        fk_perfil=fk_perfil,
        cantidad_requerida=cantidad_requerida,
        salario=salario,
        jornada=jornada,
        horas_semanales=horas_semanales,
        tipo_contrato=tipo_contrato,
        forma_pago=forma_pago,
        auxilio_transporte=auxilio_transporte,
        rodamiento=rodamiento,
        auxilio_extralegal=auxilio_extralegal,
        valor_variable=valor_variable,
        fk_ciudad_servicio=fk_ciudad_servicio,
        observacion=observacion,
        localizaciones=localizaciones, estado_requision=estado_requision
    )
    create_requisicion(db, requisicion_in)
    return RedirectResponse(url="/gestion_humana/requisiciones?success=created", status_code=status.HTTP_303_SEE_OTHER)

@app.post("/gestion_humana/requisiciones/update/{req_id}")
def process_update_requisicion(
    req_id: int,
    fk_perfil: int = Form(...),
    cantidad_requerida: int = Form(...),
    salario: int = Form(0),
    jornada: str = Form(None),
    horas_semanales: int = Form(None),
    tipo_contrato: str = Form(None),
    forma_pago: str = Form(None),
    auxilio_transporte: int = Form(0),
    rodamiento: int = Form(0),
    auxilio_extralegal: int = Form(0),
    valor_variable: int = Form(0),
    fk_ciudad_servicio: int = Form(None),
    observacion: str = Form(None),
    localizaciones: List[int] = Form([]), estado_requision: int = Form(1),
    user=Depends(get_current_user_from_cookie),
    db: Session = Depends(get_db)
):
    if not user:
        return RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)
    
    if salario <= 0:
        raise HTTPException(status_code=400, detail="El salario debe ser mayor a cero.")
    if not localizaciones or len(localizaciones) == 0:
        raise HTTPException(status_code=400, detail="Debe asociar al menos una sede a la requisición.")
    
    # Forzar carga de modelos para resolver relaciones
    from app.models.contrato import Contrato
    from app.models.empresa import Empresa
    from app.models.perfil_laboral import PerfilLaboral
    from app.models.requisicion_personal import RequisicionLocalizacion

    requisicion = db.query(RequisicionPersonal).options(
        joinedload(RequisicionPersonal.localizaciones).joinedload(RequisicionLocalizacion.sede)
    ).filter(RequisicionPersonal.id == req_id).first()
    if not requisicion:
        raise HTTPException(status_code=404, detail="Requisición no encontrada")
    
    requisicion_in = RequisicionPersonalUpdate(
        fk_perfil=fk_perfil,
        cantidad_requerida=cantidad_requerida,
        salario=salario,
        jornada=jornada,
        horas_semanales=horas_semanales,
        tipo_contrato=tipo_contrato,
        forma_pago=forma_pago,
        auxilio_transporte=auxilio_transporte,
        rodamiento=rodamiento,
        auxilio_extralegal=auxilio_extralegal,
        valor_variable=valor_variable,
        fk_ciudad_servicio=fk_ciudad_servicio,
        observacion=observacion,
        localizaciones=localizaciones, estado_requision=estado_requision
    )
    update_requisicion(db, requisicion, requisicion_in)
    return RedirectResponse(url="/gestion_humana/requisiciones?success=updated", status_code=status.HTTP_303_SEE_OTHER)

@app.post("/gestion_humana/requisiciones/delete/{req_id}")
def process_delete_requisicion(
    req_id: int,
    user=Depends(get_current_user_from_cookie),
    db: Session = Depends(get_db)
):
    if not user:
        return RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)
    
    try:
        delete_requisicion(db, req_id)
        return RedirectResponse(url="/gestion_humana/requisiciones?success=deleted", status_code=status.HTTP_303_SEE_OTHER)
    except ValueError as e:
        # Aquí capturamos la validación restrictiva
        return RedirectResponse(url="/gestion_humana/requisiciones?error=has_dependencies", status_code=status.HTTP_303_SEE_OTHER)

@app.get("/api/requisiciones/{req_id}")
def api_get_requisicion(
    req_id: int,
    user=Depends(get_current_user_from_cookie),
    db: Session = Depends(get_db)
):
    if not user:
        return {"error": "Unauthorized"}
    
    from app.models.requisicion_personal import RequisicionLocalizacion
    requisicion = db.query(RequisicionPersonal).options(
        joinedload(RequisicionPersonal.localizaciones).joinedload(RequisicionLocalizacion.sede)
    ).filter(RequisicionPersonal.id == req_id).first()
    if not requisicion:
        return {"error": "Requisición no encontrada"}
    
    return {
        "id": requisicion.id,
        "fk_perfil": requisicion.fk_perfil,
        "cantidad_requerida": requisicion.cantidad_requerida,
        "salario": requisicion.salario,
        "jornada": requisicion.jornada,
        "horas_semanales": requisicion.horas_semanales,
        "tipo_contrato": requisicion.tipo_contrato,
        "forma_pago": requisicion.forma_pago,
        "auxilio_transporte": requisicion.auxilio_transporte,
        "rodamiento": requisicion.rodamiento,
        "auxilio_extralegal": requisicion.auxilio_extralegal,
        "valor_variable": requisicion.valor_variable,
        "fk_ciudad_servicio": requisicion.fk_ciudad_servicio,
        "observacion": requisicion.observacion,
        "localizaciones": [loc.id_localizacion for loc in requisicion.localizaciones]
    }

# --- VACANTES ---
@app.get("/gestion_humana/vacantes", response_class=HTMLResponse)
def list_vacantes(
    request: Request,
    page: int = 1,
    per_page: int = 10,
    search: str = "",
    user=Depends(get_current_user_from_cookie),
    db: Session = Depends(get_db)
):
    if not user:
        return RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)
        
    skip = (page - 1) * per_page
    total_vacantes = vacante_service.count_vacantes(db, search=search)
    vacantes = vacante_service.get_vacantes(db, skip=skip, limit=per_page, search=search)
    
    total_pages = math.ceil(total_vacantes / per_page) if per_page > 0 else 1
    
    return templates.TemplateResponse("pages/vacante_list.html", {
        "request": request,
        "user": user,
        "vacantes": vacantes,
        "page": page,
        "total_pages": total_pages,
        "per_page": per_page,
        "search": search
    })

@app.get("/gestion_humana/vacantes/{vacante_id}", response_class=HTMLResponse)
def view_vacante_detail(
    request: Request,
    vacante_id: int,
    user=Depends(get_current_user_from_cookie),
    db: Session = Depends(get_db)
):
    if not user:
        return RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)
        
    vacante = vacante_service.get_vacante_by_id(db, vacante_id)
    if not vacante:
        raise HTTPException(status_code=404, detail="Vacante no encontrada")
        
    procesos_vinculados = proceso_service.get_procesos_by_vacante(db, vacante_id)
        
    return templates.TemplateResponse("pages/vacante_detail.html", {
        "request": request,
        "user": user,
        "vacante": vacante,
        "procesos": procesos_vinculados
    })

# --- PROCESOS ---
@app.get("/gestion_humana/procesos", response_class=HTMLResponse)
def list_procesos(
    request: Request,
    page: int = 1,
    per_page: int = 10,
    search: str = "",
    sort_by: str = "id",
    order: str = "desc",
    user=Depends(get_current_user_from_cookie),
    db: Session = Depends(get_db)
):
    if not user:
        return RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)
        
    skip = (page - 1) * per_page
    total_procesos = proceso_service.count_procesos(db, search=search)
    procesos = proceso_service.get_procesos(db, skip=skip, limit=per_page, search=search, sort_by=sort_by, order=order)
    
    total_pages = math.ceil(total_procesos / per_page) if per_page > 0 else 1
    
    return templates.TemplateResponse("pages/proceso_list.html", {
        "request": request,
        "user": user,
        "procesos": procesos,
        "page": page,
        "total_pages": total_pages,
        "per_page": per_page,
        "search": search,
        "sort_by": sort_by,
        "order": order
    })

@app.get("/gestion_humana/procesos/nuevo", response_class=HTMLResponse)
def new_proceso_view(
    request: Request,
    vacante: Optional[int] = None,
    user=Depends(get_current_user_from_cookie),
    db: Session = Depends(get_db)
):
    if not user:
        return RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)
    
    # Cargar candidatos y vacantes para los selects
    from app.services.candidato import get_all_candidatos
    candidatos, _ = get_all_candidatos(db, limit=5000)
    vacantes_db = vacante_service.get_vacantes(db, skip=0, limit=2000)

    return templates.TemplateResponse("pages/proceso_form.html", {
        "request": request,
        "user": user,
        "proceso": None,
        "candidatos": candidatos,
        "vacantes": vacantes_db,
        "vacante_preseleccionada": vacante
    })

@app.get("/gestion_humana/procesos/editar/{proceso_id}", response_class=HTMLResponse)
def edit_proceso_view(
    request: Request,
    proceso_id: int,
    user=Depends(get_current_user_from_cookie),
    db: Session = Depends(get_db)
):
    if not user:
        return RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)
        
    proceso = proceso_service.get_proceso_by_id(db, proceso_id)
    if not proceso:
        raise HTTPException(status_code=404, detail="Proceso no encontrado")
        
    # Cargar candidatos y vacantes para los selects (aunque estarán disabled en UI)
    from app.services.candidato import get_all_candidatos
    candidatos, _ = get_all_candidatos(db, limit=5000)
    vacantes_db = vacante_service.get_vacantes(db, skip=0, limit=2000)

    return templates.TemplateResponse("pages/proceso_form.html", {
        "request": request,
        "user": user,
        "proceso": proceso,
        "candidatos": candidatos,
        "vacantes": vacantes_db,
        # Si el proceso no tiene datos económicos, podemos sugerir los de la requisición en la UI
        "requisicion_defaults": proceso.vacante.requisicion if (proceso.vacante and proceso.vacante.requisicion) else None
    })

@app.post("/gestion_humana/procesos/create")
async def create_proceso(
    request: Request,
    user=Depends(get_current_user_from_cookie),
    db: Session = Depends(get_db)
):
    if not user:
        return RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)
        
    form = await request.form()
    
    # Mapeo manual de campos (bools y opcionales)
    def clean_bool(key): return form.get(key) in ['true', 'on', '1']
    def clean_float(key): return float(form.get(key)) if form.get(key) else None
    
    from app.schemas.proceso import ProcesoCreate
    proceso_data = ProcesoCreate(
        id_candidato=int(form.get('id_candidato')),
        id_vacante=int(form.get('id_vacante')),
        estado_proceso=form.get('estado_proceso'),
        referido_nuevo=form.get('referido_nuevo'),
        # Fase 1
        estado_atraccion=form.get('estado_atraccion'),
        observacion_atraccion=form.get('observacion_atraccion'),
        solicitud_documentos=clean_bool('solicitud_documentos'),
        policia=clean_bool('policia'),
        procuraduria=clean_bool('procuraduria'),
        contraloria=clean_bool('contraloria'),
        sagrilaf=clean_bool('sagrilaf'),
        compliance=clean_float('compliance'),
        curso_etiqueta_y_protocolo=clean_bool('curso_etiqueta_y_protocolo'),
        curso_manipulacion_alimentos=clean_bool('curso_manipulacion_alimentos'),
        fecha_curso_manipulacion=form.get('fecha_curso_manipulacion') if form.get('fecha_curso_manipulacion') else None,
        vacunas=form.get('vacunas'),
        # Fase 2
        estado_seleccion=form.get('estado_seleccion'),
        observacion_seleccion=form.get('observacion_seleccion'),
        cita_examenes_medicos=clean_bool('cita_examenes_medicos'),
        resultado_examen=form.get('resultado_examen'),
        informe_entrevista=clean_bool('informe_entrevista'),
        validacion_documentos=clean_bool('validacion_documentos'),
        semanas_cotizadas=int(form.get('semanas_cotizadas')) if form.get('semanas_cotizadas') else None,
        # Fase 3
        contratado=form.get('contratado') or 'No',
        observacion_contratacion=form.get('observacion_contratacion'),
        eps=form.get('eps'),
        fondo_pension=form.get('fondo_pension'),
        caja_compensacion_familiar=form.get('caja_compensacion_familiar'),
        cuenta_bancaria=clean_bool('cuenta_bancaria'),
        documentos_completos_contratacion=clean_bool('documentos_completos_contratacion'),
        carnet=clean_bool('carnet'),
        fecha_ingreso=datetime.strptime(form.get('fecha_ingreso'), '%Y-%m-%d') if form.get('fecha_ingreso') else None,
        fecha_firma=datetime.strptime(form.get('fecha_firma'), '%Y-%m-%d') if form.get('fecha_firma') else None,
        estado_de_propuesta=form.get('estado_de_propuesta'),
        fecha_fin=datetime.strptime(form.get('fecha_fin'), '%Y-%m-%d') if form.get('fecha_fin') else None
    )
    
    from app.models.proceso import Proceso
    db_proceso = Proceso(**proceso_data.model_dump(exclude_none=True))
    
    if db_proceso.estado_de_propuesta == 'Contrato Firmado':
        db_proceso.contratado = 'Si'
    
    # Lógica de Actualización Automática de Estado
    # Replicando comportamiento de la consulta de actualización masiva
    estado_doc = getattr(db_proceso, 'estado_documento', None)

    if db_proceso.estado_atraccion == 'Aplica' and db_proceso.estado_seleccion == 'Aplica' and db_proceso.contratado == 'Si':
        db_proceso.estado_proceso = 'Contratado'
    elif db_proceso.estado_atraccion == 'Aplica' and db_proceso.estado_seleccion == 'Aplica' and db_proceso.contratado == 'No':
        db_proceso.estado_proceso = 'Pendiente Firma'
    elif db_proceso.estado_atraccion == 'Aplica' and db_proceso.estado_seleccion == 'Aplica':
        db_proceso.estado_proceso = 'Seleccionado'
    elif db_proceso.estado_atraccion == 'Aplica' and db_proceso.estado_seleccion == 'No Aplica':
        db_proceso.estado_proceso = 'Rechazado'
    elif db_proceso.estado_atraccion == 'Aplica':
        db_proceso.estado_proceso = 'Preseleccionado'
    elif db_proceso.estado_atraccion == 'No Aplica':
        db_proceso.estado_proceso = 'Rechazado'
    elif estado_doc == 'signed':
        db_proceso.estado_proceso = 'Contrato Firmado'
    else:
        db_proceso.estado_proceso = 'Candidato'

    db.add(db_proceso)
    db.commit()
    db.refresh(db_proceso)
    
    # Lógica de integración Zapsing para nuevos procesos
    if db_proceso.estado_de_propuesta == "Enviar Contrato":
        from sqlalchemy import text
        query = text("""
            INSERT INTO slc_firma_zapsing (
                id_proceso, estado_de_propuesta, nombre_completo, tipo_documento, numero_de_cedula, 
                lugar_de_expedicion, ciudad_de_domicilio, jornada, fecha_de_nacimiento, lugar_de_nacimiento, 
                fecha_de_inicio_laboral, fecha_fin, fecha_de_contrato, nacionalidad, sede_asignada, 
                ciudad_de_servicio, duracion_del_contrato, cargo_del_empleado, telefono, direccion, 
                correo_electronico, tipo_de_contrato, empresa, salario, forma_de_pago, indicativo
            )
            SELECT 
                p.id AS id_proceso, p.estado_de_propuesta AS estado_de_propuesta, c.nombre_completo, ci.tipo_identificacion AS tipo_documento, 
                c.identificacion AS numero_de_cedula, cme.nombre_completo AS lugar_de_expedicion, cmr.nombre_completo AS ciudad_de_domicilio, cr.jornada, 
                CONCAT(DAY(c.fecha_nacimiento), ' de ', CASE MONTH(c.fecha_nacimiento) 
                    WHEN 1 THEN 'enero' WHEN 2 THEN 'febrero' WHEN 3 THEN 'marzo' WHEN 4 THEN 'abril' 
                    WHEN 5 THEN 'mayo' WHEN 6 THEN 'junio' WHEN 7 THEN 'julio' WHEN 8 THEN 'agosto' 
                    WHEN 9 THEN 'septiembre' WHEN 10 THEN 'octubre' WHEN 11 THEN 'noviembre' WHEN 12 THEN 'diciembre' 
                END, ' de ', YEAR(c.fecha_nacimiento)) AS fecha_de_nacimiento,             
                cmn.nombre_completo AS lugar_de_nacimiento, 
                CONCAT(DAY(p.fecha_ingreso), ' de ', CASE MONTH(p.fecha_ingreso) 
                    WHEN 1 THEN 'enero' WHEN 2 THEN 'febrero' WHEN 3 THEN 'marzo' WHEN 4 THEN 'abril' 
                    WHEN 5 THEN 'mayo' WHEN 6 THEN 'junio' WHEN 7 THEN 'julio' WHEN 8 THEN 'agosto' 
                    WHEN 9 THEN 'septiembre' WHEN 10 THEN 'octubre' WHEN 11 THEN 'noviembre' WHEN 12 THEN 'diciembre' 
                END, ' de ', YEAR(p.fecha_ingreso)) AS fecha_de_inicio_laboral, 
                CONCAT(DAY(p.fecha_fin), ' de ', CASE MONTH(p.fecha_fin) 
                    WHEN 1 THEN 'enero' WHEN 2 THEN 'febrero' WHEN 3 THEN 'marzo' WHEN 4 THEN 'abril' 
                    WHEN 5 THEN 'mayo' WHEN 6 THEN 'junio' WHEN 7 THEN 'julio' WHEN 8 THEN 'agosto' 
                    WHEN 9 THEN 'septiembre' WHEN 10 THEN 'octubre' WHEN 11 THEN 'noviembre' WHEN 12 THEN 'diciembre' 
                END, ' de ', YEAR(p.fecha_fin)) AS fecha_fin, 
                CONCAT(DAY(p.fecha_firma), ' de ', CASE MONTH(p.fecha_firma) 
                    WHEN 1 THEN 'enero' WHEN 2 THEN 'febrero' WHEN 3 THEN 'marzo' WHEN 4 THEN 'abril' 
                    WHEN 5 THEN 'mayo' WHEN 6 THEN 'junio' WHEN 7 THEN 'julio' WHEN 8 THEN 'agosto' 
                    WHEN 9 THEN 'septiembre' WHEN 10 THEN 'octubre' WHEN 11 THEN 'noviembre' WHEN 12 THEN 'diciembre' 
                END, ' de ', YEAR(p.fecha_firma)) AS fecha_de_contrato,         
                cp.nacionalidad, ct.contrato AS sede_asignada, cmp.municipio AS ciudad_de_servicio, ct.duracion_contrato AS duracion_del_contrato,  
                cc.cargo AS cargo_del_empleado, c.numero_contacto AS telefono, c.direccion, c.correo AS correo_electronico, 
                cr.tipo_contrato AS tipo_de_contrato, e.nombre_corto AS empresa, CONCAT('$', FORMAT(cr.salario, 0)) AS salario, cr.forma_pago AS forma_de_pago,
                57 AS indicativo
            FROM slc_procesos p 
            LEFT JOIN slc_candidatos c ON p.id_candidato = c.id
            LEFT JOIN slc_vacantes v ON p.id_vacante = v.id
            LEFT JOIN conf_municipios cme ON c.fk_lugar_expedicion = cme.id
            LEFT JOIN conf_municipios cmr ON c.fk_lugar_residencia = cmr.id
            LEFT JOIN contratos_requisicion_personal cr ON v.id_req_personal = cr.id
            LEFT JOIN contratos_perfiles pf ON cr.fk_perfil = pf.id
            LEFT JOIN conf_cargos cc ON pf.fk_cargo = cc.id
            LEFT JOIN conf_municipios cmn ON c.fk_lugar_nacimiento = cmn.id
            LEFT JOIN conf_departamentos cd ON cmn.fk_departamento = cd.id
            LEFT JOIN conf_paises cp ON cd.fk_pais= cp.id
            LEFT JOIN contratos ct ON pf.fk_contrato = ct.id
            LEFT JOIN empresas e ON ct.fk_empresa = e.id
            LEFT JOIN conf_municipios cmp ON cr.fk_ciudad_servicio = cmp.id
            LEFT JOIN conf_tipo_identificacion ci ON c.fk_tipo_documento = ci.id
            WHERE p.id = :proceso_id
            ON DUPLICATE KEY UPDATE
                estado_de_propuesta = VALUES(estado_de_propuesta),
                nombre_completo = VALUES(nombre_completo),
                tipo_documento = VALUES(tipo_documento),
                numero_de_cedula = VALUES(numero_de_cedula),
                lugar_de_expedicion = VALUES(lugar_de_expedicion),
                ciudad_de_domicilio = VALUES(ciudad_de_domicilio),
                jornada = VALUES(jornada),
                fecha_de_nacimiento = VALUES(fecha_de_nacimiento),
                lugar_de_nacimiento = VALUES(lugar_de_nacimiento),
                fecha_de_inicio_laboral = VALUES(fecha_de_inicio_laboral),
                fecha_fin = VALUES(fecha_fin),
                fecha_de_contrato = VALUES(fecha_de_contrato),
                nacionalidad = VALUES(nacionalidad),
                sede_asignada = VALUES(sede_asignada),
                ciudad_de_servicio = VALUES(ciudad_de_servicio),
                duracion_del_contrato = VALUES(duracion_del_contrato),
                cargo_del_empleado = VALUES(cargo_del_empleado),
                telefono = VALUES(telefono),
                direccion = VALUES(direccion),
                correo_electronico = VALUES(correo_electronico),
                tipo_de_contrato = VALUES(tipo_de_contrato),
                empresa = VALUES(empresa),
                salario = VALUES(salario),
                forma_de_pago = VALUES(forma_de_pago),
                indicativo = VALUES(indicativo)
        """)
        try:
            result = db.execute(query, {"proceso_id": db_proceso.id})
            print(f"DEBUG(Create): Filas afectadas en Zapsing: {result.rowcount}")
        except Exception as e:
            print(f"ERROR(Create) en Zapsing: {str(e)}")
            
        # db_proceso.estado_de_propuesta = "Contrato Enviado" # Eliminado por requerimiento: flujo externo gestiona el cambio
        db.commit()

    return RedirectResponse(
        url=f"/gestion_humana/procesos/editar/{db_proceso.id}", 
        status_code=status.HTTP_302_FOUND
    )

@app.post("/gestion_humana/procesos/update/{proceso_id}")
async def update_proceso(
    proceso_id: int,
    request: Request,
    user=Depends(get_current_user_from_cookie),
    db: Session = Depends(get_db)
):
    if not user:
        return RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)
        
    db_proceso = proceso_service.get_proceso_by_id(db, proceso_id)
    if not db_proceso:
        raise HTTPException(status_code=404, detail="Proceso no encontrado")
        
    form = await request.form()
    
    # Actualizar campos
    def clean_bool(key): return form.get(key) in ['true', 'on', '1']
    def clean_float(key): return float(form.get(key)) if form.get(key) else None
    
    db_proceso.estado_proceso = form.get('estado_proceso')
    db_proceso.referido_nuevo = form.get('referido_nuevo')
    # Fase 1
    db_proceso.estado_atraccion = form.get('estado_atraccion')
    db_proceso.observacion_atraccion = form.get('observacion_atraccion')
    db_proceso.solicitud_documentos = clean_bool('solicitud_documentos')
    db_proceso.policia = clean_bool('policia')
    db_proceso.procuraduria = clean_bool('procuraduria')
    db_proceso.contraloria = clean_bool('contraloria')
    db_proceso.sagrilaf = clean_bool('sagrilaf')
    db_proceso.compliance = clean_float('compliance')
    db_proceso.pruebas_etikos = clean_float('pruebas_etikos')
    db_proceso.pruebas_disc = clean_float('pruebas_disc')
    db_proceso.prueba_escritura = clean_bool('prueba_escritura')
    db_proceso.prueba_hospitalaria = clean_bool('prueba_hospitalaria')
    db_proceso.curso_etiqueta_y_protocolo = clean_bool('curso_etiqueta_y_protocolo')
    db_proceso.curso_manipulacion_alimentos = clean_bool('curso_manipulacion_alimentos')
    db_proceso.fecha_curso_manipulacion = form.get('fecha_curso_manipulacion') if form.get('fecha_curso_manipulacion') else None
    db_proceso.vacunas = form.get('vacunas')
    
    # Nuevos Campos Económicos
    db_proceso.salario = clean_float('salario')
    db_proceso.auxilio_transporte = clean_float('auxilio_transporte')
    db_proceso.periodo_pago = form.get('periodo_pago')
    db_proceso.horas_semanales = int(form.get('horas_semanales')) if form.get('horas_semanales') else None
    db_proceso.jornada = form.get('jornada')
    db_proceso.rodamiento = clean_float('rodamiento')
    db_proceso.auxilio_extralegal = clean_float('auxilio_extralegal')
    db_proceso.valor_variable = clean_float('valor_variable')
    db_proceso.ciudad_servicio = form.get('ciudad_servicio')
    db_proceso.observacion_economica = form.get('observacion_economica')
    # Fase 2
    db_proceso.estado_seleccion = form.get('estado_seleccion')
    db_proceso.observacion_seleccion = form.get('observacion_seleccion')
    db_proceso.cita_examenes_medicos = clean_bool('cita_examenes_medicos')
    db_proceso.resultado_examen = form.get('resultado_examen')
    db_proceso.informe_entrevista = clean_bool('informe_entrevista')
    db_proceso.validacion_documentos = clean_bool('validacion_documentos')
    db_proceso.semanas_cotizadas = int(form.get('semanas_cotizadas')) if form.get('semanas_cotizadas') else None
    # Fase 3
    db_proceso.contratado = form.get('contratado')
    db_proceso.observacion_contratacion = form.get('observacion_contratacion')
    db_proceso.eps = form.get('eps')
    db_proceso.fondo_pension = form.get('fondo_pension')
    db_proceso.caja_compensacion_familiar = form.get('caja_compensacion_familiar')
    db_proceso.cuenta_bancaria = clean_bool('cuenta_bancaria')
    db_proceso.documentos_completos_contratacion = clean_bool('documentos_completos_contratacion')
    db_proceso.carnet = clean_bool('carnet')
    db_proceso.fecha_ingreso = datetime.strptime(form.get('fecha_ingreso'), '%Y-%m-%d') if form.get('fecha_ingreso') else None
    if 'fecha_firma' in form:
        db_proceso.fecha_firma = datetime.strptime(form.get('fecha_firma'), '%Y-%m-%d') if form.get('fecha_firma') else None
    db_proceso.estado_de_propuesta = form.get('estado_de_propuesta')
    db_proceso.fecha_fin = datetime.strptime(form.get('fecha_fin'), '%Y-%m-%d') if form.get('fecha_fin') else None

    if db_proceso.estado_de_propuesta == 'Contrato Firmado':
        db_proceso.contratado = 'Si'

    # Lógica de Actualización Automática de Estado
    # Replicando comportamiento de la consulta de actualización masiva
    estado_doc = getattr(db_proceso, 'estado_documento', None)
    
    if db_proceso.estado_atraccion == 'Aplica' and db_proceso.estado_seleccion == 'Aplica' and db_proceso.contratado == 'Si':
        db_proceso.estado_proceso = 'Contratado'
    elif db_proceso.estado_atraccion == 'Aplica' and db_proceso.estado_seleccion == 'Aplica' and db_proceso.contratado == 'No':
        db_proceso.estado_proceso = 'Pendiente Firma'
    elif db_proceso.estado_atraccion == 'Aplica' and db_proceso.estado_seleccion == 'Aplica':
        db_proceso.estado_proceso = 'Seleccionado'
    elif db_proceso.estado_atraccion == 'Aplica' and db_proceso.estado_seleccion == 'No Aplica':
        db_proceso.estado_proceso = 'Rechazado'
    elif db_proceso.estado_atraccion == 'Aplica':
        db_proceso.estado_proceso = 'Preseleccionado'
    elif db_proceso.estado_atraccion == 'Rechazado':
        db_proceso.estado_proceso = 'Rechazado'
    elif estado_doc == 'signed':
        db_proceso.estado_proceso = 'Contrato Firmado'
    else:
        db_proceso.estado_proceso = 'Candidato'

    # Lógica de integración para firma electrónica (Zapsing)
    if db_proceso.estado_de_propuesta == "Enviar Contrato":
        db.commit() # Asegurar que el proceso esté guardado para el SELECT subquery
        query = text("""
            INSERT INTO slc_firma_zapsing (
                id_proceso, estado_de_propuesta, nombre_completo, tipo_documento, numero_de_cedula, 
                lugar_de_expedicion, ciudad_de_domicilio, jornada, fecha_de_nacimiento, lugar_de_nacimiento, 
                fecha_de_inicio_laboral, fecha_fin, fecha_de_contrato, nacionalidad, sede_asignada, 
                ciudad_de_servicio, duracion_del_contrato, cargo_del_empleado, telefono, direccion, 
                correo_electronico, tipo_de_contrato, empresa, salario, forma_de_pago, indicativo
            )
            SELECT 
                p.id AS id_proceso, p.estado_de_propuesta AS estado_de_propuesta, c.nombre_completo, ci.tipo_identificacion AS tipo_documento, 
                c.identificacion AS numero_de_cedula, cme.nombre_completo AS lugar_de_expedicion, cmr.nombre_completo AS ciudad_de_domicilio, cr.jornada, 
                CONCAT(DAY(c.fecha_nacimiento), ' de ', CASE MONTH(c.fecha_nacimiento) 
                    WHEN 1 THEN 'enero' WHEN 2 THEN 'febrero' WHEN 3 THEN 'marzo' WHEN 4 THEN 'abril' 
                    WHEN 5 THEN 'mayo' WHEN 6 THEN 'junio' WHEN 7 THEN 'julio' WHEN 8 THEN 'agosto' 
                    WHEN 9 THEN 'septiembre' WHEN 10 THEN 'octubre' WHEN 11 THEN 'noviembre' WHEN 12 THEN 'diciembre' 
                END, ' de ', YEAR(c.fecha_nacimiento)) AS fecha_de_nacimiento,             
                cmn.nombre_completo AS lugar_de_nacimiento, 
                CONCAT(DAY(p.fecha_ingreso), ' de ', CASE MONTH(p.fecha_ingreso) 
                    WHEN 1 THEN 'enero' WHEN 2 THEN 'febrero' WHEN 3 THEN 'marzo' WHEN 4 THEN 'abril' 
                    WHEN 5 THEN 'mayo' WHEN 6 THEN 'junio' WHEN 7 THEN 'julio' WHEN 8 THEN 'agosto' 
                    WHEN 9 THEN 'septiembre' WHEN 10 THEN 'octubre' WHEN 11 THEN 'noviembre' WHEN 12 THEN 'diciembre' 
                END, ' de ', YEAR(p.fecha_ingreso)) AS fecha_de_inicio_laboral, 
                CONCAT(DAY(p.fecha_fin), ' de ', CASE MONTH(p.fecha_fin) 
                    WHEN 1 THEN 'enero' WHEN 2 THEN 'febrero' WHEN 3 THEN 'marzo' WHEN 4 THEN 'abril' 
                    WHEN 5 THEN 'mayo' WHEN 6 THEN 'junio' WHEN 7 THEN 'julio' WHEN 8 THEN 'agosto' 
                    WHEN 9 THEN 'septiembre' WHEN 10 THEN 'octubre' WHEN 11 THEN 'noviembre' WHEN 12 THEN 'diciembre' 
                END, ' de ', YEAR(p.fecha_fin)) AS fecha_fin, 
                CONCAT(DAY(p.fecha_firma), ' de ', CASE MONTH(p.fecha_firma) 
                    WHEN 1 THEN 'enero' WHEN 2 THEN 'febrero' WHEN 3 THEN 'marzo' WHEN 4 THEN 'abril' 
                    WHEN 5 THEN 'mayo' WHEN 6 THEN 'junio' WHEN 7 THEN 'julio' WHEN 8 THEN 'agosto' 
                    WHEN 9 THEN 'septiembre' WHEN 10 THEN 'octubre' WHEN 11 THEN 'noviembre' WHEN 12 THEN 'diciembre' 
                END, ' de ', YEAR(p.fecha_firma)) AS fecha_de_contrato,         
                cp.nacionalidad, ct.contrato AS sede_asignada, cmp.municipio AS ciudad_de_servicio, ct.duracion_contrato AS duracion_del_contrato,  
                cc.cargo AS cargo_del_empleado, c.numero_contacto AS telefono, c.direccion, c.correo AS correo_electronico, 
                cr.tipo_contrato AS tipo_de_contrato, e.nombre_corto AS empresa, CONCAT('$', FORMAT(cr.salario, 0)) AS salario, cr.forma_pago AS forma_de_pago,
                57 AS indicativo
            FROM slc_procesos p 
            LEFT JOIN slc_candidatos c ON p.id_candidato = c.id
            LEFT JOIN slc_vacantes v ON p.id_vacante = v.id
            LEFT JOIN conf_municipios cme ON c.fk_lugar_expedicion = cme.id
            LEFT JOIN conf_municipios cmr ON c.fk_lugar_residencia = cmr.id
            LEFT JOIN contratos_requisicion_personal cr ON v.id_req_personal = cr.id
            LEFT JOIN contratos_perfiles pf ON cr.fk_perfil = pf.id
            LEFT JOIN conf_cargos cc ON pf.fk_cargo = cc.id
            LEFT JOIN conf_municipios cmn ON c.fk_lugar_nacimiento = cmn.id
            LEFT JOIN conf_departamentos cd ON cmn.fk_departamento = cd.id
            LEFT JOIN conf_paises cp ON cd.fk_pais= cp.id
            LEFT JOIN contratos ct ON pf.fk_contrato = ct.id
            LEFT JOIN empresas e ON ct.fk_empresa = e.id
            LEFT JOIN conf_municipios cmp ON cr.fk_ciudad_servicio = cmp.id
            LEFT JOIN conf_tipo_identificacion ci ON c.fk_tipo_documento = ci.id
            WHERE p.id = :proceso_id
            ON DUPLICATE KEY UPDATE
                estado_de_propuesta = VALUES(estado_de_propuesta),
                nombre_completo = VALUES(nombre_completo),
                tipo_documento = VALUES(tipo_documento),
                numero_de_cedula = VALUES(numero_de_cedula),
                lugar_de_expedicion = VALUES(lugar_de_expedicion),
                ciudad_de_domicilio = VALUES(ciudad_de_domicilio),
                jornada = VALUES(jornada),
                fecha_de_nacimiento = VALUES(fecha_de_nacimiento),
                lugar_de_nacimiento = VALUES(lugar_de_nacimiento),
                fecha_de_inicio_laboral = VALUES(fecha_de_inicio_laboral),
                fecha_fin = VALUES(fecha_fin),
                fecha_de_contrato = VALUES(fecha_de_contrato),
                nacionalidad = VALUES(nacionalidad),
                sede_asignada = VALUES(sede_asignada),
                ciudad_de_servicio = VALUES(ciudad_de_servicio),
                duracion_del_contrato = VALUES(duracion_del_contrato),
                cargo_del_empleado = VALUES(cargo_del_empleado),
                telefono = VALUES(telefono),
                direccion = VALUES(direccion),
                correo_electronico = VALUES(correo_electronico),
                tipo_de_contrato = VALUES(tipo_de_contrato),
                empresa = VALUES(empresa),
                salario = VALUES(salario),
                forma_de_pago = VALUES(forma_de_pago),
                indicativo = VALUES(indicativo)
        """)
        try:
            result = db.execute(query, {"proceso_id": db_proceso.id})
            print(f"DEBUG(Update): Filas afectadas en Zapsing: {result.rowcount}")
        except Exception as e:
            print(f"ERROR(Update) en Zapsing: {str(e)}")
            
        # Cambiar el estado una vez registrado para disparar el flujo externo
        # db_proceso.estado_de_propuesta = "Contrato Enviado" # Eliminado por requerimiento: flujo externo gestiona el cambio

    db.commit()
    db.refresh(db_proceso)
    
    active_tab = form.get('active_tab', 'tabs-general')
    
    return RedirectResponse(
        url=f"/gestion_humana/procesos/editar/{db_proceso.id}?success=updated&tab={active_tab}", 
        status_code=status.HTTP_302_FOUND
    )


@app.get("/api/riesgos_arl/{riesgo_id}")
def api_get_riesgo_arl(
    riesgo_id: int,
    user=Depends(get_current_user_from_cookie),
    db: Session = Depends(get_db)
):
    if not user:
        return {"error": "Unauthorized"}
    
    riesgo = db.query(RiesgoARL).filter(RiesgoARL.id == riesgo_id).first()
    if not riesgo:
        return {"error": "Riesgo no encontrado"}
    
    return {
        "id": riesgo.id,
        "clase": riesgo.clase,
        "valor": riesgo.valor
    }

@app.get("/api/cargos/{cargo_id}")
def get_cargo_api(
    cargo_id: int,
    user=Depends(get_current_user_from_cookie),
    db: Session = Depends(get_db)
):
    if not user:
        return {"error": "Not authenticated"}
    cargo = get_cargo_by_id(db, cargo_id)
    if not cargo:
        return {"error": "Cargo not found"}
    return {
        "id": cargo.id,
        "cargo": cargo.cargo
    }

# --- PERFILES LABORALES ---
@app.get("/administracion/perfiles_laborales", response_class=HTMLResponse)
def list_perfiles(
    request: Request,
    search: str = None,
    page: int = 1,
    per_page: int = 10,
    sort_by: str = "id",
    order: str = "desc",
    user=Depends(get_current_user_from_cookie),
    db: Session = Depends(get_db)
):
    if not user:
        return RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)
    
    offset = (page - 1) * per_page
    perfiles, total = get_all_perfiles(db, search=search, limit=per_page, offset=offset, sort_by=sort_by, order=order)
    total_pages = (total + per_page - 1) // per_page
    
    # Cargar catálogos para los selectores del modal
    cargos, _ = get_all_cargos(db, limit=1000)
    contratos, _ = get_all_contratos(db, limit=1000)
    riesgos_arl = db.query(RiesgoARL).all()
    
    return templates.TemplateResponse("pages/perfiles_laborales.html", {
        "request": request,
        "user": user,
        "perfiles": perfiles,
        "cargos": cargos,
        "contratos": contratos,
        "riesgos_arl": riesgos_arl,
        "search": search,
        "page": page,
        "per_page": per_page,
        "total": total,
        "total_pages": total_pages,
        "sort_by": sort_by,
        "order": order
    })

@app.post("/administracion/perfiles_laborales/create")
def process_create_perfil(
    request: Request,
    perfil: Optional[str] = Form(None),
    fk_cargo: int = Form(...),
    fk_riesgo_arl: Optional[int] = Form(None),
    fk_contrato: int = Form(...),
    descripcion_perfil: Optional[str] = Form(None),
    num_perfil: Optional[int] = Form(None),
    user=Depends(get_current_user_from_cookie),
    db: Session = Depends(get_db)
):
    if not user:
        return RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)
    
    perfil_in = PerfilLaboralCreate(
        perfil=perfil,
        fk_cargo=fk_cargo,
        fk_riesgo_arl=fk_riesgo_arl,
        fk_contrato=fk_contrato,
        descripcion_perfil=descripcion_perfil,
        num_perfil=num_perfil
    )
    create_perfil(db, perfil_in)
    return RedirectResponse(url="/administracion/perfiles_laborales?success=created", status_code=status.HTTP_303_SEE_OTHER)

@app.post("/administracion/perfiles_laborales/update/{perfil_id}")
def process_update_perfil(
    perfil_id: int,
    request: Request,
    perfil: Optional[str] = Form(None),
    fk_cargo: int = Form(...),
    fk_riesgo_arl: Optional[int] = Form(None),
    fk_contrato: int = Form(...),
    descripcion_perfil: Optional[str] = Form(None),
    num_perfil: Optional[int] = Form(None),
    user=Depends(get_current_user_from_cookie),
    db: Session = Depends(get_db)
):
    if not user:
        return RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)
    
    perfil_in = PerfilLaboralCreate(
        perfil=perfil,
        fk_cargo=fk_cargo,
        fk_riesgo_arl=fk_riesgo_arl,
        fk_contrato=fk_contrato,
        descripcion_perfil=descripcion_perfil,
        num_perfil=num_perfil
    )
    update_perfil(db, perfil_id, perfil_in)
    return RedirectResponse(url="/administracion/perfiles_laborales?success=updated", status_code=status.HTTP_303_SEE_OTHER)

@app.post("/administracion/perfiles_laborales/delete/{perfil_id}")
def process_delete_perfil(
    perfil_id: int,
    user=Depends(get_current_user_from_cookie),
    db: Session = Depends(get_db)
):
    if not user:
        return RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)
    
    delete_perfil(db, perfil_id)
    return RedirectResponse(url="/administracion/perfiles_laborales?success=deleted", status_code=status.HTTP_303_SEE_OTHER)

@app.get("/api/perfiles_laborales/{perfil_id}")
def get_perfil_api(
    perfil_id: int,
    user=Depends(get_current_user_from_cookie),
    db: Session = Depends(get_db)
):
    if not user:
        return {"error": "Not authenticated"}
    perfil = get_perfil_by_id(db, perfil_id)
    if not perfil:
        return {"error": "Perfil not found"}
    return {
        "id": perfil.id,
        "perfil": perfil.perfil,
        "fk_cargo": perfil.fk_cargo,
        "fk_riesgo_arl": perfil.fk_riesgo_arl,
        "fk_contrato": perfil.fk_contrato,
        "descripcion_perfil": perfil.descripcion_perfil,
        "num_perfil": perfil.num_perfil
    }
@app.get("/contratos", response_class=HTMLResponse)
def list_contratos(
    request: Request, 
    search: str = None, 
    page: int = 1, 
    per_page: int = 10,
    sort_by: str = "id",
    order: str = "desc",
    user=Depends(get_current_user_from_cookie), 
    db: Session = Depends(get_db)
):
    if not user:
        return RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)
    
    offset = (page - 1) * per_page
    contratos, total = get_all_contratos(db, search=search, limit=per_page, offset=offset, sort_by=sort_by, order=order)
    
    # Obtener lista de empresas para el selector del modal
    empresas = db.query(Empresa).all()
    
    total_pages = (total + per_page - 1) // per_page
    
    return templates.TemplateResponse("pages/contratos.html", {
        "request": request, 
        "user": user, 
        "contratos": contratos, 
        "empresas": empresas,
        "search": search, 
        "page": page, 
        "per_page": per_page,
        "total": total,
        "total_pages": total_pages,
        "sort_by": sort_by,
        "order": order
    })

@app.post("/contratos/create")
def process_create_contrato(
    request: Request, 
    contrato: Optional[str] = Form(None),
    fk_empresa: Optional[int] = Form(None),
    nombre_corto: Optional[str] = Form(None),
    nombre_completo: Optional[str] = Form(None),
    direccion: Optional[str] = Form(None),
    fecha_iniciacion_contrato: Optional[date] = Form(None),
    fecha_terminacion_contrato: Optional[date] = Form(None),
    sector_economico: Optional[str] = Form(None),
    fk_coordinador: Optional[int] = Form(None),
    user=Depends(get_current_user_from_cookie), 
    db: Session = Depends(get_db)
):
    if not user:
        return RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)
    
    contrato_in = ContratoCreate(
        contrato=contrato,
        fk_empresa=fk_empresa,
        nombre_corto=nombre_corto,
        nombre_completo=nombre_completo,
        direccion=direccion,
        fecha_iniciacion_contrato=fecha_iniciacion_contrato,
        fecha_terminacion_contrato=fecha_terminacion_contrato,
        sector_economico=sector_economico,
        fk_coordinador=fk_coordinador
    )
    create_contrato(db, contrato_in)
    return RedirectResponse(url="/contratos?success=created", status_code=status.HTTP_303_SEE_OTHER)

@app.post("/contratos/update/{contrato_id}")
def process_update_contrato(
    contrato_id: int,
    request: Request,
    contrato: Optional[str] = Form(None),
    fk_empresa: Optional[int] = Form(None),
    nombre_corto: Optional[str] = Form(None),
    nombre_completo: Optional[str] = Form(None),
    direccion: Optional[str] = Form(None),
    fecha_iniciacion_contrato: Optional[date] = Form(None),
    fecha_terminacion_contrato: Optional[date] = Form(None),
    sector_economico: Optional[str] = Form(None),
    fk_coordinador: Optional[int] = Form(None),
    user=Depends(get_current_user_from_cookie),
    db: Session = Depends(get_db)
):
    if not user:
        return RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)
    
    contrato_in = ContratoCreate(
        contrato=contrato,
        fk_empresa=fk_empresa,
        nombre_corto=nombre_corto,
        nombre_completo=nombre_completo,
        direccion=direccion,
        fecha_iniciacion_contrato=fecha_iniciacion_contrato,
        fecha_terminacion_contrato=fecha_terminacion_contrato,
        sector_economico=sector_economico,
        fk_coordinador=fk_coordinador
    )
    update_contrato(db, contrato_id, contrato_in)
    return RedirectResponse(url="/contratos?success=updated", status_code=status.HTTP_303_SEE_OTHER)

@app.post("/contratos/delete/{contrato_id}")
def process_delete_contrato(
    contrato_id: int,
    user=Depends(get_current_user_from_cookie),
    db: Session = Depends(get_db)
):
    if not user:
        return RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)
    
    delete_contrato(db, contrato_id)
    return RedirectResponse(url="/contratos?success=deleted", status_code=status.HTTP_303_SEE_OTHER)

@app.get("/api/contratos/{contrato_id}")
def get_contrato_api(
    contrato_id: int,
    user=Depends(get_current_user_from_cookie),
    db: Session = Depends(get_db)
):
    if not user:
        return {"error": "Not authenticated"}
    contrato = get_contrato_by_id(db, contrato_id)
    if not contrato:
        return {"error": "Contrato not found"}
    return {
        "id": contrato.id,
        "contrato": contrato.contrato,
        "fk_empresa": contrato.fk_empresa,
        "nombre_corto": contrato.nombre_corto,
        "nombre_completo": contrato.nombre_completo,
        "direccion": contrato.direccion,
        "fecha_iniciacion_contrato": contrato.fecha_iniciacion_contrato.isoformat() if contrato.fecha_iniciacion_contrato else None,
        "fecha_terminacion_contrato": contrato.fecha_terminacion_contrato.isoformat() if contrato.fecha_terminacion_contrato else None,
        "sector_economico": contrato.sector_economico,
        "fk_coordinador": contrato.fk_coordinador
    }

@app.post("/empresas/delete/{empresa_id}")
def process_delete_empresa(
    empresa_id: int,
    user=Depends(get_current_user_from_cookie),
    db: Session = Depends(get_db)
):
    if not user:
        return RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)
    
    if has_dependencies(db, empresa_id):
        # En una situación ideal agregaríamos un query param de error y mostrarlo en el front,
        # pero para mantenerlo simple por ahora redirigimos sin eliminar.
        return RedirectResponse(url="/empresas?error=dependency", status_code=status.HTTP_303_SEE_OTHER)
    
    delete_empresa(db, empresa_id)
    return RedirectResponse(url="/empresas?success=deleted", status_code=status.HTTP_303_SEE_OTHER)

@app.get("/candidatos", response_class=HTMLResponse)
def list_candidatos(
    request: Request, 
    search: str = None, 
    page: int = 1, 
    per_page: int = 10,
    sort_by: str = "id",
    order: str = "desc",
    user=Depends(get_current_user_from_cookie), 
    db: Session = Depends(get_db)
):
    if not user:
        return RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)
    
    offset = (page - 1) * per_page
    candidatos, total = get_all_candidatos(db, search=search, limit=per_page, offset=offset, sort_by=sort_by, order=order)
    
    total_pages = (total + per_page - 1) // per_page
    
    # Obtener catálogos para los selectores del formulario
    tipos_documento = db.query(TipoIdentificacion).all()
    municipios = db.query(Municipio).order_by(Municipio.municipio).all()
    generos = ["Femenino", "Masculino"]
    tipos_rh = ["O+", "O-", "A+", "A-", "B+", "B-", "AB+", "AB-"]
    
    return templates.TemplateResponse("pages/candidatos.html", {
        "request": request, 
        "user": user, 
        "candidatos": candidatos, 
        "search": search,
        "page": page,
        "per_page": per_page,
        "total": total,
        "total_pages": total_pages,
        "tipos_documento": tipos_documento,
        "municipios": municipios,
        "generos": generos,
        "tipos_rh": tipos_rh,
        "sort_by": sort_by,
        "order": order
    })

@app.get("/candidatos/nuevo", response_class=HTMLResponse)
def nuevo_candidato(
    request: Request,
    user=Depends(get_current_user_from_cookie),
    db: Session = Depends(get_db)
):
    if not user:
        return RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)
        
    tipos_documento = db.query(TipoIdentificacion).all()
    municipios = db.query(Municipio).order_by(Municipio.municipio).all()
    generos = ["Femenino", "Masculino"]
    tipos_rh = ["O+", "O-", "A+", "A-", "B+", "B-", "AB+", "AB-"]
    
    return templates.TemplateResponse("pages/candidato_form.html", {
        "request": request,
        "user": user,
        "candidato": None,
        "tipos_documento": tipos_documento,
        "municipios": municipios,
        "generos": generos,
        "tipos_rh": tipos_rh
    })

@app.get("/candidatos/editar/{candidato_id}", response_class=HTMLResponse)
def editar_candidato(
    candidato_id: int,
    request: Request,
    user=Depends(get_current_user_from_cookie),
    db: Session = Depends(get_db)
):
    if not user:
        return RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)
        
    candidato = db.query(Candidato).filter(Candidato.id == candidato_id).first()
    if not candidato:
        raise HTTPException(status_code=404, detail="Candidato no encontrado")
        
    tipos_documento = db.query(TipoIdentificacion).all()
    municipios = db.query(Municipio).order_by(Municipio.municipio).all()
    generos = ["Femenino", "Masculino"]
    tipos_rh = ["O+", "O-", "A+", "A-", "B+", "B-", "AB+", "AB-"]
    
    return templates.TemplateResponse("pages/candidato_form.html", {
        "request": request,
        "user": user,
        "candidato": candidato,
        "tipos_documento": tipos_documento,
        "municipios": municipios,
        "generos": generos,
        "tipos_rh": tipos_rh
    })
@app.post("/candidatos/create")
def process_create_candidato(
    request: Request,
    first_name: str = Form(None),
    last_name: str = Form(None),
    fk_tipo_documento: int = Form(None),
    identificacion: str = Form(...),
    fecha_expedicion: str = Form(None),
    fk_lugar_expedicion: int = Form(None),
    numero_contacto: str = Form(None),
    numero_contacto2: str = Form(None),
    genero: str = Form(None),
    fecha_nacimiento: str = Form(None),
    fk_lugar_nacimiento: int = Form(None),
    correo: str = Form(None),
    direccion: str = Form(None),
    barrio: str = Form(None),
    fk_lugar_residencia: int = Form(None),
    rh: str = Form(None),
    user=Depends(get_current_user_from_cookie),
    db: Session = Depends(get_db)
):
    if not user:
        return RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)
    
    # Procesamiento inteligente de fechas si vienen vacías
    fecha_exp_val = fecha_expedicion if fecha_expedicion else None
    fecha_nac_val = fecha_nacimiento if fecha_nacimiento else None
    
    # Generar nombre_completo concatenando
    nombre_comp = f"{first_name or ''} {last_name or ''}".strip() or None
    
    candidato_in = CandidatoCreate(
        first_name=first_name,
        last_name=last_name,
        nombre_completo=nombre_comp,
        fk_tipo_documento=fk_tipo_documento,
        identificacion=identificacion,
        fecha_expedicion=fecha_exp_val,
        fk_lugar_expedicion=fk_lugar_expedicion,
        numero_contacto=numero_contacto,
        numero_contacto2=numero_contacto2,
        genero=genero,
        fecha_nacimiento=fecha_nac_val,
        fk_lugar_nacimiento=fk_lugar_nacimiento,
        correo=correo,
        direccion=direccion,
        barrio=barrio,
        fk_lugar_residencia=fk_lugar_residencia,
        rh=rh
    )
    create_candidato(db, candidato_in)
    return RedirectResponse(url="/candidatos?success=created", status_code=status.HTTP_303_SEE_OTHER)

@app.post("/candidatos/update/{candidato_id}")
def process_update_candidato(
    candidato_id: int,
    request: Request,
    first_name: str = Form(None),
    last_name: str = Form(None),
    fk_tipo_documento: int = Form(None),
    identificacion: str = Form(...),
    fecha_expedicion: str = Form(None),
    fk_lugar_expedicion: int = Form(None),
    numero_contacto: str = Form(None),
    numero_contacto2: str = Form(None),
    genero: str = Form(None),
    fecha_nacimiento: str = Form(None),
    fk_lugar_nacimiento: int = Form(None),
    correo: str = Form(None),
    direccion: str = Form(None),
    barrio: str = Form(None),
    fk_lugar_residencia: int = Form(None),
    rh: str = Form(None),
    user=Depends(get_current_user_from_cookie),
    db: Session = Depends(get_db)
):
    if not user:
        return RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)
    
    # Procesamiento inteligente de fechas si vienen vacías
    fecha_exp_val = fecha_expedicion if fecha_expedicion else None
    fecha_nac_val = fecha_nacimiento if fecha_nacimiento else None
    
    # Generar nombre_completo concatenando
    nombre_comp = f"{first_name or ''} {last_name or ''}".strip() or None
    
    candidato_in = CandidatoCreate(
        first_name=first_name,
        last_name=last_name,
        nombre_completo=nombre_comp,
        fk_tipo_documento=fk_tipo_documento,
        identificacion=identificacion,
        fecha_expedicion=fecha_exp_val,
        fk_lugar_expedicion=fk_lugar_expedicion,
        numero_contacto=numero_contacto,
        numero_contacto2=numero_contacto2,
        genero=genero,
        fecha_nacimiento=fecha_nac_val,
        fk_lugar_nacimiento=fk_lugar_nacimiento,
        correo=correo,
        direccion=direccion,
        barrio=barrio,
        fk_lugar_residencia=fk_lugar_residencia,
        rh=rh
    )
    update_candidato(db, candidato_id, candidato_in)
    return RedirectResponse(url="/candidatos?success=updated", status_code=status.HTTP_303_SEE_OTHER)

@app.get("/api/candidatos/{candidato_id}")
def get_candidato_api(
    candidato_id: int,
    user=Depends(get_current_user_from_cookie),
    db: Session = Depends(get_db)
):
    if not user:
        return {"error": "Not authenticated"}
    candidato = get_candidato_by_id(db, candidato_id)
    if not candidato:
        return {"error": "Candidato not found"}
    return {
        "id": candidato.id,
        "first_name": candidato.first_name,
        "last_name": candidato.last_name,
        "nombre_completo": candidato.nombre_completo,
        "fk_tipo_documento": candidato.fk_tipo_documento,
        "identificacion": candidato.identificacion,
        "fecha_expedicion": str(candidato.fecha_expedicion) if candidato.fecha_expedicion else "",
        "fk_lugar_expedicion": candidato.fk_lugar_expedicion,
        "numero_contacto": candidato.numero_contacto,
        "numero_contacto2": candidato.numero_contacto2,
        "genero": candidato.genero,
        "fecha_nacimiento": str(candidato.fecha_nacimiento) if candidato.fecha_nacimiento else "",
        "fk_lugar_nacimiento": candidato.fk_lugar_nacimiento,
        "correo": candidato.correo,
        "direccion": candidato.direccion,
        "barrio": candidato.barrio,
        "fk_lugar_residencia": candidato.fk_lugar_residencia,
        "rh": candidato.rh
    }

@app.get("/api/perfiles/{perfil_id}/detalles")
def get_perfil_detalles_api(
    perfil_id: int,
    user=Depends(get_current_user_from_cookie),
    db: Session = Depends(get_db)
):
    if not user:
        return {"error": "Not authenticated"}
    
    try:
        from app.models.perfil_laboral import PerfilLaboral
        from app.models.contrato import Contrato
        from app.models.empresa import Empresa
        from app.models.contrato_localizacion import ContratoLocalizacion
        from sqlalchemy.orm import joinedload

        perfil = db.query(PerfilLaboral).options(joinedload(PerfilLaboral.contrato)).filter(PerfilLaboral.id == perfil_id).first()
        if not perfil:
            return {"error": "Perfil no encontrado"}
            
        sedes = db.query(ContratoLocalizacion).filter(
            ContratoLocalizacion.fk_contrato == perfil.fk_contrato,
            ContratoLocalizacion.status == True
        ).all()
        
        return {
            "id": perfil.id,
            "perfil": perfil.perfil,
            "fk_contrato": perfil.fk_contrato,
            "contrato_nombre": (perfil.contrato.nombre_completo or perfil.contrato.contrato) if perfil.contrato else "N/A",
            "sedes": [{"id": s.id, "name": s.name, "complete_name": s.complete_name} for s in sedes]
        }
    except Exception as e:
        return {"error": str(e)}

@app.post("/candidatos/delete/{candidato_id}")
def process_delete_candidato(
    candidato_id: int,
    user=Depends(get_current_user_from_cookie),
    db: Session = Depends(get_db)
):
    if not user:
        return RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)
    
    # Aquí podríamos añadir validación de dependencias si slc_candidatos tuviera relaciones críticas
    delete_candidato(db, candidato_id)
    return RedirectResponse(url="/candidatos?success=deleted", status_code=status.HTTP_303_SEE_OTHER)

# --- RUTAS DE LOCALIZACIONES ---

@app.get("/administracion/localizaciones", response_class=HTMLResponse)
def list_localizaciones(
    request: Request,
    search: str = None,
    page: int = 1,
    per_page: int = 10,
    sort_by: str = "id",
    order: str = "desc",
    user=Depends(get_current_user_from_cookie),
    db: Session = Depends(get_db)
):
    if not user:
        return RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)
    
    offset = (page - 1) * per_page
    localizaciones, total = get_all_localizaciones(db, search=search, limit=per_page, offset=offset, sort_by=sort_by, order=order)
    
    # Necesitamos contratos y municipios para el modal de creación
    contratos = get_all_contratos(db, limit=1000)[0]
    municipios = db.query(Municipio).order_by(Municipio.municipio).all()
    
    total_pages = (total + per_page - 1) // per_page
    
    return templates.TemplateResponse("pages/localizaciones.html", {
        "request": request,
        "user": user,
        "localizaciones": localizaciones,
        "contratos": contratos,
        "search": search,
        "page": page,
        "per_page": per_page,
        "total": total,
        "total_pages": total_pages,
        "sort_by": sort_by,
        "order": order,
        "municipios": municipios
    })

@app.post("/administracion/localizaciones/create")
def process_create_localizacion(
    request: Request,
    fk_contrato: int = Form(...),
    parent_id: Optional[int] = Form(None),
    name: str = Form(..., alias="localizacion"),
    direccion: Optional[str] = Form(None),
    fk_municipio: Optional[int] = Form(None),
    is_active: bool = Form(True, alias="estado"),
    user=Depends(get_current_user_from_cookie),
    db: Session = Depends(get_db)
):
    if not user:
        return RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)
    
    localizacion_in = ContratoLocalizacionCreate(
        fk_contrato=fk_contrato,
        parent_id=parent_id,
        name=name,
        status=is_active,
        direccion=direccion,
        fk_municipio=fk_municipio
    )
    create_localizacion(db, localizacion_in)
    return RedirectResponse(url="/administracion/localizaciones?success=created", status_code=status.HTTP_303_SEE_OTHER)

@app.post("/administracion/localizaciones/update/{localizacion_id}")
def process_update_localizacion(
    localizacion_id: int,
    fk_contrato: int = Form(...),
    parent_id: Optional[int] = Form(None),
    name: str = Form(..., alias="localizacion"),
    direccion: Optional[str] = Form(None),
    fk_municipio: Optional[int] = Form(None),
    is_active: bool = Form(True, alias="estado"),
    user=Depends(get_current_user_from_cookie),
    db: Session = Depends(get_db)
):
    if not user:
        return RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)
    
    localizacion_in = ContratoLocalizacionUpdate(
        fk_contrato=fk_contrato,
        parent_id=parent_id,
        name=name,
        status=is_active,
        direccion=direccion,
        fk_municipio=fk_municipio
    )
    update_localizacion(db, localizacion_id, localizacion_in)
    return RedirectResponse(url="/administracion/localizaciones?success=updated", status_code=status.HTTP_303_SEE_OTHER)

@app.post("/administracion/localizaciones/delete/{localizacion_id}")
def process_delete_localizacion(
    localizacion_id: int,
    user=Depends(get_current_user_from_cookie),
    db: Session = Depends(get_db)
):
    if not user:
        return RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)
    
    delete_localizacion(db, localizacion_id)
    return RedirectResponse(url="/administracion/localizaciones?success=deleted", status_code=status.HTTP_303_SEE_OTHER)

@app.get("/api/localizaciones/{localizacion_id}")
def get_localizacion_api(
    localizacion_id: int,
    user=Depends(get_current_user_from_cookie),
    db: Session = Depends(get_db)
):
    if not user:
        return {"error": "Not authenticated"}
    localizacion = get_localizacion_by_id(db, localizacion_id)
    if not localizacion:
        return {"error": "Localización not found"}
    return {
        "id": localizacion.id,
        "fk_contrato": localizacion.fk_contrato,
        "parent_id": localizacion.parent_id,
        "name": localizacion.name,
        "complete_name": localizacion.complete_name,
        "direccion": localizacion.direccion,
        "fk_municipio": localizacion.fk_municipio,
        "status": localizacion.status
    }

@app.get("/api/localizaciones/by_contrato/{contrato_id}")
def get_localizaciones_by_contrato(
    contrato_id: int,
    user=Depends(get_current_user_from_cookie),
    db: Session = Depends(get_db)
):
    if not user:
        return {"error": "Not authenticated"}
    
    # Buscamos todas las localizaciones de este contrato que sean sede principal (o todas para simplificar el selector)
    # Por ahora devolvemos todas las del contrato para que puedan ser padres.
    from app.models.contrato_localizacion import ContratoLocalizacion
    locs = db.query(ContratoLocalizacion).filter(ContratoLocalizacion.fk_contrato == contrato_id).all()
    
    return [{"id": l.id, "name": l.name, "complete_name": l.complete_name} for l in locs]

@app.get("/login", response_class=HTMLResponse)
def login_page(request: Request):
    return templates.TemplateResponse("login.html", {"request": request})

@app.post("/login")
def login(
    request: Request,
    username: Optional[str] = Form(None),
    password: Optional[str] = Form(None),
    remember_me: str = Form(None),
    db: Session = Depends(get_db)
):
    if not username or not password:
        return templates.TemplateResponse("login.html", {
            "request": request, 
            "error": "Debe ingresar usuario y contraseña"
        })

    user = authenticate_user(db, username, password)
    if not user:
        return templates.TemplateResponse("login.html", {"request": request, "error": "Credenciales inválidas"})
    
    # Validación de grupos: Solo Administradores o Gestion Sandor pueden entrar
    # Eximimos a superusuarios
    from sqlalchemy.orm import joinedload
    db_user = db.query(AuthUser).options(joinedload(AuthUser.groups)).filter(AuthUser.id == user.id).first()
    
    if not db_user.is_superuser:
        allowed_groups = {"Administradores", "Gestion Sandor"}
        user_groups = {g.name for g in db_user.groups}
        if not (allowed_groups & user_groups):
            return templates.TemplateResponse("login.html", {
                "request": request, 
                "error": "Acceso restringido. Su usuario no pertenece a los grupos permitidos (Administradores o Gestion Sandor)."
            })

    # Si "Recuérdame" está marcado (record_me valdrá 'on'), el token dura 30 días, si no, lo normal
    if remember_me == "on":
        access_token_expires = timedelta(days=30)
        max_age = 30 * 24 * 60 * 60  # 30 días en segundos
    else:
        access_token_expires = timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
        max_age = None  # Eliminar al cerrar el navegador

    access_token = create_access_token(
        data={"sub": user.username}, expires_delta=access_token_expires
    )
    
    response = RedirectResponse(url="/", status_code=status.HTTP_302_FOUND)
    response.set_cookie(key="access_token", value=access_token, httponly=True, max_age=max_age)
    return response

@app.get("/logout")
def logout():
    response = RedirectResponse(url="/login")
    response.delete_cookie("access_token")
    return response

# --- ESTRUCTURA GEOGRÁFICA (Pestañas: Países, Departamentos, Municipios) ---
@app.get("/administracion/configuracion/estructura-geografica", response_class=HTMLResponse)
def config_geografica_page(
    request: Request,
    db: Session = Depends(get_db),
    active_tab: str = "paises",
    search: str = None,
    page: int = 1,
    per_page: int = 15,
    user=Depends(verificar_permiso("municipios", "ver"))
):
    if not user:
        return RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)
    
    paises = []
    departamentos = []
    municipios = []
    total_items = 0
    
    if active_tab == "paises":
        query = db.query(Pais)
        if search:
            query = query.filter(Pais.pais.ilike(f"%{search}%"))
        total_items = query.count()
        paises = query.offset((page - 1) * per_page).limit(per_page).all()
        
    elif active_tab == "departamentos":
        query = db.query(Departamento)
        if search:
            query = query.filter(Departamento.departamento.ilike(f"%{search}%"))
        total_items = query.count()
        departamentos = query.offset((page - 1) * per_page).limit(per_page).all()
        
    elif active_tab == "municipios":
        query = db.query(Municipio)
        if search:
            query = query.filter(Municipio.municipio.ilike(f"%{search}%"))
        total_items = query.count()
        municipios = query.offset((page - 1) * per_page).limit(per_page).all()
    
    total_pages = math.ceil(total_items / per_page) if total_items > 0 else 1
    
    return templates.TemplateResponse("pages/estructura_geografica.html", {
        "request": request,
        "user": user,
        "settings": settings,
        "active_tab": active_tab,
        "paises": paises,
        "departamentos": departamentos,
        "municipios": municipios,
        "search": search,
        "page": page,
        "per_page": per_page,
        "total_pages": total_pages,
        "total_items": total_items
    })

# --- CRUD PAÍSES ---
@app.post("/administracion/configuracion/pais/crear")
def crear_pais(
    request: Request,
    pais: str = Form(...),
    code: str = Form(None),
    codigo: str = Form(None),
    nacionalidad: str = Form(None),
    latitud: float = Form(None),
    longitud: float = Form(None),
    prefijo: str = Form(None),
    user=Depends(get_current_user_from_cookie),
    db: Session = Depends(get_db)
):
    if not user:
        return RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)
    nuevo = Pais(
        pais=pais, 
        code=code or None, 
        codigo=codigo or None, 
        nacionalidad=nacionalidad or None,
        latitud=latitud,
        longitud=longitud,
        prefijo=prefijo or None
    )
    db.add(nuevo)
    db.commit()
    return RedirectResponse(url="/administracion/configuracion/estructura-geografica?active_tab=paises&success=created", status_code=status.HTTP_303_SEE_OTHER)

@app.post("/administracion/configuracion/pais/editar/{pais_id}")
def editar_pais(
    pais_id: int,
    request: Request,
    pais: str = Form(...),
    code: str = Form(None),
    codigo: str = Form(None),
    nacionalidad: str = Form(None),
    latitud: float = Form(None),
    longitud: float = Form(None),
    prefijo: str = Form(None),
    user=Depends(get_current_user_from_cookie),
    db: Session = Depends(get_db)
):
    if not user:
        return RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)
    obj = db.query(Pais).filter(Pais.id == pais_id).first()
    if obj:
        obj.pais = pais
        obj.code = code or None
        obj.codigo = codigo or None
        obj.nacionalidad = nacionalidad or None
        obj.latitud = latitud
        obj.longitud = longitud
        obj.prefijo = prefijo or None
        db.commit()
    return RedirectResponse(url="/administracion/configuracion/estructura-geografica?active_tab=paises&success=updated", status_code=status.HTTP_303_SEE_OTHER)

@app.post("/administracion/configuracion/pais/eliminar/{pais_id}")
def eliminar_pais(
    pais_id: int,
    request: Request,
    user=Depends(get_current_user_from_cookie),
    db: Session = Depends(get_db)
):
    if not user:
        return RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)
    obj = db.query(Pais).filter(Pais.id == pais_id).first()
    if obj:
        try:
            db.delete(obj)
            db.commit()
        except Exception:
            db.rollback()
            return RedirectResponse(url="/administracion/configuracion/estructura-geografica?active_tab=paises&error=has_dependencies", status_code=status.HTTP_303_SEE_OTHER)
    return RedirectResponse(url="/administracion/configuracion/estructura-geografica?active_tab=paises&success=deleted", status_code=status.HTTP_303_SEE_OTHER)

# --- CONFIGURACIÓN DE BASE DE DATOS (.env) ---
@app.get("/administracion/configuracion/base-de-datos", response_class=HTMLResponse)
def config_db_page(request: Request, user=Depends(verificar_permiso("config_db", "ver"))):
    if not user:
        return RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)
    return templates.TemplateResponse("pages/config_db_form.html", {"request": request, "user": user, "settings": settings})

@app.post("/administracion/configuracion/base-de-datos")
def update_db_config(
    request: Request,
    MYSQL_HOST: str = Form(...),
    MYSQL_PORT: int = Form(...),
    MYSQL_USER: str = Form(...),
    MYSQL_PASSWORD: str = Form(...),
    MYSQL_DATABASE: str = Form(...),
    user=Depends(get_current_user_from_cookie)
):
    if not user:
        return RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)
    
    # Valores del formulario para pre-rellenar en caso de error
    form_values = {
        "MYSQL_HOST": MYSQL_HOST,
        "MYSQL_PORT": MYSQL_PORT,
        "MYSQL_USER": MYSQL_USER,
        "MYSQL_PASSWORD": MYSQL_PASSWORD,
        "MYSQL_DATABASE": MYSQL_DATABASE,
    }
    
    # ─── Validar la conexión ANTES de guardar ───────────────────────────────
    try:
        import mysql.connector
        test_conn = mysql.connector.connect(
            host=MYSQL_HOST,
            port=MYSQL_PORT,
            user=MYSQL_USER,
            password=MYSQL_PASSWORD,
            database=MYSQL_DATABASE,
            connection_timeout=5
        )
        test_conn.close()
    except Exception as conn_err:
        return templates.TemplateResponse("pages/config_db_form.html", {
            "request": request,
            "user": user,
            "settings": settings,
            "form_values": form_values,
            "error": f"No se pudo conectar a la base de datos: {str(conn_err)}"
        })
    # ────────────────────────────────────────────────────────────────────────

    # Conexión exitosa: guardar en .env y aplicar en memoria
    env_content = f"""MYSQL_USER={MYSQL_USER}
MYSQL_PASSWORD={MYSQL_PASSWORD}
MYSQL_HOST={MYSQL_HOST}
MYSQL_PORT={MYSQL_PORT}
MYSQL_DATABASE={MYSQL_DATABASE}
SECRET_KEY={settings.SECRET_KEY}
"""
    if settings.APP_LOGO:
        env_content += f"APP_LOGO={settings.APP_LOGO}\n"

    try:
        with open(".env", "w") as f:
            f.write(env_content)
        
        # Sincronizar settings en memoria
        settings.MYSQL_HOST = MYSQL_HOST
        settings.MYSQL_PORT = MYSQL_PORT
        settings.MYSQL_USER = MYSQL_USER
        settings.MYSQL_PASSWORD = MYSQL_PASSWORD
        settings.MYSQL_DATABASE = MYSQL_DATABASE
        
        return RedirectResponse(url="/administracion/configuracion/base-de-datos?success=updated", status_code=status.HTTP_303_SEE_OTHER)
    except Exception as e:
        return templates.TemplateResponse("pages/config_db_form.html", {
            "request": request,
            "user": user,
            "settings": settings,
            "form_values": form_values,
            "error": f"Error al guardar configuración: {str(e)}"
        })

# --- CONFIGURACIÓN DE IDENTIDAD VISUAL (Logo) ---
@app.get("/administracion/configuracion/identidad", response_class=HTMLResponse)
def config_identidad_page(request: Request, user=Depends(verificar_permiso("config_identidad", "ver"))):
    if not user:
        return RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)
    return templates.TemplateResponse("pages/config_identidad_form.html", {"request": request, "user": user, "settings": settings})

@app.post("/administracion/configuracion/identidad")
def update_identidad_config(
    request: Request,
    logo: UploadFile = File(None),
    favicon: UploadFile = File(None),
    layout_fluid: bool = Form(False),
    user=Depends(get_current_user_from_cookie)
):
    print(f"DEBUG: update_identidad_config called. user={user}")
    print(f"DEBUG: layout_fluid received={layout_fluid}")
    
    if not user:
        print("DEBUG: No user found, redirecting to login")
        return RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)
    
    app_logo_name = settings.APP_LOGO
    app_favicon_name = settings.APP_FAVICON

    # Manejar subida de logo
    if logo and logo.filename:
        os.makedirs("app/static/img", exist_ok=True)
        ext = os.path.splitext(logo.filename)[1]
        app_logo_name = f"app_logo{ext}"
        logo_path = os.path.join("app/static/img", app_logo_name)

        with open(logo_path, "wb") as buffer:
            shutil.copyfileobj(logo.file, buffer)

    # Manejar subida de favicon
    if favicon and favicon.filename:
        os.makedirs("app/static", exist_ok=True)
        ext = os.path.splitext(favicon.filename)[1]
        app_favicon_name = f"app_favicon{ext}"
        favicon_path = os.path.join("app/static", app_favicon_name)
        with open(favicon_path, "wb") as buffer:
            shutil.copyfileobj(favicon.file, buffer)

    env_content = f"""MYSQL_USER={settings.MYSQL_USER}
MYSQL_PASSWORD={settings.MYSQL_PASSWORD}
MYSQL_HOST={settings.MYSQL_HOST}
MYSQL_PORT={settings.MYSQL_PORT}
MYSQL_DATABASE={settings.MYSQL_DATABASE}
SECRET_KEY={settings.SECRET_KEY}
LAYOUT_FLUID={str(layout_fluid).upper()}
"""
    print(f"DEBUG: Writing to .env. New content will have LAYOUT_FLUID={str(layout_fluid).upper()}")
    if app_logo_name:
        env_content += f"APP_LOGO={app_logo_name}\n"
    if app_favicon_name:
        env_content += f"APP_FAVICON={app_favicon_name}\n"

    try:
        with open(".env", "w") as f:
            f.write(env_content)
        
        # Sincronizar settings en memoria
        settings.APP_LOGO = app_logo_name
        settings.APP_FAVICON = app_favicon_name
        settings.LAYOUT_FLUID = layout_fluid
        
        return RedirectResponse(url="/administracion/configuracion/identidad?success=updated", status_code=status.HTTP_303_SEE_OTHER)
    except Exception as e:
        return templates.TemplateResponse("pages/config_identidad_form.html", {
            "request": request, 
            "user": user, 
            "settings": settings, 
            "error": f"Error al guardar logo: {str(e)}"
        })


@app.get("/health")
def health_check(db: Session = Depends(get_db)):
    try:
        from sqlalchemy import text
        db.execute(text("SELECT 1"))
        return {"status": "ok", "database": "connected"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# ─────────────────────────────────────────────
# ENDPOINTS MÓVILES (React Native / Expo Go)
# Usan JSON + Bearer token, sin cookies de sesión
# ─────────────────────────────────────────────

from pydantic import BaseModel as PydanticBaseModel
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials

mobile_bearer = HTTPBearer()

class MobileLoginRequest(PydanticBaseModel):
    username: str
    password: str

class MobileUserResponse(PydanticBaseModel):
    id: int
    username: str
    first_name: str
    last_name: str
    email: str
    is_superuser: bool

@app.post("/api/mobile/login")
def mobile_login(
    credentials: MobileLoginRequest,
    db: Session = Depends(get_db)
):
    """Endpoint de login para la app móvil. Devuelve JSON con Bearer token."""
    if not credentials.username or not credentials.password:
        raise HTTPException(status_code=400, detail="Debe ingresar usuario y contraseña")

    user = authenticate_user(db, credentials.username, credentials.password)
    if not user:
        raise HTTPException(status_code=401, detail="Credenciales inválidas")

    # Validación de grupos: Solo Administradores o Gestion Sandor (o superusuarios)
    db_user = db.query(AuthUser).options(joinedload(AuthUser.groups)).filter(AuthUser.id == user.id).first()
    if not db_user.is_superuser:
        allowed_groups = {"Administradores", "Gestion Sandor"}
        user_groups = {g.name for g in db_user.groups}
        if not (allowed_groups & user_groups):
            raise HTTPException(
                status_code=403,
                detail="Acceso restringido. Su usuario no pertenece a los grupos permitidos."
            )

    access_token_expires = timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    access_token = create_access_token(
        data={"sub": user.username}, expires_delta=access_token_expires
    )

    return {
        "token": access_token,
        "token_type": "bearer",
        "user": {
            "id": db_user.id,
            "username": db_user.username,
            "first_name": db_user.first_name or "",
            "last_name": db_user.last_name or "",
            "email": db_user.email or "",
            "is_superuser": db_user.is_superuser,
        }
    }


@app.get("/api/mobile/me")
def mobile_me(
    credentials: HTTPAuthorizationCredentials = Depends(mobile_bearer),
    db: Session = Depends(get_db)
):
    """Devuelve información del usuario autenticado mediante Bearer token."""
    token = credentials.credentials
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
        username: str = payload.get("sub")
        if username is None:
            raise HTTPException(status_code=401, detail="Token inválido")
    except JWTError:
        raise HTTPException(status_code=401, detail="Token inválido o expirado")

    user = db.query(AuthUser).options(joinedload(AuthUser.groups)).filter(AuthUser.username == username).first()
    if not user:
        raise HTTPException(status_code=404, detail="Usuario no encontrado")

    return {
        "id": user.id,
        "username": user.username,
        "first_name": user.first_name or "",
        "last_name": user.last_name or "",
        "email": user.email or "",
        "is_superuser": user.is_superuser,
    }

# ─────────────────────────────────────────────
# MÓDULO DE USUARIOS
# ─────────────────────────────────────────────

@app.get("/administracion/usuarios", response_class=HTMLResponse)
def lista_usuarios(
    request: Request,
    page: int = 1,
    per_page: int = 10,
    search: str = None,
    sort_by: str = "id",
    order: str = "asc",
    db: Session = Depends(get_db),
    user=Depends(verificar_permiso("usuarios", "ver"))
):
    if not user:
        return RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)
    
    from app.models.perfil_permiso import Perfil, UsuarioPerfil
    from sqlalchemy.orm import joinedload

    skip = (page - 1) * per_page
    # Cargamos usuarios con sus perfiles asignados
    usuarios = db.query(AuthUser).options(joinedload(AuthUser.perfil_asignado).joinedload(UsuarioPerfil.perfil)).filter(
        AuthUser.groups.any(Group.name.in_(["Administradores", "Gestion Sandor"]))
    )
    
    if search:
        search_f = f"%{search}%"
        usuarios = usuarios.filter(
            (AuthUser.username.like(search_f)) | 
            (AuthUser.first_name.like(search_f)) | 
            (AuthUser.last_name.like(search_f)) | 
            (AuthUser.email.like(search_f))
        )
    
    total = usuarios.count()
    
    if order == "desc":
        usuarios = usuarios.order_by(getattr(AuthUser, sort_by).desc())
    else:
        usuarios = usuarios.order_by(getattr(AuthUser, sort_by).asc())
        
    usuarios = usuarios.offset(skip).limit(per_page).all()
    
    total_pages = max(1, -(-total // per_page))
    
    # Lista de perfiles para los modales
    perfiles = db.query(Perfil).filter(Perfil.activo == True).all()

    success = request.query_params.get("success")
    error = request.query_params.get("error")
    return templates.TemplateResponse("pages/usuarios.html", {
        "request": request, "user": user,
        "usuarios": usuarios, "total": total,
        "page": page, "per_page": per_page,
        "total_pages": total_pages, "search": search,
        "sort_by": sort_by, "order": order,
        "success": success, "error": error,
        "perfiles_disponibles": perfiles
    })

@app.post("/administracion/usuarios/create")
def crear_usuario(
    request: Request,
    username: str = Form(...),
    first_name: str = Form(...),
    last_name: str = Form(...),
    email: str = Form(...),
    password: str = Form(...),
    is_staff: bool = Form(False),
    is_superuser: bool = Form(False),
    fk_perfil: int = Form(None),
    db: Session = Depends(get_db),
    user=Depends(get_current_user_from_cookie)
):
    if not user:
        return RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)
    if exists_username(db, username):
        return RedirectResponse(url="/administracion/usuarios?error=username_exists", status_code=status.HTTP_303_SEE_OTHER)
    data = UsuarioCreate(
        username=username, first_name=first_name, last_name=last_name,
        email=email, password=password, is_staff=is_staff, is_superuser=is_superuser
    )
    new_user = create_usuario(db, data)
    
    # Asignar Perfil si se proporcionó
    if fk_perfil and new_user:
        from app.models.perfil_permiso import UsuarioPerfil
        db_up = UsuarioPerfil(fk_user=new_user.id, fk_perfil=fk_perfil)
        db.add(db_up)
        db.commit()
        
    return RedirectResponse(url="/administracion/usuarios?success=created", status_code=status.HTTP_303_SEE_OTHER)

@app.post("/administracion/usuarios/update/{user_id}")
def editar_usuario(
    user_id: int,
    request: Request,
    first_name: str = Form(...),
    last_name: str = Form(...),
    email: str = Form(...),
    is_staff: bool = Form(False),
    is_superuser: bool = Form(False),
    is_active: bool = Form(True),
    fk_perfil: int = Form(None),
    db: Session = Depends(get_db),
    user=Depends(get_current_user_from_cookie)
):
    if not user:
        return RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)
    data = UsuarioUpdate(
        first_name=first_name, last_name=last_name, email=email,
        is_staff=is_staff, is_superuser=is_superuser, is_active=is_active
    )
    update_usuario(db, user_id, data)
    
    # Actualizar Perfil
    from app.models.perfil_permiso import UsuarioPerfil
    db_up = db.query(UsuarioPerfil).filter(UsuarioPerfil.fk_user == user_id).first()
    if fk_perfil:
        if db_up:
            db_up.fk_perfil = fk_perfil
        else:
            db_up = UsuarioPerfil(fk_user=user_id, fk_perfil=fk_perfil)
            db.add(db_up)
    elif db_up:
        db.delete(db_up)
        
    db.commit()
    return RedirectResponse(url="/administracion/usuarios?success=updated", status_code=status.HTTP_303_SEE_OTHER)

@app.post("/administracion/usuarios/password/{user_id}")
def cambiar_password(
    user_id: int,
    request: Request,
    new_password: str = Form(...),
    confirm_password: str = Form(...),
    db: Session = Depends(get_db),
    user=Depends(get_current_user_from_cookie)
):
    if not user:
        return RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)
    if new_password != confirm_password:
        return RedirectResponse(url="/administracion/usuarios?error=password_mismatch", status_code=status.HTTP_303_SEE_OTHER)
    change_password(db, user_id, new_password)
    return RedirectResponse(url="/administracion/usuarios?success=password_changed", status_code=status.HTTP_303_SEE_OTHER)

@app.post("/administracion/usuarios/delete/{user_id}")
def eliminar_usuario(
    user_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_user_from_cookie)
):
    if not user:
        return RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)
    delete_usuario(db, user_id)
    return RedirectResponse(url="/administracion/usuarios?success=deleted", status_code=status.HTTP_303_SEE_OTHER)

@app.get("/api/usuarios/{user_id}")
def api_get_usuario(
    user_id: int,
    db: Session = Depends(get_db),
    user=Depends(get_current_user_from_cookie)
):
    if not user:
        raise HTTPException(status_code=401, detail="No autenticado")
    u = get_usuario_by_id(db, user_id)
    if not u:
        raise HTTPException(status_code=404, detail="Usuario no encontrado")
    
    fk_perfil = None
    if u.perfil_asignado and len(u.perfil_asignado) > 0:
        fk_perfil = u.perfil_asignado[0].fk_perfil

    return {
        "id": u.id, "username": u.username,
        "first_name": u.first_name, "last_name": u.last_name,
        "email": u.email, "is_staff": u.is_staff,
        "is_superuser": u.is_superuser, "is_active": u.is_active,
        "fk_perfil": fk_perfil
    }

# ─────────────────────────────────────────────
# MÓDULO DE PERFILES Y PERMISOS
# ─────────────────────────────────────────────

@app.get("/administracion/perfiles", response_class=HTMLResponse)
def lista_perfiles(
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(verificar_permiso("perfiles", "ver"))
):
    if not user:
        return RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)
    
    from app.models.perfil_permiso import Perfil
    perfiles = db.query(Perfil).all()
    success = request.query_params.get("success")
    
    return templates.TemplateResponse("pages/perfiles.html", {
        "request": request, "user": user,
        "perfiles": perfiles, "success": success
    })

@app.post("/administracion/perfiles/create")
def crear_perfil(
    nombre: str = Form(...),
    descripcion: str = Form(None),
    db: Session = Depends(get_db),
    user=Depends(get_current_user_from_cookie)
):
    if not user:
        return RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)
    
    from app.models.perfil_permiso import Perfil
    db_perfil = Perfil(nombre=nombre, descripcion=descripcion)
    db.add(db_perfil)
    db.commit()
    return RedirectResponse(url="/administracion/perfiles?success=created", status_code=status.HTTP_303_SEE_OTHER)

@app.post("/administracion/perfiles/update/{perfil_id}")
async def editar_perfil(
    perfil_id: int,
    request: Request,
    descripcion: str = Form(None),
    activo: str = Form("true"),
    db: Session = Depends(get_db),
    user=Depends(get_current_user_from_cookie)
):
    if not user:
        return RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)
    
    from app.models.perfil_permiso import Perfil, PerfilPermiso
    db_perfil = db.query(Perfil).filter(Perfil.id == perfil_id).first()
    if not db_perfil:
        raise HTTPException(status_code=404, detail="Perfil no encontrado")
    
    db_perfil.descripcion = descripcion
    db_perfil.activo = (activo == "true")
    
    # Procesar Permisos
    form_data = await request.form()
    modulos = [
        'dashboard', 'empresas', 'contratos', 'departamentos', 'municipios', 
        'config_db', 'config_identidad', 'usuarios', 'perfiles',
        'procesos', 'requisiciones', 'vacantes', 'candidatos',
        'cargos', 'riesgos_arl', 'perfiles_laborales', 'localizaciones'
    ]
    
    # Limpiar permisos actuales
    db.query(PerfilPermiso).filter(PerfilPermiso.fk_perfil == perfil_id).delete()
    
    for m in modulos:
        v = form_data.get(f"permiso_{m}_ver") == "on"
        c = form_data.get(f"permiso_{m}_crear") == "on"
        e = form_data.get(f"permiso_{m}_editar") == "on"
        b = form_data.get(f"permiso_{m}_borrar") == "on"
        
        if any([v, c, e, b]):
            db_p = PerfilPermiso(
                fk_perfil=perfil_id,
                modulo=m,
                can_ver=v,
                can_crear=c,
                can_editar=e,
                can_borrar=b
            )
            db.add(db_p)
            
    db.commit()
    return RedirectResponse(url="/administracion/perfiles?success=updated", status_code=status.HTTP_303_SEE_OTHER)

@app.post("/administracion/perfiles/delete/{perfil_id}")
def eliminar_perfil(
    perfil_id: int,
    db: Session = Depends(get_db),
    user=Depends(get_current_user_from_cookie)
):
    if not user:
        return RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)
    
    from app.models.perfil_permiso import Perfil, UsuarioPerfil
    # Desvincular usuarios
    db.query(UsuarioPerfil).filter(UsuarioPerfil.fk_perfil == perfil_id).delete()
    # Borrado en cascada (PerfilPermiso) manejado por SQLAlchemy
    db.query(Perfil).filter(Perfil.id == perfil_id).delete()
    db.commit()
    return RedirectResponse(url="/administracion/perfiles?success=deleted", status_code=status.HTTP_303_SEE_OTHER)

@app.get("/api/perfiles/{perfil_id}")
def api_get_perfil(
    perfil_id: int,
    db: Session = Depends(get_db),
    user=Depends(get_current_user_from_cookie)
):
    if not user:
        raise HTTPException(status_code=401)
    
    from app.models.perfil_permiso import Perfil
    from sqlalchemy.orm import joinedload
    
    p = db.query(Perfil).options(joinedload(Perfil.permisos)).filter(Perfil.id == perfil_id).first()
    if not p:
        raise HTTPException(status_code=404)
        
    permisos = []
    for perm in p.permisos:
        permisos.append({
            "modulo": perm.modulo,
            "can_ver": perm.can_ver,
            "can_crear": perm.can_crear,
            "can_editar": perm.can_editar,
            "can_borrar": perm.can_borrar
        })
        
    return {
        "id": p.id,
        "nombre": p.nombre,
        "descripcion": p.descripcion,
        "activo": p.activo,
        "permisos": permisos
    }

# ─────────────────────────────────────────────
# IMPERSONACIÓN DE USUARIOS
# ─────────────────────────────────────────────

@app.get("/administracion/usuarios/impersonate/{user_id}")
def impersonate_usuario(
    user_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_user_from_cookie)
):
    if not user:
        return RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)

    # Solo staff o superusuario pueden impersonar
    if not (user.is_staff or user.is_superuser):
        return RedirectResponse(url="/administracion/usuarios?error=sin_permiso", status_code=status.HTTP_303_SEE_OTHER)

    # No se puede impersonar desde una sesión ya impersonada
    if getattr(user, '_is_impersonating', False):
        return RedirectResponse(url="/administracion/usuarios?error=ya_impersonando", status_code=status.HTTP_303_SEE_OTHER)

    # No se puede impersonar a sí mismo
    real_username = jwt.decode(
        request.cookies.get("access_token"), settings.SECRET_KEY, algorithms=[settings.ALGORITHM]
    ).get("sub")
    if user.username == real_username and user.id == user_id:
        return RedirectResponse(url="/administracion/usuarios?error=mismo_usuario", status_code=status.HTTP_303_SEE_OTHER)

    target = get_usuario_by_id(db, user_id)
    if not target:
        return RedirectResponse(url="/administracion/usuarios?error=usuario_no_encontrado", status_code=status.HTTP_303_SEE_OTHER)

    response = RedirectResponse(url="/", status_code=status.HTTP_303_SEE_OTHER)
    response.set_cookie(
        key="impersonate_user_id",
        value=str(user_id),
        httponly=True,
        samesite="lax"
    )
    return response


@app.get("/administracion/usuarios/stop-impersonate")
def stop_impersonate(
    request: Request,
    user=Depends(get_current_user_from_cookie)
):
    response = RedirectResponse(url="/administracion/usuarios", status_code=status.HTTP_303_SEE_OTHER)
    response.delete_cookie("impersonate_user_id")
    return response

# ─────────────────────────────────────────────
# API MÓVIL (Sincronizado)
# ─────────────────────────────────────────────

from pydantic import BaseModel as PydanticBaseModel
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials

mobile_bearer = HTTPBearer()

class MobileLoginRequest(PydanticBaseModel):
    username: str
    password: str

@app.post("/api/mobile/login")
def mobile_login(
    credentials: MobileLoginRequest,
    db: Session = Depends(get_db)
):
    """Endpoint de login para la app móvil. Devuelve JSON con Bearer token."""
    if not credentials.username or not credentials.password:
        raise HTTPException(status_code=400, detail="Debe ingresar usuario y contraseña")

    user = authenticate_user(db, credentials.username, credentials.password)
    if not user:
        raise HTTPException(status_code=401, detail="Credenciales inválidas")

    db_user = db.query(AuthUser).options(joinedload(AuthUser.groups)).filter(AuthUser.id == user.id).first()
    if not db_user.is_superuser:
        allowed_groups = {"Administradores", "Gestion Sandor"}
        user_groups = {g.name for g in db_user.groups}
        if not (allowed_groups & user_groups):
            raise HTTPException(
                status_code=403,
                detail="Acceso restringido. Su usuario no pertenece a los grupos permitidos."
            )

    access_token_expires = timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    access_token = create_access_token(
        data={"sub": user.username}, expires_delta=access_token_expires
    )

    return {
        "token": access_token,
        "token_type": "bearer",
        "user": {
            "id": db_user.id,
            "username": db_user.username,
            "first_name": db_user.first_name or "",
            "last_name": db_user.last_name or "",
            "email": db_user.email or "",
            "is_superuser": db_user.is_superuser,
        }
    }


@app.get("/api/mobile/me")
def mobile_me(
    credentials: HTTPAuthorizationCredentials = Depends(mobile_bearer),
    db: Session = Depends(get_db)
):
    """Devuelve información del usuario autenticado mediante Bearer token."""
    token = credentials.credentials
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
        username: str = payload.get("sub")
        if username is None:
            raise HTTPException(status_code=401, detail="Token inválido")
    except JWTError:
        raise HTTPException(status_code=401, detail="Token inválido o expirado")

    user = db.query(AuthUser).options(joinedload(AuthUser.groups)).filter(AuthUser.username == username).first()
    if not user:
        raise HTTPException(status_code=404, detail="Usuario no encontrado")

    return {
        "id": user.id,
        "username": user.username,
        "first_name": user.first_name or "",
        "last_name": user.last_name or "",
        "email": user.email or "",
        "is_superuser": user.is_superuser,
    }
