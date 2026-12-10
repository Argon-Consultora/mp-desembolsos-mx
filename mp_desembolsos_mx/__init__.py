"""SDK de Python para transferencias (Payouts) de Mercado Pago México.

Solo expone operaciones de salida de dinero: crear, consultar, listar y cancelar
transferencias, además de la firma Ed25519 de producción y el parseo de webhooks.
"""

from __future__ import annotations

from .client import PayoutsClient
from .config import Config, Environment
from .exceptions import (
    ApiError,
    AuthenticationError,
    BadRequestError,
    ConfigurationError,
    ForbiddenError,
    NotFoundError,
    PayoutsError,
    PreconditionFailedError,
    ServerError,
    SignatureError,
    ValidationError,
)
from .models import (
    AccountType,
    Amount,
    BankAccount,
    MpAccount,
    Payout,
    PayoutConfig,
    PayoutReference,
    PayoutRequest,
    PayoutSummary,
    PayoutTransaction,
    SummaryItem,
    Transaction,
    TransactionPage,
    TransactionRequest,
    WebhookNotification,
)
from .signing import Ed25519Signer, generate_key_pair
from .transport import HttpResponse, Transport, UrllibTransport

__all__ = [
    "AccountType",
    "Amount",
    "ApiError",
    "AuthenticationError",
    "BadRequestError",
    "BankAccount",
    "Config",
    "ConfigurationError",
    "Ed25519Signer",
    "Environment",
    "ForbiddenError",
    "HttpResponse",
    "MpAccount",
    "NotFoundError",
    "Payout",
    "PayoutConfig",
    "PayoutReference",
    "PayoutRequest",
    "PayoutSummary",
    "PayoutTransaction",
    "PayoutsClient",
    "PayoutsError",
    "PreconditionFailedError",
    "ServerError",
    "SignatureError",
    "SummaryItem",
    "Transaction",
    "TransactionPage",
    "TransactionRequest",
    "Transport",
    "UrllibTransport",
    "ValidationError",
    "WebhookNotification",
    "generate_key_pair",
]

__version__ = "0.1.0"
