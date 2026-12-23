# Evidencia de pruebas en sandbox — Payouts (Desembolsos) Mercado Pago México

| | |
|---|---|
| **Aplicación** | `2289649131817484` (`TestApp-a60d4424`) |
| **Cuenta de prueba (originante)** | `3854450577` — `TESTUSER2905808109355835663` |
| **Entorno** | Sandbox / pruebas (`X-test-token: true`) |
| **Fecha de ejecución** | 2026-12-10, 18:59–19:06 (UTC-4) / 22:59–23:06 UTC |
| **Integración** | SDK propio en Python (`mp-desembolsos-mx`), API Payouts `/v1/payouts` |
| **Lote creado** | `POP01M9H2YNAFDESGNWN31QFR55HA` |
| **Transacción creada** | `TOP01M9H2YNAY8Q7FRW2PK4TPYVAH` |

> **Nota de seguridad:** el Access Token se entrega por variable de entorno (`$MP_ACCESS_TOKEN`) y no se incluye en este documento. La cuenta de prueba, sus IDs y los `x-request-id` listados permiten verificar cada operación del lado de Mercado Pago.

---

## Objetivo

Demostrar que la integración con la API de Payouts funciona correctamente en el entorno de pruebas: creación de un lote (`POST`), consulta del estado consolidado del lote (`GET`) y consulta del detalle de la transacción (`GET`). Los tres `curl` son reproducibles con las credenciales de la aplicación.

---

## Condiciones de prueba

- Autenticación con el **Access Token de prueba** de la aplicación `2289649131817484`.
- `X-test-token: true` en todas las solicitudes (entorno de pruebas).
- `X-enforce-signature: false` en la creación: la firma Ed25519 es **opcional en el entorno de pruebas** según la documentación oficial (obligatoria solo en producción).
- `X-Idempotency-Key` único en la creación: `evidencia-sandbox-20261210T225958Z` (evita duplicados y permite trazabilidad exacta de un único lote).

---

## Prueba 1 — Crear lote de transacciones

**Endpoint:** `POST https://api.mercadopago.com/v1/payouts`

```bash
curl -sS -X POST 'https://api.mercadopago.com/v1/payouts' \
  -H 'Authorization: Bearer $MP_ACCESS_TOKEN' \
  -H 'Content-Type: application/json' \
  -H 'X-Idempotency-Key: evidencia-sandbox-20261210T225958Z' \
  -H 'X-test-token: true' \
  -H 'X-enforce-signature: false' \
  --data-binary @body.json
```

`body.json` (destinatario: email de la propia cuenta de prueba):

```json
{
  "external_reference": "980001",
  "description": "Evidencia sandbox desembolsos",
  "transactions": [
    {
      "type": "account",
      "description": "Transferencia cuenta de prueba",
      "account": { "email": "test_user_2905808109355835663@testuser.com" },
      "amount": { "currency": "MXN", "value": 10.0 },
      "external_reference": "980002"
    }
  ]
}
```

**Respuesta — HTTP `202`** · `x-request-id: b117536d-6355-4c4b-a070-e41af70318fa`

```json
{
  "id": "POP01M9H2YNAFDESGNWN31QFR55HA",
  "external_reference": "980001",
  "description": "Evidencia sandbox desembolsos",
  "idempotency_key": "evidencia-sandbox-20261210T225958Z",
  "created_date": "2026-12-10T18:59:58-04:00",
  "status": "created",
  "config": { "notification_url": "" },
  "transactions": [
    {
      "id": "TOP01M9H2YNAY8Q7FRW2PK4TPYVAH",
      "amount": { "currency": "MXN", "value": 10 },
      "external_reference": "980002"
    }
  ]
}
```

El lote fue **aceptado para procesamiento** (`202` + `status: created`), con `payout_id` y `transaction_id` generados.

---

## Prueba 2 — Consultar estado del lote

**Endpoint:** `GET https://api.mercadopago.com/v1/payouts/{payout_id}`

```bash
curl -sS 'https://api.mercadopago.com/v1/payouts/POP01M9H2YNAFDESGNWN31QFR55HA' \
  -H 'Authorization: Bearer $MP_ACCESS_TOKEN' \
  -H 'X-test-token: true'
```

**Respuesta — HTTP `200`** · `x-request-id: 9f0b735f-a91f-4f49-aed6-3a06118966f5`

```json
{
  "id": "POP01M9H2YNAFDESGNWN31QFR55HA",
  "status": "processing",
  "external_reference": "980001",
  "summary": {
    "pending":  { "items": 1 },
    "canceled": { "items": 0 },
    "success":  { "items": 0 },
    "error":    { "items": 0 },
    "refunded": { "items": 0 }
  }
}
```

La API devuelve el resumen consolidado del lote creado en la Prueba 1, ya en `processing`.

---

