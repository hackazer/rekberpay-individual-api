// End-to-end Smart URL flow against the RekberPay personal API.
//
//   node flow.mjs            real calls when REKBERPAY_API_KEY is set
//   node flow.mjs --dry-run  print every request, call nothing (default without a key)
//
// Steps: sign a link, create the escrow from it (the caller becomes the buyer),
// list payment methods, start a payment, poll the payment status, then the
// seller marks it shipped and the buyer confirms receipt, which releases it.
import { randomUUID } from 'node:crypto';
import { createInterface } from 'node:readline/promises';
import { buildSignedLink } from './sign.mjs';

const env = process.env;
const BASE = (env.REKBERPAY_API_BASE ?? 'https://api.rekberpay.com/v1').replace(/\/+$/, '');
const DRY_RUN = process.argv.includes('--dry-run') || !env.REKBERPAY_API_KEY;
const BUYER_KEY = env.REKBERPAY_API_KEY || (DRY_RUN ? '<buyer-api-key>' : '');
const SELLER_KEY = env.SELLER_API_KEY || (DRY_RUN ? '<seller-api-key>' : '');
const SECRET = env.LINK_SIGNING_SECRET ?? (DRY_RUN ? 'dry_run_secret_not_real' : '');
const SELLER_ID = env.SELLER_ID ?? (DRY_RUN ? '00000002-0000-4000-8000-000000000000' : '');
const METHOD = env.PAY_METHOD ?? 'qris';
const AMOUNT = Number(env.AMOUNT ?? 250000);
const POLL_SECONDS = Number(env.POLL_SECONDS ?? 120);

if (!SECRET || !SELLER_ID) {
    console.error('Set LINK_SIGNING_SECRET and SELLER_ID (or run with --dry-run).');
    process.exit(1);
}

// Canned answers for --dry-run, trimmed copies of the documented shapes.
const ESCROW_ID = '00000001-0000-4000-8000-000000000000';
const DRY = {
    'POST /escrows/from-link': { success: true, data: { id: ESCROW_ID, status: 'pending_payment', amount: `${AMOUNT}.00`, partner_ref: 'dry-run' } },
    'GET /gateways/available-methods': { success: true, data: [{ provider: 'manual_qris', supported_methods: ['qris'], is_manual: true }] },
    [`POST /escrows/${ESCROW_ID}/pay`]: { success: true, data: { payment_link_id: '00000003-0000-4000-8000-000000000000', method: 'qris', provider: 'manual_qris', qr_code_url: 'https://api.rekberpay.com/uploads/escrow/example.jpg', amount: AMOUNT, escrow_amount: AMOUNT, expires_at: '2026-12-18T05:00:00.000Z' } },
    [`POST /escrows/${ESCROW_ID}/claim-payment`]: { success: true, data: { id: ESCROW_ID, status: 'pending_review' } },
    [`GET /escrows/${ESCROW_ID}/payment-status`]: { success: true, data: { status: 'paid', amount: `${AMOUNT}.00` } },
    [`POST /escrows/${ESCROW_ID}/send`]: { success: true, data: { id: ESCROW_ID, status: 'sent' } },
    [`POST /escrows/${ESCROW_ID}/confirm`]: { success: true, data: { id: ESCROW_ID, status: 'released' } },
    [`GET /escrows/${ESCROW_ID}`]: { success: true, data: { id: ESCROW_ID, status: 'released', available_actions: [] } },
};

async function call(method, path, { key, body, idempotent = method !== 'GET' } = {}) {
    const headers = { Accept: 'application/json' };
    if (key) headers.Authorization = `Bearer ${key}`;
    if (body !== undefined) headers['Content-Type'] = 'application/json';
    if (idempotent) headers['Idempotency-Key'] = randomUUID(); // store it with your order to retry safely

    if (DRY_RUN) {
        const shown = { ...headers };
        // Never print a real key.
        if (key && !key.startsWith('<')) shown.Authorization = 'Bearer <redacted>';
        console.log(`\n> ${method} ${BASE}${path}`);
        console.log('  headers', JSON.stringify(shown));
        if (body !== undefined) console.log('  body   ', JSON.stringify(body));
        const canned = DRY[`${method} ${path}`];
        console.log('< (dry run) ', JSON.stringify(canned));
        return { status: 200, body: canned };
    }

    const res = await fetch(`${BASE}${path}`, {
        method,
        headers,
        body: body === undefined ? undefined : JSON.stringify(body),
    });
    const json = await res.json().catch(() => ({}));
    return { status: res.status, body: json };
}

