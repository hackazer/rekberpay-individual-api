# Jasa Pembayaran (pay-on-behalf orders)

Jasa Pembayaran is RekberPay's pay-on-behalf service. A buyer who cannot pay a
merchant directly asks RekberPay to buy for them. The buyer pays the item price
plus a service fee, RekberPay makes the purchase and hands back the result (an
account, a receipt, a licence key). If RekberPay does not deliver within the
SLA window, the order total is refunded to the buyer's RekberPay balance
automatically.

An order has no seller, chat, dispute or shipping, and its own statuses. Do not
reuse escrow endpoints or status names for it.

Full reference: https://docs.rekberpay.com/reference/jasa-pembayaran

All endpoints take a personal API key. Writes accept `Idempotency-Key`.

| Method | Path |
|--------|------|
| `GET` | [`/v1/jasabayar/config`](#get-v1jasabayarconfig) |
| `POST` | [`/v1/jasabayar/quote`](#post-v1jasabayarquote) |
| `POST` | [`/v1/jasabayar`](#post-v1jasabayar) |
| `GET` | [`/v1/jasabayar`](#get-v1jasabayar) |
| `GET` | [`/v1/jasabayar/:id`](#get-v1jasabayarid) |
| `POST` | [`/v1/jasabayar/:id/cancel`](#post-v1jasabayaridcancel) |
| `POST` | [`/v1/jasabayar/:id/pay`](#post-v1jasabayaridpay) |
| `GET` | [`/v1/jasabayar/:id/payment-status`](#get-v1jasabayaridpayment-status) |
| `POST` | [`/v1/jasabayar/:id/claim-payment`](#post-v1jasabayaridclaim-payment) |

## Order statuses

| Status | Meaning |
|--------|---------|
| `awaiting_payment` | Created, not paid. The buyer can still cancel |
| `pending_review` | The buyer reported a manual transfer. RekberPay is checking it |
| `paid` | Paid and queued. The SLA clock runs |
| `processing` | RekberPay is buying. The SLA clock runs |
| `delivered` | The result was handed over |
| `refunded` | Item price plus service fee went back to the buyer's balance. A payment method fee is not returned |
| `cancelled` | Cancelled before payment |

---

## GET /v1/jasabayar/config

Whether the service is on, the fee rule, the SLA and the price limits.

```bash
curl https://api.rekberpay.com/v1/jasabayar/config \
  -H "Authorization: Bearer $REKBERPAY_API_KEY"
```

`200 OK`

```json
{
    "success": true,
    "data": {
        "enabled": true,
        "fee_type": "percentage",
        "fee_value": 5,
        "fee_min_idr": 5000,
        "fee_max_idr": null,
        "sla_hours": 48,
        "min_item_price_idr": 10000,
        "max_item_price_idr": 10000000
    }
}
```

The values are an example (they are also the defaults). Read them live before
showing prices. `fee_max_idr` is `null` when the fee has no cap.

---

## POST /v1/jasabayar/quote

The fee and total for an item price. Note the camelCase fields in this answer.

| Field | Type | Required | Meaning |
|-------|------|----------|---------|
| `item_price` | integer | Yes | Rupiah, `0` or more. The quote does not check the order limits, so check `min_item_price_idr` and `max_item_price_idr` yourself |

```bash
curl -X POST https://api.rekberpay.com/v1/jasabayar/quote \
  -H "Authorization: Bearer $REKBERPAY_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{ "item_price": 150000 }'
```

`200 OK`

```json
{
    "success": true,
    "data": {
        "itemPrice": 150000,
        "serviceFee": 7500,
        "total": 157500
    }
}
```

| Status | Code | When |
|--------|------|------|
| `400` | `INVALID_BODY` | `item_price` missing or not a whole number |

---

## POST /v1/jasabayar

Creates an order. RekberPay calculates the fee itself, and any fee you send is
ignored. Needs a confirmed email and a complete profile.

| Field | Type | Required | Meaning |
|-------|------|----------|---------|
| `target_url` | string | Yes | Where to buy. `http` or `https`, up to 2,048 characters |
| `target_label` | string | No | What is being bought, up to 255 characters, no `<` or `>` |
| `item_price` | integer | Yes | Rupiah, from `min_item_price_idr` (Rp10.000) to `max_item_price_idr` |
| `notes` | string | No | Instructions, up to 3,000 characters |

```bash
curl -X POST https://api.rekberpay.com/v1/jasabayar \
  -H "Authorization: Bearer $REKBERPAY_API_KEY" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: 55555552-5555-4555-8555-555555555555" \
  -d '{
    "target_url": "https://shop.example.com/products/keyboard-tkl",
    "target_label": "Keyboard mekanikal TKL",
    "item_price": 150000,
    "notes": "Warna hitam, switch brown."
  }'
```

`201 Created`

```json
{
    "success": true,
    "data": {
        "id": "00000006-0000-4000-8000-000000000000",
        "target_url": "https://shop.example.com/products/keyboard-tkl",
        "target_label": "Keyboard mekanikal TKL",
        "notes": "Warna hitam, switch brown.",
        "item_price": 150000,
        "service_fee": 7500,
        "total": 157500,
        "status": "awaiting_payment",
        "sla_deadline_at": null,
        "paid_at": null,
        "delivered_at": null,
        "delivery_note": null,
        "has_credentials": false,
        "first_viewed_at": null,
        "refunded_at": null,
        "refund_reason": null,
        "auto_refunded": false,
        "cancelled_at": null,
        "created_at": "2026-10-13T14:23:18.937Z",
        "updated_at": "2026-10-13T14:23:18.937Z"
    }
}
```

| Status | Code | When |
|--------|------|------|
| `400` | `INVALID_BODY` | A field failed validation (an `item_price` below the minimum included), or `target_url` is not http or https |
| `400` | `AMOUNT_TOO_LARGE` | `item_price` is above `max_item_price_idr` |
| `403` | `EMAIL_NOT_VERIFIED` | Email not confirmed yet |
| `409` | `PROFILE_INCOMPLETE` | No name or WhatsApp number yet, or Terms not accepted |
| `500` | `DB_ERROR` | Not created and nothing was charged |
| `503` | `FEATURE_DISABLED` | The service is switched off |

---

## GET /v1/jasabayar

Your orders, newest first. Query: `status`, `page` (default `1`), `limit`
(1 to 50, default `20`).

```bash
curl "https://api.rekberpay.com/v1/jasabayar?limit=20" \
  -H "Authorization: Bearer $REKBERPAY_API_KEY"
```

`200 OK` returns `data` as a list of order objects (same shape as above) and
`pagination` with `page`, `limit`, `total` and `total_pages`.

---

## GET /v1/jasabayar/:id

One order with its history. After delivery the buyer also gets `credentials`,
the delivery details. Reading them the first time sets `first_viewed_at`.

```bash
curl https://api.rekberpay.com/v1/jasabayar/00000006-0000-4000-8000-000000000000 \
  -H "Authorization: Bearer $REKBERPAY_API_KEY"
```

`200 OK` (trimmed)

```json
{
    "success": true,
    "data": {
        "id": "00000006-0000-4000-8000-000000000000",
        "item_price": 150000,
        "service_fee": 7500,
        "total": 157500,
        "status": "awaiting_payment",
        "has_credentials": false,
        "credentials": null,
        "events": [
            {
                "event": "created",
                "message": null,
                "actor_role": "buyer",
                "created_at": "2026-10-13T14:23:18.938Z"
            }
        ]
    }
}
```

| Status | Code | When |
|--------|------|------|
| `403` | `FORBIDDEN` | The order belongs to someone else |
| `404` | `NOT_FOUND` | No order with this ID |
| `500` | `DECRYPT_FAILED` | The delivery details could not be opened. Contact support with the order ID |

---

## POST /v1/jasabayar/:id/cancel

Cancels an unpaid order (`awaiting_payment`). Refused with
`PAYMENT_IN_PROGRESS` while a payment is still open. Send `{}`.

```bash
curl -X POST https://api.rekberpay.com/v1/jasabayar/00000006-0000-4000-8000-000000000000/cancel \
  -H "Authorization: Bearer $REKBERPAY_API_KEY" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: bbbbbbb2-bbbb-4bbb-8bbb-bbbbbbbbbbbb" \
  -d '{}'
```

`200 OK`

```json
{
    "success": true
}
```

| Status | Code | When |
|--------|------|------|
| `403` | `FORBIDDEN` | The order belongs to someone else |
| `404` | `NOT_FOUND` | No order with this ID |
| `409` | `ALREADY_PAID` | The order is no longer `awaiting_payment` (paid, in review, or already cancelled). Read it again before you contact support |
| `409` | `PAYMENT_IN_PROGRESS` | A payment is still open |

---

## POST /v1/jasabayar/:id/pay

Starts a payment, the same way as for an escrow (see
[payments.md](payments.md#post-v1escrowsidpay)), with the same body
(`method`, `provider`, `channel`). The answer calls the order total
`order_amount` instead of `escrow_amount`. The buyer always bears the method
fee. A manual bank transfer must be paid to the exact `pay_total`.
Rate limit: 10 payment starts a minute per user.

```bash
curl -X POST https://api.rekberpay.com/v1/jasabayar/00000006-0000-4000-8000-000000000000/pay \
  -H "Authorization: Bearer $REKBERPAY_API_KEY" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: 77777772-7777-4777-8777-777777777777" \
  -d '{ "method": "qris" }'
```

`201 Created`

```json
{
    "success": true,
    "data": {
        "payment_link_id": "00000007-0000-4000-8000-000000000000",
        "gateway_order_id": "RBP-00000006-1791901398952-e6cc94f7",
        "method": "qris",
        "provider": "manual_qris",
        "qr_code_url": "https://api.rekberpay.com/uploads/escrow/example-qris.jpg",
        "expires_at": "2026-10-13T15:23:18.952Z",
        "amount": 158918,
        "order_amount": 157500,
        "surcharge": 1418,
        "payment_fee": 1418,
        "fee_bearer": "buyer",
        "seller_fee": 0
    }
}
```

Paying from the balance (`"method": "wallet"`) answers `201` with
`status: "paid"`, `order_amount`, `surcharge`, `total_amount` and
`new_balance` (no `amount` field in this case).

Errors match the escrow pay endpoint, with these differences: the order
answers `403 FORBIDDEN` when it belongs to someone else, `404 NOT_FOUND`,
`409 INVALID_STATE` when it is no longer `awaiting_payment`,
`409 INVALID_AMOUNT` when the order total is not valid, and `500 WALLET_ERROR`
when a balance payment fails unexpectedly. There is no buyer seat, so
`NOT_BUYER`, `COUNTERPARTY_SUSPENDED` and the `NONKYC_LIMIT_*` codes do not
apply.

---

## GET /v1/jasabayar/:id/payment-status

The latest payment attempt for the order. Same fields and statuses as the
[escrow payment status](payments.md#get-v1escrowsidpayment-status), with
`escrow_id: null`. Poll it the same way.

```bash
curl https://api.rekberpay.com/v1/jasabayar/00000006-0000-4000-8000-000000000000/payment-status \
  -H "Authorization: Bearer $REKBERPAY_API_KEY"
```

`200 OK`

```json
{
    "success": true,
    "data": {
        "id": "00000007-0000-4000-8000-000000000000",
        "escrow_id": null,
        "provider": "manual_qris",
        "method": "qris",
        "gateway_order_id": "RBP-00000006-1791901398952-e6cc94f7",
        "amount": "158918.00",
        "status": "pending",
        "qr_url": "https://api.rekberpay.com/uploads/escrow/example-qris.jpg",
        "va_number": null,
        "redirect_url": null,
        "expires_at": "2026-10-13T15:23:18.952Z",
        "created_at": "2026-10-13T14:23:18.952Z",
        "updated_at": "2026-10-13T14:23:18.952Z",
        "paid_at": null,
        "surcharge_idr": "1418.00",
        "surcharge_bearer": "buyer"
    }
}
```

| Status | Code | When |
|--------|------|------|
| `403` | `FORBIDDEN` | The order belongs to someone else |
| `404` | `NOT_FOUND` | No order with this ID |
| `404` | `NO_PAYMENT` | No payment started yet |

---

## POST /v1/jasabayar/:id/claim-payment

After paying with manual QRIS or bank transfer, the buyer reports it. The order
moves to `pending_review` until RekberPay confirms the money. Send `{}`.

```bash
curl -X POST https://api.rekberpay.com/v1/jasabayar/00000006-0000-4000-8000-000000000000/claim-payment \
  -H "Authorization: Bearer $REKBERPAY_API_KEY" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: 99999992-9999-4999-8999-999999999999" \
  -d '{}'
```

`200 OK`

```json
{
    "success": true,
    "data": {
        "status": "pending_review"
    }
}
```

| Status | Code | When |
|--------|------|------|
| `403` | `NOT_BUYER` | Only the buyer can claim |
| `403` | `EMAIL_NOT_VERIFIED` | Email not confirmed yet |
| `404` | `NOT_FOUND` | No order with this ID |
| `409` | `NO_MANUAL_PAYMENT` | The latest payment attempt is not a manual one that is still open |
| `409` | `INVALID_STATE` | The order is no longer `awaiting_payment` |
