# Preview release report

27 December 2026. Status words: PASS, FIXED, FAIL, BLOCKED, NOT VERIFIED.

**Result: the preview is deployed, but without a database or Cloudinary, so it is not tested in full.** Its variables hold passwords, which
only the owner may enter. **JeevanQR is not ready for production.**

## 1. Git

| | |
|---|---|
| Working branch | `neon-setup`, on GitHub, based on `main` at `463b742`; not merged |
| Deployed commit | `451fc15` |
| On GitHub | `main` (`463b742`), `postgresql-integration`, `jeevanqr-security-and-bug-fixes`; both are fully in `main` |
| Secrets, database files, real people | PASS: none among the changes. `.env`, `.env.local` and `.neon` are ignored |
| Automatic deployment | Off for `main` and every development branch, in `vercel.json` |

## 2. Vercel project `jeevan-qr-5tb1`

| Check | Status |
|---|---|
| Live site | Still version `6e6a3a6`; `/api/health` answers 404 because that version has none |
| GitHub sends deployments to this project | PASS, seen in GitHub's deployment list. **Two more projects, `jeevanqr` and `jeevan-qr-main`, deploy the same repository** |
| Connected repository, live commit `6e6a3a6` on `main` | PASS, seen in Vercel |
| Variables | PASS: none for any environment, so `TOKEN_SECRET` is not set either |
| Pushing the branch starts no deployment | PASS |
| Security headers; private files and `/docs` not served | PASS on the preview |
| Function region Singapore | Set in `vercel.json`; NOT VERIFIED |

## 3 and 4. Preview address and commit

Commit `451fc15`, made by hand in `jeevan-qr-5tb1` only: https://jeevan-qr-5tb1-qmxkun85x-ankitpandey-28s-projects.vercel.app

| Check | Status |
|---|---|
| Pages open | PASS. Anyone with the address can open it, without a Vercel login |
| Database | **BLOCKED**: `storage: none`. `check_preview.py` stopped there and wrote nothing |
| Storing, scanning, photos, deletion on Vercel | BLOCKED until the variables are set |

FIXED on the way: our own code refused a preview's address as `SITE_URL`. A preview now uses its own; the live site still refuses temporary ones.

## 5. Neon test branch

PASS. Singapore project `wild-brook-56465571`, branch `test`, tables at `0002`. `production` has 0 rows. The Ohio project is untouched.
`check_preview.py` compares a mark of the database **before it writes anything**, and stops if the preview does not use `test`. Tried with
a different database: it stopped and wrote nothing.

## 6. Cloudinary

| Check, real account | Status |
|---|---|
| A file that is no picture | PASS, refused |
| Public preset accepts only JPEG | **FAIL**: it accepted a PNG, into no folder. Change the preset |
| Signed upload, protected viewing, no replacing, wrong type, deletion | BLOCKED: needs the API secret. The Cloudinary login in Chrome is a different account (`n5vwxjef`), not `dxnr97voo`. `python manage.py check-cloudinary` does it all |

Retry, double tap, ended link and failure: PASS with stand-ins. A photo that cannot be protected is never sent without the helper's consent: PASS.
One grey test picture stayed in the account: `rfc6bhth0pr1h3k3rrrx`. Details: [CLOUDINARY_SECURITY.md](CLOUDINARY_SECURITY.md).

## 7 and 8. QR codes

New ones: PASS. Older ones: **FAIL (High): forged ones still open.** They cannot be told from real ones, so they can only be marked.
FIXED in part: older codes nobody can confirm now show a warning below the 112 button.

The migration plan is ready and tested, and **waits for approval**: [LEGACY_QR_MIGRATION.md](LEGACY_QR_MIGRATION.md). `TOKEN_SECRET` was not changed and no sticker is refused.

## 9. Backups

| Check | Status |
|---|---|
| Encrypted before it reaches the disk, read back, wrong key or damage refused | PASS |
| Started by Windows' schedule on 27 December 2026 at 12:31, production database (0 people), read only | PASS, result 0 |
| Restore into a separate database | PASS: the scheduled file, and one from the test branch with 6 people; a deleted QR stayed deleted |
| Daily run at 13:00 | Set up; its first run is NOT VERIFIED |
| Second copy of the key and of the backups | **Missing**: only the owner can do this |

Kept for 30 days, never fewer than 7. See [BACKUP_AND_RECOVERY.md](BACKUP_AND_RECOVERY.md).

## 10 to 12. Automated tests

| Suite | Passed | Failed | Skipped |
|---|---|---|---|
| Python without a database | 193 | 0 | 0 |
| The same with signing on and unsigned codes allowed | 193 | 0 | 0 |
| Database, PostgreSQL 17 on this computer | 96 | 0 | 0 |
| Database, Neon Singapore, pooled address | 93 | 0 | 3 |
| JavaScript | 61 | 0 | 0 |
| 8 pages at 6 widths, 320 to 1280 px | 48 | 0 | 0 |
| Preview check, rehearsed on this computer with the Neon test branch | 19 | 0 | 1 blocked: Cloudinary |

The skipped database tests need the direct address; the same was done there with the real commands.

## 13. Phones and printed stickers

Android, iPhone, stickers: NOT VERIFIED. The checklist has 35 rows: [MOBILE_TESTING.md](MOBILE_TESTING.md).

## 14. Privacy and law

| | Status |
|---|---|
| Operator name, contact e-mail | BLOCKED: missing. The notice tells visitors not to enter real details |
| Purpose, who sees it, photos, location permission, deletion, complaints, consent, English and Hindi | FIXED or present; not reviewed by a lawyer |
| One year of retention against deleting at once | BLOCKED: question for a lawyer, see [PRIVACY.md](PRIVACY.md) |

## 15. Speed

Vercel to Neon: **NOT VERIFIED**, the preview has no database yet. From this computer to Singapore: scan 357 ms median, with 20 at once 527 ms, no errors.
This says nothing about Vercel.

## 16. Security review

| Severity | Finding | Status |
|---|---|---|
| High | Older QR codes can be forged and hold readable details | FAIL, plan waits for approval |
| Medium | Anyone can upload pictures with the public preset | FAIL, change it in Cloudinary |
| Medium | Accident locations are kept until deletion | Choose a period |
| Low | Pillow 13.0.0, CVE-2026-137940: no fixed version in the advisory or on PyPI. The app never uses the affected part | Not fixed |
| Low | `/api/stats` shows anyone the number of registered people | Open |
| Low | Page policy allows inline scripts; no way to use it was found | Open |

The other 52 Python packages of the app and all Node packages have no known vulnerability. SQL injection, script injection, another owner's
deletion, file paths, upload type, rate limit, logs: no finding. CSRF does not apply: there are no cookies or logins.

## Before production

1. Preview with its variables, and `check_preview.py` without a failure
2. Cloudinary secret set, preset restricted, `check-cloudinary` PASS
3. Decision on the older QR codes
4. Phone and sticker checklist
5. Operator name and e-mail; answers from a lawyer
6. Second copy of the backup key; a daily run seen to work
7. Production variables checked in Vercel, then a separate approval
