# Resumen — carpeta `APIAdmin` (API de administración y analíticas)

> Documento pensado para pasar contexto completo del proyecto. Complementa a `Analitycs/Resumen.md`.

## 1. Qué es

API **FastAPI** que alimenta el panel de administración de la app "Anti-Procrastinación". Hace dos cosas:

1. **Analíticas/reportes** (solo lectura) sobre los datos que el ETL (`Analitycs/`) cargó en PostgreSQL, con caché en Redis.
2. **Autenticación y gestión de administradores** con roles `SUPERADMIN` y `Admin`.

Comparte la misma BD PostgreSQL (`anti_procrastinacion`) y el mismo Redis que levanta `Analitycs/docker-compose.yml`.

## 2. Estructura

```
APIAdmin/
├── README.md, Testing (1).md
└── FastApi/
    ├── docker-compose.yml, postgre.sql, indexes.sql, .env.example
    ├── Analyticas del admin.txt         # listado de analíticas requeridas
    ├── specs/001-reportes-fastapi/      # spec, plan, research, data-model, tasks, contracts/openapi.yaml
    └── service/
        ├── .env / .env.example
        ├── requirements.txt, pytest.ini
        ├── COMO_EJECUTAR.md, TESTING.md
        ├── app/
        │   ├── main.py                  # app FastAPI, CORS, routers, /test
        │   ├── config.py                # Settings
        │   ├── core/security.py         # bcrypt + token HMAC + dependencias de auth
        │   ├── core/timezone.py         # manejo de zona horaria del cliente
        │   ├── db/ (postgres.py, redis_client.py)
        │   ├── cache/analytics_cache.py # cached(key, ttl, loader), invalidate_pattern
        │   ├── dto/analytics_dto.py     # modelos Pydantic de request/response
        │   ├── repositories/
        │   │   ├── analytics_repository.py  # SQL de analíticas
        │   │   └── admin_repository.py      # CRUD sobre admin_users
        │   ├── services/
        │   │   ├── analytics_service.py     # lógica + caché
        │   │   └── auth_service.py          # login (BD primero, luego admin del .env)
        │   ├── routers/ (auth, analytics, admin, internal)
        │   ├── etl/                     # copia anterior del ETL (la vigente está en Analitycs/)
        │   └── static/test_front.html   # front temporal de pruebas en /test (solo dev/qa)
        └── tests/ (unit/ e integration/, fixtures SQL, conftest.py)
```

Arquitectura en capas: **router → service → repository → PostgreSQL**, con Redis como caché en el service.

## 3. Autenticación

- `POST /api/admin/auth/login` con `{username, password, timezone}` → `{access_token, token_type, expires_at}`.
- `timezone` debe ser un nombre **IANA válido** (p. ej. `America/Argentina/Buenos_Aires`; `America/Buenos_Aires` es legacy y se rechaza).
- El token es **propio, firmado con HMAC (stdlib)**, sin librerías JWT, y **expira a medianoche** en la zona horaria del admin. Se envía como `Authorization: Bearer <token>`.
- Validación de credenciales: primero busca en `admin_users` (bcrypt, `is_active`); si no, cae al admin de entorno (`ADMIN_USERNAME` / `ADMIN_PASSWORD_HASH`; por defecto `admin` / `Admin12345` en dev).
- `POST /api/admin/auth/test-login`: login de prueba solo para Swagger.
- Errores: `401` sin token/expirado/credenciales inválidas; `403` sin permiso. Formato `{ "detail": ... }`.

## 4. Endpoints

### Analíticas — `/api/admin/analytics/…` (requieren token)

| Ruta | Parámetros | Devuelve |
|---|---|---|
| `GET /users/total` | — | total de usuarios |
| `GET /users/active` | `period` = day\|week\|month\|total, `period_key` | usuarios activos |
| `GET /screen-time/age-range` | `min_age`, `max_age` | tiempo de pantalla por rango de edad |
| `GET /apps/top5` | — | top 5 apps por tiempo de pantalla |
| `GET /challenges/summary` | — | total de desafíos y promedios por usuario |
| `GET /tasks/summary` | `status` | promedio de tareas por usuario |
| `GET /tasks/by-status` | `status` | tareas por estado |
| `GET /devices` | — | usuarios por dispositivo |
| `GET /registration-period` | `period`; header `X-Client-Timezone` | registros por período |
| `GET /age/average` | — | edad promedio (hoy llega como string, ej. `"18.000…"`; mejora pendiente) |
| `GET /gender` | — | distribución por género |
| `GET /country` | `country` (opcional) | usuarios por país |

