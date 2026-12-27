# Preview release report

27 December 2026. Status words: PASS, FIXED, FAIL, BLOCKED, NOT VERIFIED.

**Result: the preview works with the Neon test database, and protected photos passed there (`f7eaeea`), except that a deleted photo stayed in
Cloudinary's delivery network for a short time. The change for that and for the camera is tested on one computer only, not on a preview.**
**Photos from the camera of a real phone: NOT VERIFIED.**
**JeevanQR is not ready for production.**

## 1. Git

| | |
|---|---|
| Working branch | `neon-setup`, on GitHub, based on `main` at `463b742`; not merged |
| Deployed commit | `713ec53` |
| On GitHub | `main` (`463b742`), `postgresql-integration`, `jeevanqr-security-and-bug-fixes`; both are fully in `main` |
| Secrets, database files, real people | PASS: none among the changes. `.env`, `.env.local` and `.neon` are ignored |
| Automatic deployment | Off for `main` and every development branch, in `vercel.json` |

## 2. Vercel project `jeevan-qr-5tb1`

| Check | Status |
|---|---|
| Live site | Still version `6e6a3a6`; `/api/health` answers 404 because that version has none |
| GitHub sends deployments to this project | PASS, seen in GitHub's deployment list. **Two more projects, `jeevanqr` and `jeevan-qr-main`, deploy the same repository** |
| Connected repository, live commit `6e6a3a6` on `main` | PASS, seen in Vercel |
| Variables | PASS: only `DATABASE_URL` and `DATABASE_URL_UNPOOLED`, Preview only, branch `neon-setup` only. Production and Development have none; no `TOKEN_SECRET` |
| Pushing the branch starts no deployment | PASS |
| Security headers; private files and `/docs` not served | PASS on the preview |
| Function region Singapore | PASS |

## 3 and 4. Preview address and commit

Commit `713ec53`, made by hand in `jeevan-qr-5tb1` only. The address is not written here: this repository is public, and the preview needs no login.
It is in Vercel under Deployments.

Tested on 27 December 2026 with invented people only. Anyone with the address can open the preview, without a Vercel login.

| Check | Status |
|---|---|
| Target Preview, uses the test database (checked before anything was written) | PASS |
| Registration through the API and the pages; the QR picture holds the preview's own scan link, no personal details | PASS |
| Scan and emergency profile; still complete after 2.5 minutes and found in the database | PASS |
| Persistence over days or after a new deployment | NOT VERIFIED |
| Revocation: refused, details erased, another person not affected | PASS |
| Deletion with a wrong, a missing or another person's code | PASS, refused |
| Deleted QR: no profile, no QR picture, no new location; details and location gone from the database | PASS |
| Errors in Vercel's logs during the test | PASS, none |
| Photos | Set up since `f7eaeea`, see section 6 |

The first preview (`451fc15`) had no database. **The registration on it at about 12:55 was made by the project owner as a test.** It was not an
unknown visitor and not a security incident. As nothing was stored there, that QR cannot be switched off.

FIXED on the way: our own code refused a preview's address as `SITE_URL`. A preview now uses its own; the live site still refuses temporary ones.

## 5. Neon test branch

PASS. Singapore project, branch `test`, tables at `0002`. It has its own password since 27 December: before, it was the same as
in `production`, because Neon copies it to a new branch. "Reset from parent" could bring the old one back. `production` has 0 rows. The Ohio project is untouched.
`check_preview.py` compares a mark of the database **before it writes anything**, and stops if the preview does not use `test`. Tried with
a different database: it stopped and wrote nothing.

## 6. Cloudinary

Tested on 27 December 2026 with the real account `dxnr97voo` (test) and generated pictures, on one computer with a **local database, not Neon**:
all 20 checks passed.

| Check, real account | Status |
|---|---|
| Protected photo: signed upload, opened with the site's link | PASS |
| Opened without permission | PASS, denied |
| Replaced by a second picture | PASS: the original stayed, as intended |
| Correct delete code | PASS: deletes the QR's data and its photo at Cloudinary. A wrong code is refused |
| Public preset, JPEG | PASS, accepted; the test picture was deleted |
| Public preset, PNG | PASS, refused; no asset was created. The preset was changed: earlier that day it had accepted one |
| A file that is no picture | PASS, refused |
| Assets already in the account | The same 63 before and after; the test modified none |
| Signed upload of a PNG | PASS, refused |
| Signed upload with a changed permission | PASS, refused: 401 Invalid Signature |
| `python manage.py check-cloudinary`, run afterwards | PASS, 8 of 8. Its test assets are gone, the 63 existing ones and the preset are unchanged |
| Public preset can be used by anyone who knows its name | **OPEN**, see section 16 |
| Protected photos on the Vercel preview, `f7eaeea` | PASS: upload, link of this site, access refused without a signature, deletion |
| Signed address at Cloudinary after the deletion, same preview | **FAIL**: it still worked after 27 seconds, not after about two minutes. No browser ever gets that address |
| Upload that finishes after the deletion | PASS with a stand-in: deleted by `manage.py delete-photos`. The daily run is **NOT SET UP** |
| The changed way of reading photos, which should leave no such copy | PASS with a stand-in. NOT VERIFIED on the real account |
| Camera of a real phone | NOT VERIFIED |

