"""
Repository de admins — tabla admin_users en PostgreSQL (ver tablaGeneralAdmin.sql).
"""
from typing import Optional

from app.db.postgres import get_pool

_COLS = "admin_id, username, email, rol, is_active, created_by, created_at"


def _to_dict(row) -> dict:
    keys = ["admin_id", "username", "email", "rol", "is_active", "created_by", "created_at"]
    return dict(zip(keys, row))


class AdminRepository:

    def get_auth_by_username(self, username: str) -> Optional[dict]:
        """Devuelve credenciales (incluye password_hash) solo para el login."""
        with get_pool().connection() as conn:
            row = conn.execute(
                "SELECT username, password_hash, rol, is_active FROM admin_users WHERE username = %s",
                (username,),
            ).fetchone()
        if not row:
            return None
        return dict(zip(["username", "password_hash", "rol", "is_active"], row))

    def get_by_username(self, username: str) -> Optional[dict]:
        with get_pool().connection() as conn:
            row = conn.execute(
                f"SELECT {_COLS} FROM admin_users WHERE username = %s", (username,)
            ).fetchone()
        return _to_dict(row) if row else None

    def list_all(self) -> list[dict]:
        with get_pool().connection() as conn:
            rows = conn.execute(
                f"SELECT {_COLS} FROM admin_users ORDER BY admin_id"
            ).fetchall()
        return [_to_dict(r) for r in rows]

    def create(self, username: str, email: Optional[str], password_hash: str,
               created_by: Optional[int]) -> dict:
        """Inserta un admin con rol 'Admin' (el SUPERADMIN solo se crea por CLI)."""
        with get_pool().connection() as conn:
            row = conn.execute(
                f"""INSERT INTO admin_users (username, email, password_hash, rol, created_by)
                    VALUES (%s, %s, %s, 'Admin', %s)
                    RETURNING {_COLS}""",
                (username, email, password_hash, created_by),
            ).fetchone()
        return _to_dict(row)

    def update(self, username: str, fields: dict) -> Optional[dict]:
        """Actualiza solo las columnas permitidas (email, password_hash, is_active)."""
        allowed = {"email", "password_hash", "is_active"}
        sets = {k: v for k, v in fields.items() if k in allowed}
        if not sets:
            return self.get_by_username(username)
        assignments = ", ".join(f"{k} = %({k})s" for k in sets)
        with get_pool().connection() as conn:
            row = conn.execute(
                f"UPDATE admin_users SET {assignments} WHERE username = %(_u)s RETURNING {_COLS}",
                {**sets, "_u": username},
            ).fetchone()
        return _to_dict(row) if row else None

    def delete(self, username: str) -> bool:
        with get_pool().connection() as conn:
            cur = conn.execute("DELETE FROM admin_users WHERE username = %s", (username,))
            return cur.rowcount > 0


admin_repository = AdminRepository()
