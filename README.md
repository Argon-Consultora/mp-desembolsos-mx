# mp-desembolsos-mx

SDK de Python para **transferencias salientes (Payouts)** de Mercado Pago México.

Solo cubre desembolsos desde la cuenta de Mercado Pago hacia otras cuentas (Mercado Pago o bancos externos). No incluye cobros, checkout ni reembolsos de pagos entrantes.

## Instalación

Este SDK **no está en PyPI público**: se distribuye por el repositorio privado de GitHub `Argon-Consultora/mp-desembolsos-mx`. Quien instale necesita acceso concedido por un administrador de la organización (clave SSH o token).

```bash
# Con clave SSH autorizada (rama principal):
pip install "mp-desembolsos-mx @ git+ssh://git@github.com/Argon-Consultora/mp-desembolsos-mx.git"

# Versión fija por tag (recomendado en producción):
pip install "mp-desembolsos-mx @ git+ssh://git@github.com/Argon-Consultora/mp-desembolsos-mx.git@v0.1.0"

# Con token HTTPS (útil en CI o sin clave SSH); el token necesita acceso de
# lectura al repositorio:
pip install "mp-desembolsos-mx @ git+https://<TOKEN>@github.com/Argon-Consultora/mp-desembolsos-mx.git"
```

En `requirements.txt` o `pyproject.toml` (dependencia fija):

```
mp-desembolsos-mx @ git+ssh://git@github.com/Argon-Consultora/mp-desembolsos-mx.git@v0.1.0
```

Para desarrollo local con tests y herramientas:

```bash
pip install -e ".[dev]"
```

Para dar acceso a una nueva persona: un admin de `Argon-Consultora` la invita al repositorio (o agrega su clave SSH como *deploy key* de solo lectura).

## Configuración

El SDK lee `.env` mediante `Config.from_env()`. Copia `.env.example` a `.env` y completa los valores.

| Variable | Descripción | Requerida |
| --- | --- | --- |
| `MP_ACCESS_TOKEN` | Access Token de la aplicación | sí |
| `MP_ENVIRONMENT` | `sandbox` (default) o `production` | no |
| `MP_PRIVATE_KEY_PATH` | Ruta al PEM privado Ed25519 (producción) | en producción |
| `MP_PRIVATE_KEY_PEM` | PEM privado en línea, alternativa a la ruta | no |
| `MP_BASE_URL` | Override de `https://api.mercadopago.com` | no |
| `MP_TIMEOUT` | Timeout HTTP en segundos (default 30) | no |
| `MP_MAX_RETRIES` | Reintentos en 500/502 (default 2) | no |

```python
from mp_desembolsos_mx import Config, PayoutsClient

# Desde variables de entorno del proceso:
client = PayoutsClient(Config.from_env())

# O cargando directamente el archivo .env local:
client = PayoutsClient(Config.from_dotenv())
```

`from_dotenv()` usa stdlib (sin `python-dotenv`) y las variables del proceso tienen prioridad sobre el archivo.

### Seguridad (SDK compartido)

Este SDK se distribuye: **ninguna clave ni dato sensible vive en el código**. Todo se entrega por variables de entorno:

- `MP_ACCESS_TOKEN` es obligatorio y `Config` lo oculta en `repr()`.
- La llave privada Ed25519 se entrega con `MP_PRIVATE_KEY_PATH` o `MP_PRIVATE_KEY_PEM` (esta última ideal para CI/contenedores).
- `.env` y `*.pem` están en `.gitignore`; `.env.example` solo contiene placeholders.
- Los tests usan tokens ficticios (`APP_USR-test-token`), nunca credenciales reales.
- La llave pública (`mppublic.pem`) no es secreta y debe enviarse al equipo de integraciones de Mercado Pago.

Si una credencial se expuso, renuévala en el panel antes de seguir operando.

