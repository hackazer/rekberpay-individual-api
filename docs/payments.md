# Payments

The buyer can pay on the hosted checkout at
`https://rekberpay.com/escrow/<id>/pay`, or your app can drive the same steps:
list the methods, start a payment, show the QRIS or transfer details, and poll
the status. The money goes to the payment partner, which holds it until
RekberPay forwards a release or refund instruction.

Full reference: https://docs.rekberpay.com/reference/payments
Guide with polling code: https://docs.rekberpay.com/guides/payments-and-status

| Method | Path | Auth |
|--------|------|------|
| `GET` | [`/v1/gateways/available-methods`](#get-v1gatewaysavailable-methods) | Optional |
| `GET` | [`/v1/escrows/fee-estimate`](#get-v1escrowsfee-estimate) | API key |
| `POST` | [`/v1/escrows/:id/pay`](#post-v1escrowsidpay) | API key, buyer |
| `GET` | [`/v1/escrows/:id/payment-status`](#get-v1escrowsidpayment-status) | API key, buyer or seller |
| `POST` | [`/v1/escrows/:id/claim-payment`](#post-v1escrowsidclaim-payment) | API key, buyer |

There are no payment webhooks for personal escrows. Poll `payment-status`.

---

## GET /v1/gateways/available-methods

The payment methods that are switched on right now. Changes show up within
seconds, so cache it for a minute at most. No auth needed. With a key, a manual
QRIS image comes back as a URL signed for you. A key that is invalid or revoked
still gets `401 INVALID_TOKEN`.

| Query | Meaning |
|-------|---------|
| `amount` | Optional. Whole rupiah before the method fee. Adds `surcharge`, `payment_fee`, `fee_bearer`, `seller_fee` and `payer_total` to each method, and hides methods that cannot take this amount. Anything that is not a positive whole number is ignored |
| `kind` | `escrow` (default) or `jasabayar`. Pass `jasabayar` with the order `total` when paying an order |

```bash
curl "https://api.rekberpay.com/v1/gateways/available-methods?amount=250000"
```

`200 OK` (trimmed to two methods; the live list can hold more)

```json
{
    "success": true,
    "data": [
        {
            "provider": "manual_qris",
            "display_name": "QRIS",
            "supported_methods": ["qris"],
            "is_manual": true,
            "is_wallet": false,
            "fee_percent": 0.9,
            "fee_fixed": 0,
            "fee_mode": "flat",
            "fee_tier_threshold_idr": 0,
            "fee_below_fixed_idr": 0,
            "fee_below_percent": 0,
            "fee_above_percent": 0,
            "surcharge": 2250,
            "payment_fee": 2250,
            "fee_bearer": "buyer",
            "seller_fee": 0,
            "payer_total": 252250
        },
        {
            "provider": "bank_transfer_manual",
            "display_name": "Bank Transfer (Manual)",
            "supported_methods": ["bank_transfer"],
            "is_manual": true,
            "is_wallet": false,
            "fee_percent": 0,
            "fee_fixed": 2000,
            "fee_mode": "flat",
            "fee_tier_threshold_idr": 0,
            "fee_below_fixed_idr": 0,
            "fee_below_percent": 0,
            "fee_above_percent": 0,
            "config": {
                "bank_name": "Bank BCA",
                "account_number": "0000000000",
                "account_holder": "PT. INOVASI KSATRIA INDONESIA"
            },
            "surcharge": 2000,
            "payment_fee": 2000,
            "fee_bearer": "buyer",
            "seller_fee": 0,
            "payer_total": 252000
        }
    ]
}
```

`supported_methods` are the values you pass as `method` when you start a
payment. RekberPay sets the fee per payment method and can change it, so the
fee figures in these examples are only samples. Read the real fee from this
answer (best with the `amount` quote) and from the pay answer. `is_manual: true` means RekberPay checks the transfer by hand, so the
buyer must call `claim-payment` after paying. With `fee_mode: "tiered"`,
amounts below `fee_tier_threshold_idr` pay `fee_below_fixed_idr` plus
`fee_below_percent` percent, and amounts from it pay `fee_above_percent`
percent. Other fields can appear: `va_channels` and
`default_va_channel` for virtual accounts, `cstore_channels` for store payment
codes, `min_amount` and `max_amount` for the balance, and a `config` object
with the bank account or QRIS image of a manual method (the account number
above is a placeholder). Prefer the `amount`
quote over computing a fee from these yourself.

---

## GET /v1/escrows/fee-estimate

What the seller receives for an amount, before any escrow exists. The caller is
priced as the seller, so their loyalty discount and an unused fee voucher show
up here (the voucher is not used up by this call). Use it instead of computing
the fee yourself.

The published escrow fee is 1% with a Rp2.500 minimum, paid by the seller at
release. The rate is configured on the server and RekberPay can change it at
any time, so this answer is the authority. Treat the figures below as an
example and always read the live answer. `fee` is never more than `gross`.

```bash
curl "https://api.rekberpay.com/v1/escrows/fee-estimate?amount=250000" \
  -H "Authorization: Bearer $REKBERPAY_API_KEY"
```

`200 OK`

```json
{
    "success": true,
    "data": {
        "gross": 250000,
        "fee": 2500,
        "net": 247500,
        "manual_payment_fee": 0,
        "fee_type": "percentage",
        "fee_value": 1,
        "fee_before_discount": 2500,
        "loyalty_discount_percent": 0,
        "loyalty_discount_idr": 0,
        "voucher_code": null,
        "voucher_discount_idr": 0
    }
}
```

`fee` is what is charged after discounts. `fee_before_discount`,
`loyalty_discount_idr` and `voucher_discount_idr` explain the difference.
`manual_payment_fee` is always `0` here: it only applies to a real payment.

| Status | Code | When |
|--------|------|------|
| `400` | `INVALID_AMOUNT` | `amount` is missing, not a whole number, or outside 1,000 to 500,000,000 |

---

## POST /v1/escrows/:id/pay

Starts a payment with the chosen method and returns what to show the buyer.

- **Who can call:** the buyer, with a confirmed email and a complete profile,
  while the escrow is `pending_payment`. If the buyer seat is empty, the caller
  takes it first. The seller can never pay.
- **Headers:** `Content-Type: application/json`, `Idempotency-Key`.
- **Rate limit:** 10 payment starts a minute per user, on top of the shared 300.

| Field | Type | Required | Meaning |
|-------|------|----------|---------|
| `method` | string | Yes | A value from `supported_methods`, for example `qris` or `bank_transfer`, or `wallet` to pay from the RekberPay balance when that is on |
| `provider` | string | No | A specific `provider` from the methods list. Without it RekberPay picks an automatic method first, then a manual one |
| `channel` | string | No | The bank for a virtual account (from `va_channels`), or the store for `cstore` (from `cstore_channels`, required there). Not allowed with `wallet` |

```bash
curl -X POST https://api.rekberpay.com/v1/escrows/00000001-0000-4000-8000-000000000000/pay \
  -H "Authorization: Bearer $REKBERPAY_API_KEY" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: 66666660-6666-4666-8666-666666666666" \
  -d '{ "method": "qris" }'
```

`201 Created`

```json
{
    "success": true,
    "data": {
        "payment_link_id": "00000004-0000-4000-8000-000000000000",
        "gateway_order_id": "RBP-00000001-1791901398340-ba720621",
        "method": "qris",
        "provider": "manual_qris",
        "qr_code_url": "https://api.rekberpay.com/uploads/escrow/example-qris.jpg",
        "expires_at": "2026-10-13T15:23:18.340Z",
        "amount": 252250,
        "escrow_amount": 250000,
        "surcharge": 2250,
        "payment_fee": 2250,
        "fee_bearer": "buyer",
        "seller_fee": 0
    }
}
```

`amount` is what the buyer pays (`escrow_amount` plus `surcharge`).
`payment_fee` is the method fee whoever pays it, `fee_bearer` says who
(`buyer` or `seller`), and `seller_fee` is the part taken from the seller at
release.

A manual bank transfer returns the account in `va_number` and `va_bank`, plus
`pay_total` and `unique_code`. The buyer must transfer exactly `pay_total`
(`amount` plus a unique code of Rp1 to Rp999), not `amount`. The rule is the
same for any method: whenever `pay_total` is in the answer, show and ask for
`pay_total`.

```json
{
    "success": true,
    "data": {
        "payment_link_id": "00000005-0000-4000-8000-000000000000",
        "gateway_order_id": "RBP-00000001-1791901512007-4f3c2a19",
        "method": "bank_transfer",
        "provider": "bank_transfer_manual",
        "va_number": "0000000000",
        "va_bank": "bank_mandiri",
        "expires_at": "2026-11-10T03:12:44.000Z",
        "amount": 252000,
        "escrow_amount": 250000,
        "surcharge": 2000,
        "payment_fee": 2000,
        "fee_bearer": "buyer",
        "seller_fee": 0,
        "pay_total": 252347,
        "unique_code": 347
    }
}
```

More on this: https://docs.rekberpay.com/guides/manual-bank-unique-code

Fields that do not apply to the method are left out. Other methods can return
`payment_url`, `deep_link_url` or `qr_expires_at` (when the QR stops being
scannable). A store payment code (`cstore`) also returns the store in
`va_bank`, plus `payment_name` and `store_fee`. Picking the same open manual
method again answers `200 OK` with the same payment and `"resumed": true`.
When `expires_at` passes, start a new payment with a new `Idempotency-Key`.

Paying from the balance (`"method": "wallet"`) settles at once. It answers
`201` with `status: "paid"`, `amount`, `escrow_amount`, `surcharge` and
`new_balance`, and no polling is needed.

| Status | Code | When |
|--------|------|------|
| `400` | `MISSING_METHOD` | No `method` |
| `400` | `UNSUPPORTED_METHOD` | No enabled method matches, or the named `provider` is not available |
| `400` | `INVALID_CHANNEL` | Bad or missing `channel`, or a `channel` sent with `wallet` |
| `400` | `AMOUNT_OUT_OF_RANGE` | The total is outside what this method takes |
| `400` | `WALLET_DISABLED`, `BELOW_MIN_AMOUNT`, `ABOVE_MAX_AMOUNT` | Balance payments are off, or the amount is outside the balance limits |
| `402` | `INSUFFICIENT_BALANCE` | The balance does not cover the total |
| `403` | `NOT_BUYER` | You are the seller, or someone else holds the buyer seat |
| `403` | `EMAIL_NOT_VERIFIED` | Email not confirmed yet |
| `400`, `403`, `429` | `NONKYC_LIMIT_AMOUNT`, `NONKYC_LIMIT_LIFETIME`, `NONKYC_LIMIT_DAILY` | Taking an empty buyer seat would put you over a limit for accounts without KYC |
| `403` | `NONKYC_LIMIT_SELLER_AT_PAYMENT` | The seller of a signed-link escrow has no room left in their limit |
| `404` | `ESCROW_NOT_FOUND` | No escrow with this ID |
| `409` | `INVALID_STATE` | The escrow is not waiting for payment |
| `409` | `ESCROW_ALREADY_PAID` | An earlier payment turned out to be paid already |
| `409` | `PAYMENT_IN_PROGRESS` | An earlier QRIS could not be cancelled yet |
| `409` | `PROFILE_INCOMPLETE`, `ACCOUNT_NOT_ACTIVE`, `COUNTERPARTY_SUSPENDED` | Profile not complete, an account is not active, or the seller is suspended |
| `429` | `TOO_MANY_PAYMENT_LINKS`, `TOO_MANY_OPEN_PAYMENTS` | Too many open payments on this escrow, or for you |
| `500` | `WALLET_PAYMENT_FAILED` | The balance payment failed. Nothing was charged |
| `502` | `GATEWAY_ERROR` | The payment partner refused the charge. Try again or pick another method |
| `503` | `NO_GATEWAYS`, `ADAPTER_NOT_LOADED`, `GATEWAY_MISCONFIGURED`, `UNIQUE_CODE_BUSY` | Not available right now. Try again later or pick another method |

---

## GET /v1/escrows/:id/payment-status

The latest payment attempt for the escrow. Either party can read it. Poll it
every 5 seconds while the checkout is open, and stop once `status` is no
longer `pending` or `awaiting_confirmation`. For an automatic method, give up
and show a "payment pending" message after about two minutes. A manual
transfer can sit in `awaiting_confirmation` much longer while RekberPay checks
it, so poll that more slowly.

```bash
curl https://api.rekberpay.com/v1/escrows/00000001-0000-4000-8000-000000000000/payment-status \
  -H "Authorization: Bearer $REKBERPAY_API_KEY"
```

`200 OK`

```json
{
    "success": true,
    "data": {
        "id": "00000004-0000-4000-8000-000000000000",
        "escrow_id": "00000001-0000-4000-8000-000000000000",
        "provider": "manual_qris",
        "method": "qris",
        "gateway_order_id": "RBP-00000001-1791901398340-ba720621",
        "amount": "252250.00",
        "status": "paid",
        "qr_url": "https://api.rekberpay.com/uploads/escrow/example-qris.jpg",
        "va_number": null,
        "redirect_url": null,
        "expires_at": "2026-10-13T15:23:18.340Z",
        "created_at": "2026-10-13T14:23:18.340Z",
        "updated_at": "2026-10-13T14:23:18.364Z",
        "paid_at": "2026-10-13T14:23:18.364Z",
        "surcharge_idr": "2250.00",
        "surcharge_bearer": "buyer"
    }
}
```

`status` is one of `pending`, `awaiting_confirmation` (a manual transfer was
reported and RekberPay is checking it), `paid`, `expired`, `failed`,
`rejected` or `fraud` (refused after a manual check) or `superseded` (another
attempt replaced this one). Only `paid` means paid. Treat any unknown value as
not paid. `amount` and `surcharge_idr` are strings here. A manual bank
transfer also carries `pay_total` and `unique_code`, so a reloaded checkout
can show them again.

| Status | Code | When |
|--------|------|------|
| `403` | `FORBIDDEN` | You are not a party |
| `404` | `ESCROW_NOT_FOUND` | No escrow with this ID |
| `404` | `NO_PAYMENT` | No payment started yet. Not a failure, keep polling |

When the payment is `paid`, the escrow itself moves to `paid`. Read it with
`GET /v1/escrows/:id` for the lifecycle from there.

---

## POST /v1/escrows/:id/claim-payment

The buyer's "I have paid" step for manual QRIS and bank transfer. The escrow
moves from `pending_payment` to `pending_review`, and the payment to
`awaiting_confirmation`, while RekberPay checks the transfer. No money moves
in this call. Send `{}`.

```bash
curl -X POST https://api.rekberpay.com/v1/escrows/00000001-0000-4000-8000-000000000000/claim-payment \
  -H "Authorization: Bearer $REKBERPAY_API_KEY" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: 88888880-8888-4888-8888-888888888888" \
  -d '{}'
```

`200 OK` returns the escrow with `"status": "pending_review"` and
`"user_role": "buyer"`.

| Status | Code | When |
|--------|------|------|
| `403` | `NOT_BUYER` | Only the buyer can claim. An empty buyer seat refuses everyone, so start the payment first |
| `403` | `EMAIL_NOT_VERIFIED` | Email not confirmed yet |
| `403` | `NONKYC_LIMIT_SELLER_AT_PAYMENT` | The seller of a signed-link escrow has no room left |
| `404` | `ESCROW_NOT_FOUND` | No escrow with this ID |
| `409` | `NO_MANUAL_PAYMENT` | The latest payment attempt is not a manual one that is still open |
| `409` | `INVALID_STATE` | The escrow is no longer `pending_payment` |
