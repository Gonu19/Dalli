from app.config import Settings, clear_settings_cache, get_settings


def test_settings_can_be_injected_without_operational_secrets(monkeypatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://test:test@db:5432/test")
    monkeypatch.setenv("JWT_SECRET", "test-only-secret")
    clear_settings_cache()

    try:
        settings = get_settings()

        assert isinstance(settings, Settings)
        assert settings.database_url.endswith("/test")
        assert settings.jwt_secret.get_secret_value() == "test-only-secret"
    finally:
        clear_settings_cache()


def test_leftover_llm_environment_does_not_block_startup(monkeypatch) -> None:
    """예전 운영 `.env`에 남은 OPENAI_*·LLM_* 값이 있어도 설정 로딩이 실패하지 않는다."""
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://test:test@db:5432/test")
    monkeypatch.setenv("JWT_SECRET", "test-only-secret")
    monkeypatch.setenv("OPENAI_API_KEY", "leftover-value")
    monkeypatch.setenv("LLM_ENABLED", "true")
    monkeypatch.setenv("LLM_TIMEOUT_SEC", "99")
    clear_settings_cache()

    try:
        settings = get_settings()

        assert not hasattr(settings, "openai_api_key")
        assert not hasattr(settings, "llm_enabled")
    finally:
        clear_settings_cache()