Retry, double tap, ended link and failure: PASS with stand-ins. A photo that cannot be protected is never sent without the helper's consent: PASS.
One grey test picture from an earlier test stayed in the account: `rfc6bhth0pr1h3k3rrrx`. Details: [CLOUDINARY_SECURITY.md](CLOUDINARY_SECURITY.md).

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
| Daily run at 13:00 | PASS on 27 December; a week of runs is NOT VERIFIED |
| Second copy of the key and of the backups | **Missing**: only the owner can do this |

Kept for 30 days, never fewer than 7. See [BACKUP_AND_RECOVERY.md](BACKUP_AND_RECOVERY.md).

## 10 to 12. Automated tests

Run again on 27 December 2026 with the changes made after `713ec53`, on one computer. The two marked rows are older.

| Suite | Passed | Failed | Skipped |
|---|---|---|---|
| Python without a database | 236 | 0 | 0 |
| The same with signing on and unsigned codes allowed | 236 | 0 | 0 |
| Database, PostgreSQL 17 on this computer | 114 | 0 | 0 |
| Database, Neon Singapore, pooled address. **Older: `713ec53`, not repeated** | 93 | 0 | 3 |
| JavaScript | 83 | 0 | 0 |
| Chrome with a local server: new and older links, camera, deletion, no code in addresses or the log | 26 | 0 | 0 |
| 8 pages at 6 widths, 320 to 1280 px | 48 | 0 | 0 |
| `scripts/set-preview-variables.py` with a fake Vercel | 142 | 0 | 0 |
| Preview check, on the real preview. **Older: `713ec53`, not repeated** | 20 | 0 | 1 blocked: Cloudinary |

The database tests skipped on Neon need the direct address; the same was done there with the real commands.

## 13. Phones and printed stickers

Android, iPhone, stickers: NOT VERIFIED. The checklist has 35 rows: [MOBILE_TESTING.md](MOBILE_TESTING.md).

## 14. Privacy and law

| | Status |
|---|---|
| Operator name, contact e-mail | BLOCKED: missing. The notice tells visitors not to enter real details |
| Purpose, who sees it, photos, location permission, deletion, complaints, consent, English and Hindi | FIXED or present; not reviewed by a lawyer |
| One year of retention against deleting at once | BLOCKED: question for a lawyer, see [PRIVACY.md](PRIVACY.md) |

## 15. Speed

Measured from this computer, so its internet connection is included.

| | |
|---|---|
| First answer after the deployment | 2,080 ms |
| Scan, median and slowest of 15 | 410 ms, 1,434 ms |
| Scan with 20 at once, median | 330 ms |
| Same connection, without and with a look into the database, median | 165 ms, 199 to 205 ms |

So the database adds about 35 to 40 ms.

## 16. Security review

| Severity | Finding | Status |
|---|---|---|
| High | Older QR codes can be forged and hold readable details | FAIL, plan waits for approval |
| Medium | Anyone can upload pictures with the public preset | Open: it now accepts only JPEG, but its name is public and it has no size limit. Watch the usage |
| Medium | Vercel's logs show complete QR links; an older one holds readable details | Open, see below |
| Medium | Accident locations are kept until deletion | Choose a period |
| Low | Pillow 13.0.0, CVE-2026-137940: no fixed version in the advisory or on PyPI. The app never uses the affected part | Not fixed |
| Low | `/api/stats` shows anyone the number of registered people | Open |
| Low | Page policy allows inline scripts; no way to use it was found | Open |

The other 52 Python packages of the app and all Node packages have no known vulnerability. SQL injection, script injection, another owner's
deletion, file paths, upload type, rate limit, the app's own log messages: no finding. CSRF does not apply: there are no cookies or logins.

### QR links in Vercel's logs

Checked on 27 December 2026 in the preview's logs, with an invented code. Logs of the live site were not opened.

| What | Finding |
|---|---|
| Older QR code (`eyJ...`) | **Sensitive.** The complete link is shown. Name, blood group, and names and numbers of the contacts can be read from it without any key, even after deletion |
| New QR code (`v2....`) | Holds no details, but opens the profile until the QR is deleted |
| Link of a protected photo | It is also in the address, so expect it in the logs. It opens the photo for up to 7 days. |
| Accident coordinates, delete code | PASS: not in any address. They are sent in the body and in a header, which the log details did not show |
| The app's own messages | PASS: 9 kinds of broken codes with invented details, none of them repeated in the log |

Who can see it: everybody who can open the Vercel project. How long: [1 hour on the Hobby plan](https://vercel.com/docs/logs/runtime), 1 day on Pro, up to 30 days with
Observability Plus. The live site uses the older kind, so its scans are affected today. Whether anybody misused such a link was not checked.

Proposed:

1. **Done in the code and tested on this computer, not yet on Vercel.** New QR codes keep their code behind a `#` in the link, and the page sends it in the request body. Browsers do not send that part of an address, so
   it reaches no log. Best before the first new stickers are printed. Older links must go on working.
2. Replace the older stickers, see [LEGACY_QR_MIGRATION.md](LEGACY_QR_MIGRATION.md). Their link is already printed, so nothing else keeps it out of the logs.
3. Until then: few people in the Vercel project, two-factor login, no longer log storage, and a sentence in the privacy notice.

## Before production

1. Preview check with Cloudinary, without a failure or anything blocked
2. `check-cloudinary` with the changed way of reading photos, and the photo test on a new preview
3. Decision on the older QR codes; the new `#` links checked on a preview, also in its logs
4. Phone and sticker checklist
5. Operator name and e-mail; answers from a lawyer
6. Second copy of the backup key; daily runs seen for a week
7. Production variables checked in Vercel, then a separate approval
