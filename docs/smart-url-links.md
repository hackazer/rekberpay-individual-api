# Smart URL links (signed partner links)

A Smart URL is a link to `rekberpay.com` that carries a pre-filled escrow: the
seller, the item, the price and your order reference. You sign it on your
server with HMAC-SHA256. The buyer's API key (or session) then posts it to the
API, and the buyer gets a `pending_payment` escrow at the signed price.

Full docs: https://docs.rekberpay.com/authentication

## What you need

- A link signing secret from RekberPay, kept server side as `LINK_SIGNING_SECRET`.
  Ask for it at developers@rekberpay.com. It only signs links. It is never sent
  to the API.
- The seller's RekberPay user ID (a UUID v4).
- The buyer's personal API key. Whoever calls `POST /v1/escrows/from-link`
  becomes the buyer.

## Link parameters

Only these keys are read from the link. Anything else in the query string is
ignored and not signed.

| Key | Required | Meaning |
|-----|----------|---------|
| `amount` | Yes | Price in rupiah, plain digits from `1000` to `500000000`. No decimals, separators, sign or leading zero |
| `seller` | Yes | Seller's RekberPay user ID, UUID v4. Must exist, must not be the caller, and must not be suspended |
| `item` | Yes | Item or service name. HTML tags and control characters are stripped, then it is cut to 255 characters |
| `expires` | Yes | Unix time in seconds. In the future and at most 30 days away |
| `ref` | Yes | Your order ID, stored as `partner_ref`. Up to 64 characters |
| `v` | Yes | Signature version. Always `1` |
| `buyer` | No | The buyer's RekberPay user ID. If set, only that user can use the link, and only once |
| `category` | No | `goods` (default), `service` or `digital` |
| `desc` | No | Longer description, cleaned like `item` and cut to 1000 characters |
| `sig` | Yes | The hex HMAC-SHA256 signature (upper or lower case). Not part of the canonical string |

## The canonical string

1. Take the keys above (not `sig`) in this exact order:
   `amount, buyer, category, desc, expires, item, ref, seller, v`.
   It is alphabetical.
2. Drop any key whose value is empty or missing.
3. Write each one as `key=encodeURIComponent(value)` and join them with `&`.
4. HMAC-SHA256 the string with `LINK_SIGNING_SECRET` and hex encode it.

The link is `https://rekberpay.com/?<canonical string>&sig=<hex>`. The host must
be `rekberpay.com` or a partner host RekberPay has enabled for you.

The API does not compare your query string byte for byte. It reads the link,
URL-decodes each value, and builds the canonical string again from those
values. So what you sign must be the values themselves. One trap: when the
link is read, a literal `+` in the query string turns into a space. If you
build the link from the canonical string above, spaces are already `%20` and
a real `+` is `%2B`, so this never bites.

Example canonical string:

```text
amount=250000&category=service&expires=1798761600&item=Jasa%20Logo%20Design&ref=ORDER_12345&seller=00000002-0000-4000-8000-000000000000&v=1
```

The encoding must match JavaScript's `encodeURIComponent` byte for byte. It
leaves `A-Z a-z 0-9 - _ . ! ~ * ' ( )` as they are and percent-encodes
everything else as UTF-8. Python's `quote(v, safe="")` and PHP's
`rawurlencode` both escape `! ' ( ) *`, so a name like `Kaos (L)!` fails with
`SIG_MISMATCH` unless you correct for it. See
[examples/python/sign.py](../examples/python/sign.py).

Avoid a literal `%` in `item` and `desc`. The API decodes these two values once
more after reading the link, so `Diskon 50%` is refused with
`400 INVALID_ENCODING`.

### Node.js

```js
import { createHmac } from 'node:crypto';

const ALLOWED = ['amount', 'buyer', 'category', 'desc', 'expires', 'item', 'ref', 'seller', 'v'];

function canonicalString(params) {
    return ALLOWED
        .filter((k) => params[k] !== undefined && params[k] !== null && String(params[k]) !== '')
        .map((k) => `${k}=${encodeURIComponent(String(params[k]))}`)
        .join('&');
}

const params = {
    seller: '00000002-0000-4000-8000-000000000000',
    item: 'Jasa Logo Design',
    category: 'service',
    amount: 250000,
    ref: 'ORDER_12345',
    expires: Math.floor(Date.now() / 1000) + 7 * 24 * 60 * 60,
    v: 1,
};
const canonical = canonicalString(params);
const sig = createHmac('sha256', process.env.LINK_SIGNING_SECRET).update(canonical).digest('hex');
const link = `https://rekberpay.com/?${canonical}&sig=${sig}`;
```

### Python

```python
import hashlib, hmac, os, time
from urllib.parse import quote

