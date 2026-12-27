# Security and privacy

What protects people's data today, and what does not.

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
| HTTPS | Vercel sends a two-year rule for the site and its subdomains; other servers get a two-year rule from the app |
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
7. **A photo can have a public link that does not end,** if it cannot be protected and the helper agrees to that. Until then it is
   not sent. See [CLOUDINARY_SECURITY.md](CLOUDINARY_SECURITY.md).
   **Some photos are not deleted:** those taken before this version, those whose record did not reach the server, all
   of them if the Cloudinary secret is not set, and copies in WhatsApp or in Cloudinary's own backups.
8. **Database backups** keep deleted data until they expire.
9. **The database host can read the details.** They are encrypted on its disks, not by this app.
10. **Unsigned Cloudinary uploads are open to anyone** who reads `config.js`. Limit the preset to images and one folder.
11. **Location reports are kept** until the owner deletes the QR, or you run `python manage.py forget-locations`.
12. The Content Security Policy still allows inline scripts, because the pages use them.
13. Web server access logs contain page addresses. New links keep the QR's code out of them, see [QR_SECURITY.md](QR_SECURITY.md).
    **Links printed before that, `/scan/CODE`, and links of protected photos still appear in the logs.**

## Privacy law

See [PRIVACY.md](PRIVACY.md). Still open: the contact person in the notice, a way for the listed contacts to object,
retention periods, and a legal review.

## More

[QR_SECURITY.md](QR_SECURITY.md), [moving older printed QR codes](LEGACY_QR_MIGRATION.md), [photos](CLOUDINARY_SECURITY.md),
[backups](BACKUP_AND_RECOVERY.md), [incidents](INCIDENT_RESPONSE.md), and the open findings in [FINAL_AUDIT_REPORT.md](FINAL_AUDIT_REPORT.md).
