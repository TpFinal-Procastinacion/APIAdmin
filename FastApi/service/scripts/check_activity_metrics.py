"""Verificación real SQL/HTTP/Redis, con datos exclusivamente en tablas temporales."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from contextlib import nullcontext
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4
from zoneinfo import ZoneInfo
import psycopg
from fastapi.testclient import TestClient
from app.config import settings
from app.core.security import issue_session_token
from app.main import app
from app.repositories import analytics_repository as repository_module
from app.services import analytics_service as service_module
from app.db.redis_client import get_redis
from app.core.timezone import period_bounds_epoch_ms

repo = repository_module.analytics_repository
prefix = f'check:activity:{uuid4().hex}'
r = get_redis()
with psycopg.connect(settings.postgres_dsn, connect_timeout=3) as conn:
    conn.execute('CREATE TEMP TABLE dim_users (user_id text PRIMARY KEY, age integer, registered_at bigint)')
    conn.execute('CREATE TEMP TABLE fact_app_usage (user_id text, usage_date text, package_name text, minutes_used numeric, UNIQUE(user_id,usage_date,package_name))')
    conn.execute("INSERT INTO dim_users VALUES ('ana',12,NULL),('bruno',14,NULL),('carla',11,NULL),('dante',17,NULL),('eva',NULL,NULL)")
    rows = [('ana','2026-10-01','a',40),('ana','2026-10-01','b',20),('ana','2026-10-02','a',40)]
    rows += [('bruno',f'2026-10-0{i}','a',n) for i,n in enumerate([120,100,80,100],1)]
    rows += [('dante','2026-10-01','a',900),('eva','2026-10-01','a',900)]
    conn.cursor().executemany('INSERT INTO fact_app_usage VALUES (%s,%s,%s,%s) ON CONFLICT DO NOTHING', rows + rows)
    conn.commit()
    pool = SimpleNamespace(connection=lambda: nullcontext(conn))
    token, _ = issue_session_token(settings.admin_username, ZoneInfo('UTC'))
    headers = {'Authorization':f'Bearer {token}'}
    try:
        with patch.object(repository_module, 'get_pool', return_value=pool), patch.object(service_module, 'KEY_PREFIX', prefix), TestClient(app) as client:
            for _ in range(2):
                response = client.get('/api/admin/analytics/screen-time/age-range?min_age=10&max_age=15', headers=headers)
                assert response.status_code == 200, response.text
                assert response.json()['avg_minutes'] == 75, response.text
            assert repo.average_screen_time_by_age_range(12,12) == 50
            assert repo.average_screen_time_by_age_range(14,14) == 100
            assert repo.average_screen_time_by_age_range(90,99) is None
            conn.execute("INSERT INTO dim_users VALUES ('zero',90,NULL)")
            conn.execute("INSERT INTO fact_app_usage VALUES ('zero','2026-10-01','a',0)")
            assert repo.average_screen_time_by_age_range(90,99) == 0
            conn.execute('TRUNCATE dim_users')
            # Límite de mes: septiembre en Buenos Aires, octubre en UTC.
            stamp = int(datetime(2026,10,1,1,tzinfo=timezone.utc).timestamp()*1000)
            conn.execute("INSERT INTO dim_users VALUES ('boundary',20,%s)", (stamp,))
            for zones in [('UTC','America/Argentina/Buenos_Aires'),('America/Argentina/Buenos_Aires','UTC')]:
                for key in list(r.scan_iter(f'{prefix}:registration-age:*')): r.delete(key)
                for _ in range(2):
                    for zone in zones:
                        body = client.get('/api/admin/analytics/registration-period?period=all', headers={**headers,'X-Client-Timezone':zone}).json()
                        assert body['labels'] == (['2026-10'] if zone=='UTC' else ['2026-09']), body
                        assert body['values'] == [1], body
            # Ventanas fijas, antes/exactamente/después de los cortes y cruces de zona.
            fixed_now = datetime(2026,11,19,12,tzinfo=timezone.utc)
            original_bounds = period_bounds_epoch_ms
            def fixed_bounds(period,tz): return original_bounds(period,tz,fixed_now)
            with patch.object(service_module.timezone_module,'period_bounds_epoch_ms',side_effect=fixed_bounds):
                utc_since,utc_until = fixed_bounds('last_week',ZoneInfo('UTC'))
                ar_since,ar_until = fixed_bounds('last_week',ZoneInfo('America/Argentina/Buenos_Aires'))
                conn.execute('TRUNCATE dim_users')
                for i,ms in enumerate([utc_since-1,utc_since,utc_since+1,utc_since+2,ar_since-1,ar_since,ar_since+1,utc_until-1,utc_until,utc_until+1,ar_until-1,ar_until,ar_until+1]):
                    conn.execute('INSERT INTO dim_users VALUES (%s,20,%s)',(str(i),ms))
                conn.commit()
                for zones in [('UTC','America/Argentina/Buenos_Aires'),('America/Argentina/Buenos_Aires','UTC')]:
                    for key in list(r.scan_iter(f'{prefix}:registration-age:*')): r.delete(key)
                    for _ in range(2):
                        for zone in zones:
                            since,until=fixed_bounds('last_week',ZoneInfo(zone))
                            expected=conn.execute('SELECT count(*) FROM dim_users WHERE registered_at >= %s AND registered_at < %s',(since,until)).fetchone()[0]
                            body=client.get('/api/admin/analytics/registration-period?period=last_week',headers={**headers,'X-Client-Timezone':zone}).json()
                            assert sum(body['values']) == expected, body
                assert repo.users_by_registration_period(utc_until,utc_until,'UTC') == []
                assert len(repo.users_by_registration_period(None,None,'UTC')) == 1
                conn.execute('TRUNCATE dim_users')
                assert repo.users_by_registration_period(None,None,'UTC') == []
            for period in ['last_week','last_month','last_3_months','last_year']:
                since,until=original_bounds(period,ZoneInfo('America/Argentina/Buenos_Aires'),fixed_now)
                assert until > since
    finally:
        for key in list(r.scan_iter(f'{prefix}:*')): r.delete(key)
print('OK: M3=75 con caché fría/caliente, igual peso, deduplicación, edades inclusivas, sin datos y cero.')
print('OK: M5 SQL/API/Redis, buckets locales, dos zonas en ambos órdenes, cortes [desde,hasta), all y vacío. Sin modificar tablas reales.')
