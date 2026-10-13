"""
AdminsService — gestion de administradores adicionales (extension de FR-020).
Solo un superadmin puede crear/editar/eliminar (ver core/security.require_superadmin).
El admin primario (env vars) nunca aparece en esta tabla y no puede editarse/
eliminarse desde acá.
"""
import time

from fastapi import HTTPException

from app.config import settings
from app.core.security import hash_password
from app.repositories.admins_repository import admins_repository


class AdminsService:

    def list_admins(self) -> list[dict]:
        return admins_repository.list_all()

    def create_admin(self, username: str, password: str, role: str) -> dict:
        if username == settings.admin_username:
            raise HTTPException(status_code=409, detail="El nombre de usuario está reservado")
        if admins_repository.get_by_username(username):
            raise HTTPException(status_code=409, detail="Ya existe un admin con ese username")

        created_at = int(time.time() * 1000)
        return admins_repository.create(username, hash_password(password), role, created_at)

    def update_admin(self, admin_id: int, password: str | None, role: str | None) -> dict:
        existing = admins_repository.get_by_id(admin_id)
        if not existing:
            raise HTTPException(status_code=404, detail="Admin no encontrado")

        password_hash = hash_password(password) if password else None
        return admins_repository.update(admin_id, password_hash, role)

    def delete_admin(self, admin_id: int, requester_username: str) -> None:
        existing = admins_repository.get_by_id(admin_id)
        if not existing:
            raise HTTPException(status_code=404, detail="Admin no encontrado")
        if existing["username"] == requester_username:
            raise HTTPException(status_code=409, detail="No podés eliminar tu propia cuenta")

        admins_repository.delete(admin_id)


admins_service = AdminsService()
