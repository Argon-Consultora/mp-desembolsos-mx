"""Jerarquía de errores del SDK de Payouts."""

from __future__ import annotations

import json
from typing import Any


class PayoutsError(Exception):
    """Error base de la librería."""


class ConfigurationError(PayoutsError):
    """La configuración del cliente es inválida o incompleta."""


class ValidationError(PayoutsError):
    """Los datos enviados al SDK no cumplen el contrato de la API."""


class SignatureError(PayoutsError):
    """No fue posible generar la firma Ed25519 de la solicitud."""


class ApiError(PayoutsError):
    """La API de Mercado Pago devolvió un error."""

    def __init__(
        self,
        status_code: int,
        code: str | None = None,
        message: str | None = None,
        body: bytes = b"",
    ) -> None:
        self.status_code = status_code
        self.code = code
        self.message = message or f"Error {status_code} de la API de Mercado Pago"
        self.body = body
        super().__init__(f"[{status_code}] {self.code or 'error'}: {self.message}")

    @property
    def retryable(self) -> bool:
        return self.status_code in {500, 502}


class BadRequestError(ApiError):
    """HTTP 400."""


class AuthenticationError(ApiError):
    """HTTP 401: Access Token inválido."""


class ForbiddenError(ApiError):
    """HTTP 403: sin permisos."""


class NotFoundError(ApiError):
    """HTTP 404: recurso no encontrado."""


class PreconditionFailedError(ApiError):
    """HTTP 412: el estado de la transacción no permite cancelarla."""


class ServerError(ApiError):
    """HTTP 500/502: error del servidor o del gateway."""


_ERROR_BY_STATUS: dict[int, type[ApiError]] = {
    400: BadRequestError,
    401: AuthenticationError,
    403: ForbiddenError,
    404: NotFoundError,
    412: PreconditionFailedError,
    500: ServerError,
    502: ServerError,
}


def error_from_response(status_code: int, body: bytes) -> ApiError:
    """Construye el error apropiado a partir de una respuesta HTTP fallida."""
    payload: dict[str, Any] = {}
    if body:
        try:
            decoded = json.loads(body)
            if isinstance(decoded, dict):
                payload = decoded
        except (UnicodeDecodeError, json.JSONDecodeError):
            pass

    code = payload.get("code") or payload.get("error")
    message = (
        payload.get("message") or payload.get("description") or payload.get("error_description")
    )
    error_class = _ERROR_BY_STATUS.get(status_code, ApiError)
    return error_class(
        status_code=status_code,
        code=str(code) if code is not None else None,
        message=str(message) if message is not None else None,
        body=body,
    )
