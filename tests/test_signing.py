from __future__ import annotations

import base64

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ed25519, rsa

from mp_desembolsos_mx import ConfigurationError, SignatureError
from mp_desembolsos_mx.signing import Ed25519Signer, generate_key_pair


def test_signature_is_base64_of_ed25519_signature_over_raw_body() -> None:
    private_pem, public_pem = generate_key_pair()
    signer = Ed25519Signer.from_pem(private_pem)
    body = b'{"external_reference":"000197"}'

    signature = signer.sign(body)

    public_key = serialization.load_pem_public_key(public_pem)
    assert isinstance(public_key, ed25519.Ed25519PublicKey)
    public_key.verify(base64.b64decode(signature), body)


def test_signature_changes_with_body() -> None:
    private_pem, _ = generate_key_pair()
    signer = Ed25519Signer.from_pem(private_pem)

    assert signer.sign(b"a") != signer.sign(b"b")


def test_non_ed25519_key_is_rejected() -> None:
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )

    with pytest.raises(ConfigurationError, match="Ed25519"):
        Ed25519Signer.from_pem(pem)


def test_encrypted_private_key_is_rejected() -> None:
    private_pem, _ = generate_key_pair()
    encrypted = serialization.load_pem_private_key(private_pem, password=None).private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.BestAvailableEncryption(b"secret"),
    )

    with pytest.raises(SignatureError):
        Ed25519Signer.from_pem(encrypted)
