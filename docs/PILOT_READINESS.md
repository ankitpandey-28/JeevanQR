# Pilot readiness

**Status: NOT READY.** Nothing here starts a pilot. JeevanQR has no government or hospital partner and must not claim one.

## Before the first real person

- [ ] Neon project with a separate branch for tests; `python manage.py check` prints PASS on both
- [ ] `SITE_OPERATOR` and `PRIVACY_CONTACT` filled in, in `frontend/js/config.js`
- [ ] Cloudinary secret on the server; a protected photo opens and is gone after deletion
- [ ] Every row of [MOBILE_TESTING.md](MOBILE_TESTING.md) done on one Android phone and one iPhone
- [ ] Printed stickers scanned in daylight, at night, wet and scratched
- [ ] Vercel preview tested with the test database
- [ ] A Neon restore practised, and a limit set for backups
- [ ] The questions in [PRIVACY.md](PRIVACY.md) answered by a lawyer
- [ ] A monitor calls `/api/health` every few minutes and alerts a person

## Onboarding, for 10 to 20 adults you know

1. Explain: this helps a bystander call your family. It does not call an ambulance. 112 comes first.
2. They read the notice, ask their contacts, and make the QR themselves.
3. They write down the delete code. It cannot be replaced.
4. Print the QR at least 4 cm wide and test it with two phones. Put it where a helper sees it without moving the
   injured person, on the outside of the helmet or on the vehicle.
5. Never post a picture of the QR online.

## Support

One named person reads `PRIVACY_CONTACT` daily. For a lost delete code: make sure that the person owns the QR, then
`python manage.py revoke LINK`. Never ask for a delete code by message.

## If something goes wrong

| What | Do |
|---|---|
| Site or database down | Check `/api/health`, then the Vercel and Neon status pages. The 112 button works while the page itself opens |
| Data leaked | Change the database password and Cloudinary secret, keep the logs, write down times, tell the affected people, ask the lawyer at once: the Board may have to be told without delay |
| Secret leaked | Change it at the provider first, then in Vercel. Do **not** change `TOKEN_SECRET` without checking: it breaks QR codes signed with it |
| Data lost | [POSTGRESQL_SETUP.md](POSTGRESQL_SETUP.md), then delete again whoever had deleted since the backup |
| Bad release | Vercel > Deployments > Promote the earlier one. Do not downgrade the database |

## Targets, to be measured in the pilot

Scan page details visible within 3 seconds on 4G for 95 of 100 scans; health check successful 99.5% of the time;
every deletion finished within a day. These are goals, not results.

Ask each participant: did it scan the first time, was it clear whom to call, what was confusing?