function must(result, label) {
    if (result.body?.success) return result.body.data;
    const err = result.body?.error ?? {};
    throw new Error(`${label} failed: ${result.status} ${err.code ?? ''} ${err.message ?? ''}`.trim());
}

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function main() {
    console.log(DRY_RUN ? 'DRY RUN: no network calls.' : `Calling ${BASE}`);

    // 1. Sign the link on your server. The amount is signed, so the buyer cannot change it.
    const params = {
        seller: SELLER_ID,
        item: 'Jasa Logo Design',
        category: 'service',
        amount: AMOUNT,
        ref: `ORDER_${Date.now()}`,
        expires: Math.floor(Date.now() / 1000) + 7 * 24 * 60 * 60, // at most 30 days ahead
        v: 1,
    };
    const link = buildSignedLink(params, SECRET);
    console.log('\nsigned link', link);

    // 2. Create the escrow. The API key's user becomes the buyer.
    const escrow = must(await call('POST', '/escrows/from-link', { key: BUYER_KEY, body: { link } }), 'from-link');
    console.log('escrow', escrow.id, escrow.status);

    // 3. Payment methods (no auth needed), then start a payment as the buyer.
    const gateways = must(await call('GET', '/gateways/available-methods', { idempotent: false }), 'available-methods');
    const pay = must(await call('POST', `/escrows/${escrow.id}/pay`, { key: BUYER_KEY, body: { method: METHOD } }), 'pay');
    const toPay = pay.pay_total ?? pay.amount; // a manual bank transfer must be paid to the exact pay_total
    console.log(`pay Rp${toPay} via ${pay.method}`, pay.qr_code_url ?? pay.va_number ?? pay.payment_url ?? '');

    // Manual QRIS and bank transfer: after paying, the buyer reports it and RekberPay checks the transfer.
    const isManual = gateways.find((g) => g.provider === pay.provider)?.is_manual === true;
    if (isManual) {
        if (!DRY_RUN) {
            const rl = createInterface({ input: process.stdin, output: process.stdout });
            await rl.question('Pay it, then press Enter to report the transfer... ');
            rl.close();
        }
        must(await call('POST', `/escrows/${escrow.id}/claim-payment`, { key: BUYER_KEY, body: {} }), 'claim-payment');
    }

    // 4. Poll every 5 seconds. 404 NO_PAYMENT is not a failure. Stop on a final status.
    const deadline = Date.now() + POLL_SECONDS * 1000;
    let status = 'pending';
    while (Date.now() < deadline) {
        const r = await call('GET', `/escrows/${escrow.id}/payment-status`, { key: BUYER_KEY });
        if (r.body?.success) status = r.body.data.status;
        else if (r.body?.error?.code !== 'NO_PAYMENT') must(r, 'payment-status');
        console.log('payment status', status);
        if (['paid', 'failed', 'expired', 'rejected', 'fraud', 'superseded'].includes(status)) break;
        await sleep(5000);
    }
    if (status !== 'paid') {
        console.log('Not paid yet. Keep polling later, or start a new payment when it expired.');
        return;
    }

    // 5. The seller marks it shipped (needs the seller's own key).
    if (!SELLER_KEY) {
        console.log('Paid. Set SELLER_API_KEY to mark it shipped, or let the seller do it in RekberPay.');
        return;
    }
    must(await call('POST', `/escrows/${escrow.id}/send`, { key: SELLER_KEY, body: {} }), 'send');

    // 6. The buyer confirms receipt. This normally releases in the same call.
    const confirmed = must(await call('POST', `/escrows/${escrow.id}/confirm`, { key: BUYER_KEY, body: {} }), 'confirm');
    if (confirmed.status === 'received') {
        // Rare: left in `received`. Release it explicitly.
        must(await call('POST', `/escrows/${escrow.id}/release`, { key: BUYER_KEY, body: {} }), 'release');
    }
    const final = must(await call('GET', `/escrows/${escrow.id}`, { key: BUYER_KEY }), 'get escrow');
    console.log('\nfinal escrow status', final.status);
}

main().catch((err) => {
    console.error(err.message);
    process.exit(1);
});
