# QR code security

## New QR codes

- The QR holds only `v2.` and 22 random characters (128 bits, from Python's `secrets`). No name, number or blood group.
- The link is `https://SITE/scan#v2.…`. Browsers do not send the part after `#`, so the code reaches no access log.
  The page reads it and sends it in the body of `POST /api/scan` and the requests below that address.
- Registration answers with the picture itself (`qrImageUrl` is a `data:` address). The older `GET /api/qr/CODE` still works, but no page uses it.
- Links printed before that, `/scan/CODE`, keep working. Their code is in the address, so a scan of one still puts it into access logs.
- A public site without a database refuses registrations: the QR would have to hold the details.
- The database stores only a SHA-256 hash of the code, and of the owner's delete code. A stolen database does not contain usable codes.
- The server looks the code up. Unknown and malformed codes get 404, deleted ones 410.
- Deleting needs the delete code, which is not in the QR. It removes the details and switches the QR off in one transaction.
- Anyone who scans a QR that is on sees the details, without a login. That is its purpose.
- **There is no expiry date**, on purpose: a sticker must not stop working by itself before an accident.
- New codes do not depend on `TOKEN_SECRET`.

## Tested

| Check | Result |
|---|---|
| Valid, unknown, malformed, forged and deleted new codes | PASS |
| Very long code, SQL in the code | PASS, 404, nothing leaked |
| Another owner's delete code, wrong code, repeated deletion | PASS, refused, or answered as already done |
| 25 scans at once, and 10 during a deletion | PASS, never an error; deleted for everyone afterwards |
| Restored backup: a deleted QR stays deleted | PASS |
| 20 writes per minute, counted for all servers together | PASS |
| `#` links in Chrome with a local server: 144 requests and the access log do not contain the code | PASS |
| Missing and damaged codes after `#`; two codes one after the other in the same tab | PASS |
| New and older links and requests give the same answers, before and after deletion | PASS |
| `#` links on real phones, on Vercel, and in Vercel's logs | NOT TESTED |
| Older codes: unsigned, forged, wrongly signed, signed, on the list of known ones, switched off, deleted, malformed, 36 scans at once | PASS, as described in [LEGACY_QR_MIGRATION.md](LEGACY_QR_MIGRATION.md) |
| Expired codes | Does not apply |

Scanning is never rate limited: many helpers can share one mobile network address. Guessing a 128-bit code is not realistic.

## Open

**High: older QR codes can be forged** and hold readable personal data. They now open with a warning. Blocking forged ones
needs step 3 of the migration plan, which waits for approval.

`POST /api/scan` and the older `GET /api/users/CODE/public` answer `verified: false` for an older QR that nobody can confirm.