Las respuestas de distribución incluyen `labels`, `values` y `percentages`, listas para graficar.

### Administradores — `/api/admin/admins`

| Ruta | Quién |
|---|---|
| `POST ""` crear admin (rol `Admin`) | solo SUPERADMIN |
| `GET ""` listar admins | solo SUPERADMIN |
| `GET /{username}` ver un admin | solo SUPERADMIN |
| `PATCH /{username}` editar | solo SUPERADMIN |
| `DELETE /{username}` eliminar | solo SUPERADMIN |
| `GET /me` ver mi perfil | cualquier admin |
| `PATCH /me` cambiar mi email | cualquier admin |
| `PATCH /me/password` (`current_password`, `new_password`) | cualquier admin |

Reglas: un admin normal **no** ve la lista ni edita a otros; el SUPERADMIN **no** es editable/eliminable vía `/{username}`; el username `me` está reservado; solo hay un SUPERADMIN (creado por CLI desde `Analitycs/service`).

### Interno
- `POST /internal/cache/invalidate-reports` (header `X-Internal-Secret` = `ETL_CACHE_INVALIDATION_SECRET`): borra `admin:analytics:*` en Redis.
- `GET /health`, Swagger en `/docs`, y `/test` (front temporal, solo `ENVIRONMENT` dev/qa).

## 5. Caché (Redis)

- Claves con prefijo `admin:analytics:*`.
- TTL según tipo de dato: `cache_ttl_realtime` (activos), `cache_ttl_default` (la mayoría), `cache_ttl_slow` (dispositivos, edad, género, país).
- Se invalida cuando el ETL termina (directo a Redis o por el endpoint interno).

## 6. CORS

`main.py` agrega `CORSMiddleware`: `allow_origins=["*"]` en dev/qa y `[]` en otros entornos; métodos y headers `*`; sin credenciales. Necesario para que `FrontAdmin` (otro origen, p. ej. `http://localhost:5500`) consuma la API. **Pendiente verificar** con una petición real/preflight.

## 7. Variables de entorno (`service/.env`)

`POSTGRES_HOST/PORT/DB/USER/PASSWORD` (5432), `REDIS_HOST/PORT/DB` (6379), `ENVIRONMENT`, `ADMIN_USERNAME`, `ADMIN_PASSWORD_HASH`, `TEST_ADMIN_USER`, `TEST_ADMIN_PASSWORD`, `DEFAULT_CLIENT_TIMEZONE`, `ETL_CACHE_INVALIDATION_SECRET`.

## 8. Cómo ejecutarlo

```bash
# 1) Infra: desde Analitycs/
docker compose up -d
# 2) API
cd APIAdmin/FastApi/service
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
# Swagger: http://localhost:8000/docs   |  Front de prueba: http://localhost:8000/test
# Tests
pytest
```

## 9. Dependencias

`fastapi`, `uvicorn[standard]`, `psycopg[binary]`, `psycopg-pool`, `redis`, `pydantic-settings`, `firebase-admin`, `python-dotenv`, `bcrypt`, `pytest`, `pytest-asyncio`, `httpx`.

## 10. Estado y pendientes

- **Funciona**: login, los 12 endpoints de analíticas (200 con la BD cargada por el ETL), CRUD de admins, `/me`, `/me/password`. Se corrigieron errores SQL `AmbiguousParameter` en `users_by_country` y `registration-period` (casts `::text` y `::bigint`).
- **Pendiente**:
  - Probar de punta a punta la matriz de permisos (admin normal → 403 en list/get/edit/delete de otros).
  - Contraseña actual del superadmin desconocida (`SuperTest123` da 401): resetear borrando la fila SUPERADMIN y corriendo el CLI.
  - `age/average` devuelve string; convertir a número.
  - Verificar CORS.
  - Eliminar `/test` y `static/test_front.html` cuando el front real esté listo.
  - Limpiar datos de prueba (admin `sele`); `postgre.sql` local no tiene `admin_users`.
- **Front real**: `FrontAdmin/` (repo aparte) solo tiene `config.js` (`API_BASE_URL = http://localhost:8000`); falta login, dashboard, estilos y lógica. Todo el código de front debe vivir allí.
