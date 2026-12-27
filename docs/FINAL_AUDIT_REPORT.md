# Final engineering report

**Newer results: [PREVIEW_RELEASE_REPORT.md](PREVIEW_RELEASE_REPORT.md).** Backups, older QR codes and test counts changed after this was written.

27 December 2026. Local branch `neon-setup`, based on `main` at `463b742`. All tests used invented data.

## 1. Summary

**Recommendation: B, PREVIEW READY.** The code is ready for a controlled preview with the test database.
**It is not ready for production or for real people:** no phone was tested, protected photos never ran against the real
Cloudinary account, old QR codes can be forged, and the privacy notice names no operator.

The live site still runs the older version `6e6a3a6`. Nothing from this work is committed, pushed or deployed.

## 2. Architecture

Phone > Vercel (static pages, FastAPI functions in Singapore) > Neon PostgreSQL 18 in Singapore. Photos: browser > Cloudinary,
shown through this site. WhatsApp and calls are opened on the phone; a person presses Send or Call.
Without `DATABASE_URL` the app uses JSON files; on Vercel it then stores nothing. See [DATABASE_ARCHITECTURE.md](DATABASE_ARCHITECTURE.md).

## 3. Git

| Branch | State |
|---|---|
| `main` | `463b742`, the same here and on GitHub. Contains all three branches below |
| `postgresql-integration` (`930b194`), `jeevanqr-security-and-bug-fixes` (`2b49ce7`) | On GitHub, fully merged |
| `production-readiness` (`15df1d6`) | Only on this computer, fully merged, nothing missing |
| `neon-setup` | Only on this computer: it has no commits of its own yet. Its changes are uncommitted |

No secrets or database dumps in the files or in the whole history. **Tracked in the public repository since the first versions:**
`database/photos.json` and 28 small files in `uploads/`. Not removed without the owner's approval.
Automatic deployment is off for `main` and every development branch.

## 4. Changes in this round

Listed in [CHANGELOG.md](../CHANGELOG.md).

## 5 and 6. Bugs found and fixed

| Severity | Found | Status |
|---|---|---|
| High | A photo that could not be protected went out with a permanent public link, and the helper was told only afterwards | FIXED: nothing is sent until the helper agrees |
| Medium | Our one-year HTTPS rule would have replaced the two-year rule the live site sends today | FIXED before it was deployed |
| Medium | The first scan after a server start took 3.1 to 3.4 s | FIXED: 1.9 s, or 0.4 s once the server ran for 3 s |
| Medium | No backup command, no check of a backup | FIXED: `manage.py backup` and `restore`. The schedule is still missing |
| Low | Six unused Node packages, with 10 known vulnerabilities between them and their dependencies | FIXED: removed, `npm audit` finds 0 |
| Low | The deployment guide told readers to set `TOKEN_SECRET` | FIXED |

## 7 and 8. Neon Singapore and migrations

Project `wild-brook-56465571`. Both branches are at migration `0002`. `production` is **empty** (0 rows in all 8 data tables), `test` is
used by `backend/.env`. The Ohio project and its two branches were not touched. PASS.

## 9. Backup and recovery

PASS on the test branch: backup, complete read-back, checksum, restore into a separate database, refusal to restore over the database
in use, and Neon's return to an earlier time. A scheduled backup is **NOT SET UP**. See [BACKUP_AND_RECOVERY.md](BACKUP_AND_RECOVERY.md).

## 10 and 11. QR codes

New ones: PASS, see [QR_SECURITY.md](QR_SECURITY.md). Old ones: still open and **still can be forged** (High).
The plan in [LEGACY_QR_MIGRATION.md](LEGACY_QR_MIGRATION.md) needs approval. `TOKEN_SECRET` was not changed.

## 12. Cloudinary

Code and tests PASS; the real account is **BLOCKED** without its secret. See [CLOUDINARY_SECURITY.md](CLOUDINARY_SECURITY.md).

## 13. Emergency workflow

| Step | Result |
|---|---|
| Register, consent, QR, download, scan without login, contacts, 112 and 1033, delete, scan after deletion | PASS in Edge on this computer |
| Photo, GPS, WhatsApp with a prefilled message, call links | PASS in tests with stand-ins. Real phones NOT VERIFIED |

108 is not offered as a national number. The site claims no ambulance dispatch, delivery, partner or government link.

## 14. Privacy and law

**Incomplete.** Operator name and contact are empty. The questions in [PRIVACY.md](PRIVACY.md) need an Indian lawyer, above all this one: the
rules seem to demand one year of retention, while the app deletes at once. No legal compliance is claimed.

