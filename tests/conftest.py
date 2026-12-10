from __future__ import annotations

from dataclasses import dataclass

import pytest

from mp_desembolsos_mx import Config, Environment
from mp_desembolsos_mx.transport import HttpResponse, Transport


@dataclass
class Call:
    method: str
    url: str
    headers: dict[str, str]
    body: bytes | None
    timeout: float


class FakeTransport(Transport):
    """Transport de prueba: devuelve respuestas en orden y registra cada llamada."""

    def __init__(self, *responses: HttpResponse | Exception) -> None:
        self._responses = list(responses)
        self.calls: list[Call] = []

    def send(
        self,
        *,
        method: str,
        url: str,
        headers: dict[str, str],
        body: bytes | None,
        timeout: float,
    ) -> HttpResponse:
        self.calls.append(Call(method, url, dict(headers), body, timeout))
        response = self._responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response


def response(status_code: int, body: bytes = b"{}", **headers: str) -> HttpResponse:
    return HttpResponse(status_code=status_code, body=body, headers=headers)


@pytest.fixture
def sandbox_config() -> Config:
    return Config(access_token="APP_USR-test-token", environment=Environment.SANDBOX)


@pytest.fixture
def fake_transport() -> FakeTransport:
    return FakeTransport()
