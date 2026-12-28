# Test report

## 28 December 2026

Windows 11, Python 3.13. Only the automated tests were run again; the other checks below are from 27 December.

| Check | Result |
|---|---|
| Python: `python -m pytest -q`, without the PostgreSQL file | PASS, 378 of 378 |
| Python: `test_postgres.py` with a local PostgreSQL 19 and `requirements-backup.txt` | PASS, 114 of 114 |
| JavaScript: `node --test tests/*.cjs` | PASS, 83 of 83 |

## 27 December 2026

27 December 2026, Windows 11, Python 3.13, Node 22. Automated tests ran on a copy of the project.

## Automated

| Check | Result |
|---|---|
| Python: `python -m pytest -q` | PASS, 289 of 289 with a real PostgreSQL 17 on this computer. Of the 96 database tests, 93 pass on Neon in Singapore over its pooled address and 3 are skipped there (backup, checked with the real commands instead). Without a database, 193 run and the PostgreSQL file is skipped |
| JavaScript: `node --test tests/*.cjs` | PASS, 61 of 61 |
| Browser: create a QR, scan, open camera, delete, scan again (Edge, stand-in camera) | PASS |
| 8 pages at 320, 375, 390, 430, 768 and 1280 px, with 20 contacts and very long names: nothing cut off, buttons at least 44 px high | PASS, 48 of 48 |
| Database upgrade from `0001` to `0002` with 500 profiles | PASS, unchanged |
| Backup with `pg_dump`, restore into a new database, scan and delete there | PASS, same counts, a deleted QR stayed deleted |
| Known vulnerabilities (OSV database for the 53 Python packages; npm audit) | Python: one open, Pillow CVE-2026-137940, no fixed version on PyPI. Node: none |
| A photo that cannot be protected is not sent before the helper agrees (Edge, Cloudinary blocked) | PASS |
| Real `database/` and `uploads/` unchanged by the tests | PASS |

These use a stand-in camera, uploads, GPS and WhatsApp windows. They check the logic, not real phones.

## Speed, on this computer only

One server process and a local PostgreSQL, 6 seconds each. The network, Vercel and Neon add to this and were
**not measured**. No request failed, and at most 10 database connections were used.

| Scans at once | Per second | Median | 95% below |
|---|---|---|---|
| 1 | 432 | 2.2 ms | 2.8 ms |
| 10 | 560 | 14.5 ms | 27.2 ms |
| 50 | 493 | 97.5 ms | 142.6 ms |
| 100 | 356 | 278.0 ms | 378.0 ms |
| 20 registrations | 149 | 127.1 ms | 200.7 ms |

## Real services

| Check | Result |
|---|---|
| Neon Singapore, `test` branch: register, scan, server restart, delete, forged code | PASS |
| First scan after a server start, measured from India, 3 runs each | Before: 3.1 to 3.4 s. After: 1.9 s at once, 0.4 s when the server had run for 3 seconds |
| Scan while the Neon database is asleep, 3 runs | PASS, 1.7 to 2.0 s |
| Protected upload, showing it and its deletion at Cloudinary | **NOT VERIFIED**: needs the API secret. The signatures equal those of Cloudinary's own library |
| Scans at once from this computer: 1, 10, 25 | PASS, no errors, median 347, 238 and 539 ms |
| Neon: `manage.py backup` and `restore`, and a branch from an earlier moment | PASS on the `test` branch, invented data |
| Deleting a real photo from Cloudinary | **NOT VERIFIED**: needs the API secret; tests use a stand-in |
| Real upload of one 64x48 test JPG with preset `jeevanqr_unsigned` | PASS, `node scripts/check-cloudinary.cjs` |
| `secure_url` is `https`, on `res.cloudinary.com/dxnr97voo/image/upload/` | PASS |
| The link opens | PASS, HTTP 200, `image/jpeg`, a readable 64x48 JPEG |
| Upload with the network cut | PASS, clear error, photo kept, Retry shown |
| Upload refused by Cloudinary (wrong preset on purpose) | PASS, HTTP 400 shown, photo kept, Retry shown |
| Retry sends the same photo, and a double tap sends it once | PASS. The final success was a stand-in reply, to avoid a second real upload |
| Upload from the page's own camera flow to Cloudinary | **NOT VERIFIED** with a real success; covered by the phone checklist |
| Vercel with the new headers and settings | **NOT VERIFIED**: not deployed |

## Real phones

| Check | Android Chrome | iPhone Safari |
|---|---|---|
| Camera permission, preview, capture | **NOT VERIFIED** | **NOT VERIFIED** |
| Phone camera app fallback | **NOT VERIFIED** | **NOT VERIFIED** |
| Upload, retry after losing the network | **NOT VERIFIED** | **NOT VERIFIED** |
| WhatsApp opens the right chat with the message | **NOT VERIFIED** | **NOT VERIFIED** |
| GPS location in the message | **NOT VERIFIED** | **NOT VERIFIED** |
| QR with 6 or more contacts scans from a printed sticker | **NOT VERIFIED** | **NOT VERIFIED** |
| Calls from the scan page | **NOT VERIFIED** | **NOT VERIFIED** |

Use [MOBILE_TESTING.md](MOBILE_TESTING.md) and update this table with what really happened.

## QR density (older kind)

QR codes made with PostgreSQL are always small, whatever the number of contacts. This is about the older kind.

More contacts make a denser QR. In simulated phone photos, OpenCV's basic decoder read 18 of 18 with 1 contact,
14 of 18 with 3, 13 of 18 with 6, 4 of 18 with 10 and 1 of 18 with 18. Phone cameras usually read better than this
decoder, so this shows the trend, not the limit. Test the real sticker size, and prefer 1 to 3 contacts until then.

NOT VERIFIED: deletion on Vercel. It works in tests with separate server processes sharing one PostgreSQL; without
`DATABASE_URL` Vercel still cannot delete. See [SECURITY.md](SECURITY.md).
