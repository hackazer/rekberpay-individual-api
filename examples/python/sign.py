"""Smart URL (partner link) signing, version 1.

Same algorithm as the RekberPay API verifier: allowlisted keys in this fixed
alphabetical order, empty values dropped, `key=encodeURIComponent(value)`
joined with `&`, then HMAC-SHA256 with your link signing secret, hex encoded.
"""
import hashlib
import hmac
from urllib.parse import quote

ALLOWED_PARAMS = ["amount", "buyer", "category", "desc", "expires", "item", "ref", "seller", "v"]

# JavaScript's encodeURIComponent leaves these unescaped: A-Z a-z 0-9 - _ . ! ~ * ' ( )
# quote() with safe="" would escape ! * ' ( ) and break the signature.
_JS_SAFE = "-_.!~*'()"


def encode_uri_component(value) -> str:
    return quote(str(value), safe=_JS_SAFE)


def canonical_string(params: dict) -> str:
    return "&".join(
        f"{k}={encode_uri_component(params[k])}"
        for k in ALLOWED_PARAMS
        if params.get(k) is not None and str(params[k]) != ""
    )


def sign_params(params: dict, secret: str) -> str:
    if not secret:
        raise ValueError("sign_params: empty secret")
    return hmac.new(secret.encode(), canonical_string(params).encode(), hashlib.sha256).hexdigest()


def build_signed_link(params: dict, secret: str, host: str = "rekberpay.com") -> str:
    """The link you POST to /v1/escrows/from-link."""
    return f"https://{host}/?{canonical_string(params)}&sig={sign_params(params, secret)}"
