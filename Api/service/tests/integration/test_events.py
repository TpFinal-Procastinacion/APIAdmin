from datetime import datetime as RealDatetime
from unittest.mock import MagicMock
from zoneinfo import ZoneInfo

import pytest

from app.repositories.events_repository import EventsRepository, events_repository
from app.services import events_service

PATH = "/api/admin/analytics/events/summary"


@pytest.fixture
def admin_token():
    from app.core.security import issue_session_token
    token, _ = issue_session_token("admin", ZoneInfo("UTC"))
    return {"Authorization": f"Bearer {token}"}


def example(available=True):
    return {"available": available, "total_events": 3 if available else 0,
            "users": 2 if available else 0, "groups": 0,
            "by_type": [{"event_type": "streak_broken", "count": 3}] if available else [],
            "by_day": [], "recent": []}


def test_events_require_session(client):
    assert client.get(PATH).status_code == 401


def test_events_filters_timezone_cache(client, admin_token, monkeypatch):
    calls = []
    def load(since, until, tz):
        calls.append((since, until, tz))
        return example()
    monkeypatch.setattr(events_repository, "summary", load)
    headers = {**admin_token, "X-Client-Timezone": "America/Argentina/Buenos_Aires"}
    response = client.get(PATH, params={"days": 7}, headers=headers)
    assert response.status_code == 200
    body = response.json()
    assert body["total_events"] == 3
    assert body["days"] == 7
    assert body["timezone"] == "America/Argentina/Buenos_Aires"
    client.get(PATH, params={"days": 7}, headers=headers)
    assert len(calls) == 1
    client.get(PATH, params={"days": 30}, headers=headers)
    assert len(calls) == 2
    for value in (0, -1, 8, 365, "all", "oops"):
        assert client.get(PATH, params={"days": value}, headers=headers).status_code == 422


def test_missing_store_is_distinct_from_empty(client, admin_token, monkeypatch):
    monkeypatch.setattr(events_repository, "summary", lambda *args: example(False))
    response = client.get(PATH, headers=admin_token)
    assert response.status_code == 200
    assert response.json()["available"] is False


def test_calendar_bounds_include_today(monkeypatch, fake_redis):
    class Clock(RealDatetime):
        @classmethod
        def now(cls, tz):
            return cls(2026, 11, 16, 12, tzinfo=tz)
    monkeypatch.setattr(events_service, "datetime", Clock)
    captured = []
    monkeypatch.setattr(events_repository, "summary", lambda *args: captured.append(args) or example())
    tz = ZoneInfo("America/Argentina/Buenos_Aires")
    body = events_service.events_summary(7, tz)
    assert body["from_date"] == "2026-11-10"
    assert body["through_date"] == "2026-11-16"
    assert captured[0] == (int(RealDatetime(2026, 11, 10, tzinfo=tz).timestamp()*1000),
                           int(RealDatetime(2026, 11, 17, tzinfo=tz).timestamp()*1000), tz.key)


def test_missing_table_does_not_query_events(monkeypatch):
    conn = MagicMock()
    conn.execute.return_value.fetchone.return_value = (None,)
    pool = MagicMock()
    pool.connection.return_value.__enter__.return_value = conn
    monkeypatch.setattr("app.repositories.events_repository.get_pool", lambda: pool)
    assert EventsRepository().summary(1, 2, "UTC")["available"] is False
    assert conn.execute.call_count == 2
