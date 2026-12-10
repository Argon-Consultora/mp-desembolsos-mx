# Contexto para agentes de IA — mp-desembolsos-mx

Este archivo es contexto de entrada para un agente de IA que deba continuar o revisar la integración. Está pensado para leerse en una sola pasada. El README humano está en `README.md`.

## 1. Qué es este proyecto

SDK de Python para **transferencias salientes (Payouts)** de Mercado Pago México: mover dinero **desde** la cuenta de Mercado Pago hacia otras cuentas de Mercado Pago o cuentas bancarias externas.

**No incluye** cobros entrantes. No usar `Orders API` (`/v1/orders`) ni `Payments API` (`/v1/payments`) para transferir: son para cobros. La API correcta es **Payouts** (`/v1/payouts`).

Estado actual: SDK implementado y verificado con tests; **la operación real contra sandbox está bloqueada por Mercado Pago** (ver §6). No es un bug del SDK.

## 2. Stack y comandos

- Python ≥ 3.10, dependencia de runtime: `cryptography` (solo firma Ed25519 de producción).
- Entorno de desarrollo ya creado: `.venv/` (ignorado por git).
- HTTP con `urllib` de stdlib; transporte inyectable para tests.

```bash
cd /home/barba/projects/mp-desembolsos-mx
.venv/bin/python -m pytest -q          # 44 tests
.venv/bin/ruff check .
.venv/bin/mypy mp_desembolsos_mx
```

## 3. Mapa de archivos

| Archivo | Contenido |
| --- | --- |
| `mp_desembolsos_mx/client.py` | `PayoutsClient`: 5 endpoints, headers, idempotencia, reintentos 500/502 |
| `mp_desembolsos_mx/models.py` | Validación y serialización de solicitudes; parseo de respuestas |
| `mp_desembolsos_mx/config.py` | `Config`, `Environment`, `from_env()`, `from_dotenv()` |
| `mp_desembolsos_mx/signing.py` | `Ed25519Signer`, `generate_key_pair()` |
| `mp_desembolsos_mx/exceptions.py` | Jerarquía de errores y mapeo HTTP → excepción |
| `mp_desembolsos_mx/transport.py` | `Transport` (Protocol), `UrllibTransport`, `HttpResponse` |
| `tests/` | 44 tests con transporte simulado, sin red |
| `.env` / `.env.example` | Credenciales locales (gitignored) / plantilla sin secretos |

## 4. Contrato de la API (lo que implementa el SDK)

```
POST   /v1/payouts                                              -> 202
GET    /v1/payouts/{payout_id}                                  -> 200
GET    /v1/payouts/{payout_id}/transactions?limit&offset&status -> 200
GET    /v1/payouts/{payout_id}/transactions/{transaction_id}    -> 200
PUT    /v1/payouts/{payout_id}/transactions/{transaction_id}/cancel -> 204
```

Headers:

| Header | Sandbox | Producción |
| --- | --- | --- |
| `Authorization` | `Bearer <ACCESS_TOKEN>` | `Bearer <ACCESS_TOKEN>` |
| `X-Idempotency-Key` | obligatorio en POST/PUT | obligatorio |
| `X-test-token` | `true` | `false` |
| `X-enforce-signature` | `false` | `true` |
| `X-signature` | no | `base64(Ed25519(body_json_bytes))` |

Reglas de validación: `external_reference` = 1–50 dígitos; `description` solo letras, números, `-`, `_` y espacios; `amount.value` entre 0 y 10 000 000 000 en `MXN`; `transactions.type` siempre `"account"`; máximo 1000 transacciones por lote; `schedule_date` ISO `YYYY-MM-DDTHH:MM:SS` sin zona horaria; `notification_url` HTTPS y no `localhost`.

Nota: en las respuestas el objeto transacción trae `"type": "TRANSACTION"`; eso no es el `type` que se envía.

## 5. Uso mínimo

```python
from decimal import Decimal
from mp_desembolsos_mx import Amount, Config, PayoutsClient, PayoutRequest, TransactionRequest

client = PayoutsClient(Config.from_dotenv())   # o Config.from_env()

payout = client.create_payout(
    PayoutRequest(
        external_reference="000197",
        transactions=[
            TransactionRequest.to_mp_account(
                email="destinatario@example.com",
                amount=Amount(Decimal("50.00"), "MXN"),
                external_reference="000198",
            )
        ],
    ),
    idempotency_key="lote-000197-1",  # opcional; por defecto UUID v4
)
client.get_payout(payout.id)
client.list_transactions(payout.id, limit=10, offset=0, status="success")
client.get_transaction(payout.id, payout.transactions[0].id)
client.cancel_transaction(payout.id, payout.transactions[0].id,
                          comments="Cancelado", deleted_by="user_123")
notification = client.parse_webhook(request_body)
```

Para banco externo: `TransactionRequest.to_bank_account(holder=..., number=..., bank_id=..., owner_type=..., owner_value=..., account_type=AccountType.CHECKING, branch=..., amount=..., external_reference=...)`.

Para producción: el `.env` de este workspace ya tiene `MP_ENVIRONMENT=production` y `MP_PRIVATE_KEY_PATH` apuntando a `mpprivate.pem` (modo `600`, ignorado por git). La llave pública está en `mppublic.pem` y **debe enviarse al equipo de integraciones de Mercado Pago** antes de operar. También hay que activar el entorno de producción en el panel y usar su Access Token. El SDK genera `X-signature = base64(Ed25519(body_bytes))` y envía `X-enforce-signature: true`, `X-test-token: false`.

## 6. Bloqueo actual (evidencia)

Todas las llamadas a `/v1/payouts`, con cualquier credencial disponible, devuelven:

