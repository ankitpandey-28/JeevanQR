# Change log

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
