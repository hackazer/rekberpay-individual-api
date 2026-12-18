// Smart URL (partner link) signing, version 1.
// Same algorithm as the RekberPay API verifier: allowlisted keys in this
// fixed alphabetical order, empty values dropped, `key=encodeURIComponent(value)`
// joined with `&`, then HMAC-SHA256 with your link signing secret, hex encoded.
import { createHmac } from 'node:crypto';

export const ALLOWED_PARAMS = ['amount', 'buyer', 'category', 'desc', 'expires', 'item', 'ref', 'seller', 'v'];

export function canonicalString(params) {
    return ALLOWED_PARAMS
        .filter((k) => params[k] !== undefined && params[k] !== null && String(params[k]) !== '')
        .map((k) => `${k}=${encodeURIComponent(String(params[k]))}`)
        .join('&');
}

export function signParams(params, secret) {
    if (!secret) throw new Error('signParams: empty secret');
    return createHmac('sha256', secret).update(canonicalString(params)).digest('hex');
}

// The link you POST to /v1/escrows/from-link. Only rekberpay.com (or a partner
// host RekberPay enabled for you) is accepted as the host.
export function buildSignedLink(params, secret, host = 'rekberpay.com') {
    return `https://${host}/?${canonicalString(params)}&sig=${signParams(params, secret)}`;
}
