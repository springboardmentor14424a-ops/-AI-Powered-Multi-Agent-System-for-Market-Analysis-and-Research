import pytest

from app.core.config import _resolve_cookie_secure, _resolve_jwt_secret


def test_production_rejects_missing_or_placeholder_jwt_secret(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.delenv("JWT_SECRET_KEY", raising=False)
    with pytest.raises(RuntimeError, match="JWT_SECRET_KEY"):
        _resolve_jwt_secret()

    monkeypatch.setenv("JWT_SECRET_KEY", "replace_with_a_strong_random_secret_min_32_chars")
    with pytest.raises(RuntimeError, match="JWT_SECRET_KEY"):
        _resolve_jwt_secret()


def test_production_accepts_stable_jwt_secret(monkeypatch):
    secret = "a" * 40
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("JWT_SECRET_KEY", secret)
    assert _resolve_jwt_secret() == secret


def test_development_retains_runtime_jwt_fallback(monkeypatch):
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.delenv("JWT_SECRET_KEY", raising=False)
    assert len(_resolve_jwt_secret()) >= 32


def test_production_requires_secure_cookies(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("COOKIE_SECURE", "false")
    with pytest.raises(RuntimeError, match="COOKIE_SECURE"):
        _resolve_cookie_secure()

    monkeypatch.setenv("COOKIE_SECURE", "true")
    assert _resolve_cookie_secure() is True


def test_development_cookie_default_remains_insecure(monkeypatch):
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.delenv("COOKIE_SECURE", raising=False)
    assert _resolve_cookie_secure() is False


def test_production_detects_either_environment_flag(monkeypatch):
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("NODE_ENV", "production")
    from app.core.config import _is_production
    assert _is_production() is True

    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("NODE_ENV", "development")
    assert _is_production() is True


def test_production_requires_explicit_database_url(monkeypatch):
    from app.core.config import _normalize_database_url
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.delenv("NODE_ENV", raising=False)
    monkeypatch.delenv("DATABASE_URL", raising=False)
    with pytest.raises(RuntimeError, match="DATABASE_URL"):
        _normalize_database_url(None)


def test_production_accepts_explicit_database_url(monkeypatch):
    from app.core.config import _normalize_database_url
    url = "postgresql://stockpilot:example@db.example.com:5432/stockpilot"
    monkeypatch.setenv("APP_ENV", "production")
    assert _normalize_database_url(url) == (
        "postgresql+psycopg://stockpilot:example@db.example.com:5432/stockpilot"
    )
