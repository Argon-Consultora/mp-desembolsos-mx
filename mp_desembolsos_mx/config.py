"""Configuración del cliente, con soporte para variables de entorno."""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path

from .exceptions import ConfigurationError
from .signing import Ed25519Signer


class Environment(str, Enum):
    SANDBOX = "sandbox"
    PRODUCTION = "production"


@dataclass(frozen=True)
class Config:
    access_token: str = field(repr=False)
    environment: Environment = Environment.SANDBOX
    private_key_pem: bytes | None = field(default=None, repr=False)
    base_url: str = "https://api.mercadopago.com"
    timeout: float = 30.0
    max_retries: int = 2

    def __post_init__(self) -> None:
        if isinstance(self.environment, str):
            try:
                object.__setattr__(self, "environment", Environment(self.environment.lower()))
            except ValueError as exc:
                raise ConfigurationError(
                    f"environment inválido: {self.environment!r}. Usa 'sandbox' o 'production'."
                ) from exc
        if not isinstance(self.environment, Environment):
            raise ConfigurationError(
                "environment debe ser Environment.SANDBOX o Environment.PRODUCTION"
            )

        if not self.access_token or not self.access_token.strip():
            raise ConfigurationError("El access_token es obligatorio")

        if self.environment is Environment.PRODUCTION and not self.private_key_pem:
            raise ConfigurationError(
                "El ambiente de producción requiere private_key_pem (firma Ed25519 obligatoria)"
            )

        if self.timeout <= 0:
            raise ConfigurationError("timeout debe ser mayor a 0")
        if self.max_retries < 0:
            raise ConfigurationError("max_retries no puede ser negativo")
        object.__setattr__(self, "base_url", self.base_url.rstrip("/"))

    @property
    def is_sandbox(self) -> bool:
        return self.environment is Environment.SANDBOX

    @property
    def signer(self) -> Ed25519Signer | None:
        if self.private_key_pem is None:
            return None
        return Ed25519Signer.from_pem(self.private_key_pem)

    @classmethod
    def from_dotenv(
        cls,
        path: str | Path = ".env",
        environment: Environment | str | None = None,
    ) -> Config:
        """Carga un archivo .env y construye la configuración.

        Las variables del entorno del proceso tienen prioridad sobre el archivo.
        No se imprimen ni registran los valores leídos.
        """
        file_path = Path(path)
        if not file_path.is_file():
            raise ConfigurationError(f"No se encontró el archivo {file_path}")
        values: dict[str, str] = {}
        for line in file_path.read_text(encoding="utf-8").splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("#") or "=" not in stripped:
                continue
            key, value = stripped.split("=", 1)
            values[key.strip()] = value.strip().strip('"').strip("'")
        values.update(os.environ)
        return cls.from_env(env=values, environment=environment)

    @classmethod
    def from_env(
        cls,
        env: Mapping[str, str] | None = None,
        environment: Environment | str | None = None,
    ) -> Config:
        """Construye la configuración desde variables de entorno.

        Variables: MP_ACCESS_TOKEN, MP_ENVIRONMENT, MP_PRIVATE_KEY_PATH,
        MP_PRIVATE_KEY_PEM, MP_BASE_URL, MP_TIMEOUT, MP_MAX_RETRIES.
        """
        values = dict(os.environ if env is None else env)
        access_token = values.get("MP_ACCESS_TOKEN", "")
        if not access_token:
            raise ConfigurationError("Falta la variable de entorno MP_ACCESS_TOKEN")

        raw_environment = environment or values.get("MP_ENVIRONMENT", Environment.SANDBOX.value)

        private_key_pem: bytes | None = None
        key_path = values.get("MP_PRIVATE_KEY_PATH")
        if key_path:
            try:
                private_key_pem = Path(key_path).read_bytes()
            except OSError as exc:
                raise ConfigurationError(f"No se pudo leer MP_PRIVATE_KEY_PATH: {exc}") from exc
        elif values.get("MP_PRIVATE_KEY_PEM"):
            private_key_pem = values["MP_PRIVATE_KEY_PEM"].replace("\\n", "\n").encode("utf-8")

        kwargs: dict[str, object] = {
            "access_token": access_token,
            "environment": raw_environment,
            "private_key_pem": private_key_pem,
        }
        if values.get("MP_BASE_URL"):
            kwargs["base_url"] = values["MP_BASE_URL"]
        if values.get("MP_TIMEOUT"):
            try:
                kwargs["timeout"] = float(values["MP_TIMEOUT"])
            except ValueError as exc:
                raise ConfigurationError("MP_TIMEOUT debe ser numérico") from exc
        if values.get("MP_MAX_RETRIES"):
            try:
                kwargs["max_retries"] = int(values["MP_MAX_RETRIES"])
            except ValueError as exc:
                raise ConfigurationError("MP_MAX_RETRIES debe ser entero") from exc

        return cls(**kwargs)  # type: ignore[arg-type]
