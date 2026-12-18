# Public directory

Read-only endpoints for the public member directory, profiles and published
ratings. No key needed, and all three allow any origin
(`Access-Control-Allow-Origin: *`), so a browser page can call them directly.
Answers are cached and can be up to 60 seconds old.

Full reference: https://docs.rekberpay.com/reference/public

| Method | Path | Rate limit without a key |
|--------|------|--------------------------|
| `GET` | [`/v1/public/users`](#get-v1publicusers) | 30 a minute per IP |
| `GET` | [`/v1/public/users/:username`](#get-v1publicusersusername) | 60 a minute per IP |
| `GET` | [`/v1/public/users/:username/ratings`](#get-v1publicusersusernameratings) | 60 a minute per IP |

With a personal API key, these per-IP limits are skipped and the shared budget
of 300 requests a minute per user applies instead.

## Account status

Every user object carries the account's status. Check it before you send
someone to deal with a member.

| Field | Meaning |
|-------|---------|
| `suspended` | RekberPay suspended the account |
| `fraud_flagged` | RekberPay suspended it for fraud or a scam |
| `fraud_flagged_at` | When it was flagged (ISO 8601), or `null` |
| `account_status` | `active`, `suspended` or `fraud_flagged` |

A suspended account keeps its public profile and ratings, with a warning, and
nobody can start a new rekber with it. `fraud_flagged` wins over `suspended`
in `account_status`.

---

## GET /v1/public/users

The directory. Suspended accounts are listed after every active one,
fraud-flagged ones last.

| Query | Meaning |
|-------|---------|
| `page` | 1 to 50. Default `1`. Narrow `search` to reach members past page 50 |
| `limit` | 1 to 50. Default `24` |
| `search` | Up to 32 characters, matched against username and name |
| `sort` | `top` (default), `new` or `verified`. `newest` is read as `new` |
| `verified` | `1` or `true` for verified users only, `0` or `false` for no filter |

```bash
curl "https://api.rekberpay.com/v1/public/users?search=budi.santoso&limit=5"
```

`200 OK`

```json
{
    "success": true,
    "data": {
        "users": [
            {
                "username": "budi.santoso",
                "full_name": "Budi Santoso",
                "is_verified": false,
                "joined_at": "2026-10-13T14:23:17.597Z",
                "total_escrows_completed": 0,
                "average_rating": null,
                "rating_count": 0,
                "suspended": false,
                "fraud_flagged": false,
                "fraud_flagged_at": null,
                "account_status": "active"
            }
        ],
        "page": 1,
        "limit": 5,
        "total": 1,
        "has_more": false,
        "capped": false
    }
}
```

`total` is a lower bound: the items so far plus one when there is a next page.
Page with `has_more`. `capped` is `true` on page 50 when more members match.

| Status | Code | When |
|--------|------|------|
| `400` | `INVALID_QUERY` | A query value is out of range or not allowed |
| `429` | `RATE_LIMITED` | Over the limit. Wait for `Retry-After` seconds |

---

## GET /v1/public/users/:username

A public profile: name, verification, completed escrows, average rating, linked
shops and the 20 latest published ratings. `username` is 1 to 32 characters of
`a-z`, `0-9`, `_` and `.`. Upper case is read as lower case, and anything else
answers `404 USER_NOT_FOUND`.

```bash
curl https://api.rekberpay.com/v1/public/users/budi.santoso
```

`200 OK`

```json
{
    "success": true,
    "data": {
        "username": "budi.santoso",
        "full_name": "Budi Santoso",
        "is_verified": true,
        "joined_at": "2026-10-13T14:23:17.597Z",
        "total_escrows_completed": 4,
        "average_rating": 5,
        "rating_count": 1,
        "social_instagram": null,
        "social_shopee": null,
        "social_tiktokshop": null,
        "suspended": false,
        "fraud_flagged": false,
        "fraud_flagged_at": null,
        "account_status": "active",
        "recent_ratings": [
            {
                "stars": 5,
                "review": "Barang sesuai, pengiriman cepat",
                "created_at": "2026-11-02T08:14:51.000Z",
                "rater_username": "sari.wulandari",
                "rater_is_verified": false,
                "ratee_role": "seller",
                "via_partner": null
            }
        ]
    }
}
```

Each rating has `stars`, `review`, `created_at`, `rater_username`,
`rater_is_verified`, `ratee_role` (`buyer` or `seller`) and `via_partner`.
The list endpoint and the profile work out `total_escrows_completed` and the
rating numbers separately, so they can differ for a while. For one member, trust
the profile.

| Status | Code | When |
|--------|------|------|
| `404` | `USER_NOT_FOUND` | No user with this username |
| `429` | `RATE_LIMITED` | Over the limit |

---

## GET /v1/public/users/:username/ratings

Published ratings the user received, newest first. A rating is published once
both sides have rated, or after 3 days, so a new rating can take a while to
appear. A member with too few completed escrows still shows as new: their
profile has `total_escrows_completed: 0` and no ratings, and this list is
empty with `total: 0`.

| Query | Meaning |
|-------|---------|
| `page` | 1 to 10,000. Default `1` |
| `limit` | 1 to 50. Default `20` |

```bash
curl "https://api.rekberpay.com/v1/public/users/budi.santoso/ratings?limit=5"
```

`200 OK`

```json
{
    "success": true,
    "data": {
        "page": 1,
        "limit": 5,
        "total": 1,
        "items": [
            {
                "stars": 5,
                "review": "Barang sesuai, pengiriman cepat",
                "created_at": "2026-11-02T08:14:51.000Z",
                "rater_username": "sari.wulandari",
                "rater_is_verified": false,
                "ratee_role": "seller",
                "via_partner": null
            }
        ]
    }
}
```

| Status | Code | When |
|--------|------|------|
| `400` | `INVALID_QUERY` | `page` or `limit` out of range |
| `404` | `USER_NOT_FOUND` | No user with this username |
| `429` | `RATE_LIMITED` | Over the limit |
