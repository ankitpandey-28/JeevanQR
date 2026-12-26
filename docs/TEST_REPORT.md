# Test report

27 December 2026, Windows 11, Python 3.13, Node 22. Automated tests ran on a copy of the project.

## Automated

| Check | Result |
|---|---|
| Python: `python -m pytest -q` | PASS, 251 of 251 with a real PostgreSQL 17 on this computer. Without one, 189 run and the PostgreSQL file is skipped |
| JavaScript: `node --test tests/*.cjs` | PASS, 54 of 54 |
| Browser: create a QR, scan, open camera, delete, scan again (Edge, stand-in camera) | PASS |
| All pages at 320 px width, also with a 60-letter name | PASS |
| Real `database/` and `uploads/` unchanged by the tests | PASS |

These use a stand-in camera, uploads, GPS and WhatsApp windows. They check the logic, not real phones.

## Real services

| Check | Result |
|---|---|
| Neon, its pooled address, and the delay after sleep | **NOT VERIFIED**: no Neon database yet |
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
