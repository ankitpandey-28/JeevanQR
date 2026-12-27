# Accident photos at Cloudinary

Cloud `dxnr97voo`, unsigned preset `jeevanqr_unsigned`.

## How a photo is sent

1. The page asks this server for permission. The server chooses a random name and signs one upload of one JPEG, valid for an hour.
   The API secret never reaches the browser.
2. The browser sends the photo to Cloudinary as type `authenticated`, which Cloudinary shows to nobody without a signature.
3. Contacts get a link to **this site**. It works for 7 days, and stops at once when the QR is deleted.
4. For each view this server fetches the photo with a signed download address that ends after a minute. No browser ever gets it.
5. Deleting the QR ends the link at once and deletes the photo at Cloudinary. If that fails, it stays on a list.
   Its name also stays there for two hours after the permission, see [Daily clean-up](#daily-clean-up).

**If a photo cannot be protected, it is not sent.** The page says so and offers Retry, and a second button that says in
English and Hindi that a public link is open to anyone who has it and does not end. Only a tap on that button uses the
unsigned preset. The choice exists because a photo can matter in an accident.

This is what every helper sees until these are true: the three `CLOUDINARY_` variables are set, PostgreSQL is used, and
the QR is stored in the database. **Photos from older QR codes can only have a public link.**

## Copies after a deletion

Until 27 December 2026 the server read photos from `res.cloudinary.com`, with a signed address without an end. Measured on the preview: after the
deletion that address still showed the photo 27 seconds later, and no longer about two minutes later. The link of this site was refused at once.

The reason: that is Cloudinary's delivery network, which [keeps copies for up to 30 days](https://cloudinary.com/documentation/invalidate_cached_media_assets_on_the_cdn).
A deletion with `invalidate` removes them within seconds or minutes, but by default not those of signed addresses; that needs a request to
Cloudinary's support. Whether that rule or an earlier removal ended it in our case is not known.

Now the server uses the address of `private_download_url`, which Cloudinary [answers itself each time, without such a copy](https://cloudinary.com/documentation/control_access_to_media).
So there should be nothing to remove for protected photos. **NOT VERIFIED on the real account**: `python manage.py check-cloudinary` reads and deletes
a test picture this way. Cloudinary counts such a view as twice the traffic, and the photo comes in the size the page made (at most 1600 pixels).

`invalidate` is still sent with every deletion. A **public** photo can therefore stay visible for some seconds or minutes after it was deleted.

## Daily clean-up

An upload that was allowed just before the QR is deleted can finish after it, because Cloudinary accepts the permission for one hour. At the moment
of the deletion Cloudinary then says "not found". So the server keeps the random name of a protected photo until two hours after the permission.
Only a deletion that Cloudinary confirms, or a "not found", **after** that ends it. The second hour is for slow uploads and clocks that differ.

```bash
python manage.py delete-photos
```

- It deletes the photos of deleted QR codes that failed or arrived late. It can be run at any time, repeatedly, and twice at once.
- It deletes one exact name at a time, taken from the list in this database. It never looks at a folder and never compares the account with the
  database: a preview and production can share the account, and a photo of one is unknown to the other.
- Result 0: nothing failed. Result 1: some photos could not be deleted, or a setting is missing. It shows only numbers, no names.

**It must run once a day, and is NOT SET UP.** Without it a photo that arrived late stays stored, though no link opens it. To set it up, after a
separate decision:

1. Run it from the `backend` folder with the `DATABASE_URL` of the database that belongs to the site, and the three `CLOUDINARY_` values.
   Each database needs its own run. `backend/.env` here points to the **test** branch, so a plain run on this computer does not clean production.
2. Give the values to the job as protected settings, not in the command and not in the project folder.
3. Any time of day will do. What the run finds too early is taken by the next one, so a late photo is gone after at most about 26 hours.
4. On Windows: a daily task like the one of `scripts/schedule-backup.ps1`. That task itself only reads and must not be reused for this.
5. Look at the result every week: a run that ends with 1 several days in a row needs a look at Cloudinary and the settings.

## The public preset

Reviewed on 27 December 2026 from the settings read earlier that day; nothing was changed.

| Risk | Now |
|---|---|
| Anyone can read the name of the preset in `config.js` and upload JPEG pictures to this account, without a QR | **OPEN**. It can use up the quota, and strangers' pictures would be stored under the operator's name |
| No size limit in the preset | OPEN. The page makes small pictures, but a stranger does not use the page |
| A public photo is open to anyone with its link, without an end | By design, after the helper agreed |
| It is deleted with the QR only if this server could remember it | A public photo sent while the server had no Cloudinary secret is not remembered. It must be deleted by hand |
| Overwriting another picture, other file types | Closed: no overwriting, only `jpg` and `jpeg` |

The preset is needed only for the public way out, for example for older QR codes. Safer: let the server sign public uploads as well, for a known QR only,
and then switch the preset off. That needs a decision and a change of the account, so it is not done.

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
| `python manage.py check-cloudinary` | PASS, 8 of 8 checks, see below. **Before** the change of the address, not repeated |
| Public preset can be used by anyone who knows its name | **OPEN**, see the dashboard list below |
| A file that is no picture, sent to the real preset | PASS, refused: "Invalid image file" |
| The real preset accepts only JPEG | PASS since the preset was changed: it refuses a PNG. Earlier on 27 December 2026 it had accepted one |
| Settings of the preset, read through the Admin API | PASS: unsigned, `jpg` and `jpeg`, folder `jeevanqr`, no overwriting, folder not part of the name |
| Other settings of the account | NOT VERIFIED |
| Protected photos on a Vercel preview, `f7eaeea` | PASS, except the copy after a deletion, see above |
| Reading photos with the download address | PASS with a stand-in; its signature equals that of Cloudinary's own library. NOT VERIFIED on the real account |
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
An upload allowed just before the QR is deleted can still arrive within the hour. No link leads to it, but it stays until the daily clean-up,
which is not set up yet.
