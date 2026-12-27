# Change log

## Branch `neon-setup`, 27 December 2026

- **New QR codes link to `/scan#CODE`.** The code no longer reaches access logs. Printed links `/scan/CODE` keep working.
- The pages send the code in the body of `/api/scan…`; the older addresses with the code in them stay.
- `/api/register` answers with the QR picture itself in `qrImageUrl`, no longer with an address that holds the code.
- A public site without `DATABASE_URL` refuses registrations instead of putting the details into the QR.
- Neon project in Singapore linked (`neon.ts`, two npm development tools), with `production` and `test` branches.
- Faster first scan: fewer messages when a connection opens, and the server connects when it starts.
- **Photos: if a photo cannot be protected it is no longer sent by itself.** The helper can agree to a public link.
- **Camera: it can no longer hang.** It is given up after 20 seconds, Cancel frees the button at once, and the phone's camera app is offered after 5.
  Until the details are loaded the page says so, instead of "Camera service not available". Loading is ended after 15 seconds and tried again.
- Protected photos are read with an address that Cloudinary does not copy into its delivery network. A photo deleted while it is fetched is not shown.
- The details are loaded once at a time. Coming back online during loading could remove the contacts, or leave the camera on after Cancel.
- A protected upload that finishes after the QR was deleted is now deleted too: its name is kept for two hours. `manage.py delete-photos` has to run daily, not set up.
- `manage.py backup` and `manage.py restore`; `python-dotenv` is now listed in the requirements.
- Vercel's own two-year HTTPS rule is no longer replaced by a shorter one.
- Older QR codes that nobody can confirm show a warning. `manage.py keep LINK` puts one on the list of known ones.
- Backups are encrypted; `scripts/schedule-backup.ps1` sets up a daily one.
- On a Vercel preview, QR codes open the preview. `check_preview.py` and `manage.py check-cloudinary` test the real services.
- Privacy notice `2026-12-27.2`: location permission, protected photos, complaints.
- Unused Node packages removed: express, multer, body-parser, cors, qrcode, nodemon.
- Automatic deployment off for this branch. New documents: final report, QR security, older QR codes, photos, backups, incidents.

## 27 December 2026, branch `production-readiness`

Findings and reasons: [docs/AUDIT_REPORT.md](docs/AUDIT_REPORT.md)

- Security: FastAPI, Starlette, python-multipart, Pillow and other packages upgraded; HSTS header.
- Photos: signed uploads and links through this site that end after 7 days, with the old public upload as the way out.
- Privacy: notice in English and Hindi, consent box, accepted version stored, command to delete old locations.
- Reliability: `/api/health`; damaged saved browser data no longer stops a page.
- Pages: zoom allowed, larger Remove buttons, name limit shown in the form, empty icons not requested.
- Vercel: functions in Singapore, automatic deployment off for this branch.
- Database: migration `0002`. **Run `python -m alembic upgrade head` before deploying.**

Printed QR codes keep working: neither their format nor their check changed.

## Earlier

- PostgreSQL storage, random QR codes, deletion (`930b194`)
- Security and bug fixes, real camera, Cloudinary upload (`2b49ce7`, merged as `87250fa`)
