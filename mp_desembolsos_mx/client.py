"""Cliente para la API de Payouts de Mercado Pago (transferencias salientes)."""

from __future__ import annotations

import json
import uuid
from typing import Any
from urllib.parse import urlencode

from .config import Config
from .exceptions import ValidationError, error_from_response
from .models import (
    Payout,
    PayoutRequest,
    Transaction,
    TransactionPage,
    WebhookNotification,
)
from .transport import HttpResponse, Transport, UrllibTransport

_RETRYABLE_STATUSES = {500, 502}


class PayoutsClient:
    """Operaciones de desembolso: crear, consultar, listar, cancelar y webhooks."""

    def __init__(self, config: Config, transport: Transport | None = None) -> None:
        self.config = config
        self._transport = transport or UrllibTransport()
        self._signer = config.signer

    # --- API pública ------------------------------------------------------

    def create_payout(
        self,
        request: PayoutRequest,
        *,
        idempotency_key: str | None = None,
    ) -> Payout:
        """Crea un lote de transferencias. Devuelve el payout aceptado (HTTP 202)."""
        payload = self._request(
            "POST",
            "/v1/payouts",
            body=request.to_dict(),
            idempotency_key=idempotency_key,
        )
        return Payout.from_dict(payload)

    def get_payout(self, payout_id: str) -> Payout:
        """Obtiene el estado y resumen consolidado de un lote."""
        payload = self._request("GET", f"/v1/payouts/{_path(payout_id, 'payout_id')}")
        return Payout.from_dict(payload)

    def list_transactions(
        self,
        payout_id: str,
        *,
        limit: int = 100,
        offset: int = 0,
        status: str | None = None,
    ) -> TransactionPage:
        """Lista las transacciones de un lote (máximo 100 por página)."""
        if not 1 <= limit <= 100:
            raise ValidationError("limit debe estar entre 1 y 100")
        if offset < 0:
            raise ValidationError("offset no puede ser negativo")
        params: dict[str, int | str] = {"limit": limit, "offset": offset}
        if status:
            params["status"] = status
        query = urlencode(params)
        payload = self._request(
            "GET",
            f"/v1/payouts/{_path(payout_id, 'payout_id')}/transactions?{query}",
        )
        return TransactionPage.from_dict(payload)

    def get_transaction(self, payout_id: str, transaction_id: str) -> Transaction:
        """Obtiene el detalle de una transferencia específica."""
        payload = self._request(
            "GET",
            f"/v1/payouts/{_path(payout_id, 'payout_id')}/transactions/"
            f"{_path(transaction_id, 'transaction_id')}",
        )
        return Transaction.from_dict(payload)

    def cancel_transaction(
        self,
        payout_id: str,
        transaction_id: str,
        *,
        comments: str,
        deleted_by: str,
        idempotency_key: str | None = None,
    ) -> None:
        """Cancela una transferencia programada aún no procesada (HTTP 204)."""
        self._request(
            "PUT",
            f"/v1/payouts/{_path(payout_id, 'payout_id')}/transactions/"
            f"{_path(transaction_id, 'transaction_id')}/cancel",
            body={"comments": comments, "deleted_by": deleted_by},
            idempotency_key=idempotency_key,
        )

    @staticmethod
    def parse_webhook(payload: dict[str, Any] | str | bytes) -> WebhookNotification:
        """Convierte el cuerpo de una notificación en un objeto tipado."""
        if isinstance(payload, bytes):
            decoded: dict[str, Any] = json.loads(payload.decode("utf-8"))
        elif isinstance(payload, str):
            decoded = json.loads(payload)
        else:
            decoded = payload
        return WebhookNotification.from_dict(decoded)

    # --- Interno ----------------------------------------------------------

    def _request(
        self,
        method: str,
        path: str,
        *,
        body: dict[str, Any] | None = None,
        idempotency_key: str | None = None,
    ) -> dict[str, Any]:
        raw_body = _serialize(body) if body is not None else None
        key = idempotency_key or str(uuid.uuid4())
        headers = self._build_headers(method, raw_body, key)
        url = f"{self.config.base_url}{path}"

        for attempt in range(self.config.max_retries + 1):
            response = self._transport.send(
                method=method,
                url=url,
                headers=headers,
                body=raw_body,
                timeout=self.config.timeout,
            )
            if response.status_code < 400:
                return _decode_response(response)
            error = error_from_response(response.status_code, response.body)
            if error.status_code in _RETRYABLE_STATUSES and attempt < self.config.max_retries:
                continue
            raise error

        raise AssertionError("unreachable")

    def _build_headers(
        self, method: str, raw_body: bytes | None, idempotency_key: str
    ) -> dict[str, str]:
        headers = {
            "Accept": "application/json",
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.config.access_token}",
        }
        if self.config.is_sandbox:
            headers["X-test-token"] = "true"
        else:
            headers["X-test-token"] = "false"

        # La firma y el enforce aplican a las operaciones de escritura.
        if method in {"POST", "PUT"}:
            headers["X-Idempotency-Key"] = idempotency_key
            headers["X-enforce-signature"] = "false" if self.config.is_sandbox else "true"
            if not self.config.is_sandbox:
                if self._signer is None or raw_body is None:
                    raise ValidationError("No se puede firmar la solicitud: falta la llave privada")
                headers["X-signature"] = self._signer.sign(raw_body)
        return headers


def _serialize(payload: dict[str, Any]) -> bytes:
    return json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def _decode_response(response: HttpResponse) -> dict[str, Any]:
    if not response.body:
        return {}
    payload = json.loads(response.body)
    if not isinstance(payload, dict):
        raise ValidationError("La API devolvió un JSON inesperado")
    return payload


def _path(value: str, name: str) -> str:
    if not value or "/" in value or "?" in value or "#" in value:
        raise ValidationError(f"{name} inválido")
    return value
