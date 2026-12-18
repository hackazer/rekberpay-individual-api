# RekberPay personal API: docs and examples

RekberPay is an Indonesian escrow (rekber) service, and this personal API lets
your app create and follow escrows and Jasa Pembayaran orders for a RekberPay
user, including escrows started from signed Smart URL links.

- Website: https://rekberpay.com
- Enterprise (business workspaces, a separate API): https://enterprise.rekberpay.com/
- Full documentation: https://docs.rekberpay.com

This repo is a short guide with runnable examples. When something here and the
docs disagree, the docs win.

## What the API is for

- **Escrows (rekber).** A buyer pays, the payment partner holds the funds, the
  seller ships, the buyer confirms, and RekberPay forwards the release
  instruction so the seller gets paid. A refund instruction sends the money
  back to the buyer instead.
- **Smart URL links.** Your server signs a link with the seller, item, price and
  your order ID. The buyer opens or posts it and gets an escrow at the signed
  price. See [docs/smart-url-links.md](docs/smart-url-links.md).
- **Jasa Pembayaran.** Pay-on-behalf orders: RekberPay buys from a merchant for
  the buyer. See [docs/jasa-pembayaran.md](docs/jasa-pembayaran.md).
- **Payments.** Start a payment, show QRIS or transfer details, poll the status.
  See [docs/payments.md](docs/payments.md).
- **Public directory.** Look up members, their verification, status and ratings.
  See [docs/public-directory.md](docs/public-directory.md).

## Base URL

```text
https://api.rekberpay.com/v1
```

All requests and responses are JSON. Escrow and payment-status rows return
amounts as strings with two decimals, for example `"250000.00"`. The fee
estimate, the payment start answer and Jasa Pembayaran orders return plain
numbers. Each endpoint page shows which.

## Authentication

There are two credentials, for two different jobs.

### 1. Personal API key (bearer)

```http
Authorization: Bearer <your-api-key>
```

A key acts as the RekberPay user who made it, on every personal route. Keys
look like `rpk_` followed by 43 more characters. The user creates one in the
RekberPay dashboard. It is shown once. Creating a new key revokes every older
key at once, with no grace period, so switch your integration right away.
A password reset or change also revokes the key. Older keys without the `rpk_`
prefix keep working until they are rotated. Key calls do not need a CSRF
token. `GET /v1/auth/me/api-key` answers `has_key`, a masked preview in
`api_key`, `created_at` and `last_used_at`.

Workspace keys (`rpe_...`) belong to the Enterprise API and are refused here
with `401 WORKSPACE_KEY_ONLY`.

Docs: https://docs.rekberpay.com/authentication and https://docs.rekberpay.com/guides/api-keys

### 2. HMAC-signed links (Smart URL)

A link signing secret (`LINK_SIGNING_SECRET`) signs partner links. It never
leaves your server and is never sent to the API. The canonical string is:

1. the keys `amount, buyer, category, desc, expires, item, ref, seller, v`, in
   that order (it is alphabetical), leaving out empty ones;
2. each written as `key=encodeURIComponent(value)`;
3. joined with `&`.

Sign it with HMAC-SHA256, hex encode the result, and build
`https://rekberpay.com/?<canonical>&sig=<hex>`. `amount`, `seller`, `item`,
`expires` (at most 30 days ahead), `ref` and `v=1` are required. The buyer's
API key then posts `{ "link": "..." }` to `POST /v1/escrows/from-link`.

Watch the encoder: it must match JavaScript's `encodeURIComponent` exactly.
Python's `quote(v, safe="")` and PHP's `rawurlencode` escape `! ' ( ) *`,
which breaks the signature for names that use them. Full details and code:
[docs/smart-url-links.md](docs/smart-url-links.md).

## Testing: there is no sandbox for personal escrows

