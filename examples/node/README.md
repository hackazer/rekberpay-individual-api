# Node.js example

Node 18 or newer. No dependencies: only the built-in `fetch` and `node:crypto`.

| File | What it does |
|------|--------------|
| `sign.mjs` | Builds the canonical string and signs a Smart URL link |
| `sign.test.mjs` | Signs a fixed input with a fake secret and checks the known digest |
| `flow.mjs` | Signs a link, creates the escrow, starts a payment, polls it, then ships and confirms |

## Run it

```bash
npm test             # self-check of the signer
npm run dry-run      # prints every request, calls nothing
```

Without `REKBERPAY_API_KEY` the script always runs as a dry run, so it is safe in CI.

For a real run, set these and run `npm start`:

| Variable | Required | Meaning |
|----------|----------|---------|
| `REKBERPAY_API_KEY` | Yes | Personal API key of the **buyer**. The caller of `from-link` becomes the buyer |
| `LINK_SIGNING_SECRET` | Yes | Your partner link signing secret. Server side only |
| `SELLER_ID` | Yes | The seller's RekberPay user ID (UUID v4) |
| `SELLER_API_KEY` | No | The seller's key, used only to mark the escrow shipped |
| `REKBERPAY_API_BASE` | No | Default `https://api.rekberpay.com/v1` |
| `PAY_METHOD` | No | Default `qris`. Use a value from `supported_methods` |
| `AMOUNT` | No | Rupiah, 1000 to 500000000. Default `250000` |
| `POLL_SECONDS` | No | How long to poll the payment status. Default `120` |

A real run creates a real escrow and real payment instructions. Test with
small amounts and your own test accounts: the personal API has no sandbox mode.
With a manual method (static QRIS or bank transfer) the script waits for you to
pay and press Enter, then reports the transfer. RekberPay checks it before the
payment turns `paid`, so the script may stop before that. Run the polling again
later.