En sandbox el SDK envía automáticamente `X-test-token: true` y `X-enforce-signature: false`; en producción, `X-test-token: false`, `X-enforce-signature: true` y la firma Ed25519.

## Transferir a otra cuenta de Mercado Pago

```python
from decimal import Decimal

from mp_desembolsos_mx import Amount, PayoutRequest, TransactionRequest

payout = client.create_payout(
    PayoutRequest(
        external_reference="000197",          # 1-50 dígitos, único
        description="Payout comisiones",       # letras, números, -, _ y espacios
        notification_url="https://mi-dominio.com/webhooks/payouts",
        transactions=[
            TransactionRequest.to_mp_account(
                email="destinatario@example.com",
                amount=Amount(Decimal("50.00"), "MXN"),
                external_reference="000198",
                description="Comision vendedor",
            )
        ],
    )
)
print(payout.id, payout.status)
```

## Transferir a un banco externo (CLABE)

```python
from mp_desembolsos_mx import AccountType, Amount, PayoutRequest, TransactionRequest

payout = client.create_payout(
    PayoutRequest(
        external_reference="000197",
        transactions=[
            TransactionRequest.to_bank_account(
                holder="Miguel Hernandez",
                number="646016230131277849",
                bank_id="646",                       # primeros 3 dígitos de la CLABE
                branch="0001",
                owner_type="CURP",
                owner_value="MEMP840321HDFRNSO",
                account_type=AccountType.CHECKING,
                amount=Amount(Decimal("10.50"), "MXN"),
                external_reference="000199",
            )
        ],
    )
)
```

Un lote admite hasta **1000 transacciones**; cada una se procesa de forma independiente.

## Programar y cancelar

```python
PayoutRequest(
    external_reference="000197",
    schedule_date="2026-12-31T14:30:00",   # ISO sin zona horaria, fecha futura
    transactions=[...],
)

client.cancel_transaction(
    payout.id,
    payout.transactions[0].id,
    comments="Cancelado por el cliente",
    deleted_by="user_123",
)
```

La cancelación solo aplica a transacciones `pending` o `in_process`, con al menos 12 horas de antelación, y devuelve `None` (HTTP 204).

## Consultar estado

```python
payout = client.get_payout(payout.id)
print(payout.summary.success.items, payout.summary.error.items)

page = client.list_transactions(payout.id, limit=10, offset=0, status="success")
tx = client.get_transaction(payout.id, page.transactions[0].id)
print(tx.status, tx.status_detail)
```

> Un HTTP 202 confirma que el lote fue **aceptado**, no que todas las transferencias fueron validadas. Consulta el estado de cada transacción (o usa webhooks) para conocer el resultado real.

## Webhooks

Registra `notification_url` al crear el payout. El SDK parsea la notificación:

```python
notification = client.parse_webhook(request_body)
print(notification.transaction_id, notification.payout.id, notification.status)
```

Tu endpoint debe responder `200` o `201` en menos de 22 segundos. Ante la falta de respuesta, Mercado Pago reintenta cada 15 minutos. No uses `localhost` ni `127.0.0.1` como `notification_url`.

## Producción: firma Ed25519

En producción la firma del body es obligatoria (`X-signature`) y `X-enforce-signature` debe ser `true`; `X-test-token` va en `false`. El SDK la genera automáticamente con la llave privada, firmando **los bytes exactos** del body JSON y codificando la firma en Base64.

En este workspace ya se generó el par con `generate_key_pair()`:

- `mpprivate.pem` — permisos `600`, ignorado por git, configurado en `MP_PRIVATE_KEY_PATH`.
- `mppublic.pem` — llave pública que hay que enviar al equipo de integraciones de Mercado Pago.

Si necesitas generar otro par:

```bash
openssl genpkey -algorithm ed25519 -out mpprivate.pem && \
openssl pkey -in mpprivate.pem -pubout -out mppublic.pem
```

