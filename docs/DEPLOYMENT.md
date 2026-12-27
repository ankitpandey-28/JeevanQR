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

```bash
vercel login
vercel link --project jeevan-qr-5tb1
vercel env ls                                   # names only: is anything there for Preview already?
vercel env add DATABASE_URL preview --sensitive           # Neon branch TEST, pooled, from backend/.env
vercel env add DATABASE_URL_UNPOOLED preview --sensitive  # Neon branch TEST, direct, from backend/.env
vercel env add CLOUDINARY_CLOUD_NAME preview
vercel env add CLOUDINARY_API_KEY preview
vercel env add CLOUDINARY_API_SECRET preview --sensitive
vercel                                          # without --prod: a preview
```

- Shorter, for the branch `neon-setup`: `vercel login`, then `python scripts/set-preview-variables.py`. It copies the values of the test branch
  from `backend/.env`, only for Preview, and shows none of them. Then deploy the branch again.
- Choose only **Preview** for these. The addresses in `.env.local` are **production**: never use them here.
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

Without `DATABASE_URL` nothing is stored on Vercel: no location reports and no deletion.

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
