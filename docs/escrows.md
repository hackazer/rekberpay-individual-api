# Escrows

An escrow (rekber) protects one deal between a buyer and a seller. The buyer
pays, the payment partner holds the funds, the seller ships, and when the buyer
confirms receipt RekberPay tells the payment partner to release the money to
the seller (amount minus the RekberPay fee). If something goes wrong, a
dispute or a refund instruction sends it back to the buyer instead.

Full reference: https://docs.rekberpay.com/reference/escrows

All endpoints here take a personal API key (`Authorization: Bearer <api-key>`).
Every write accepts `Idempotency-Key` (UUID v4). See the
[README](../README.md#idempotency).

## Status flow

```text
pending_payment --(automatic payment)--------------> paid -> sent -> received -> released
       |  \--(manual transfer, claim-payment)-> pending_review -^
       +-> cancelled

paid, sent, received -> disputed -> released / refunded / hold
paid, sent           -> refunded   (cancel by agreement of both parties)
hold                 -> released / refunded
```

| Status | Meaning |
|--------|---------|
| `pending_payment` | Created, waiting for the buyer to pay |
| `pending_review` | The buyer reported a manual transfer. RekberPay is checking it |
| `paid` | Paid. The payment partner holds the funds and the seller can ship |
| `sent` | The seller marked it shipped |
| `received` | The buyer confirmed. Normally released in the same call |
| `released` | The seller was paid, amount minus the fee |
| `disputed` | A party opened a dispute. RekberPay decides |
| `hold` | RekberPay put the disputed escrow on hold. It ends as `released` or `refunded` |
| `refunded` | RekberPay told the payment partner to send the money back to the buyer |
| `cancelled` | Cancelled before payment. Final |

Who does what: the seller sends from `paid`, the buyer confirms from `sent`,
either party cancels from `pending_payment`. `GET /v1/escrows/:id` returns
`available_actions` for the caller, so you never have to guess. The values are
`pay`, `cancel`, `send`, `receive`, `release`, `dispute` and
`cancel_by_agreement`. `pay` means "start a payment" with
[`POST /v1/escrows/:id/pay`](payments.md#post-v1escrowsidpay), and `receive`
is the [`confirm`](#post-v1escrowsidconfirm) endpoint. The list is empty in
`pending_review` and in final states.

## Endpoints

| Method | Path | Who |
|--------|------|-----|
| `POST` | [`/v1/escrows`](#post-v1escrows) | Buyer or seller |
| `POST` | `/v1/escrows/from-link` | Buyer. See [smart-url-links.md](smart-url-links.md) |
| `GET` | [`/v1/escrows`](#get-v1escrows) | Any signed-in user |
| `GET` | [`/v1/escrows/:id`](#get-v1escrowsid) | Buyer or seller |
| `GET` | [`/v1/escrows/:id/preview`](#get-v1escrowsidpreview) | Anyone |
| `POST` | [`/v1/escrows/:id/send`](#post-v1escrowsidsend) | Seller |
| `POST` | [`/v1/escrows/:id/confirm`](#post-v1escrowsidconfirm) | Buyer |
| `POST` | [`/v1/escrows/:id/release`](#post-v1escrowsidrelease) | Buyer |
| `POST` | [`/v1/escrows/:id/cancel`](#post-v1escrowsidcancel) | Buyer or seller |

Paying for an escrow is in [payments.md](payments.md).

---

## POST /v1/escrows

Creates an escrow with you on one side. The other seat stays open until
someone joins with the `join_code` or the escrow link. If you pass
`counterparty_email` or `counterparty_username`, RekberPay also emails them an
invite.

- **Who can call:** any user with a confirmed email and a complete profile.
- **Headers:** `Content-Type: application/json`, `Idempotency-Key`.
- **Rate limit:** 20 escrows a minute per user, on top of the shared 300 a minute.

| Field | Type | Required | Meaning |
|-------|------|----------|---------|
| `role` | string | Yes | `buyer` or `seller`: your side |
| `item_name` | string | Yes | 1 to 255 characters, no `<`, `>` or `"` |
| `amount` | integer | Yes | Whole rupiah, 1,000 to 500,000,000 |
| `category` | string | No | `goods` (default), `service` or `digital` |
| `description` | string | No | Up to 3,000 characters |
| `counterparty_email` | string | No | Email of the other side, for the invite |
| `counterparty_username` | string | No | Username of the other side, up to 100 characters. Ignored when `counterparty_email` is given |
| `source_url` | string | No | Link to the listing, `http://` or `https://`, up to 2,048 characters |
| `source_screenshot_url`, `attachment_url` | string | No | A file you uploaded to RekberPay first, by its upload URL. Not covered in this repo |
| `deadline_at` | string | No | ISO 8601 with offset. Shown only, RekberPay does not act on it |

```bash
curl -X POST https://api.rekberpay.com/v1/escrows \
  -H "Authorization: Bearer $REKBERPAY_API_KEY" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: 22222220-2222-4222-8222-222222222222" \
  -d '{
    "role": "seller",
    "item_name": "Kamera Fujifilm X-T30 bekas",
    "amount": 250000,
    "category": "goods",
    "description": "Body only, shutter count 8.000, lengkap dengan dus."
  }'
```

`201 Created` (trimmed)

```json
{
    "success": true,
    "data": {
        "id": "00000001-0000-4000-8000-000000000000",
        "buyer_id": null,
        "seller_id": "00000002-0000-4000-8000-000000000000",
        "item_name": "Kamera Fujifilm X-T30 bekas",
        "amount": "250000.00",
        "description": "Body only, shutter count 8.000, lengkap dengan dus.",
        "category": "goods",
        "status": "pending_payment",
        "counterparty_email": null,
        "counterparty_username": null,
        "partner_ref": null,
        "created_at": "2026-10-13T14:23:18.305Z",
        "updated_at": "2026-10-13T14:23:18.305Z",
        "join_code": "RBP-B91XXZY0"
    }
}
```

| Status | Code | When |
|--------|------|------|
| `400` | `INVALID_BODY` | A field failed validation, the counterparty username does not exist, or the counterparty account is suspended. `error.details.fieldErrors` names the field |
| `400` | `SELF_COUNTERPARTY` | The counterparty email or username is your own |
| `400` | `NONKYC_LIMIT_AMOUNT` | No KYC yet and the amount is above the per-escrow limit |
| `403` | `EMAIL_NOT_VERIFIED` | Email not confirmed yet |
| `403` | `NONKYC_LIMIT_LIFETIME` | No KYC yet and this would pass the lifetime total |
| `409` | `PROFILE_INCOMPLETE` | No name or WhatsApp number yet, or Terms not accepted |
| `409` | `ACCOUNT_NOT_ACTIVE` | Your account is not active |
| `429` | `NONKYC_LIMIT_DAILY` | No KYC yet and too many escrows in 24 hours |
| `500` | `DB_ERROR` | Not created. Retry with the same `Idempotency-Key` |

The `NONKYC_LIMIT_*` answers also carry a top-level `limits` object with what
the caller has left. RekberPay sets the limits and can change them, so read
them from that object instead of hard-coding numbers. An unpaid escrow counts
toward the total until it is cancelled. See
https://docs.rekberpay.com/reference/escrows#limits-for-accounts-without-kyc.

---

## GET /v1/escrows

Escrows where you are the buyer or the seller, newest first.

| Query | Meaning |
|-------|---------|
| `status` | Only this status, for example `paid` |
| `active` | `1` for escrows still in progress. Wins over `status` |
| `q` | Search on ID prefix, item name and category. Up to 60 characters |
| `fields` | `summary` for a lighter list: `id`, `item_name`, `amount`, `status`, `created_at`, the party IDs and `user_role`. Its `pagination.total` stops counting at 100 and adds `total_capped` |
| `page` | Default `1` |
| `limit` | 1 to 50. Default `20` |

```bash
curl "https://api.rekberpay.com/v1/escrows?active=1&limit=20" \
  -H "Authorization: Bearer $REKBERPAY_API_KEY"
```

`200 OK` (trimmed: each item carries the same columns as the create answer)

```json
{
    "success": true,
    "data": [
        {
            "id": "00000001-0000-4000-8000-000000000000",
            "buyer_id": "00000003-0000-4000-8000-000000000000",
            "seller_id": "00000002-0000-4000-8000-000000000000",
            "item_name": "Jasa desain logo toko",
            "amount": "300000.00",
            "category": "service",
            "status": "paid",
            "created_at": "2026-10-13T14:23:18.794Z",
            "updated_at": "2026-10-13T14:23:18.823Z",
            "dispute_resolution": null,
            "user_role": "buyer"
        }
    ],
    "pagination": {
        "page": 1,
        "limit": 20,
        "total": 1,
        "total_pages": 1
    }
}
```

---

## GET /v1/escrows/:id

The full state of one escrow. Use `status` for the lifecycle and
`available_actions` for what the caller can do next.

```bash
curl https://api.rekberpay.com/v1/escrows/00000001-0000-4000-8000-000000000000 \
  -H "Authorization: Bearer $REKBERPAY_API_KEY"
```

`200 OK` (trimmed)

```json
{
    "success": true,
    "data": {
        "id": "00000001-0000-4000-8000-000000000000",
        "buyer_id": "00000003-0000-4000-8000-000000000000",
        "seller_id": "00000002-0000-4000-8000-000000000000",
        "item_name": "Kamera Fujifilm X-T30 bekas",
        "amount": "250000.00",
        "category": "goods",
        "status": "sent",
        "paid_at": "2026-10-13T14:23:18.363Z",
        "released_at": null,
        "tracking_courier": "jne",
        "tracking_number": "CGK0123456789",
        "buyer_username": "rina.wijaya",
        "seller_username": "budi.santoso",
        "join_code": "RBP-B91XXZY0",
        "auto_completion": {
            "kind": "auto_release_after_delivery",
            "at": null,
            "pendingEvent": true
        },
        "user_role": "buyer",
        "available_actions": ["receive", "dispute", "cancel_by_agreement"],
        "payment_amount": 252250,
        "payment_provider": "manual_qris",
        "payment_method": "qris",
        "payment_surcharge": 2250
    }
}
```

| Field | Meaning |
|-------|---------|
| `user_role` | Your side, `buyer` or `seller` |
| `available_actions` | What you can do next, from the list in [Status flow](#status-flow) |
| `auto_completion` | The next automatic step: `kind`, `at` (ISO time or `null`) and `pendingEvent`. `kind` is `none`, `auto_refund_unshipped`, `auto_release_after_delivery` (waits for the courier to report delivery, so `at` is `null` and `pendingEvent` is `true`), `auto_release_delivered`, `auto_release_no_tracking` or `auto_release_digital` |
| `payment_amount`, `payment_provider`, `payment_method`, `payment_surcharge` | From the latest payment attempt, as numbers. Without one, the first three are left out and `payment_surcharge` is `0` |
| `tracking` | Courier, AWB and the official tracking link, or `null` |
| `join_code` | The code the other side can join with. Parties only |
| `buyer_email`, `seller_email` | Only your own email is filled |

| Status | Code | When |
|--------|------|------|
| `403` | `FORBIDDEN` | You are not a party |
| `404` | `NOT_FOUND` | No escrow with this ID |

---

## GET /v1/escrows/:id/preview

A small public view for share links. Works without auth. With a key it also
tells you whether you are a party, and fills in your own name and email.
User IDs are never returned. A key that is invalid or revoked still gets
`401 INVALID_TOKEN`, so leave the header out rather than send a bad one.
Rate limit: the shared budget (100 a minute per IP without a key, 300 a minute
per user with one).

```bash
curl https://api.rekberpay.com/v1/escrows/00000001-0000-4000-8000-000000000000/preview
```

`200 OK` (trimmed)

```json
{
    "success": true,
    "data": {
        "id": "00000001-0000-4000-8000-000000000000",
        "item_name": "iPhone 15 Pro 256GB",
        "description": "",
        "amount": "22500000.00",
        "status": "pending_payment",
        "category": "goods",
        "has_buyer": true,
        "has_seller": true,
        "is_party": false,
        "buyer_username": "rina.wijaya",
        "seller_username": "budi.santoso",
        "buyer_account_status": "active",
        "seller_account_status": "active",
        "created_at": "2026-10-13T03:21:40.087Z"
    }
}
```

| Status | Code | When |
|--------|------|------|
| `404` | `NOT_FOUND` | No escrow with this ID |

---

## POST /v1/escrows/:id/send

The seller marks the item as sent, from `paid`. For physical goods you can add
the courier and tracking number (resi) here.

| Field | Type | Required | Meaning |
|-------|------|----------|---------|
| `courier` | string | No | Courier slug, for example `jne`. Needs `tracking_number` |
| `tracking_number` | string | No | AWB, 3 to 64 characters. Needs `courier` |
| `custom_delivery_days` | integer | No | Expected transit days for goods with a courier that cannot be tracked. Required in that case, refused for a trackable courier and for `service` or `digital` |
| `tracking_phone_last5` | string | No | Last 5 digits of the sender's or receiver's phone, digits only. Kept for `jne` only, which asks for them to track |

```bash
curl -X POST https://api.rekberpay.com/v1/escrows/00000001-0000-4000-8000-000000000000/send \
  -H "Authorization: Bearer $SELLER_API_KEY" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: 33333330-3333-4333-8333-333333333333" \
  -d '{ "courier": "jne", "tracking_number": "CGK0123456789" }'
```

`200 OK` returns the escrow with `"status": "sent"` and a `shipping` object:

```json
{
    "success": true,
    "data": {
        "id": "00000001-0000-4000-8000-000000000000",
        "status": "sent",
        "auto_release_at": null,
        "user_role": "seller",
        "available_actions": ["dispute", "cancel_by_agreement"],
        "shipping": {
            "mode": "tracked",
            "courier": "jne",
            "tracking_number": "CGK0123456789",
            "custom_delivery_days": null,
            "auto_release_hours": null
        }
    }
}
```

`shipping.mode` is `tracked`, `estimate`, `none` or `digital`.
`auto_release_hours` is `null` while the release timer waits for the courier
to report delivery. The status is checked first, so a call from the wrong
status gets `INVALID_TRANSITION` before any shipping field is looked at.

| Status | Code | When |
|--------|------|------|
| `400` | `UNKNOWN_COURIER` | Not a known courier slug |
| `400` | `TRACKING_INCOMPLETE` | `courier` and `tracking_number` must come together |
| `400` | `INVALID_TRACKING_NUMBER` | The AWB is not 3 to 64 characters |
| `400` | `CUSTOM_DAYS_REQUIRED`, `CUSTOM_DAYS_NOT_APPLICABLE`, `CUSTOM_DAYS_OUT_OF_RANGE`, `CUSTOM_DELIVERY_DISABLED` | Transit days missing, not allowed, out of range (`error.details.max_days` gives the limit), or switched off |
| `400` | `INVALID_PHONE_LAST5` | `tracking_phone_last5` is not exactly 5 digits |
| `409` | `AWB_IN_USE`, `AWB_PREDATES_PAYMENT` | The AWB is on another live escrow, or was recorded before payment |
| `400` | `INVALID_TRANSITION` | Not allowed from this status for your side |
| `403` | `NOT_A_PARTY` | You are not the buyer or the seller |
| `404` | `NOT_FOUND` | No escrow with this ID |
| `409` | `CONCURRENT_MODIFICATION` | The escrow changed during the call. Read it again |

---

## POST /v1/escrows/:id/confirm

The buyer confirms the item arrived, from `sent`. The escrow moves to
`received` and, in the same call, to `released`: RekberPay instructs the
payment partner to pay the seller the amount minus the fee. Confirming again
is safe: an escrow already `received` or `released` answers `200 OK` with its
current state. Send `{}` as the body.

```bash
curl -X POST https://api.rekberpay.com/v1/escrows/00000001-0000-4000-8000-000000000000/confirm \
  -H "Authorization: Bearer $REKBERPAY_API_KEY" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: 44444440-4444-4444-8444-444444444444" \
  -d '{}'
```

`200 OK` (trimmed)

```json
{
    "success": true,
    "data": {
        "id": "00000001-0000-4000-8000-000000000000",
        "status": "released",
        "paid_at": "2026-10-13T14:23:18.363Z",
        "released_at": "2026-10-13T14:23:18.000Z",
        "user_role": "buyer",
        "available_actions": []
    }
}
```

In rare cases the answer stays at `received` because RekberPay acted on the
escrow at the same moment. Read it again, and call `release` if it is still
`received`.

| Status | Code | When |
|--------|------|------|
| `400` | `INVALID_TRANSITION` | Not allowed from this status for your side |
| `403` | `NOT_A_PARTY` | You are not the buyer or the seller |
| `404` | `NOT_FOUND` | No escrow with this ID |
| `409` | `CONCURRENT_MODIFICATION` | The escrow changed during the call. Read it again |

---

## POST /v1/escrows/:id/release

Releases an escrow that was left in `received`. You normally do not need it,
because `confirm` releases in the same call. Buyer only. Send `{}`.

```bash
curl -X POST https://api.rekberpay.com/v1/escrows/00000001-0000-4000-8000-000000000000/release \
  -H "Authorization: Bearer $REKBERPAY_API_KEY" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: 55555550-5555-4555-8555-555555555555" \
  -d '{}'
```

On success it returns the escrow with `"status": "released"`. On an escrow
that is already released:

`400 Bad Request`

```json
{
    "success": false,
    "error": {
        "code": "INVALID_TRANSITION",
        "message": "Aksi \"release\" tidak valid dari status \"released\" sebagai buyer"
    }
}
```

Errors are the same as for `confirm`.

---

## POST /v1/escrows/:id/cancel

Cancels an escrow before anything was paid, from `pending_payment`. Either
party can call it. While a payment is still open it is refused with
`PAYMENT_IN_PROGRESS`. An escrow in `pending_review` cannot be cancelled. Once
the escrow is paid, both parties can agree to cancel (`cancel_by_agreement`,
which refunds the buyer, through `POST /v1/escrows/:id/cancel-request` and
`.../cancel-request/accept`), or either can open a dispute. Both are on the
official reference. Send `{}`.

```bash
curl -X POST https://api.rekberpay.com/v1/escrows/00000001-0000-4000-8000-000000000000/cancel \
  -H "Authorization: Bearer $REKBERPAY_API_KEY" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: 66666660-6666-4666-8666-666666666666" \
  -d '{}'
```

`200 OK` returns the escrow with `"status": "cancelled"` and `cancelled_at` set.

| Status | Code | When |
|--------|------|------|
| `400` | `INVALID_TRANSITION` | Not allowed from this status for your side |
| `403` | `NOT_A_PARTY` | You are not the buyer or the seller |
| `404` | `NOT_FOUND` | No escrow with this ID |
| `409` | `PAYMENT_IN_PROGRESS` | A payment is still open. Wait until it completes or expires |
| `409` | `CONCURRENT_MODIFICATION` | The escrow changed during the call. Read it again |

## Not covered here

Joining an open seat, tracking, extending the auto-release timer, cancel by
agreement after payment, chat, ratings and disputes are documented at
https://docs.rekberpay.com/reference/escrows and
https://docs.rekberpay.com/reference/disputes.