ALLOWED = ["amount", "buyer", "category", "desc", "expires", "item", "ref", "seller", "v"]
JS_SAFE = "-_.!~*'()"  # what encodeURIComponent leaves unescaped

def canonical_string(params):
    return "&".join(
        f"{k}={quote(str(params[k]), safe=JS_SAFE)}"
        for k in ALLOWED
        if params.get(k) is not None and str(params[k]) != ""
    )

params = {
    "seller": "00000002-0000-4000-8000-000000000000",
    "item": "Jasa Logo Design",
    "category": "service",
    "amount": 250000,
    "ref": "ORDER_12345",
    "expires": int(time.time()) + 7 * 24 * 60 * 60,
    "v": 1,
}
canonical = canonical_string(params)
sig = hmac.new(os.environ["LINK_SIGNING_SECRET"].encode(), canonical.encode(), hashlib.sha256).hexdigest()
link = f"https://rekberpay.com/?{canonical}&sig={sig}"
```

The same signers live in [examples/node/sign.mjs](../examples/node/sign.mjs) and
[examples/python/sign.py](../examples/python/sign.py), and each is checked
against a fixed digest by
[examples/node/sign.test.mjs](../examples/node/sign.test.mjs) and
[examples/python/test_sign.py](../examples/python/test_sign.py).

## POST /v1/escrows/from-link

Creates an escrow from a signed link. The caller becomes the buyer, the seller
comes from the signed `seller`, and the amount is always the signed `amount`.

- **Auth:** personal API key (`Authorization: Bearer <api-key>`) or a session
  with `X-CSRF-Token`.
- **Who can call:** the buyer. The account needs a confirmed email and a
  complete profile (name, WhatsApp number, accepted Terms).
- **Headers:** `Content-Type: application/json`, and `Idempotency-Key` (UUID v4)
  so a retry never creates a second escrow.
- **Rate limit:** the shared budget of 300 calls a minute per user, plus the
  catalogue link limit below. The 20 a minute limit of `POST /v1/escrows` does
  not apply here.

### Body

| Field | Type | Required | Meaning |
|-------|------|----------|---------|
| `link` | string | Yes | The signed link |
| `amount` | integer | No | An echo of the signed amount. If you send it, it must equal the signed `amount` or you get `422 AMOUNT_MISMATCH` |

### Request

```bash
curl -X POST https://api.rekberpay.com/v1/escrows/from-link \
  -H "Authorization: Bearer $REKBERPAY_API_KEY" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: 55555552-5555-4555-8555-555555555555" \
  -d '{
    "link": "https://rekberpay.com/?amount=22500000&category=goods&expires=1798761600&item=iPhone%2015%20Pro%20256GB&ref=MARKETPLACE_98765&seller=00000002-0000-4000-8000-000000000000&v=1&sig=<hex-signature>"
  }'
```

### Response

`201 Created`

```json
{
    "success": true,
    "data": {
        "id": "00000001-0000-4000-8000-000000000000",
        "buyer_id": "00000003-0000-4000-8000-000000000000",
        "seller_id": "00000002-0000-4000-8000-000000000000",
        "item_name": "iPhone 15 Pro 256GB",
        "amount": "22500000.00",
        "description": "",
        "category": "goods",
        "status": "pending_payment",
        "partner_ref": "MARKETPLACE_98765",
        "partner_sig_version": 1,
        "paid_at": null,
        "released_at": null,
        "created_at": "2026-10-13T03:21:40.087Z",
        "updated_at": "2026-10-13T03:21:40.087Z"
    }
}
```

Trimmed. The full escrow object is in [escrows.md](escrows.md#get-v1escrowsid).
`amount` comes back as a string with two decimals. Store `id` against your
order. The API does not return a checkout URL: the hosted checkout is
`https://rekberpay.com/escrow/<id>/pay`, or drive the payment yourself with
[payments.md](payments.md).

### Sending the same link twice

