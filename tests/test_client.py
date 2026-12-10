from __future__ import annotations

import base64
import json
from decimal import Decimal

import pytest
from cryptography.hazmat.primitives import serialization

from mp_desembolsos_mx import (
    AuthenticationError,
    BadRequestError,
    Config,
    Environment,
    NotFoundError,
    PayoutsClient,
    PreconditionFailedError,
    ServerError,
)
from mp_desembolsos_mx.models import Amount, PayoutRequest, TransactionRequest
from mp_desembolsos_mx.signing import generate_key_pair
from tests.conftest import FakeTransport, response

CREATE_BODY = {
    "id": "POP01KKYN1QY2SS1MKAY4KP6SSRCT",
    "external_reference": "000197",
    "idempotency_key": "0d5020ed-1af6-469c-ae06-c3bec19954bb",
    "created_date": "2026-01-15T10:30:00Z",
    "status": "created",
    "transactions": [
        {
            "id": "TOP01KV681P6SJ38NQHWX3SF2WM22",
            "amount": {"currency": "MXN", "value": 50},
            "external_reference": "000198",
        }
    ],
}


def payout_request() -> PayoutRequest:
    return PayoutRequest(
        external_reference="000197",
        transactions=[
            TransactionRequest.to_mp_account(
                email="dest@example.com",
                amount=Amount(value=Decimal("50"), currency="MXN"),
                external_reference="000198",
            )
        ],
    )


def test_create_payout_sends_sandbox_headers_and_parses_response(
    sandbox_config: Config, fake_transport: FakeTransport
) -> None:
    fake_transport._responses.append(response(202, json.dumps(CREATE_BODY).encode()))
    client = PayoutsClient(sandbox_config, transport=fake_transport)

    payout = client.create_payout(payout_request(), idempotency_key="fixed-key")

    assert payout.id == "POP01KKYN1QY2SS1MKAY4KP6SSRCT"
    assert payout.status == "created"
    assert payout.transactions[0].id == "TOP01KV681P6SJ38NQHWX3SF2WM22"
    call = fake_transport.calls[0]
    assert call.method == "POST"
    assert call.url.endswith("/v1/payouts")
    assert call.headers["Authorization"] == "Bearer APP_USR-test-token"
    assert call.headers["X-Idempotency-Key"] == "fixed-key"
    assert call.headers["X-test-token"] == "true"
    assert call.headers["X-enforce-signature"] == "false"
    assert "X-signature" not in call.headers
    assert json.loads(call.body or b"")["external_reference"] == "000197"


def test_create_payout_generates_idempotency_key_when_not_given(
    sandbox_config: Config, fake_transport: FakeTransport
) -> None:
    fake_transport._responses.append(response(202, json.dumps(CREATE_BODY).encode()))

    PayoutsClient(sandbox_config, transport=fake_transport).create_payout(payout_request())

    key = fake_transport.calls[0].headers["X-Idempotency-Key"]
    assert len(key) == 36


def test_production_signature_covers_exact_body_bytes(fake_transport: FakeTransport) -> None:
    private_pem, public_pem = generate_key_pair()
    config = Config(
        access_token="APP_USR-prod-token",
        environment=Environment.PRODUCTION,
        private_key_pem=private_pem,
    )
    fake_transport._responses.append(response(202, json.dumps(CREATE_BODY).encode()))

    PayoutsClient(config, transport=fake_transport).create_payout(payout_request())

    headers = fake_transport.calls[0].headers
    assert headers["X-enforce-signature"] == "true"
    assert headers["X-test-token"] == "false"
    public_key = serialization.load_pem_public_key(public_pem)
    public_key.verify(base64.b64decode(headers["X-signature"]), fake_transport.calls[0].body)


def test_get_payout(sandbox_config: Config, fake_transport: FakeTransport) -> None:
    payload = {
        "id": "POP01",
        "status": "completed",
        "external_reference": "000197",
        "summary": {
            "pending": {"items": 0},
            "canceled": {"items": 0},
            "success": {"items": 1},
            "error": {"items": 0},
        },
    }
    fake_transport._responses.append(response(200, json.dumps(payload).encode()))

    payout = PayoutsClient(sandbox_config, transport=fake_transport).get_payout("POP01")

    assert payout.summary is not None
    assert payout.summary.success.items == 1
    assert fake_transport.calls[0].url.endswith("/v1/payouts/POP01")
    assert fake_transport.calls[0].method == "GET"


