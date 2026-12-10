from __future__ import annotations

from decimal import Decimal

import pytest

from mp_desembolsos_mx import ValidationError
from mp_desembolsos_mx.models import (
    AccountType,
    Amount,
    BankAccount,
    PayoutRequest,
    TransactionRequest,
)


def test_mp_account_transaction_serialization() -> None:
    tx = TransactionRequest.to_mp_account(
        email="dest@example.com",
        amount=Amount(value=Decimal("50.00"), currency="MXN"),
        external_reference="000198",
        description="Comision vendedor",
    )

    assert tx.to_dict() == {
        "type": "account",
        "description": "Comision vendedor",
        "account": {"email": "dest@example.com"},
        "amount": {"currency": "MXN", "value": 50},
        "external_reference": "000198",
    }


def test_bank_account_transaction_serialization() -> None:
    tx = TransactionRequest.to_bank_account(
        holder="Miguel Hernandez",
        number="646016230131277849",
        bank_id="646",
        branch="0001",
        owner_type="CURP",
        owner_value="MEMP840321HDFRNSO",
        account_type=AccountType.CHECKING,
        amount=Amount(value=Decimal("10.5"), currency="MXN"),
        external_reference="000199",
    )

    assert tx.to_dict() == {
        "type": "account",
        "account": {
            "holder": "Miguel Hernandez",
            "number": "646016230131277849",
            "bank_id": "646",
            "branch": "0001",
            "owner_type": "CURP",
            "owner_value": "MEMP840321HDFRNSO",
            "account_type": "checking_account",
        },
        "amount": {"currency": "MXN", "value": 10.5},
        "external_reference": "000199",
    }


def test_payout_request_serialization_and_optional_fields() -> None:
    payment = TransactionRequest.to_mp_account(
        email="dest@example.com",
        amount=Amount(value=1, currency="MXN"),
        external_reference="000198",
    )
    request = PayoutRequest(
        external_reference="000197",
        transactions=[payment],
        description="Payout comisiones",
        schedule_date="2026-12-31T14:30:00",
        notification_url="https://example.com/webhooks/payouts",
    )

    assert request.to_dict() == {
        "external_reference": "000197",
        "description": "Payout comisiones",
        "schedule_date": "2026-12-31T14:30:00",
        "config": {"notification_url": "https://example.com/webhooks/payouts"},
        "transactions": [payment.to_dict()],
    }


@pytest.mark.parametrize("bad_reference", ["abc-123", "000197@mp", "", "x" * 51, 12345])
def test_external_reference_must_be_numeric_string_up_to_50_chars(bad_reference) -> None:
    with pytest.raises(ValidationError, match="external_reference"):
        PayoutRequest(external_reference=bad_reference, transactions=[])


@pytest.mark.parametrize("bad_description", ["Pago, vendedor", "Envio$100", "Pago. Final"])
def test_description_rejects_punctuation(bad_description) -> None:
    with pytest.raises(ValidationError, match="description"):
        PayoutRequest(external_reference="000197", transactions=[], description=bad_description)


def test_amount_bounds() -> None:
    with pytest.raises(ValidationError, match="value"):
        Amount(value=-1, currency="MXN")
    with pytest.raises(ValidationError, match="value"):
        Amount(value=Decimal("10000000001"), currency="MXN")


def test_amount_requires_currency() -> None:
    with pytest.raises(ValidationError, match="currency"):
        Amount(value=10, currency="USD")


def test_notification_url_rejects_localhost() -> None:
    with pytest.raises(ValidationError, match="notification_url"):
        PayoutRequest(
            external_reference="000197",
            transactions=[],
            notification_url="http://localhost:8000/webhook",
        )


def test_payout_requires_at_least_one_transaction() -> None:
    with pytest.raises(ValidationError, match="transactions"):
        PayoutRequest(external_reference="000197", transactions=[])


def test_payout_rejects_more_than_1000_transactions() -> None:
    payment = TransactionRequest.to_mp_account(
        email="dest@example.com",
        amount=Amount(value=1, currency="MXN"),
        external_reference="000198",
    )
    with pytest.raises(ValidationError, match="1000"):
        PayoutRequest(external_reference="000197", transactions=[payment] * 1001)


def test_bank_account_requires_holder() -> None:
    with pytest.raises(ValidationError, match="holder"):
        BankAccount(
            holder="",
            number="646016230131277849",
            bank_id="646",
            owner_value="CURP123",
            owner_type="CURP",
        )
