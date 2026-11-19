"""Prueba explícita con PostgreSQL/Redis local; los fixtures viven en una tabla temporal.
Ejecutar desde service: .venv/bin/python -B scripts/check_events_integration.py
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from contextlib import nullcontext
from types import SimpleNamespace
from zoneinfo import ZoneInfo
from fastapi.testclient import TestClient
import psycopg
from app.config import settings
from app.core.security import issue_session_token
from app.main import app
from app.repositories import events_repository as module

# Validar SQL y límites con una tabla temporal; no insertar ejemplos en el historial real.
with psycopg.connect(settings.postgres_dsn, connect_timeout=3) as conn:
    assert conn.execute("SELECT to_regclass('ingesta.fact_events')").fetchone()[0]
    conn.execute('CREATE TEMP TABLE events_integration (LIKE ingesta.fact_events INCLUDING ALL)')
    from datetime import datetime
    tz = ZoneInfo('America/Argentina/Buenos_Aires')
    since = int(datetime(2026,11,16,tzinfo=tz).timestamp()*1000)
    until = since + 86400000
    fixtures = [('a','streak_broken','u1',None,since,since),
                ('b','streak_broken','u1',None,None,since+1000),
                ('c','challenge_started',None,'g1',since+2000,since+2000),
                ('d','streak_broken','u2',None,since-1,since),
                ('e','streak_broken','u3',None,until,until)]
    for event_id, kind, user, group, occurred, received in fixtures:
        conn.execute("INSERT INTO events_integration (event_id,event_type,user_id,group_id,event_date,occurred_at,received_at,payload) VALUES (%s,%s,%s,%s,'2026-11-16',%s,%s,'{}')", (event_id,kind,user,group,occurred,received))
    conn.commit()
    class ConnectionProxy:
        def execute(self, sql, params=None):
            return conn.execute(sql.replace('ingesta.fact_events', 'pg_temp.events_integration'), params)
    original = module.get_pool
    module.get_pool = lambda: SimpleNamespace(connection=lambda: nullcontext(ConnectionProxy()))
    try:
        result = module.events_repository.summary(since,until,tz.key)
        assert result['total_events'] == 3, result
        assert result['users'] == 1 and result['groups'] == 1
        assert result['by_day'] == [{'day':'2026-11-16','count':3}]
        assert result['by_type'] == [{'event_type':'streak_broken','count':2},{'event_type':'challenge_started','count':1}]
        assert [r['event_id'] for r in result['recent']] == ['c','b','a']
        assert result['recent'][1]['received_time_used'] is True
    finally:
        module.get_pool = original
        conn.rollback()
print('SQL real: conteos, límites, zona horaria, orden y fecha de recepción correctos; fixtures solo en tabla temporal.')
token, _ = issue_session_token(settings.admin_username, ZoneInfo('America/Argentina/Buenos_Aires'))
with TestClient(app) as client:
    result = client.get('/api/admin/analytics/events/summary?days=30', headers={'Authorization':f'Bearer {token}', 'X-Client-Timezone':'America/Argentina/Buenos_Aires'})
    assert result.status_code == 200, result.text
    assert result.json()['available'] is True
    print('API real + PostgreSQL + Redis:', result.status_code, 'eventos:', result.json()['total_events'])
