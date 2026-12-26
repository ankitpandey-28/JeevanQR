# Security and privacy

What protects people's data today, what does not, and the plan for QR codes that can be switched off everywhere.

## What the QR contains

**QR codes made with PostgreSQL** hold only a random code. The details come from the database, so deleting them there
really stops the QR. Anyone who scans a QR that is on can still read the details: that is its purpose, and no login is
asked of a rescuer.

**Older QR codes, and those made without a database,** hold the name, blood group, contacts and phone numbers. They are
encoded, **not encrypted**: anyone who has the QR can read them without this site, even after it was switched off.
The only remedy is to destroy the printed QR and make a new one.

## In place

| Area | Protection |
|---|---|
| Forged QR codes | Refused when `TOKEN_SECRET` is set and `ALLOW_UNSIGNED_TOKENS` is `false` |
| Deletion | The owner's delete code removes details, locations and known photos, and switches the QR off, in one transaction |
| Database | Holds only hashes of QR and delete codes. SSL required. Errors never contain personal data |
| Photo deletion | A photo is linked to a QR only with Cloudinary's own signature, so nobody can delete another person's photo |
| Delete code | Random, shown only to the owner, stored as a hash, never in the QR |
| Rate limit | 20 writes per minute, per address and action, counted for all servers together with PostgreSQL. Scanning is never limited |
| Input | Indian numbers only, known blood groups, length limits, Google Maps links only |
| Photo files on this server | JPEG, PNG or WebP by content, 5 MB at most, names that cannot be guessed |
| Accident photos | With the Cloudinary secret and PostgreSQL: signed upload of one JPEG, shown only through this site for 7 days, and the link stops at once when the QR is deleted |
| Consent | Unticked box, and the accepted notice version is stored |
| Cloudinary links | Only `https` image links from the site's own account are shared |
| Browser | Content Security Policy, no framing, no referrer, camera and location only for this site |
| Logs | No names, coordinates or tokens in the app's own messages |
| Data files | Written completely or not at all; a damaged file is set aside, never overwritten |

## Known limits

1. **Without `DATABASE_URL`, Vercel stores nothing.** Deletion answers 501 there, and the page says so.
2. **A new QR needs the database.** If it is down, the page shows 112 and tries again, but no details.
3. **An old QR opens during an outage without checking whether it was deleted.** See
   [DATABASE_ARCHITECTURE.md](DATABASE_ARCHITECTURE.md).
4. **Old unsigned QR codes can be forged** while `TOKEN_SECRET` is empty or `ALLOW_UNSIGNED_TOKENS=true`. New ones cannot.
   Imported old ones are recognised by the database, also with `ALLOW_UNSIGNED_TOKENS=false`.
5. **Old QR codes without a delete code** can be switched off only by the operator: `python manage.py revoke LINK`.
   Check first that the person asking is the owner.
6. **There are no accounts.** Whoever has the delete code is treated as the owner. A lost code cannot be replaced.
7. **Some photos have public links that do not end,** if the secret is not set, the QR is an old one that is not in the
   database, or the protected upload fails: then the photo goes out with a public link, and the page says so.
   **Some photos are not deleted:** those taken before this version, those whose record did not reach the server, all
   of them if the Cloudinary secret is not set, and copies in WhatsApp or in Cloudinary's own backups.
8. **Database backups** keep deleted data until they expire.
9. **The database host can read the details.** They are encrypted on its disks, not by this app.
10. **Unsigned Cloudinary uploads are open to anyone** who reads `config.js`. Limit the preset to images and one folder.
11. **Location reports are kept** until the owner deletes the QR, or you run `python manage.py forget-locations`.
12. The Content Security Policy still allows inline scripts, because the pages use them.
13. Web server access logs contain page addresses, and a scan address contains the QR's code.

## Privacy law

See [PRIVACY.md](PRIVACY.md). Still open: the contact person in the notice, a way for the listed contacts to object,
retention periods, and a legal review.

## Moving printed QR codes to the new kind

1. **Now.** Every new QR is the new kind. All old ones keep opening. Keep `ALLOW_UNSIGNED_TOKENS=true` if any were
   printed, and import the JSON data if there is any.
2. **Replace.** Ask owners to make a new QR, destroy the old one, and switch it off with its delete code.
3. **Close.** Turn `ALLOW_UNSIGNED_TOKENS` off only after a date that was announced well ahead. Even then the page keeps
   the 112 button.
