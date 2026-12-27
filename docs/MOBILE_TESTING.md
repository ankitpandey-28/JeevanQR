# Test checklist for real phones and stickers

Automated tests use a stand-in camera and network. They do not show that a real phone works.
**Until somebody fills this in, every row is NOT VERIFIED.** Write PASS, FAIL or a note; never PASS for something not done.

## Before you start

1. Use the **preview**, not the live site, and invented names. `python check_preview.py ADDRESS` must show 0 failed.
2. If the preview asks for a Vercel login, sign in on the phone too, or change Deployment Protection in Vercel.
3. The site must be open over `https://`. Phones block the camera otherwise.
4. Make a QR with two contacts whose phones you can check. Tell them it is a test. Write down the delete code.
5. On Android, scan with the camera app or Google Lens and open the link in Chrome. On iPhone, use the Camera app, which opens
   Safari. A link opened inside WhatsApp may block the camera: open it in the browser.

**Never really call 112 for a test.** Look at the number in the dialler and go back.

## Phones

| # | Do | Expected | Android Chrome | iPhone Safari |
|---|---|---|---|---|
| **Scan** | | | | |
| 1 | Scan the QR | The page opens without login; name, blood group and contacts within a few seconds | | |
| 2 | Tap Generate without the privacy box, then with it | First a message, then the QR | | |
| 3 | Enlarge the scan page with two fingers | It enlarges | | |
| **Camera** | | | | |
| 4 | Tap Take Accident Photo | The browser asks for the camera | | |
| 5 | Tap Cancel while it is still asking | The camera stays off, the button comes back | | |
| 5a | Tap Take Accident Photo and do not answer the question | After 5 seconds Use Phone Camera App appears, after 20 the button comes back with an explanation | | |
| 5b | Open the page on a slow connection and tap the camera button at once | "Loading the details", no error. The button works once the name is shown | | |
| 5c | Turn on airplane mode, open the link, turn it off again after a few seconds, then open the camera and tap Cancel | The contacts appear and stay, the camera light goes off | | |
| 6 | Allow it | Live picture from the back camera, inside the page | | |
| 7 | Tap Capture | Your photo is shown and the camera light goes off | | |
| 8 | Block the camera and tap again | Clear message, and Use Phone Camera App works | | |
| 9 | Cover the camera and capture | "completely black", nothing sent | | |
| 10 | Switch apps or take a call during the preview | The camera turns off and can be opened again | | |
| **Photo upload** | | | | |
| 11 | Wait after a capture, with the Cloudinary secret set | "Photo uploaded" and "for 7 days" | | |
| 12 | Open the link on another phone | The photo opens; the address is this site's, not cloudinary.com | | |
| 13 | Take a photo from an older QR, or without the secret | "The photo was not sent", and a button that explains the public link. Sent only after a tap there | | |
| **Location, WhatsApp, calls** | | | | |
| 14 | Share the photo to two contacts, allow location | One WhatsApp button for each contact | | |
| 15 | Tap each one | WhatsApp opens the right chat, with photo link, location and patient details. Nothing is sent before you press Send | | |
| 16 | Send it, open both links on the other phone | The photo and the right place open | | |
| 17 | Block location, then share | The message has the photo and says that location is not available | | |
| 18 | Ignore the location question, then share | The buttons appear within about 12 seconds | | |
| 19 | Tap Auto-Share Location | WhatsApp opens with the location | | |
| 20 | Tap Call for a contact | The dialler shows +91 and the right number. Do not call | | |
| 21 | Tap Call 112, and 1033 | The dialler shows the number. **Do not call** | | |
| **Bad network** | | | | |
| 22 | Set the phone to 3G or 2G and scan | The 112 button first, then the details | | |
| 23 | Open the camera, turn on airplane mode, capture | Upload fails, the photo stays, Retry works when back online | | |
| 24 | Turn on airplane mode, reload the scan page | The browser says that there is no internet. Without internet the page cannot open | | |
| **Switching off** | | | | |
| 25 | Delete the QR with a wrong code, then with the right one | Refused, then "Deleted from the server" | | |
| 26 | Scan it again, and open the photo link of row 12 | "The owner has deleted this QR code"; the photo is gone, also from the Cloudinary Media Library | | |
| 27 | Operator: `python manage.py revoke LINK` for another QR, then scan it | The same message | | |

## Printed stickers

Print at 2.5, 4 and 6 cm, on the material that will really be used.

| # | Do | Expected | 2.5 cm | 4 cm | 6 cm |
|---|---|---|---|---|---|
| 28 | Daylight, from 20 to 30 cm | Opens at the first try | | | |
| 29 | Night, street light only; then with the phone's torch | Opens, at least with the torch | | | |
| 30 | Phone camera, Google Lens, one other QR app | All open the same page | | | |
| 31 | Wet, dusty, on a curved helmet | Opens | | | |
| 32 | Scratch it, then cover a corner that has no large square | Opens. Note when it stops | | | |
| 33 | An older sticker with 1, 3, 6 and 10 contacts | Opens with the "Older QR" warning. Note the largest number that scans easily | | | |
| 34 | Stick a new QR over an old one | Only the new one is read | | | |
| 35 | A sticker that was switched off | "The owner has deleted this QR code" | | | |

## Result

| | Android | iPhone |
|---|---|---|
| Model and system version | | |
| Browser version | | |
| Tested by, date | | |
| Address of the preview | | |

Copy the results into [TEST_REPORT.md](TEST_REPORT.md). Delete the test QR codes, and look in Cloudinary for test photos that stayed.