2. Envía `mppublic.pem` al equipo de integraciones de Mercado Pago (es obligatorio antes de operar en producción). Guarda `mpprivate.pem` solo en el backend.

3. Activa el entorno de producción en el panel y copia su Access Token a `MP_ACCESS_TOKEN`. En este workspace `MP_ENVIRONMENT=production` y `MP_PRIVATE_KEY_PATH` ya están configurados en `.env`.

La firma es Base64 de `Ed25519(body_json_exacto)`, por lo que el SDK serializa el body una sola vez y usa esos mismos bytes para firmar y enviar.

También puedes generar el par desde Python:

```python
from mp_desembolsos_mx import generate_key_pair

private_pem, public_pem = generate_key_pair()
```

## Idempotencia y reintentos

`create_payout` y `cancel_transaction` generan un `X-Idempotency-Key` (UUID v4) por operación. Puedes pasar el tuyo:

```python
client.create_payout(request, idempotency_key="000197-lote-1")
```

La misma clave se reutiliza en todos los reintentos. Solo se reintentan errores 500/502; los errores 4xx se lanzan de inmediato.

## Errores

```python
from mp_desembolsos_mx import ApiError, PayoutsError

try:
    client.create_payout(request)
except ApiError as exc:
    print(exc.status_code, exc.code, exc.message, exc.retryable)
except PayoutsError as exc:
    print(type(exc).__name__, exc)
```

Jerarquía: `PayoutsError` → `ConfigurationError`, `ValidationError`, `SignatureError`, `ApiError` → `BadRequestError`, `AuthenticationError`, `ForbiddenError`, `NotFoundError`, `PreconditionFailedError`, `ServerError`.

## Tests

```bash
.venv/bin/python -m pytest -q
.venv/bin/ruff check .
.venv/bin/mypy mp_desembolsos_mx
```

## Troubleshooting

### `403 PA_UNAUTHORIZED_RESULT_FROM_POLICIES` (`blocked_by: PolicyAgent`)

Ocurre cuando la cuenta o aplicación no tiene habilitado el producto **Payouts**. El Access Token puede ser válido — `GET /users/me` responde 200 — y aun así todas las rutas `/v1/payouts` devuelven 403, tanto `GET` como `POST` con `X-test-token: true`.

No se resuelve cambiando headers de sandbox ni regenerando la firma. Hay que:

1. Verificar en [Integraciones](https://www.mercadopago.com.mx/developers/panel/app) que la aplicación tenga agregado/habilitado el producto **Payouts**.
2. Usar el Access Token del entorno **Test** de esa misma aplicación.
3. Si persiste, contactar al equipo de integraciones de Mercado Pago: en México Payouts suele requerir aprobación de la cuenta y saldo disponible en la cuenta de origen.

> No intentes "saltar" el bloqueo quitando `X-test-token`: eso enviaría la operación como real si el token fuera de producción.

Para inspeccionar la configuración real de la aplicación desde la API (sin exponer los tokens):

```bash
curl -sS -H "Authorization: Bearer $MP_ACCESS_TOKEN" \
  https://api.mercadopago.com/applications/<APP_ID>
```

El respuesta incluye `scopes`, `roles`, `certification_status`, `sandbox_mode` y los campos `access_token` / `test_access_token`, que permiten comprobar si el token que estás usando es el de prueba o el de producción (comparando sin imprimirlos).

## Referencias

- [Configurar transferencias de dinero](https://www.mercadopago.com.mx/developers/es/docs/payouts/integration-configuration/money-transfers)
- [Endpoints de Payouts](https://www.mercadopago.com.mx/developers/es/docs/payouts/resources/api-endpoints)
- [Estados y errores](https://www.mercadopago.com.mx/developers/es/docs/payouts/resources/transaction-status-and-errors)
- [Salir a producción / firma](https://www.mercadopago.com.mx/developers/es/docs/payouts/go-to-production)
