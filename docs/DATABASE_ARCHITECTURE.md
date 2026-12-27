# Database architecture

PostgreSQL is the source of truth when `DATABASE_URL` is set. Without it the app uses the JSON files as before,
which is meant for local development.

## Tables

| Table | Holds | After deletion |
|---|---|---|
| `profiles` | Name, blood group, accepted privacy notice | Deleted |
| `emergency_contacts` | Name and Indian phone number, in order | Deleted with the profile |
| `helplines` | Name and number, in order | Deleted with the profile |
| `location_reports` | Coordinates and time sent from a scan | Deleted with the profile |
| `qr_codes` | Hash of the QR's code, hash of the delete code, kind, status, times | Stays, status `revoked`, no personal data |
| `emergency_photos` | Cloudinary public id or file name, hash of the link | Deleted once the photo itself is gone |
| `audit_logs` | Action, QR row, time | Stays, no personal data |
| `rate_limits` | Hash of minute, address and action; count | Removed after about two minutes |

Rules in the database, not only in the code: valid Indian numbers and blood groups, one profile per QR, an active QR
always has a profile, a switched-off QR never has one, and a photo belongs to one QR only.

## Differences from the usual design

- **No separate `users` table.** There are no accounts, so it would match `profiles` one to one.
- **No owner phone, medical history, preferences or relationship.** The app never asks for them.
- **No `updated_at`.** Details cannot be edited; the owner makes a new QR.
- **No photo link stored.** The public id is enough to delete a photo. The link would let a reader of the database open it.

## QR codes

| | New | Old |
|---|---|---|
| Code | `v2.` and 128 random bits | The person's details, readable by anyone |
| Needs the database to open | Yes | No |
| Can be switched off | By the owner's delete code, or the operator | Only by a code from before, or the operator |

New codes are not signed: a random code cannot be guessed or forged, and a signature would break every printed QR if
`TOKEN_SECRET` were ever lost. QR codes do not expire, because a sticker must still work years later.

## A scan

One query, by unique index. If the database does not answer in 6 seconds:

- **A new QR** answers 503. The page shows the 112 button and tries again three times.
- **An old QR** opens from its own contents, **without checking whether it was deleted**. In an accident the details
  matter more, and they can be read from the QR without this site anyway.

## A deletion

1. In one transaction: lock the QR row, check the delete code, switch the QR off, mark its photos, delete the profile
   with contacts, helplines and locations, write the audit row.
2. Then delete the photos. Each record goes only when Cloudinary confirms. The rest stay marked and are tried again by
   the owner's next request or `python manage.py delete-photos`. The record of a protected photo stays for two hours after its
   upload was allowed, also when it was deleted or not found: the upload may still arrive. See [CLOUDINARY_SECURITY.md](CLOUDINARY_SECURITY.md#daily-clean-up).

The answer contains `photosPending`, and the page does not call it finished until that is 0. Repeated and
simultaneous requests are safe.

## Connections

Up to 10 per process, checked before use. The first one is opened when the server starts, in the background, so the first
scan does not wait for it. Single reads use no transaction; writes always do. Limits are set inside each transaction, because Neon's pooled address shares
connections between clients. SSL is always required for a database on another computer.
