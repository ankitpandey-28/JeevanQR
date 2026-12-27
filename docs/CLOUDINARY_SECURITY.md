# Accident photos at Cloudinary

Cloud `dxnr97voo`, unsigned preset `jeevanqr_unsigned`.

## How a photo is sent

1. The page asks this server for permission. The server chooses a random name and signs one upload of one JPEG, valid for an hour.
   The API secret never reaches the browser.
2. The browser sends the photo to Cloudinary as type `authenticated`, which Cloudinary shows to nobody without a signature.
3. Contacts get a link to **this site**. It works for 7 days, and stops at once when the QR is deleted.
4. Deleting the QR deletes the photo at Cloudinary. If that fails, it stays on a list: `python manage.py delete-photos`.

**If a photo cannot be protected, it is not sent.** The page says so and offers Retry, and a second button that says in
English and Hindi that a public link is open to anyone who has it and does not end. Only a tap on that button uses the
unsigned preset. The choice exists because a photo can matter in an accident.

This is what every helper sees until these are true: the three `CLOUDINARY_` variables are set, PostgreSQL is used, and
the QR is stored in the database. **Photos from older QR codes can only have a public link.**

## Checks

| Check | Result |
|---|---|
| Nothing is sent to Cloudinary before the tap on the public button | PASS, tests and a real browser |
| Photo size and type: the page makes a small JPEG; Cloudinary is told to accept only `jpg`; this server refuses over 5 MB | PASS in tests. Real account: a PNG is refused by the public preset and in a signed upload |
| Black, empty or damaged picture | PASS, refused before sending |
| Failed upload keeps the photo; Retry; double tap sends once | PASS |
| Link ends, wrong link, link after deletion | PASS with a stand-in for Cloudinary |
| Signatures equal those of Cloudinary's own library | PASS |
| One real public upload with the preset | PASS on 27 December 2026, see below. `node scripts/check-cloudinary.cjs` leaves its picture in the account |
| Real protected upload, access without a signature, replacing, deletion | PASS, see below |
| Signed upload of a PNG, on the real account | PASS, refused |
| Signed upload with a changed permission, on the real account | PASS, refused: 401 Invalid Signature |
| `python manage.py check-cloudinary` | PASS, 8 of 8 checks, see below |
| Public preset can be used by anyone who knows its name | **OPEN**, see the dashboard list below |
| A file that is no picture, sent to the real preset | PASS, refused: "Invalid image file" |
| The real preset accepts only JPEG | PASS since the preset was changed: it refuses a PNG. Earlier on 27 December 2026 it had accepted one |
| Settings of the preset, read through the Admin API | PASS: unsigned, `jpg` and `jpeg`, folder `jeevanqr`, no overwriting, folder not part of the name |
| Other settings of the account | NOT VERIFIED |
| Photos on a Vercel preview | **BLOCKED**: the `CLOUDINARY_` variables are not set there |
| Photos from the camera of a real phone | NOT VERIFIED |

### Test with the real account, 27 December 2026

Account `dxnr97voo` (test), with this app's own code on one computer and a **local database, not Neon**. Only generated pictures and an
invented person were used. **All 20 checks passed.** This says nothing about Vercel or real phones.

| Test | Result |
|---|---|
| **Protected photo** | **PASS** |
| Signed upload of a grey JPEG; the link of this site shows it | PASS |
| Opening it at Cloudinary without a signature, with a wrong one, or as a public photo; a wrong link of this site | Denied as expected: 401, 401, 404, 404 |
| Sending a second, red picture with the same permission | The original stayed, as intended. Cloudinary answers 200 and `existing`, not an error |
| Wrong delete code | Refused, the photo stayed |
| Correct delete code | Deleted the QR's data and its photo at Cloudinary. Neither the site's link nor a signed address opens it any more |
| **Public preset, JPEG** | **PASS**: accepted, into the folder `jeevanqr`. The test picture was deleted and its link stopped working |
| **Public preset, PNG** | **PASS**: refused, "Image file format png not allowed". No asset was created |
| Assets already in the account | The same 63 before and after; the test modified none. The preset is unchanged |

### `check-cloudinary` with the real account, 27 December 2026

Run after the test above, from one computer, with the same account and generated pictures. The command does not connect to a database.
**8 of 8 checks passed.**

| Check | Result |
|---|---|
| Signed JPEG accepted as protected; this server can read it | PASS |
| Opened without a signature | PASS, denied: 401, and 404 as a public photo |
| Replaced with the same permission | PASS: the original stayed |
| Permission changed to another name | PASS, refused: 401 Invalid Signature |
| PNG named `.jpg` in a signed upload | PASS, refused: "Image file format png not allowed" |
| Deleted; nobody can read it afterwards | PASS |
| Cleanup, checked separately | PASS: the test assets are gone, the 63 existing ones and the preset are unchanged |

Protected photos do not use the preset, so Cloudinary shows them in no folder. This changes nothing for access or deletion.

## Test the real account

Put `CLOUDINARY_CLOUD_NAME`, `CLOUDINARY_API_KEY` and `CLOUDINARY_API_SECRET` in `backend/.env`, never in chat, then from `backend`:

```bash
python manage.py check-cloudinary
```

It uploads one grey test picture, checks that nobody can open or replace it, that a PNG and a changed permission are refused,
deletes it, and checks that it is gone. It touches no other picture. It was tried on a stand-in that breaks each rule in turn.

## To do in the Cloudinary dashboard

- Delete the test picture `rfc6bhth0pr1h3k3rrrx` (157 bytes, grey, 27 December 2026).

- Preset `jeevanqr_unsigned`: formats, folder and no overwriting are set; it has no size limit. **Anyone who reads `config.js`
  can still upload JPEG pictures with it**, so watch the usage, or remove the preset if you decide against public links.
- After setting the secret on the preview: do rows 11, 12 and 26 of [MOBILE_TESTING.md](MOBILE_TESTING.md).

## Not protected

Photos sent before this version; photos people saved or forwarded; copies in Cloudinary's own backups.
Protected photos stay stored after their link ended, until the QR is deleted.
