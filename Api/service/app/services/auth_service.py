"""
AuthService — login de administrador (T019). El admin primario no tiene fila en
PostgreSQL (FR-020): sus credenciales son las de `settings` (env vars) y su rol
es siempre 'superadmin'. Admins adicionales (creados por un superadmin desde el
Panel Admin) sí viven en la tabla `admins` (extensión de FR-020, ver
repositories/admins_repository.py).
"""
from fastapi import HTTPException

from app.config import settings
from app.core.security import issue_session_token, verify_password
from app.core.timezone import resolve_client_timezone
from app.dto.analytics_dto import LoginRequest
from app.repositories.admins_repository import admins_repository


class AuthService:

    def login(self, request: LoginRequest) -> dict:
        """Login definitivo (FR-001/002/020). Responde 401 generico tanto si el
        usuario no coincide como si el password no coincide, sin distinguir cual
        de los dos fallo (edge case de spec.md)."""
        role = self._resolve_role_if_valid(request.username, request.password)
        if role is None:
            raise HTTPException(status_code=401, detail="Usuario o contraseña incorrectos")

        tz = resolve_client_timezone(request.timezone)
        token, exp_ms = issue_session_token(request.username, tz, role=role)
        return {"access_token": token, "token_type": "bearer", "expires_at": exp_ms}

    def _resolve_role_if_valid(self, username: str, password: str) -> str | None:
        """Devuelve el rol si las credenciales son validas, o None. Primero
        intenta contra el admin primario (env vars), despues contra la tabla
        `admins`."""
        if username == settings.admin_username and verify_password(
            password, settings.admin_password_hash
        ):
            return "superadmin"

        row = admins_repository.get_by_username(username)
        if row and verify_password(password, row["password_hash"]):
            return row["role"]

        return None

    def test_login(self, request: LoginRequest) -> dict:
        """Login de prueba EXCLUSIVO para Swagger (T050, FR-031). Comparacion
        directa sin hash — relajacion explicita permitida solo aqui, nunca usar
        en produccion."""
        if not (
            request.username == settings.test_admin_user
            and request.password == settings.test_admin_password
        ):
            raise HTTPException(status_code=401, detail="Usuario o contraseña incorrectos")

        tz = resolve_client_timezone(request.timezone)
        token, exp_ms = issue_session_token(request.username, tz)
        return {"access_token": token, "token_type": "bearer", "expires_at": exp_ms}


auth_service = AuthService()
