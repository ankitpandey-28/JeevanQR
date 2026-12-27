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
| Photo size and type: the page makes a small JPEG; Cloudinary is told to accept only `jpg`; this server refuses over 5 MB | PASS in tests; Cloudinary's part NOT VERIFIED |
| Black, empty or damaged picture | PASS, refused before sending |
| Failed upload keeps the photo; Retry; double tap sends once | PASS |
| Link ends, wrong link, link after deletion | PASS with a stand-in for Cloudinary |
| Signatures equal those of Cloudinary's own library | PASS |
| One real public upload with the preset | PASS on an earlier version, `node scripts/check-cloudinary.cjs`. Not repeated: each run leaves a picture that cannot be deleted without the secret |
| Real protected upload, access without a signature, replacing, wrong type, deletion | **BLOCKED**: needs the API secret. One command does it all, see below |
| A file that is no picture, sent to the real preset | PASS, refused: "Invalid image file" |
| The real preset accepts only JPEG | **FAIL**: on 27 December 2026 it accepted a PNG, into no folder |
| Other settings of the account | **BLOCKED**: visible only after signing in to Cloudinary |

## Test the real account

Put `CLOUDINARY_CLOUD_NAME`, `CLOUDINARY_API_KEY` and `CLOUDINARY_API_SECRET` in `backend/.env`, never in chat, then from `backend`:

```bash
python manage.py check-cloudinary
```

It uploads one grey test picture, checks that nobody can open or replace it, that a PNG and a changed permission are refused,
deletes it, and checks that it is gone. It touches no other picture. It was tried on a stand-in that breaks each rule in turn.

## To do in the Cloudinary dashboard

- Delete the test picture `rfc6bhth0pr1h3k3rrrx` (157 bytes, grey, 27 December 2026).

- Preset `jeevanqr_unsigned`: formats `jpg` only, folder `jeevanqr`, a size limit, no overwriting. Anyone who reads `config.js`
  can use it, so watch the usage, or remove the preset if you decide against public links.
- After setting the secret on the preview: do rows 11, 12 and 26 of [MOBILE_TESTING.md](MOBILE_TESTING.md).

## Not protected

Photos sent before this version; photos people saved or forwarded; copies in Cloudinary's own backups.
Protected photos stay stored after their link ended, until the QR is deleted.
