# If something goes wrong

Fill in before the pilot. Person in charge: ________ Stand-in: ________ Lawyer: ________

## First

1. Write down the time you noticed, what you saw, and everything you do.
2. Stop the harm (table below). Do not delete logs or databases: they are needed to find out what happened.
3. Say nothing is safe or solved until it was checked.

| What | Do |
|---|---|
| Site or database down | `/api/health`, then the status pages of Vercel and Neon. The 112 button works while the page itself opens |
| Bad release | Vercel > Deployments > promote the earlier one. Do not downgrade the database |
| Database address leaked | Neon: reset the password. Then the new addresses in Vercel, and deploy |
| Cloudinary secret leaked | Cloudinary: new key, Vercel, deploy, then delete the old key |
| `TOKEN_SECRET` leaked | **Do not just change it**: that stops every QR signed with it. See [LEGACY_QR_MIGRATION.md](LEGACY_QR_MIGRATION.md) |
| Personal data seen by others | Close the way in, then "Data breach" |
| Somebody's sticker is misused | `python manage.py revoke LINK`, after making sure who is asking |
| Forged QR codes appear | Older kind only. Tell the operator; decide on step 3 of the migration plan |
| Data lost or damaged | [BACKUP_AND_RECOVERY.md](BACKUP_AND_RECOVERY.md) |

## Data breach

From India's DPDP Rules, 2025, Rule 7, as printed on dpdpa.com. A lawyer has to confirm when it applies and what else does,
for example reporting to CERT-In, whose directions are said to allow only 6 hours.

1. **Call the lawyer at once.**
2. **Affected people, without delay:** what happened and when, what it can mean for them, what was done, what they can do, whom to ask.
   Most owners cannot be reached: the app does not ask for their own number or e-mail. Put a notice on the site too.
3. **Data Protection Board, without delay:** a description; then full details within 72 hours of noticing.

## Afterwards

Within a week, without blame: what happened, why, how it was noticed, what changes. Add a test for it.
