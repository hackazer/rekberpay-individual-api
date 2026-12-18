"""Self-check: python3 examples/python/test_sign.py

The expected digest was produced by the RekberPay API's own signing code
(packages/shared linkSignature.ts, run on the link as the server parses it)
and cross-checked with `openssl dgst -sha256 -hmac`.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sign import build_signed_link, canonical_string, sign_params  # noqa: E402

SECRET = "test_secret_do_not_use"
PARAMS = {
    "seller": "00000002-0000-4000-8000-000000000000",
    "item": "Kaos 'Edisi' (L)! café",
    "desc": "Ukuran L, warna hitam",
    "category": "goods",
    "expires": 1798761600,
    "ref": "ORDER_12345",
    "amount": 250000,
    "v": 1,
}
EXPECTED_CANONICAL = (
    "amount=250000&category=goods&desc=Ukuran%20L%2C%20warna%20hitam&expires=1798761600"
    "&item=Kaos%20'Edisi'%20(L)!%20caf%C3%A9&ref=ORDER_12345"
    "&seller=00000002-0000-4000-8000-000000000000&v=1"
)
EXPECTED_SIG = "57050010e4ceabcdc1996f1eed96468d958be63d4c7e498940e117880277d6df"

assert canonical_string(PARAMS) == EXPECTED_CANONICAL, canonical_string(PARAMS)
assert sign_params(PARAMS, SECRET) == EXPECTED_SIG, sign_params(PARAMS, SECRET)
assert build_signed_link(PARAMS, SECRET).endswith("&sig=" + EXPECTED_SIG)
# Empty values are left out of the canonical string.
assert canonical_string({**PARAMS, "buyer": ""}) == EXPECTED_CANONICAL
print("ok", EXPECTED_SIG)
