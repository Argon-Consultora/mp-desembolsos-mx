"""Modelos de solicitud y respuesta de la API de Payouts (transferencias)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from enum import Enum
from typing import Any

from .exceptions import ValidationError

_EXTERNAL_REFERENCE_RE = re.compile(r"^\d{1,50}$")
_DESCRIPTION_RE = re.compile(r"^[A-Za-z0-9 _-]*$")
_SCHEDULE_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}$")
_MAX_AMOUNT = Decimal("10000000000")
_MAX_TRANSACTIONS = 1000


class AccountType(str, Enum):
    CHECKING = "checking_account"
    SAVINGS = "savings_account"


def _validate_external_reference(value: object, field_name: str = "external_reference") -> str:
    if not isinstance(value, str) or not _EXTERNAL_REFERENCE_RE.fullmatch(value):
        raise ValidationError(
            f"{field_name} debe ser una cadena de 1 a 50 dígitos, "
            "sin letras ni caracteres especiales"
        )
    return value


def _validate_description(value: str | None, field_name: str = "description") -> str | None:
    if value is not None and not _DESCRIPTION_RE.fullmatch(value):
        raise ValidationError(
            f"{field_name} solo admite letras, números, guiones, guiones bajos y espacios"
        )
    return value


@dataclass(frozen=True)
class Amount:
    value: Decimal
    currency: str = "MXN"

    def __init__(self, value: Decimal | int | float | str, currency: str = "MXN") -> None:
        try:
            amount = Decimal(str(value))
        except (InvalidOperation, ValueError) as exc:
            raise ValidationError("value debe ser un número válido") from exc
        if not (Decimal("0") <= amount <= _MAX_AMOUNT):
            raise ValidationError("value debe estar entre 0 y 10000000000")
        if currency != "MXN":
            raise ValidationError("currency debe ser MXN")
        object.__setattr__(self, "value", amount)
        object.__setattr__(self, "currency", currency)

    def to_dict(self) -> dict[str, Any]:
        # La API espera un número JSON: entero cuando no hay decimales.
        number: int | float = (
            int(self.value) if self.value == self.value.to_integral_value() else float(self.value)
        )
        return {"currency": self.currency, "value": number}

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> Amount:
        return cls(value=payload["value"], currency=payload.get("currency", "MXN"))


@dataclass(frozen=True)
class MpAccount:
    """Cuenta destino dentro de Mercado Pago."""

    email: str

    def __post_init__(self) -> None:
        if not self.email or "@" not in self.email:
            raise ValidationError("account.email debe ser un correo electrónico válido")

    def to_dict(self) -> dict[str, Any]:
        return {"email": self.email}


@dataclass(frozen=True)
class BankAccount:
    """Cuenta bancaria externa destino."""

    holder: str
    number: str
    bank_id: str
    owner_value: str
    owner_type: str
    account_type: AccountType = AccountType.CHECKING
    branch: str | None = None

    def __post_init__(self) -> None:
        required = {
            "holder": self.holder,
            "number": self.number,
            "bank_id": self.bank_id,
            "owner_value": self.owner_value,
            "owner_type": self.owner_type,
        }
        for name, value in required.items():
            if not value or not str(value).strip():
                raise ValidationError(f"account.{name} es obligatorio")
        if isinstance(self.account_type, str):
            try:
                object.__setattr__(self, "account_type", AccountType(self.account_type))
            except ValueError as exc:
                raise ValidationError("account.account_type inválido") from exc

    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {
            "holder": self.holder,
            "number": self.number,
            "bank_id": self.bank_id,
            "owner_value": self.owner_value,
            "owner_type": self.owner_type,
            "account_type": self.account_type.value,
        }
        if self.branch is not None:
            data["branch"] = self.branch
        return data


@dataclass(frozen=True)
class TransactionRequest:
    account: MpAccount | BankAccount
    amount: Amount
    external_reference: str
    description: str | None = None
    type: str = "account"

    def __post_init__(self) -> None:
        if self.type != "account":
            raise ValidationError("transactions.type solo admite 'account'")
        _validate_external_reference(self.external_reference, "transactions.external_reference")
        _validate_description(self.description, "transactions.description")

    @classmethod
    def to_mp_account(
        cls,
        *,
        email: str,
        amount: Amount,
        external_reference: str,
        description: str | None = None,
    ) -> TransactionRequest:
        return cls(
            account=MpAccount(email=email),
            amount=amount,
            external_reference=external_reference,
            description=description,
        )

    @classmethod
    def to_bank_account(
        cls,
        *,
        holder: str,
        number: str,
        bank_id: str,
        owner_value: str,
        owner_type: str,
        account_type: AccountType = AccountType.CHECKING,
        branch: str | None = None,
        amount: Amount,
        external_reference: str,
        description: str | None = None,
    ) -> TransactionRequest:
        return cls(
            account=BankAccount(
                holder=holder,
                number=number,
                bank_id=bank_id,
                owner_value=owner_value,
                owner_type=owner_type,
                account_type=account_type,
                branch=branch,
            ),
            amount=amount,
            external_reference=external_reference,
            description=description,
        )

    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {"type": self.type}
        if self.description is not None:
            data["description"] = self.description
        data["account"] = self.account.to_dict()
        data["amount"] = self.amount.to_dict()
        data["external_reference"] = self.external_reference
        return data


@dataclass(frozen=True)
class PayoutRequest:
    """Lote de una o varias transferencias."""

    external_reference: str
    transactions: list[TransactionRequest]
    description: str | None = None
    schedule_date: str | None = None
    notification_url: str | None = None

    def __post_init__(self) -> None:
        _validate_external_reference(self.external_reference)
        _validate_description(self.description)
        if self.schedule_date is not None and not _SCHEDULE_DATE_RE.fullmatch(self.schedule_date):
            raise ValidationError(
                "schedule_date debe tener formato YYYY-MM-DDTHH:MM:SS sin zona horaria"
            )
        if self.notification_url is not None:
            url = self.notification_url.lower()
            if not url.startswith("https://"):
                raise ValidationError("notification_url debe usar HTTPS")
            if any(host in url for host in ("localhost", "127.0.0.1", "0.0.0.0")):
                raise ValidationError("notification_url no puede usar dominios locales")
        if not 1 <= len(self.transactions) <= _MAX_TRANSACTIONS:
            raise ValidationError(
                f"transactions debe tener entre 1 y {_MAX_TRANSACTIONS} elementos"
            )

    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {"external_reference": self.external_reference}
        if self.description is not None:
            data["description"] = self.description
        if self.schedule_date is not None:
            data["schedule_date"] = self.schedule_date
        if self.notification_url is not None:
            data["config"] = {"notification_url": self.notification_url}
        data["transactions"] = [tx.to_dict() for tx in self.transactions]
        return data


# --- Modelos de respuesta -------------------------------------------------


@dataclass(frozen=True)
class PayoutConfig:
    notification_url: str | None = None

    @classmethod
    def from_dict(cls, payload: dict[str, Any] | None) -> PayoutConfig | None:
        if not payload:
            return None
        return cls(notification_url=payload.get("notification_url"))


@dataclass(frozen=True)
class PayoutTransaction:
    id: str
    amount: Amount | None = None
    external_reference: str | None = None

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> PayoutTransaction:
        amount = Amount.from_dict(payload["amount"]) if payload.get("amount") else None
        return cls(
            id=payload["id"],
            amount=amount,
            external_reference=payload.get("external_reference"),
        )


@dataclass(frozen=True)
class SummaryItem:
    items: int = 0


@dataclass(frozen=True)
class PayoutSummary:
    pending: SummaryItem = field(default_factory=SummaryItem)
    canceled: SummaryItem = field(default_factory=SummaryItem)
    success: SummaryItem = field(default_factory=SummaryItem)
    error: SummaryItem = field(default_factory=SummaryItem)

    @classmethod
    def from_dict(cls, payload: dict[str, Any] | None) -> PayoutSummary | None:
        if not payload:
            return None

        def item(name: str) -> SummaryItem:
            value = payload.get(name) or {}
            return SummaryItem(items=int(value.get("items", 0)))

        return cls(
            pending=item("pending"),
            canceled=item("canceled"),
            success=item("success"),
            error=item("error"),
        )


@dataclass(frozen=True)
class Payout:
    id: str
    status: str
    external_reference: str | None = None
    idempotency_key: str | None = None
    created_date: str | None = None
    description: str | None = None
    schedule_date: str | None = None
    config: PayoutConfig | None = None
    transactions: list[PayoutTransaction] = field(default_factory=list)
    summary: PayoutSummary | None = None

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> Payout:
        return cls(
            id=payload["id"],
            status=payload["status"],
            external_reference=payload.get("external_reference"),
            idempotency_key=payload.get("idempotency_key"),
            created_date=payload.get("created_date"),
            description=payload.get("description"),
            schedule_date=payload.get("schedule_date"),
            config=PayoutConfig.from_dict(payload.get("config")),
            transactions=[
                PayoutTransaction.from_dict(tx) for tx in payload.get("transactions", [])
            ],
            summary=PayoutSummary.from_dict(payload.get("summary")),
        )


@dataclass(frozen=True)
class Transaction:
    id: str
    status: str | None = None
    status_detail: str | None = None
    external_reference: str | None = None
    description: str | None = None
    type: str | None = None
    created_date: str | None = None
    last_update_date: str | None = None
    amount: Amount | None = None

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> Transaction:
        return cls(
            id=payload["id"],
            status=payload.get("status"),
            status_detail=payload.get("status_detail"),
            external_reference=payload.get("external_reference"),
            description=payload.get("description"),
            type=payload.get("type"),
            created_date=payload.get("created_date"),
            last_update_date=payload.get("last_update_date"),
            amount=Amount.from_dict(payload["amount"]) if payload.get("amount") else None,
        )


@dataclass(frozen=True)
class Paging:
    limit: int = 0
    offset: int = 0
    total: int = 0

    @classmethod
    def from_dict(cls, payload: dict[str, Any] | None) -> Paging:
        payload = payload or {}
        return cls(
            limit=int(payload.get("limit", 0)),
            offset=int(payload.get("offset", 0)),
            total=int(payload.get("total", 0)),
        )


@dataclass(frozen=True)
class TransactionPage:
    external_reference: str | None = None
    config: PayoutConfig | None = None
    paging: Paging = field(default_factory=Paging)
    transactions: list[Transaction] = field(default_factory=list)

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> TransactionPage:
        return cls(
            external_reference=payload.get("external_reference"),
            config=PayoutConfig.from_dict(payload.get("config")),
            paging=Paging.from_dict(payload.get("paging")),
            transactions=[Transaction.from_dict(tx) for tx in payload.get("transactions", [])],
        )


@dataclass(frozen=True)
class PayoutReference:
    id: str
    external_reference: str | None = None
    notification_url: str | None = None

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> PayoutReference:
        return cls(
            id=payload["id"],
            external_reference=payload.get("external_reference"),
            notification_url=payload.get("notification_url"),
        )


@dataclass(frozen=True)
class WebhookNotification:
    """Notificación HTTPS enviada por Mercado Pago ante cambios de estado."""

    transaction_id: str
    status: str | None
    payout: PayoutReference
    external_reference: str | None = None
    status_detail: str | None = None
    created_date: str | None = None
    last_updated_date: str | None = None

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> WebhookNotification:
        return cls(
            transaction_id=payload["id"],
            status=payload.get("status"),
            payout=PayoutReference.from_dict(payload["payout"]),
            external_reference=payload.get("external_reference"),
            status_detail=payload.get("status_detail"),
            created_date=payload.get("created_date"),
            last_updated_date=payload.get("last_updated_date") or payload.get("last_update_date"),
        )
