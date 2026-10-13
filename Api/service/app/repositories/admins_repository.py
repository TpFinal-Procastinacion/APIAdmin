"""
Repository de Admins — CRUD puro contra la tabla `admins` (extensión de FR-020
para permitir que un superadmin administre otros administradores).
El admin primario (env vars) nunca vive acá.
"""
from typing import Optional
from app.db.postgres import get_pool


class AdminsRepository:

    def list_all(self) -> list[dict]:
        with get_pool().connection() as conn:
            rows = conn.execute(
                "SELECT id, username, role, created_at FROM admins ORDER BY id"
            ).fetchall()
            return [
                {"id": r[0], "username": r[1], "role": r[2], "created_at": r[3]}
                for r in rows
            ]

    def get_by_username(self, username: str) -> Optional[dict]:
        with get_pool().connection() as conn:
            row = conn.execute(
                "SELECT id, username, password_hash, role, created_at FROM admins WHERE username = %s",
                (username,),
            ).fetchone()
            if not row:
                return None
            return {
                "id": row[0],
                "username": row[1],
                "password_hash": row[2],
                "role": row[3],
                "created_at": row[4],
            }

    def get_by_id(self, admin_id: int) -> Optional[dict]:
        with get_pool().connection() as conn:
            row = conn.execute(
                "SELECT id, username, role, created_at FROM admins WHERE id = %s",
                (admin_id,),
            ).fetchone()
            if not row:
                return None
            return {"id": row[0], "username": row[1], "role": row[2], "created_at": row[3]}

    def create(self, username: str, password_hash: str, role: str, created_at: int) -> dict:
        with get_pool().connection() as conn:
            row = conn.execute(
                """
                INSERT INTO admins (username, password_hash, role, created_at)
                VALUES (%s, %s, %s, %s)
                RETURNING id, username, role, created_at
                """,
                (username, password_hash, role, created_at),
            ).fetchone()
            conn.commit()
            return {"id": row[0], "username": row[1], "role": row[2], "created_at": row[3]}

    def update(self, admin_id: int, password_hash: Optional[str], role: Optional[str]) -> Optional[dict]:
        sets, params = [], []
        if password_hash is not None:
            sets.append("password_hash = %s")
            params.append(password_hash)
        if role is not None:
            sets.append("role = %s")
            params.append(role)
        if not sets:
            return self.get_by_id(admin_id)

        params.append(admin_id)
        with get_pool().connection() as conn:
            row = conn.execute(
                f"UPDATE admins SET {', '.join(sets)} WHERE id = %s "
                "RETURNING id, username, role, created_at",
                tuple(params),
            ).fetchone()
            conn.commit()
            if not row:
                return None
            return {"id": row[0], "username": row[1], "role": row[2], "created_at": row[3]}

    def delete(self, admin_id: int) -> bool:
        with get_pool().connection() as conn:
            result = conn.execute("DELETE FROM admins WHERE id = %s", (admin_id,))
            conn.commit()
            return result.rowcount > 0


admins_repository = AdminsRepository()
