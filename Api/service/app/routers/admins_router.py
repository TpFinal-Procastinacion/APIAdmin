"""
AdminsController — CRUD de administradores adicionales (extension de FR-020).
Todos los endpoints exigen rol 'superadmin' (Depends(require_superadmin)).
"""
from fastapi import APIRouter, Depends, status

from app.core.security import require_superadmin
from app.dto.analytics_dto import AdminCreateRequest, AdminDTO, AdminUpdateRequest, ErrorResponse
from app.services.admins_service import admins_service as service

_FORBIDDEN = {403: {"model": ErrorResponse, "description": "Requiere rol superadmin"}}
_UNAUTHORIZED = {401: {"model": ErrorResponse, "description": "No autenticado o sesión expirada"}}

router = APIRouter(
    prefix="/api/admin/admins",
    tags=["admins"],
    dependencies=[Depends(require_superadmin)],
)


@router.get(
    "",
    response_model=list[AdminDTO],
    summary="Listar administradores",
    responses={**_UNAUTHORIZED, **_FORBIDDEN},
)
def list_admins():
    return service.list_admins()


@router.post(
    "",
    response_model=AdminDTO,
    status_code=status.HTTP_201_CREATED,
    summary="Crear administrador",
    responses={**_UNAUTHORIZED, **_FORBIDDEN, 409: {"model": ErrorResponse, "description": "Username ya existe"}},
)
def create_admin(body: AdminCreateRequest):
    return service.create_admin(body.username, body.password, body.role)


@router.put(
    "/{admin_id}",
    response_model=AdminDTO,
    summary="Editar administrador (password y/o rol)",
    responses={**_UNAUTHORIZED, **_FORBIDDEN, 404: {"model": ErrorResponse, "description": "No encontrado"}},
)
def update_admin(admin_id: int, body: AdminUpdateRequest):
    return service.update_admin(admin_id, body.password, body.role)


@router.delete(
    "/{admin_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Eliminar administrador",
    responses={**_UNAUTHORIZED, **_FORBIDDEN, 404: {"model": ErrorResponse, "description": "No encontrado"}},
)
def delete_admin(admin_id: int, admin=Depends(require_superadmin)):
    service.delete_admin(admin_id, admin["username"])
