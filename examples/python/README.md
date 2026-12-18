# Python example

Python 3.9 or newer, standard library only (`urllib`, `hmac`, `hashlib`).

| File | What it does |
|------|--------------|
| `sign.py` | Builds the canonical string and signs a Smart URL link |
| `test_sign.py` | Signs a fixed input with a fake secret and checks the known digest |
| `flow.py` | Signs a link, creates the escrow, starts a payment, polls it, then ships and confirms |

## Run it

```bash
python3 test_sign.py        # self-check of the signer
python3 flow.py --dry-run   # prints every request, calls nothing
```

Without `REKBERPAY_API_KEY` the script always runs as a dry run, so it is safe in CI.

The environment variables are the same as in the [Node example](../node/README.md#run-it).

## One thing to watch

The canonical string uses JavaScript's `encodeURIComponent`, which leaves
`! ' ( ) * ~` unescaped. Python's `quote(value, safe="")` escapes them, so an
item name like `Kaos (L)!` would get a signature the API rejects with
`422 SIG_MISMATCH`. `sign.py` passes `safe="-_.!~*'()"` to match. Do the same
in your own code. In PHP, `rawurlencode` has the same problem: put
`! ' ( ) *` back after encoding.