- **Link with `buyer` (single use).** The first call creates the escrow. Any
  later call by that buyer, with or without an `Idempotency-Key`, creates
  nothing and answers `200 OK` with the same escrow and the header
  `Partner-Link-Replay: true`. Treat `200` and `201` the same. Anyone else
  gets `422 BUYER_MISMATCH`. Use a new `ref` for every order.
- **Link without `buyer` (catalogue link).** Any signed-in buyer can use it,
  and each call creates a new escrow. One buyer can create at most 3 escrows
  from one link (same `seller` and `ref`) every 10 minutes, then gets
  `429 LINK_USE_LIMITED`.
- A retry with the same `Idempotency-Key` and body returns the stored answer
  with `Idempotent-Replay: true` in both cases.

### Errors

| Status | Code | When |
|--------|------|------|
| `400` | `INVALID_BODY` | `link` missing or not a URL, or a body `amount` that is not an integer from 1,000 to 500,000,000 |
| `400` | `SIGNATURE_REQUIRED` | The link has partner parameters but no `sig` |
| `400` | `INVALID_ENCODING` | `item` or `desc` has broken percent-encoding |
| `422` | `HOST_NOT_ALLOWED` | The link host is not allowed |
| `422` | `UNSUPPORTED_SIG_VERSION` | `v` is not `1` |
| `422` | `SIG_INCOMPLETE` | `amount`, `ref`, `expires` or `v` is missing |
| `422` | `INVALID_EXPIRES`, `LINK_EXPIRED`, `EXPIRES_TOO_FAR` | `expires` is not a unix time, is in the past, or is more than 30 days away |
| `422` | `SIG_MISMATCH` | The signature does not match |
| `422` | `INVALID_REF` | `ref` is longer than 64 characters |
| `422` | `INVALID_AMOUNT` | The signed `amount` is not plain digits from 1000 to 500000000 |
| `422` | `AMOUNT_MISMATCH` | The body `amount` differs from the signed one |
| `422` | `INVALID_SELLER`, `SELLER_NOT_FOUND`, `SELLER_IS_BUYER` | `seller` is not a UUID v4, does not exist, or is the caller |
| `422` | `BUYER_MISMATCH` | The link names a `buyer` who is not the caller |
| `422` | `INVALID_CATEGORY`, `INVALID_ITEM` | `category` is not allowed, or `item` is empty |
| `409` | `LINK_ALREADY_USED` | A single-use link was used and its escrow no longer exists |
| `409` | `COUNTERPARTY_SUSPENDED` | The seller's account is suspended or closing |
| `409` | `PROFILE_INCOMPLETE` | The caller has no name or WhatsApp number yet, or has not accepted the Terms |
| `409` | `ACCOUNT_NOT_ACTIVE` | The caller's or the seller's account is no longer active |
| `403` | `EMAIL_NOT_VERIFIED` | The caller has not confirmed their email |
| `429` | `LINK_USE_LIMITED` | 3 escrows from this catalogue link in 10 minutes |
| `400`, `403`, `429` | `NONKYC_LIMIT_AMOUNT`, `NONKYC_LIMIT_LIFETIME`, `NONKYC_LIMIT_DAILY` | The caller has no KYC and is over a limit |
| `403` | `NONKYC_LIMIT_COUNTERPARTY` | The seller cannot take this escrow because of their own limits |
| `500` | `DB_ERROR` | Not created. Retry with the same `Idempotency-Key` |
| `503` | `LINK_SIGNING_NOT_CONFIGURED` | Link signing is not available right now |

Plus the shared auth errors listed in the [README](../README.md#errors).

## Testing your signer

There is no sandbox for personal escrows. Use small amounts and your own test
accounts, and check these on purpose:

| Try this | Expect |
|----------|--------|
| Change one character of `sig` | `422 SIG_MISMATCH` |
| `expires` in the past, or more than 30 days ahead | `422 LINK_EXPIRED`, `422 EXPIRES_TOO_FAR` |
| A signed `amount` of `999` | `422 INVALID_AMOUNT` |
| A body `amount` different from the signed one | `422 AMOUNT_MISMATCH` |
| An item name with `(`, `)` or `!` | `201`, if your encoder matches `encodeURIComponent` |

When your tests pass, email developers@rekberpay.com for the production secret
and run one small real transaction first.
