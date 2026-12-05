from pathlib import Path

from pytest import MonkeyPatch

from app.core.config import Settings


def test_settings_parses_comma_separated_cors_origins() -> None:
    cfg = Settings(CORS_ORIGINS="http://localhost:5173, http://127.0.0.1:5173")
    assert cfg.CORS_ORIGINS == ["http://localhost:5173", "http://127.0.0.1:5173"]


def test_settings_loads_comma_separated_cors_origins_from_env_file(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(
        "CORS_ORIGINS=http://localhost:5173,http://127.0.0.1:5173\n",
        encoding="utf-8",
    )
    cfg = Settings(_env_file=str(env_file))
    assert cfg.CORS_ORIGINS == ["http://localhost:5173", "http://127.0.0.1:5173"]


def test_settings_loads_comma_separated_cors_origins_from_env_var(
    monkeypatch: MonkeyPatch,
) -> None:
    monkeypatch.setenv("CORS_ORIGINS", "http://localhost:5173, http://127.0.0.1:5173")
    cfg = Settings()
    assert cfg.CORS_ORIGINS == ["http://localhost:5173", "http://127.0.0.1:5173"]


def test_settings_defaults_to_postgresql_url() -> None:
    cfg = Settings()
    assert cfg.DATABASE_URL.startswith("postgresql")