```
HTTP/2 403
{"blocked_by":"PolicyAgent","code":"PA_UNAUTHORIZED_RESULT_FROM_POLICIES","message":"At least one policy returned UNAUTHORIZED.","status":403}
```

Request IDs capturados:

| App | Fecha UTC | `x-request-id` |
| --- | --- | --- |
| `4323557804178609` | 2026-11-23 16:28:33 | `eb0adfce-9b87-4a0c-9775-9d3760072e86` |
| `4323557804178609` | 2026-11-23 16:55:35 | `d30d9a43-4715-4859-b384-e8253e5c554d` |
| `2289649131817484` | 2026-11-23 17:10:45 | `ba3984a9-06cb-48b8-b5bc-1d4394ef89ea` |

Datos verificados por API:

- `GET /users/me` → 200 con todos los tokens: usuario `3854450577`, nickname `TESTUSER2905808109355835663`, `test_user: true`, `user_owner: 1414085526`, `site_id: MLM`.
- `GET /applications/4323557804178609` y `/applications/2289649131817484` → 200: ambas `TestApp-*`, descripción "Automatic test application", `not_certified`, `sandbox_mode: false`, 25 scopes y 25 roles **sin ningún permiso de payouts**.
- Los tokens entregados coinciden con el campo `access_token` de la app (prefijo `APP_USR`); el campo `test_access_token` (prefijo `TEST`) también fue probado y da el mismo 403.
- `GET /applications/4716366203334533` → 403 `caller_not_user` (sin acceso).
- Ya descartado: `X-test-token` true/false/ausente, `X-enforce-signature` true/false/ausente, `X-signature: true`, POST del doc oficial, GETs de `/v1/payouts`.

Conclusión: no es el application id, ni el prefijo del token, ni los headers. Apunta a que **Payouts no está habilitado/aprobado para la cuenta** `1414085526` en México. Confirmación definitiva requiere panel de Mercado Pago o soporte.

**Decisión actual del usuario:** no seguir insistiendo en sandbox; salir **directamente a producción** con la firma Ed25519 del doc (`go-to-production.md`). Por eso el `.env` quedó en `production` y se generaron las llaves. Sigue siendo obligatorio enviar `mppublic.pem` a integraciones y activar el entorno de producción; sin eso, la firma no será aceptada.

## 7. Decisiones y trampas ya conocidas

- La doc de Payouts dice que al **crear la aplicación** no hay opción "Payouts": elegir **Checkout API** como solución y **Orders API** como tipo de API. Eso solo categoriza la app; la integración sigue siendo `/v1/payouts`.
- En estas apps, `APP_USR` es el token de producción y `TEST-` el de prueba. No asumir que todo `APP_USR` es sandbox: comparar el token con los campos `access_token` / `test_access_token` de `GET /applications/{id}` (sin imprimir los valores).
- `X-test-token: true` **no habilita** el producto; solo marca la solicitud como producción/prueba. En modo producción el SDK envía `false`.
- La firma Ed25519 es obligatoria **solo en producción**; en Test es opcional. El **Public Key del dashboard no se usa en Payouts**: se usa el par Ed25519 generado aparte.
- No quitar `X-test-token` para "saltar" un 403 en sandbox: podría enviar una operación real.
- Un HTTP 202 significa "lote aceptado", no "transferencia acreditada": consultar estado o webhook.
- El SDK usa `Config.from_env()` (solo `os.environ`); para cargar el `.env` hay que llamar `Config.from_dotenv()`.

## 8. Siguientes pasos pendientes

1. Enviar `mppublic.pem` al equipo de integraciones de Mercado Pago (paso obligatorio para que validen `X-signature`).
2. Activar el entorno de **producción** de la aplicación en el panel y copiar su Access Token a `MP_ACCESS_TOKEN`.
3. Solo entonces ejecutar una transferencia real autorizada por el usuario; verificar primero los headers con un transporte simulado (ya comprobado: `X-signature` presente y verificable con `mppublic.pem`).
4. Si producción devuelve 403 `invalid_signature`, revisar que la llave pública enviada corresponda a `mpprivate.pem`.
5. Opcional: confirmar qué representa `MP_TEST_SECURITY_CODE` del `.env` y registrar el trabajo en `.quinoto-spec/`.

## 9. Reglas para el agente

- El SDK se comparte: **toda clave o dato sensible va por variables de entorno** (`MP_ACCESS_TOKEN`, `MP_PRIVATE_KEY_PATH` o `MP_PRIVATE_KEY_PEM`). No hay credenciales en el código; los tests usan valores ficticios. `.env` y `*.pem` están en `.gitignore`.
- **Nunca** imprimir, registrar en memoria ni pegar en tickets los valores de `.env`; usar placeholders.
- No inventar credenciales, IDs ni respuestas de la API: verificar con curl o con el SDK.
- Antes de modificar código: ejecutar los tests; después: ruff + mypy + pytest.
- No reintentar experimentos ya descartados en §6 sin una hipótesis nueva.
- No mover dinero real: cualquier prueba debe usar `X-test-token: true` y montos mínimos.
- Si se necesita OAuth (listar aplicaciones o credenciales), pedir al usuario que lo haga desde su cliente; no pedir tokens por chat.

## 10. Referencias oficiales

- https://www.mercadopago.com.mx/developers/es/docs/payouts/overview
- https://www.mercadopago.com.mx/developers/es/docs/payouts/create-application
- https://www.mercadopago.com.mx/developers/es/docs/payouts/integration-configuration/money-transfers
- https://www.mercadopago.com.mx/developers/es/docs/payouts/resources/api-endpoints
- https://www.mercadopago.com.mx/developers/es/docs/payouts/go-to-production
