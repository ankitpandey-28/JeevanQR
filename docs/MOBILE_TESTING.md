# Mobile testing checklist

Automated tests use a stand-in camera and network. They do not show that a real
phone works. Fill this in on real phones; until then every row is **NOT VERIFIED**.

## Before you start

1. In Cloudinary, open Settings > Upload > Add upload preset. Set **Signing mode: Unsigned**,
   allow only image formats (jpg), and set a folder such as `jeevanqr`.
2. Put the preset name in `frontend/js/config.js`. Never put the API secret there.
   Run `node scripts/check-cloudinary.cjs`; continue only if it prints PASS.
3. Open the site over `https://`. Phones block the live camera on plain `http://`.
4. Create a QR with two contacts whose phones you can check. Tell them it is a test.

## Checks

| # | Check | Expected | Android Chrome | iPhone Safari |
|---|---|---|---|---|
| 1 | Scan the QR and tap Take Accident Photo | Browser asks for the camera | | |
| 2 | Allow it | Live picture from the back camera, inside the page | | |
| 3 | Tap Capture | Your photo is shown and the camera light goes off | | |
| 4 | Wait for the upload | "Photo uploaded", and the photo is in the Cloudinary Media Library | | |
| 5 | Share to two contacts | One WhatsApp button for each contact | | |
| 6 | Tap each button | WhatsApp opens the right chat with photo link, location and patient details | | |
| 7 | Press Send, open both links on the other phone | The photo and the right place open | | |
| 8 | Cover the camera completely and capture | "completely black", nothing uploaded, you can try again | | |
| 9 | Block the camera permission and tap again | Clear message, and Use Phone Camera App works | | |
| 10 | Switch apps or take a call during the preview | Camera turns off and can be opened again | | |
| 11 | Open the camera, turn on airplane mode, capture | Upload fails, the photo stays, Retry works when back online | | |
| 12 | Block location, then share | The message has the photo and says location is not available | | |
| 13 | Tap Auto-Share Location | WhatsApp opens with the location, as before | | |
| 14 | Tap Call for a contact saved with +91 | The dialler shows +91 and the right number. Do not call | | |
| 15 | Tap Call 112 | The dialler shows 112. **Do not call it for a test** | | |
| 16 | Ignore the location question, then share | WhatsApp buttons appear within about 12 seconds | | |
| 17 | Print QR codes with 1, 3, 6 and 10 contacts at sticker size and scan each | All open. Note the largest number that scans easily | | |
| 18 | Tap Take Accident Photo, then Cancel while the browser is still asking | Camera stays off and the button comes back | | |
| 19 | With PostgreSQL and the Cloudinary secret: take a photo of a wall from a test QR, then delete that QR | Scan says deleted, and the photo is gone from the Media Library | | |
| 20 | With the Cloudinary secret: read the text after an upload, then open the link on another phone | "for 7 days", and the link starts with this site's address, not cloudinary.com | | |
| 21 | Tap Generate without the privacy box, then with it | First a message, then the QR | | |
| 22 | Enlarge the scan page with two fingers | It enlarges | | |

On **Android**, scan with the camera app or Google Lens and open the link in Chrome. On **iPhone**, scan with the Camera
app, which opens Safari. A link opened inside another app, such as WhatsApp, may block the camera: open it in the browser.

Tested by / date / phone model / browser version:

Delete the test photos in Cloudinary afterwards. They are not deleted automatically.
