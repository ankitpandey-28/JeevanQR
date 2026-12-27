# Deployment

## Environment variables

| Name | Needed | Meaning |
|---|---|---|
| `SITE_URL` | On a public server; recommended on Vercel | Permanent `https://` address put in every QR. If it is not set, Vercel's permanent address for the project is used (its shortest custom domain, or else `vercel.app`). Elsewhere QR codes are not made without it |
| `DATABASE_URL` | On Vercel and any public site | PostgreSQL address. See [POSTGRESQL_SETUP.md](POSTGRESQL_SETUP.md) |
| `DATABASE_URL_UNPOOLED` | On Neon | Direct address, for schema changes only |
| `CLOUDINARY_CLOUD_NAME`, `CLOUDINARY_API_KEY`, `CLOUDINARY_API_SECRET` | To protect and delete photos | Server only, never in the frontend |
| `TOKEN_SECRET` | **Not now**, see [LEGACY_QR_MIGRATION.md](LEGACY_QR_MIGRATION.md) | Signs the older kind of QR. Changing or losing it breaks every QR signed with it: keep a safe copy |
| `ALLOW_UNSIGNED_TOKENS` | If QR codes were printed before signing | `true` keeps them working, and accepts forged ones too. See [SECURITY.md](SECURITY.md) |
| `ALLOWED_ORIGIN` | Optional | The one other site that may call the API |
| `RATE_LIMIT_PER_MINUTE` | Optional | Writes per address and action, default 20, `0` turns it off |
| `DATA_DIR` | Optional | Folder that holds `database/` and `uploads/`, default the project folder |
| `NODE_ENV` | Outside Vercel | `production` on a public server |

Make a secret with `python -c "import secrets; print(secrets.token_hex(32))"`. Never commit it.

## Cloudinary

1. In Cloudinary open **Settings > Upload > Add upload preset**.
2. Set **Signing mode: Unsigned**, allowed formats `jpg`, and a folder such as `jeevanqr`.
3. Put the preset **name** in `frontend/js/config.js`. Never put the API secret in this project.
4. Run `node scripts/check-cloudinary.cjs`. It uploads one tiny picture for real and prints PASS or the reason
   it failed. Delete the picture afterwards.

## Vercel preview

Only in the project `jeevan-qr-5tb1`. **First the variables, then the deployment.**

**Never run `vercel link`, `vercel pull` or `vercel env pull` in this folder.** They can write over `.env.local`, which holds the addresses of the
production database and is read by the daily backup.

1. In Neon, give the branch `test` its own password, different from `production`: a new branch starts with a copy of the old one.
   Put the new addresses in `backend/.env`.
2. Optional: put the three `CLOUDINARY_` values in `backend/.env` too.
3. In a normal terminal window, because the script asks you a question:

   ```bash
   vercel login
   python scripts/set-preview-variables.py
   ```

   It makes sure that the addresses are those of the test database and that team, project and GitHub repository are right, shows a summary without
   values, and sends only after you type `yes`: to Preview, for the branch `neon-setup`. It stops if one of the variables already exists,
   in any environment. To change one, delete it in Vercel first.

   If the two database variables are already there, `python scripts/set-preview-variables.py --cloudinary` adds only the three `CLOUDINARY_` values.
   It stops unless both database variables are there exactly once, for Preview and `neon-setup` only, and it never changes them.

   If something fails halfway, the script asks Vercel again and lists each variable as CONFIRMED SENT, CONFIRMED NOT SENT or UNKNOWN. It never
   sends one twice and never deletes one. The key and the secret must have the form of real ones; only `check-cloudinary` shows that they work.
4. Deploy the branch: in the project, Deployments, the menu with three dots, Create Deployment, `neon-setup`. It must say **Preview**.

- The addresses in `.env.local` are **production**: never use them for a preview.
- `SITE_URL` is not needed on a preview: it uses its own address, so its QR codes open the preview. They stop working with it,
  so never print them for real people.
- **Do not add `TOKEN_SECRET`** before the plan in [LEGACY_QR_MIGRATION.md](LEGACY_QR_MIGRATION.md) is approved: alone, it stops every older sticker.

Then check it from the `backend` folder. The check makes sure that the preview uses the test database before it writes:

```bash
python check_preview.py https://ADDRESS-OF-THE-PREVIEW
```

If it says that Vercel asks for a login, make a "Protection Bypass for Automation" secret in the project's settings and put it in
`VERCEL_AUTOMATION_BYPASS_SECRET`, in the terminal only. Then do [MOBILE_TESTING.md](MOBILE_TESTING.md).

## Production, only after a separate approval

Production needs its own variables: the addresses of the Neon branch `production`, Cloudinary, and `SITE_URL`, the permanent address.
Create the tables **before** deploying: `python -m alembic upgrade head`. Automatic deployment of `main` is off in `vercel.json`;
removing `"main": false` turns it on again.

Without `DATABASE_URL` nothing is stored on Vercel: no location reports, no deletion, and registration is refused with error 503.

## Monitoring

`GET /api/health` answers 200 with the storage in use, or 503 if the database or its tables cannot be used. Let a
monitoring service call it. `"storage": "none"` on Vercel means that `DATABASE_URL` is missing. On Neon's free plan
frequent calls keep the database awake and use up its hours.

`vercel.json` runs the functions in Singapore (`sin1`). Change it if the database is elsewhere.

## A server with a disk

```bash
python -m pip install -r backend/requirements.txt
python -m uvicorn --app-dir backend app.main:app --host 127.0.0.1 --port 3000 --proxy-headers
```

Put an HTTPS server such as Caddy or nginx in front, set `DATA_DIR` to a folder that is backed up, and run
**one** process: the data files are not made for several at once.
