from __future__ import annotations

import pytest

from mp_desembolsos_mx import Config, ConfigurationError, Environment


def test_from_env_reads_sandbox_credentials(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MP_ACCESS_TOKEN", "APP_USR-sandbox-token")
    monkeypatch.setenv("MP_ENVIRONMENT", "sandbox")

    config = Config.from_env()

    assert config.access_token == "APP_USR-sandbox-token"
    assert config.environment is Environment.SANDBOX


def test_from_env_defaults_to_sandbox(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MP_ACCESS_TOKEN", "APP_USR-sandbox-token")
    monkeypatch.delenv("MP_ENVIRONMENT", raising=False)

    assert Config.from_env().environment is Environment.SANDBOX


def test_from_env_reads_private_key_path(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    key_path = tmp_path / "mpprivate.pem"
    key_path.write_text("-----BEGIN PRIVATE KEY-----", encoding="utf-8")
    monkeypatch.setenv("MP_ACCESS_TOKEN", "APP_USR-prod-token")
    monkeypatch.setenv("MP_ENVIRONMENT", "production")
    monkeypatch.setenv("MP_PRIVATE_KEY_PATH", str(key_path))

    config = Config.from_env()

    assert config.private_key_pem == b"-----BEGIN PRIVATE KEY-----"


def test_production_requires_private_key() -> None:
    with pytest.raises(ConfigurationError, match="private_key"):
        Config(access_token="APP_USR-prod-token", environment=Environment.PRODUCTION)


def test_unknown_environment_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MP_ACCESS_TOKEN", "APP_USR-token")
    monkeypatch.setenv("MP_ENVIRONMENT", "preproduccion")

    with pytest.raises(ConfigurationError, match="environment"):
        Config.from_env()


def test_missing_access_token_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("MP_ACCESS_TOKEN", raising=False)

    with pytest.raises(ConfigurationError, match="MP_ACCESS_TOKEN"):
        Config.from_env()


def test_from_env_accepts_inline_private_key(monkeypatch: pytest.MonkeyPatch) -> None:
    from mp_desembolsos_mx import generate_key_pair

    private_pem, _ = generate_key_pair()
    monkeypatch.setenv("MP_ACCESS_TOKEN", "APP_USR-token")
    monkeypatch.setenv("MP_ENVIRONMENT", "production")
    monkeypatch.setenv("MP_PRIVATE_KEY_PEM", private_pem.decode().replace("\n", "\\n"))

    config = Config.from_env()

    assert config.private_key_pem == private_pem


def test_from_dotenv_reads_file_and_process_env_wins(
    monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text("MP_ACCESS_TOKEN=from-file\nMP_ENVIRONMENT=sandbox\n", encoding="utf-8")
    monkeypatch.setenv("MP_ACCESS_TOKEN", "from-process")

    assert Config.from_dotenv(env_file).access_token == "from-process"

    monkeypatch.delenv("MP_ACCESS_TOKEN")
    assert Config.from_dotenv(env_file).access_token == "from-file"


def test_access_token_is_not_leaked_in_repr() -> None:
    config = Config(access_token="APP_USR-super-secreto")

    assert "super-secreto" not in repr(config)
