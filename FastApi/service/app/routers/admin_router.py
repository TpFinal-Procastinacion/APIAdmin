"""
Gestion de admins (tabla admin_users).
- SUPERADMIN: crea, lista, consulta, edita y elimina a otros admins.
- Admin comun: solo ve y edita su propio perfil (/me y /me/password);
  NO puede ver la lista ni consultar a otros admins.
"""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator
from psycopg.errors import UniqueViolation

from app.core.security import hash_password, require_admin_session, verify_password
from app.repositories.admin_repository import admin_repository as repo

router = APIRouter(
    prefix="/api/admin/admins",
    tags=["admins"],
    dependencies=[Depends(require_admin_session)],
)


class CreateAdminRequest(BaseModel):
    username: str = Field(min_length=3, max_length=100)
    email: Optional[str] = Field(default=None, max_length=255)
    password: str = Field(min_length=8, max_length=128)

    @field_validator("username")
    @classmethod
    def _username_no_reservado(cls, v: str) -> str:
        if v.strip().lower() == "me":
            raise ValueError("el username 'me' esta reservado")
        return v


class AdminResponse(BaseModel):
    admin_id: int
    username: str
    email: Optional[str] = None
    rol: str
    is_active: bool
    created_by: Optional[int] = None
    created_at: int


def _require_superadmin(username: str, accion: str = "crear") -> dict:
    me = repo.get_by_username(username)
    if not me or me["rol"] != "SUPERADMIN" or not me["is_active"]:
        raise HTTPException(status_code=403, detail=f"Solo el SUPERADMIN puede {accion} admins")
    return me


@router.post("", response_model=AdminResponse, status_code=201, summary="Crear admin (solo SUPERADMIN)")
def create_admin(body: CreateAdminRequest, username: str = Depends(require_admin_session)):
    me = _require_superadmin(username)
    try:
        return repo.create(body.username, body.email, hash_password(body.password), me["admin_id"])
    except UniqueViolation:
        raise HTTPException(status_code=409, detail="El username o email ya existe")


@router.get("", response_model=list[AdminResponse], summary="Listar admins (solo SUPERADMIN)")
def list_admins(current: str = Depends(require_admin_session)):
    _require_superadmin(current, "listar")
    return repo.list_all()


@router.get("/me", response_model=AdminResponse, summary="Ver mi propio perfil (cualquier admin)")
def get_me(current: str = Depends(require_admin_session)):
    me = repo.get_by_username(current)
    if not me:
        raise HTTPException(status_code=404, detail="Esta cuenta no esta en la base de datos (admin fijo del .env)")
    return me


class UpdateMeRequest(BaseModel):
    email: Optional[str] = Field(default=None, max_length=255)


@router.patch("/me", response_model=AdminResponse, summary="Editar mi propio email (cualquier admin)")
def update_me(body: UpdateMeRequest, current: str = Depends(require_admin_session)):
    if repo.get_by_username(current) is None:
        raise HTTPException(status_code=400, detail="Esta cuenta no esta en la base de datos (admin fijo del .env)")
    fields = body.model_dump(exclude_unset=True)
    if not fields:
        raise HTTPException(status_code=422, detail="No se envio ningun campo para actualizar")
    try:
        return repo.update(current, fields)
    except UniqueViolation:
        raise HTTPException(status_code=409, detail="El email ya esta en uso")


@router.get("/{username}", response_model=AdminResponse, summary="Obtener un admin por username (solo SUPERADMIN)")
def get_admin(username: str, current: str = Depends(require_admin_session)):
    _require_superadmin(current, "consultar")
    admin = repo.get_by_username(username)
    if not admin:
        raise HTTPException(status_code=404, detail="Admin no encontrado")
    return admin


class UpdateAdminRequest(BaseModel):
    email: Optional[str] = Field(default=None, max_length=255)
    password: Optional[str] = Field(default=None, min_length=8, max_length=128)
    is_active: Optional[bool] = None


def _target_admin(username: str, me: dict) -> dict:
    target = repo.get_by_username(username)
    if not target:
        raise HTTPException(status_code=404, detail="Admin no encontrado")
    if target["rol"] == "SUPERADMIN":
        raise HTTPException(status_code=403, detail="El SUPERADMIN no se puede editar ni eliminar desde la API")
    return target


@router.patch("/{username}", response_model=AdminResponse,
              summary="Editar admin: email, contrasena o activo (solo SUPERADMIN)")
def update_admin(username: str, body: UpdateAdminRequest,
                 current: str = Depends(require_admin_session)):
    me = _require_superadmin(current, "editar")
    _target_admin(username, me)
    fields = body.model_dump(exclude_unset=True)
    if "password" in fields:
        pwd = fields.pop("password")
        if pwd is not None:
            fields["password_hash"] = hash_password(pwd)
    if not fields:
        raise HTTPException(status_code=422, detail="No se envio ningun campo para actualizar")
    try:
        updated = repo.update(username, fields)
    except UniqueViolation:
        raise HTTPException(status_code=409, detail="El email ya esta en uso")
    return updated


@router.delete("/{username}", status_code=200,
               summary="Eliminar admin (solo SUPERADMIN)")
def delete_admin(username: str, current: str = Depends(require_admin_session)):
    me = _require_superadmin(current, "eliminar")
    _target_admin(username, me)
    if not repo.delete(username):
        raise HTTPException(status_code=404, detail="Admin no encontrado")
    return {"deleted": username}


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)


@router.patch("/me/password", summary="Cambiar mi propia contrasena (cualquier admin)")
def change_my_password(body: ChangePasswordRequest, current: str = Depends(require_admin_session)):
    auth = repo.get_auth_by_username(current)
    if auth is None:
        raise HTTPException(
            status_code=400,
            detail="Esta cuenta no esta en la base de datos (admin fijo del .env): su contrasena no se cambia desde aca",
        )
    if not auth["is_active"] or not verify_password(body.current_password, auth["password_hash"]):
        raise HTTPException(status_code=403, detail="La contrasena actual es incorrecta")
    if body.current_password == body.new_password:
        raise HTTPException(status_code=422, detail="La nueva contrasena debe ser distinta de la actual")
    repo.update(current, {"password_hash": hash_password(body.new_password)})
    return {"updated": current}