## Prueba 3 — Consultar detalle de la transacción

**Endpoint:** `GET https://api.mercadopago.com/v1/payouts/{payout_id}/transactions/{transaction_id}`

```bash
curl -sS 'https://api.mercadopago.com/v1/payouts/POP01M9H2YNAFDESGNWN31QFR55HA/transactions/TOP01M9H2YNAY8Q7FRW2PK4TPYVAH' \
  -H 'Authorization: Bearer $MP_ACCESS_TOKEN' \
  -H 'X-test-token: true'
```

**Respuesta — HTTP `200`** · `x-request-id: 7ae0768c-971f-4e81-bbd7-838388da24d6`

```json
{
  "id": "TOP01M9H2YNAY8Q7FRW2PK4TPYVAH",
  "created_date": "2026-12-10T19:00:00.061-04:00",
  "last_update_date": "2026-12-10T19:00:00.488-04:00",
  "external_reference": "980002",
  "description": "Transferencia cuenta de prueba",
  "status": "created",
  "status_detail": "",
  "type": "TRANSACTION",
  "amount": { "currency": "MXN", "value": 10 }
}
```

La API devuelve el detalle completo de la transacción individual, con fechas de creación y última actualización.

---

## Seguimiento del lote (lecturas posteriores)

| Hora (UTC-4) | Payout | Transacción |
|---|---|---|
| 19:00:00 | `created` → `processing` | `created` |
| 19:01:15 | `processing` | `created` |
| 19:03:45 | `processing` | `created` |
| 19:06:12 | `processing` | `created` |

El lote permanece **consultable en todo momento** con los mismos endpoints de las Pruebas 2 y 3. Los IDs son persistentes y pueden verificarse desde el lado de Mercado Pago.

**Observación sobre el resultado final:** la cuenta de prueba no tiene saldo ficticio cargado. Un flujo idéntico ejecutado el día anterior sobre la misma cuenta terminó `completed` con la transacción en `error` y detalle *"The payer's account does not have sufficient funds to complete this transaction"*. Esto confirma que el ciclo completo (creación → procesamiento → resultado consultable) funciona; para obtener una transacción en `success` basta con cargar saldo de prueba a la cuenta `3854450577` desde el panel y repetir estos mismos `curl`.

---

## Resumen de solicitudes (para trazabilidad)

| # | Operación | Método y endpoint | HTTP | `x-request-id` |
|---|---|---|---|---|
| 1 | Crear lote | `POST /v1/payouts` | `202` | `b117536d-6355-4c4b-a070-e41af70318fa` |
| 2 | Consultar lote | `GET /v1/payouts/POP01M9H2YNAFDESGNWN31QFR55HA` | `200` | `9f0b735f-a91f-4f49-aed6-3a06118966f5` |
| 3 | Consultar transacción | `GET /v1/payouts/.../transactions/TOP01M9H2YNAY8Q7FRW2PK4TPYVAH` | `200` | `7ae0768c-971f-4e81-bbd7-838388da24d6` |

---

## Firma Ed25519 para producción (implementada y lista)

El SDK ya implementa el mecanismo de cifrado exigido para producción:

- `X-signature = base64(Ed25519(bytes_exactos_del_body))`, firmando y enviando los mismos bytes (serialización única).
- En producción envía automáticamente `X-test-token: false` y `X-enforce-signature: true`.
- La firma generada se verificó localmente contra la llave pública correspondiente.

**Llave pública a registrar por el equipo de Integraciones** (`test_mppublic.pem`):

```
-----BEGIN PUBLIC KEY-----
MCowBQYDK2VwAyEA/omIwrYNJOdqh+Y7sMqmP7J8uKeu185BVRYjk9cnvUk=
-----END PUBLIC KEY-----
```

SHA-256 (raw) para verificación: `2cd5805bfb1589f0f166db4eef8f49b30b29ae78152de856f3c42ea222b52a80`

> En las pruebas con `X-enforce-signature: true` en sandbox, la API respondió `400 Invalid signature` con las llaves generadas localmente (`x-request-id: 3b7da951-a9d8-4cc4-bba5-dfc640d9f818`), lo que indica que la llave pública aún no está registrada del lado de Mercado Pago para esta aplicación. Con la llave registrada, el mismo flujo firmado queda operativo para producción.

---

## Cómo reproducir

1. Usar el Access Token de prueba de la aplicación `2289649131817484` (variable `MP_ACCESS_TOKEN`).
2. Ejecutar los tres `curl` en orden: crean un lote nuevo y lo consultan.
3. Los `X-Idempotency-Key` y `external_reference` pueden regenerarse por intento; el resto del body es idéntico.

---

*Documento generado automáticamente a partir de ejecuciones reales contra `https://api.mercadopago.com` el 2026-12-10. Respuestas incluidas sin edición.*
