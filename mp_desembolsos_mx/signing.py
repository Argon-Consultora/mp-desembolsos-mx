"""Firma Ed25519 requerida por Payouts en el ambiente de producción."""

from __future__ import annotations

import base64

try:
    from cryptography.exceptions import UnsupportedAlgorithm
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ed25519
except ImportError:  # pragma: no cover - depende del entorno de instalación
    ed25519 = None  # type: ignore[assignment]
    serialization = None  # type: ignore[assignment]
    UnsupportedAlgorithm = Exception  # type: ignore[assignment,misc]

from .exceptions import ConfigurationError, SignatureError


def _require_cryptography() -> None:
    if ed25519 is None or serialization is None:
        raise ConfigurationError(
            "El ambiente de producción requiere 'cryptography'. "
            "Instálalo con: pip install mp-desembolsos-mx"
        )


def generate_key_pair() -> tuple[bytes, bytes]:
    """Genera un par de llaves Ed25519 en PEM (privada, pública).

    La llave pública debe enviarse al equipo de integraciones de Mercado Pago;
    la privada debe permanecer únicamente en el backend.
    """
    _require_cryptography()
    private_key = ed25519.Ed25519PrivateKey.generate()
    private_pem = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    public_pem = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    return private_pem, public_pem


class Ed25519Signer:
    """Firma los bytes exactos del body y los devuelve en Base64."""

    def __init__(self, private_key: ed25519.Ed25519PrivateKey) -> None:
        self._private_key = private_key

    @classmethod
    def from_pem(cls, pem: bytes | str) -> Ed25519Signer:
        _require_cryptography()
        if isinstance(pem, str):
            pem = pem.encode("utf-8")
        try:
            private_key = serialization.load_pem_private_key(pem, password=None)
        except (TypeError, ValueError, UnsupportedAlgorithm) as exc:
            raise SignatureError(f"No se pudo cargar la llave privada: {exc}") from exc
        if not isinstance(private_key, ed25519.Ed25519PrivateKey):
            raise ConfigurationError("La llave privada debe ser de tipo Ed25519")
        return cls(private_key)

    def sign(self, body: bytes) -> str:
        return base64.b64encode(self._private_key.sign(body)).decode("ascii")
