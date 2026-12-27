# Moving older printed QR codes to the new kind

**Status: a proposal. No sticker is refused. Approval is needed before step 3.** Ready in the code: the warning below, the list of
known stickers, and tests for every step.

## The problem

| | Older QR | New QR |
|---|---|---|
| Inside the code | Name, blood group, contacts and numbers, readable by anyone | A random code |
| Address | `/scan/eyJ...`, sometimes with `.signature` | `/scan#v2.` and 22 characters; a few test codes have `/scan/v2.` |
| Can be forged | **Yes, today** | No: an unknown code is refused |
| Can be switched off | Only on this site; the sticker stays readable | Yes, completely |

**What a forger can do:** make a code that opens on the real site with an invented name and the forger's own phone
number. A helper would call the wrong person. It gives no access to anybody's real data.

**Why wrong signatures are accepted:** the server checks a signature only if `TOKEN_SECRET` is set. Vercel's settings showed no
variables at all on 27 December 2026, so it is not set. The stickers made by that project therefore carry no signature,
unless a secret was set and removed earlier.

**What cannot be done:** a real unsigned sticker and a forged one look the same. The date inside does not help, because
a forger can write any date. Only a list of known stickers can tell them apart, and Vercel never stored one.
So during the replacement period forged codes cannot be blocked, only marked.

**The warning:** an older QR that is not on the list and not signed by this server still shows its details, and below the 112 button:
"Older QR. We cannot confirm who made it. Call 112 first. Never pay money or share a code", in English and Hindi,
with a link for the owner to make a new one. Real older stickers show it too. New QR codes never do.

## Settings and their effect

| `TOKEN_SECRET` | `ALLOW_UNSIGNED_TOKENS` | Unsigned stickers | Forged ones |
|---|---|---|---|
| not set (today) | either | Open | Open |
| set | `true` | Open | Open, if they have no signature |
| set | `false` | **Stop**, except those in the database | Refused |

New codes work the same in all three rows. Never change a `TOKEN_SECRET` that has signed printed codes.

## Plan

1. **Now, with the next release.** Every new QR is the new kind. Settings stay as they are, so every old sticker opens, with the warning.
2. **Replace, at least 6 months.** Tell owners, on the site and in person: make a new QR, stick it over the old one,
   destroy the old one. Nobody can be told individually, because no addresses are known.
   For an owner who cannot replace a sticker, put it on the list of known ones: `python manage.py keep LINK` shows the name and the
   last digits of the numbers. Ask the owner for the full numbers, then repeat with `--apply` and give them the delete code.
   Old JSON records can be imported at once ([DATA_MIGRATION.md](DATA_MIGRATION.md)).
3. **Close, on an announced date, after your approval.** Set a new `TOKEN_SECRET` and leave `ALLOW_UNSIGNED_TOKENS` at `false`.
   Known stickers keep opening. Others show that the QR is not valid, and the 112 button.
4. **If too many real stickers stop,** set `ALLOW_UNSIGNED_TOKENS=true` and deploy again. All of them open again.

Before step 3, check in Vercel that no `TOKEN_SECRET` was ever set, and scan at least three real old stickers.

## Timetable for ending support, once approved

| When | What |
|---|---|
| Release day | New kind for everyone, warning on older ones, message to owners |
| Month 3 | Remind owners. Count how many replaced or kept their sticker |
| Month 5 | Show the end date on the site |
| Month 6 | Step 3, on a weekday, with someone watching. Step 4 stays possible for good |
| Month 12 | Decide whether reading older codes is removed from the program |

If forged codes are really seen in use, step 3 can come earlier: a wrong number in an accident is worse than the 112 button alone.

## What to tell owners

> Your older JeevanQR sticker still works. It holds your name and your family's numbers inside the code, and anyone who
> scans it can read them, even without our site. Please make a new QR, stick it over the old one, and destroy the old one.
>
> आपका पुराना JeevanQR स्टिकर अभी चलता है। इसमें आपका नाम और परिवार के नंबर कोड के अंदर ही हैं और कोई भी उन्हें पढ़ सकता है।
> कृपया नया QR बनाएं, उसे पुराने के ऊपर लगाएं और पुराने को नष्ट कर दें।

## Decisions needed

1. Is the plan approved, and how long should the replacement period be?
2. Roughly how many stickers were printed, and by whom?
3. If almost none were given out, step 3 could come at once.
