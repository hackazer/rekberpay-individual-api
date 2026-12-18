// Self-check: node examples/node/sign.test.mjs
// The expected digest was produced by the RekberPay API's own signing code
// (packages/shared linkSignature.ts, run on the link as the server parses it)
// and cross-checked with `openssl dgst -sha256 -hmac`.
import assert from 'node:assert/strict';
import { buildSignedLink, canonicalString, signParams } from './sign.mjs';

const SECRET = 'test_secret_do_not_use';
const PARAMS = {
    seller: '00000002-0000-4000-8000-000000000000',
    item: "Kaos 'Edisi' (L)! café",
    desc: 'Ukuran L, warna hitam',
    category: 'goods',
    expires: 1798761600,
    ref: 'ORDER_12345',
    amount: 250000,
    v: 1,
};
const EXPECTED_CANONICAL =
    'amount=250000&category=goods&desc=Ukuran%20L%2C%20warna%20hitam&expires=1798761600' +
    "&item=Kaos%20'Edisi'%20(L)!%20caf%C3%A9&ref=ORDER_12345" +
    '&seller=00000002-0000-4000-8000-000000000000&v=1';
const EXPECTED_SIG = '57050010e4ceabcdc1996f1eed96468d958be63d4c7e498940e117880277d6df';

assert.equal(canonicalString(PARAMS), EXPECTED_CANONICAL);
assert.equal(signParams(PARAMS, SECRET), EXPECTED_SIG);
assert.ok(buildSignedLink(PARAMS, SECRET).endsWith(`&sig=${EXPECTED_SIG}`));
// Empty values are left out of the canonical string.
assert.equal(canonicalString({ ...PARAMS, buyer: '' }), EXPECTED_CANONICAL);
console.log('ok', EXPECTED_SIG);