There is no separate test server and no sandbox flag for personal escrows or
Jasa Pembayaran orders. Every call to `https://api.rekberpay.com/v1` is real.
Test with small amounts and your own test accounts, and trigger the failure
cases on purpose (a changed `sig`, an expired link, a wrong body `amount`).
Ask developers@rekberpay.com for a link signing secret, and for the production
secret once your tests pass. The examples below have a dry-run mode that calls
nothing.

Sandbox mode exists only for Enterprise workspaces: https://enterprise.rekberpay.com/

Docs: https://docs.rekberpay.com/guides/testing

## Fees

The escrow fee is paid by the seller and taken out at release. The published
rate is 1% of the escrow amount with a Rp2.500 minimum, so anything up to
Rp250.000 pays Rp2.500. The rate is configured on the RekberPay server and can
change, and a seller's loyalty discount or fee voucher lowers it, so never
hard-code it. The live answer from
`GET /v1/escrows/fee-estimate?amount=...` is the authority (see
[docs/payments.md](docs/payments.md#get-v1escrowsfee-estimate)). Payment
method fees are separate and come back with each method and each payment.

## Idempotency

`Idempotency-Key: <uuid-v4>` is optional, but send it on every write (POST,
PUT, PATCH, DELETE) so a retry after a timeout never does the work twice.

- The key must be a real UUID v4, or you get `400 IDEMPOTENCY_KEY_INVALID`.
- It is scoped to your user, the method and the exact path. The same key on
  another escrow is a different operation.
- Keys are kept for 24 hours.
- A retry with the same key and the same body returns the first answer with the
  header `Idempotent-Replay: true`, and does nothing else.
- The same key with a different body: `422 IDEMPOTENCY_KEY_CONFLICT`.
- A retry while the first call is still running: `409 IDEMPOTENCY_KEY_IN_FLIGHT`.
  Wait a moment and retry with the same key.
- Only `2xx` answers are stored. After an error the key is freed, so a retry
  with the same key runs the call again.
- GET requests ignore the header.

Make one key per operation, store it with your order, and reuse it for every
retry of that operation. Two exceptions: creating an API key is not idempotent,
and a signed link that names a `buyer` is single use on its own (a repeat
answers `200` with the same escrow and `Partner-Link-Replay: true`).

Docs: https://docs.rekberpay.com/guides/idempotency

## Errors

Every error uses the same envelope. Branch on `error.code`, never on
`message`: messages can change and many are in Indonesian.

```json
{
    "success": false,
    "error": {
        "code": "SIG_MISMATCH",
        "message": "Signature verification failed."
    }
}
```

Validation errors (`INVALID_BODY`) add `error.details.fieldErrors`. Framework
errors (rate limits, a body over 1 MiB, an unexpected `500 INTERNAL_ERROR`) add
a top-level `requestId` to quote to support.

| Status | Common codes | Retry? |
|--------|--------------|--------|
| `400` | `INVALID_BODY`, `INVALID_QUERY`, `INVALID_TRANSITION`, `IDEMPOTENCY_KEY_INVALID` | No, fix the request |
| `401` | `UNAUTHORIZED`, `SESSION_EXPIRED`, `INVALID_TOKEN`, `WORKSPACE_KEY_ONLY` | No, fix the key |
| `402` | `INSUFFICIENT_BALANCE` | No |
| `403` | `FORBIDDEN`, `NOT_A_PARTY`, `NOT_BUYER`, `EMAIL_NOT_VERIFIED`, `ACCOUNT_INACTIVE`, `SUSPENDED` | No |
| `404` | `NOT_FOUND`, `ESCROW_NOT_FOUND`, `NO_PAYMENT` (not a failure) | No |
| `409` | `INVALID_STATE`, `PROFILE_INCOMPLETE`, `ACCOUNT_NOT_ACTIVE`, `COUNTERPARTY_SUSPENDED`, `PAYMENT_IN_PROGRESS`, `CONCURRENT_MODIFICATION`, `IDEMPOTENCY_KEY_IN_FLIGHT` | Read the resource again, then decide |
| `422` | `SIG_MISMATCH`, `LINK_EXPIRED`, `AMOUNT_MISMATCH`, `BUYER_MISMATCH`, `IDEMPOTENCY_KEY_CONFLICT` | No, fix the input |
| `429` | `RATE_LIMITED` | Yes, after `Retry-After` seconds |
| `429` | `LINK_USE_LIMITED`, `TOO_MANY_PAYMENT_LINKS`, `TOO_MANY_OPEN_PAYMENTS` | Later. These carry no `Retry-After`: wait a few minutes, or for open payments to finish or expire |
| `429` | `NONKYC_LIMIT_DAILY` | Not soon. The window is a rolling 24 hours, or the user completes KYC |
| `5xx` | `DB_ERROR`, `INTERNAL_ERROR`, `GATEWAY_ERROR`, `NO_GATEWAYS` | Yes, same `Idempotency-Key`, with backoff |

Accounts without KYC have limits per escrow, per 24 hours and in total. Those
refusals (`NONKYC_LIMIT_*`) also carry a top-level `limits` object, next to
`error`, with what the caller has left.

Docs: https://docs.rekberpay.com/reference/errors and https://docs.rekberpay.com/guides/errors-and-rate-limits

Send `Content-Type: application/json` only when the request has a JSON body. A
`DELETE` or `POST` with that header and an empty body is refused before your key
is even checked, with `400 FST_ERR_CTP_EMPTY_JSON_BODY`. The samples in this repo
already do this.

## Rate limits

| Budget | Limit |
|--------|-------|
| Calls with an API key or session | 300 a minute per user, across all routes and keys |
| Calls without credentials | 100 a minute per IP address |
| Creating escrows with `POST /v1/escrows` | 20 a minute per user, on top |
| Starting a payment | 10 a minute per user, on top |
| Public directory without a key | 30 (list) or 60 (profile, ratings) a minute per IP |

Answers carry `x-ratelimit-limit`, `x-ratelimit-remaining` and
`x-ratelimit-reset`. Over the limit you get `429` with `Retry-After` in seconds.

## Webhooks or polling

Personal escrows and Jasa Pembayaran orders do **not** send webhooks. Poll
instead:

- `GET /v1/escrows/:id/payment-status` or `GET /v1/jasabayar/:id/payment-status`
  every 5 seconds while a checkout is open. Keep going while `status` is
  `pending` or `awaiting_confirmation`, and stop at anything else (`paid`,
  `expired`, `failed`, `rejected`, `fraud`, `superseded`). Only `paid` means
  paid. `404 NO_PAYMENT` means nothing was started yet.
- `GET /v1/escrows/:id` for the escrow lifecycle after payment (`status` and
  `available_actions`).

Signed outbound webhooks exist only for Enterprise workspaces.

## Endpoint index

| Method | Path | Auth | Docs |
|--------|------|------|------|
| `POST` | `/v1/escrows/from-link` | Key (buyer) | [smart-url-links.md](docs/smart-url-links.md#post-v1escrowsfrom-link) |
| `POST` | `/v1/escrows` | Key | [escrows.md](docs/escrows.md#post-v1escrows) |
| `GET` | `/v1/escrows` | Key | [escrows.md](docs/escrows.md#get-v1escrows) |
| `GET` | `/v1/escrows/:id` | Key (party) | [escrows.md](docs/escrows.md#get-v1escrowsid) |
| `GET` | `/v1/escrows/:id/preview` | Optional | [escrows.md](docs/escrows.md#get-v1escrowsidpreview) |
| `POST` | `/v1/escrows/:id/send` | Key (seller) | [escrows.md](docs/escrows.md#post-v1escrowsidsend) |
| `POST` | `/v1/escrows/:id/confirm` | Key (buyer) | [escrows.md](docs/escrows.md#post-v1escrowsidconfirm) |
| `POST` | `/v1/escrows/:id/release` | Key (buyer) | [escrows.md](docs/escrows.md#post-v1escrowsidrelease) |
| `POST` | `/v1/escrows/:id/cancel` | Key (party) | [escrows.md](docs/escrows.md#post-v1escrowsidcancel) |
| `GET` | `/v1/gateways/available-methods` | Optional | [payments.md](docs/payments.md#get-v1gatewaysavailable-methods) |
| `GET` | `/v1/escrows/fee-estimate` | Key | [payments.md](docs/payments.md#get-v1escrowsfee-estimate) |
| `POST` | `/v1/escrows/:id/pay` | Key (buyer) | [payments.md](docs/payments.md#post-v1escrowsidpay) |
| `GET` | `/v1/escrows/:id/payment-status` | Key (party) | [payments.md](docs/payments.md#get-v1escrowsidpayment-status) |
| `POST` | `/v1/escrows/:id/claim-payment` | Key (buyer) | [payments.md](docs/payments.md#post-v1escrowsidclaim-payment) |
| `GET` | `/v1/jasabayar/config` | Key | [jasa-pembayaran.md](docs/jasa-pembayaran.md#get-v1jasabayarconfig) |
| `POST` | `/v1/jasabayar/quote` | Key | [jasa-pembayaran.md](docs/jasa-pembayaran.md#post-v1jasabayarquote) |
| `POST` | `/v1/jasabayar` | Key | [jasa-pembayaran.md](docs/jasa-pembayaran.md#post-v1jasabayar) |
| `GET` | `/v1/jasabayar` | Key | [jasa-pembayaran.md](docs/jasa-pembayaran.md#get-v1jasabayar) |
| `GET` | `/v1/jasabayar/:id` | Key | [jasa-pembayaran.md](docs/jasa-pembayaran.md#get-v1jasabayarid) |
| `POST` | `/v1/jasabayar/:id/cancel` | Key | [jasa-pembayaran.md](docs/jasa-pembayaran.md#post-v1jasabayaridcancel) |
| `POST` | `/v1/jasabayar/:id/pay` | Key | [jasa-pembayaran.md](docs/jasa-pembayaran.md#post-v1jasabayaridpay) |
| `GET` | `/v1/jasabayar/:id/payment-status` | Key | [jasa-pembayaran.md](docs/jasa-pembayaran.md#get-v1jasabayaridpayment-status) |
| `POST` | `/v1/jasabayar/:id/claim-payment` | Key | [jasa-pembayaran.md](docs/jasa-pembayaran.md#post-v1jasabayaridclaim-payment) |
| `GET` | `/v1/public/users` | None | [public-directory.md](docs/public-directory.md#get-v1publicusers) |
| `GET` | `/v1/public/users/:username` | None | [public-directory.md](docs/public-directory.md#get-v1publicusersusername) |
| `GET` | `/v1/public/users/:username/ratings` | None | [public-directory.md](docs/public-directory.md#get-v1publicusersusernameratings) |
| `GET` | `/v1/auth/me/api-key` | Key | Masked key preview. https://docs.rekberpay.com/reference/auth |

## Examples

- [examples/node](examples/node/README.md): Node 18+, no dependencies.
- [examples/python](examples/python/README.md): Python 3.9+, standard library only.
- [postman/rekberpay-individual.postman_collection.json](postman/rekberpay-individual.postman_collection.json):
  every endpoint above, with `{{baseUrl}}` and `{{apiKey}}` variables.

Both scripts run the same flow: sign a link, create the escrow, start a
payment, poll it, then ship and confirm. Without `REKBERPAY_API_KEY` they run
as a dry run and only print the requests, so they are safe in CI. A real run
also needs `LINK_SIGNING_SECRET` and `SELLER_ID`, plus `SELLER_API_KEY` to mark
the escrow shipped. The full list is in
[examples/node/README.md](examples/node/README.md#run-it).

```bash
node examples/node/sign.test.mjs
node examples/node/flow.mjs --dry-run
python3 examples/python/test_sign.py
python3 examples/python/flow.py --dry-run
```

Never commit a real API key or link signing secret. The values in this repo
are placeholders.

## License

The examples and docs in this repo are released under the [MIT License](LICENSE).