def test_list_transactions_sends_pagination_and_status(
    sandbox_config: Config, fake_transport: FakeTransport
) -> None:
    payload = {
        "external_reference": "000197",
        "paging": {"limit": 10, "offset": 5, "total": 25},
        "transactions": [
            {
                "id": "TOP01",
                "status": "success",
                "status_detail": "accredited",
                "amount": {"currency": "MXN", "value": 50},
            }
        ],
    }
    fake_transport._responses.append(response(200, json.dumps(payload).encode()))

    page = PayoutsClient(sandbox_config, transport=fake_transport).list_transactions(
        "POP01", limit=10, offset=5, status="success"
    )

    assert page.paging.total == 25
    assert page.transactions[0].status_detail == "accredited"
    assert "/transactions?limit=10&offset=5&status=success" in fake_transport.calls[0].url


def test_get_transaction(sandbox_config: Config, fake_transport: FakeTransport) -> None:
    payload = {"id": "TOP01", "status": "success", "status_detail": "accredited"}
    fake_transport._responses.append(response(200, json.dumps(payload).encode()))

    tx = PayoutsClient(sandbox_config, transport=fake_transport).get_transaction("POP01", "TOP01")

    assert tx.id == "TOP01"
    assert fake_transport.calls[0].url.endswith("/v1/payouts/POP01/transactions/TOP01")


def test_cancel_transaction_returns_none_on_204(
    sandbox_config: Config, fake_transport: FakeTransport
) -> None:
    fake_transport._responses.append(response(204, b""))

    result = PayoutsClient(sandbox_config, transport=fake_transport).cancel_transaction(
        "POP01",
        "TOP01",
        comments="Cancelado por el cliente",
        deleted_by="user_123",
        idempotency_key="cancel-key",
    )

    assert result is None
    call = fake_transport.calls[0]
    assert call.method == "PUT"
    assert call.url.endswith("/v1/payouts/POP01/transactions/TOP01/cancel")
    assert call.headers["X-Idempotency-Key"] == "cancel-key"
    assert json.loads(call.body or b"") == {
        "comments": "Cancelado por el cliente",
        "deleted_by": "user_123",
    }


@pytest.mark.parametrize(
    ("status", "expected_error"),
    [
        (400, BadRequestError),
        (401, AuthenticationError),
        (404, NotFoundError),
        (412, PreconditionFailedError),
        (500, ServerError),
    ],
)
def test_api_errors_are_mapped_to_exceptions(
    fake_transport: FakeTransport, status: int, expected_error: type
) -> None:
    fake_transport._responses.append(
        response(status, json.dumps({"code": "some_code", "message": "detalle"}).encode())
    )
    config = Config(
        access_token="APP_USR-test-token",
        environment=Environment.SANDBOX,
        max_retries=0,
    )

    with pytest.raises(expected_error) as exc_info:
        PayoutsClient(config, transport=fake_transport).get_payout("POP01")

    assert exc_info.value.status_code == status
    assert exc_info.value.code == "some_code"
    assert exc_info.value.message == "detalle"


def test_retries_server_errors_with_same_idempotency_key(
    sandbox_config: Config, fake_transport: FakeTransport
) -> None:
    config = Config(
        access_token="APP_USR-test-token",
        environment=Environment.SANDBOX,
        max_retries=1,
    )
    fake_transport._responses.extend(
        [
            response(500, b'{"code":"internal_server_error"}'),
            response(202, json.dumps(CREATE_BODY).encode()),
        ]
    )

    payout = PayoutsClient(config, transport=fake_transport).create_payout(payout_request())

    assert payout.id == CREATE_BODY["id"]
    assert len(fake_transport.calls) == 2
    first_key = fake_transport.calls[0].headers["X-Idempotency-Key"]
    second_key = fake_transport.calls[1].headers["X-Idempotency-Key"]
    assert first_key == second_key


def test_does_not_retry_client_errors(fake_transport: FakeTransport) -> None:
    config = Config(access_token="APP_USR-token", environment=Environment.SANDBOX, max_retries=3)
    fake_transport._responses.append(response(400, b'{"code":"invalid_payout_id"}'))

    with pytest.raises(BadRequestError):
        PayoutsClient(config, transport=fake_transport).get_payout("POP01")

    assert len(fake_transport.calls) == 1


def test_webhook_payload_parsing() -> None:
    from mp_desembolsos_mx import WebhookNotification

    notification = WebhookNotification.from_dict(
        {
            "id": "TOP01",
            "external_reference": "000198",
            "status": "success",
            "status_detail": "accredited",
            "payout": {"id": "POP01", "external_reference": "000197"},
        }
    )

    assert notification.transaction_id == "TOP01"
    assert notification.payout.id == "POP01"
    assert notification.status == "success"
