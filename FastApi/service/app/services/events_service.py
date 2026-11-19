from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from app.cache.analytics_cache import cached
from app.repositories.events_repository import events_repository


def events_summary(days: int, tz: ZoneInfo) -> dict:
    now = datetime.now(tz)
    start = now.replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=days - 1)
    # Incluir hoy y mantener límites estables para el caché de 15 segundos.
    end = now.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)
    since, until = int(start.timestamp() * 1000), int(end.timestamp() * 1000)
    data = cached(f"admin:analytics:events:{tz.key}:{since}:{until}", 15,
                  lambda: events_repository.summary(since, until, tz.key))
    return {**data, "days": days, "timezone": tz.key,
            "from_date": start.date().isoformat(), "through_date": now.date().isoformat()}
