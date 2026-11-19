from decimal import Decimal
from unittest.mock import MagicMock, Mock

import pytest

from app.repositories import analytics_repository as repository_module
from app.services.analytics_service import analytics_service


@pytest.mark.parametrize("rows, expected", [
    ([], []),
    ([("Samsung", 3, Decimal("75.00")), (None, 1, Decimal("25.00"))],
     [{"brand": "Samsung", "count": 3, "percentage": 75.0},
      {"brand": None, "count": 1, "percentage": 25.0}]),
])
def test_repository_uses_explicit_brand_and_global_population(monkeypatch, rows, expected):
    pool = MagicMock()
    connection = pool.connection.return_value.__enter__.return_value
    connection.execute.return_value.fetchall.return_value = rows
    monkeypatch.setattr(repository_module, "get_pool", lambda: pool)
    assert repository_module.analytics_repository.users_by_device_brand() == expected
    sql = connection.execute.call_args.args[0]
    assert "NULLIF(BTRIM(device_brand), '')" in sql
    assert "SELECT COUNT(*) FROM dim_users" in sql
    assert "GROUP BY brand" in sql


def test_service_uses_distinct_cache_and_includes_unknown(monkeypatch, fake_redis):
    loader = Mock(return_value=[
        {"brand": "Samsung", "count": 3, "percentage": 75.0},
        {"brand": None, "count": 1, "percentage": 25.0},
    ])
    monkeypatch.setattr(repository_module.analytics_repository, "users_by_device_brand", loader)
    expected = {"labels": ["Samsung", "sin dato"], "values": [3, 1], "percentages": [75.0, 25.0]}
    assert analytics_service.users_by_device_brand() == expected
    assert analytics_service.users_by_device_brand() == expected
    loader.assert_called_once()
    assert fake_redis.get("admin:analytics:device-brands:v1") is not None
    assert fake_redis.get("admin:analytics:devices") is None


def test_empty_population_is_an_empty_distribution(monkeypatch, fake_redis):
    monkeypatch.setattr(repository_module.analytics_repository, "users_by_device_brand", lambda: [])
    assert analytics_service.users_by_device_brand() == {"labels": [], "values": [], "percentages": []}