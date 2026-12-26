# Security and privacy

What protects people's data today, what does not, and the plan for QR codes that can be switched off everywhere.

## What the QR contains

The QR holds the name, blood group, contact names, phone numbers and helplines. They are encoded, **not
encrypted**: anyone who scans or photographs the QR can read them, even without this site. That is what lets
a scan work without a database. It also means nothing can take the details back from a printed QR.

## In place

| Area | Protection |
|---|---|
| Forged QR codes | Refused when `TOKEN_SECRET` is set and `ALLOW_UNSIGNED_TOKENS` is `false` |
| Deletion | The owner's delete code removes details, locations and photo files, and switches the QR off |
| Delete code | Random, shown only to the owner, stored as a hash, never in the QR |
| Rate limit | 20 writes per minute, per address and action. Scanning is never limited |
| Input | Indian numbers only, known blood groups, length limits, Google Maps links only |
| Photo files on this server | JPEG, PNG or WebP by content, 5 MB at most, names that cannot be guessed |
| Cloudinary links | Only `https` image links from the site's own account are shared |
| Browser | Content Security Policy, no framing, no referrer, camera and location only for this site |
| Logs | No names, coordinates or tokens in the app's own messages |
| Data files | Written completely or not at all; a damaged file is set aside, never overwritten |

## Known limits

1. **Vercel has no permanent storage.** Deletion cannot work there. The server answers 501, gives no delete
   code, and the page says so. It works on a host with a disk.
2. **`TOKEN_SECRET` is optional.** Without it anyone can make a QR that shows invented details on this site.
3. **`ALLOW_UNSIGNED_TOKENS=true` accepts forged QR codes too.** An old real QR and a forged one look the same.
4. **There are no accounts.** Whoever has the delete code is treated as the owner. A lost code cannot be
   replaced, and QR codes made before delete codes existed have none.
5. **Rate limits count per server process** and start again with it. On Vercel they are only a light brake.
6. **Unsigned Cloudinary uploads are open to anyone** who reads `config.js`. Limit the preset to images and one
   folder, and watch the usage. Photos there are not deleted by this app; remove them in the Media Library.
7. **Location reports and photos on this server are kept** until the owner deletes the QR.
8. The Content Security Policy still allows inline scripts, because the pages use them.
9. Web server access logs contain page addresses, and a scan address contains the token.

## Privacy law

India's Digital Personal Data Protection Act, 2023 applies to details like these. The app now tells people what
the QR contains and to ask their contacts first. Still open: a privacy notice with a contact person, a way for
the listed contacts to object, fixed retention periods, and a legal review. This is not legal advice.

## Plan: QR codes that can be switched off everywhere

**Status: design only, not built.** It needs a permanent database, which is the owner's decision.

A new QR would hold only a random number and a signature, with no personal details:

    /scan/v2.<128-bit random id>.<signature>

| Table | Columns |
|---|---|
| `qr_codes` | id hash, encrypted details, delete code hash, created, revoked |
| `legacy_qr` | fingerprint of an old token, first seen, revoked, replaced by |

1. **Prepare.** Add the database. Set `TOKEN_SECRET` and keep `ALLOW_UNSIGNED_TOKENS=true`. Nothing changes for
   printed QR codes.
2. **Issue v2.** New QR codes use the new form. Signed and unsigned old ones keep opening.
3. **Tell apart.** Show "details not verified" on unsigned QR codes, and still show the details.
4. **Replace.** Owners make a new QR from an old one, which marks the old one as replaced. Print the site
   address on cards so that owners can find this.
5. **Close.** Turn `ALLOW_UNSIGNED_TOKENS` off only after a published date, and only when almost no unsigned
   scans are left. Even then the page keeps the 112 button.

QR codes should **not expire by themselves**. An expired sticker on a helmet fails exactly when it is needed.
A yearly reminder to check the details is safer.

The cost of v2: a scan needs the database. If it is down, no details are shown, so it needs monitoring and
backups first. Old QR codes do not have this weakness.
