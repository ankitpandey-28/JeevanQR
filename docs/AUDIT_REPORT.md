# Audit report

This is the earlier audit. The current state is in [FINAL_AUDIT_REPORT.md](FINAL_AUDIT_REPORT.md).

27 December 2026, branch `postgresql-integration` at `930b194`. Written before this round of changes.
The last column says what was then done on branch `production-readiness`. Earlier audits fixed 15 other bugs.

| # | Severity | Finding | Result |
|---|---|---|---|
| 1 | High | `fastapi`/`starlette`, `python-multipart` and `Pillow` versions with published vulnerabilities (pip-audit) | FIXED: upgraded. One Pillow report, CVE-2026-137940, has no fixed version yet |
| 2 | High | Accident photos had public links that never end, and no way to stop them | FIXED in code with `CLOUDINARY_API_SECRET` and PostgreSQL: photos open only through this site, for 7 days. NOT VERIFIED with the real account. Otherwise a photo is sent only if the helper agrees to a public link |
| 3 | High | No privacy notice, no recorded consent, no age check | FIXED: notice, unticked box, version stored. Operator name and contact are still EMPTY |
| 4 | Medium | Damaged saved data in the browser stopped the contact, helpline and privacy pages, also the Delete button | FIXED |
| 5 | Medium | Nothing for a monitor to watch | FIXED: `GET /api/health` |
| 6 | Medium | Accident locations kept for ever | PARTLY: `manage.py forget-locations`. You must choose the period |
| 7 | Medium | Pages forbade zooming | FIXED |
| 8 | Low | "Remove" buttons too small to tap | FIXED |
| 9 | Low | Names over 80 letters refused only at the last step | FIXED in the form |
| 10 | Low | Four icon files are empty (0 bytes) and were requested by every page | FIXED: no longer requested |
| 11 | Low | No Strict-Transport-Security header | FIXED: two years. Vercel already sends its own, which is kept |
| 12 | Low | Vercel would run in the United States, far from a Singapore database | FIXED: region `sin1`, not tried on Vercel |
| 13 | Medium | Cloudinary's unsigned preset can be used by anyone who reads `config.js` | OPEN: used only after the helper agrees. Restrict the preset |
| 14 | Medium | An old QR opens during a database outage, even if it was deleted | OPEN, on purpose: the QR itself holds the details |
| 15 | Medium | Old QR codes contain readable personal data | OPEN: replace the stickers, see [SECURITY.md](SECURITY.md) |
| 16 | Low | Four privacy settings change nothing. The page says so | OPEN: remove them, or build them |
| 17 | Low | The security policy allows inline scripts | OPEN |
| 18 | Low | `package.json` lists Node packages nothing uses; `register.js` keeps a hidden, unused QR section | Packages removed. The hidden section is OPEN: harmless |
| 19 | Low | `database/photos.json` and 28 tiny uploads are tracked in the public repository | OPEN: not deleted without your approval |

Checked without a finding: SQL injection (bound parameters only), names shown as text and not as HTML, CSRF (no
cookies), QR ownership and guessing of codes, upload type and size, CORS, secrets in the repository.
