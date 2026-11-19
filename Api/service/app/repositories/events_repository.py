"""Lectura del historial escrito por Modulo-Reportes; nunca crea tablas."""
from app.db.postgres import get_pool


class EventsRepository:
    def summary(self, since_ms: int, until_ms: int, timezone: str) -> dict:
        with get_pool().connection() as conn:
            # Una sola foto consistente para conteos y últimos eventos.
            conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
            exists = conn.execute("SELECT to_regclass('ingesta.fact_events')").fetchone()[0]
            if exists is None:
                return {"available": False, "total_events": 0, "users": 0,
                        "groups": 0, "by_type": [], "by_day": [], "recent": []}
            where = "COALESCE(occurred_at, received_at) >= %s AND COALESCE(occurred_at, received_at) < %s"
            bounds = (since_ms, until_ms)
            total, users, groups = conn.execute(
                f"SELECT COUNT(*), COUNT(DISTINCT user_id), COUNT(DISTINCT group_id) "
                f"FROM ingesta.fact_events WHERE {where}", bounds
            ).fetchone()
            types = conn.execute(
                f"SELECT event_type, COUNT(*) FROM ingesta.fact_events WHERE {where} "
                "GROUP BY event_type ORDER BY COUNT(*) DESC, event_type", bounds
            ).fetchall()
            days = conn.execute(
                "SELECT to_char(to_timestamp(COALESCE(occurred_at, received_at) / 1000.0) "
                f"AT TIME ZONE %s, 'YYYY-MM-DD') AS day, COUNT(*) FROM ingesta.fact_events WHERE {where} "
                "GROUP BY day ORDER BY day", (timezone, *bounds)
            ).fetchall()
            recent = conn.execute(
                "SELECT event_id, event_type, user_id, group_id, challenge_id, "
                "COALESCE(occurred_at, received_at), occurred_at IS NULL "
                f"FROM ingesta.fact_events WHERE {where} "
                "ORDER BY COALESCE(occurred_at, received_at) DESC, event_id LIMIT 20", bounds
            ).fetchall()
        return {
            "available": True, "total_events": total, "users": users, "groups": groups,
            "by_type": [{"event_type": name, "count": count} for name, count in types],
            "by_day": [{"day": day, "count": count} for day, count in days],
            "recent": [dict(zip(("event_id", "event_type", "user_id", "group_id",
                                  "challenge_id", "timestamp", "received_time_used"), row)) for row in recent],
        }


events_repository = EventsRepository()