## 15. Security

| Severity | Open finding | Next |
|---|---|---|
| High | Old QR codes can be forged and hold readable personal data | Approve the migration plan |
| Medium | Anyone can use the public upload preset | Restrict or remove it in Cloudinary |
| Medium | An old QR opens during a database outage, even if it was deleted | Ends with the migration |
| Medium | Accident locations are kept until deletion | Choose a period |
| Low | Pillow CVE-2026-137940 | Below |
| Low | The page policy allows inline scripts. Names are inserted as text, so no way to use this was found | Later |

**Pillow.** The [GitHub advisory](https://github.com/advisories/GHSA-rr9w-vmjp-9cg9) rates it moderate: a crafted image can crash programs that use
`ImageMath` to divide. It covers 13.0.0 and older and lists no fixed version; other sites name 13.1.0, but the newest on PyPI
on this day was 13.0.0, which we use. This app uses Pillow only to draw its own QR codes, never opens uploaded images with it, and does
not use `ImageMath`. **Not fixed, and no way to reach it was found.** Upgrade when a fixed version is out.

Checked without a finding: SQL injection, script injection through names, reading files through the address, another owner's deletion,
guessing codes and photo links, request size, rate limit, cookies (none), logs, secrets.

## 16 to 18. Automated tests

| Suite | Passed | Failed | Skipped |
|---|---|---|---|
| Python without a database | 190 | 0 | 0 |
| The same with signing on and unsigned codes allowed | 190 | 0 | 0 |
| Database, PostgreSQL 17 on this computer | 80 | 0 | 0 |
| Database, Neon Singapore, pooled address | 78 | 0 | 2 |
| JavaScript | 60 | 0 | 0 |
| Pages at 6 widths, 320 to 1280 px, long names, 20 contacts | 48 | 0 | 0 |

The 2 skipped tests make a backup, which needs the direct address. The same was done there with the real commands: PASS.

## 19 and 20. Real phones

Android: **NOT VERIFIED**. iPhone: **NOT VERIFIED**. Printed stickers: **NOT VERIFIED**. Use [MOBILE_TESTING.md](MOBILE_TESTING.md).

## 21 and 22. Vercel

Preview: **BLOCKED**, nobody is signed in to Vercel on this computer. Production: **not deployed**. The variables in Vercel could not be seen.

## 23. Speed

From this computer in India to Neon in Singapore, one server process. **Vercel was not measured.**

| Scans at once | Scans in 7 s | Median | 95% below | Errors |
|---|---|---|---|---|
| 1 | 20 | 347 ms | 412 ms | 0 |
| 10 | 245 | 238 ms | 583 ms | 0 |
| 25 | 291 | 539 ms | 880 ms | 0 |

Part of the database test suite ran at the same time, so these are rather too slow than too fast. A scan while Neon sleeps: 1.7 to 2.0 s.

## 24. Release checklist

| # | Check | Status |
|---|---|---|
| 1 | Latest code is correct | PASS in tests; not committed |
| 2 | Branches clean | NOT VERIFIED: changes wait for approval |
| 3 | No secrets committed | PASS |
| 4 | Neon production ready | PASS for the database; not connected to Vercel |
| 5, 23 | Backup and restore | PASS by hand; no schedule |
| 6 | Migrations | PASS |
| 7 | New QR codes hold no personal details | PASS |
| 8 | Old QR plan approved | BLOCKED: decision |
| 9, 10 | Switching off and deletion | PASS; real photo deletion BLOCKED |
| 11 | Protected photos | BLOCKED: Cloudinary secret |
| 12 to 16 | Camera, GPS, WhatsApp, calls on phones | NOT VERIFIED |
| 17 | No open critical or high finding | **FAIL**: old QR codes |
| 18 | Pillow assessed | PASS, not fixed |
| 19 | Privacy contact | BLOCKED: name and e-mail |
| 20 | Legal review | BLOCKED: lawyer |
| 21 | Vercel preview | BLOCKED: login |
| 22 | Speed | PASS from this computer; Vercel NOT VERIFIED |
| 24 | Automated tests | PASS |
| 25 | Documentation | PASS |

## 25. Recommendation

**B, PREVIEW READY.** Not a production candidate.

## 26. Next steps, in this order

1. Approve the commit of `neon-setup`.
2. Sign in to Vercel, and enter the **preview** variables: Neon `test`, Cloudinary.
3. Deploy the preview, and do every row of the phone checklist on it.
4. Decide on the old QR plan. Give the operator name and contact e-mail. Ask the lawyer.
5. Set up the daily backup and a monitor.
6. Then decide about production.
