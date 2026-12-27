# PostgreSQL setup

## Neon

1. Create a project at neon.com. The nearest region to India is **AWS Singapore (ap-southeast-1)**; there is none in
   India, so check whether storing data abroad is acceptable for you. The region cannot be changed later.
2. Copy two addresses from **Connect**: the pooled one (its host contains `-pooler`) and the direct one.
3. Create a second Neon branch for previews and tests, so that they never touch real data.

| Variable | Value | Used by |
|---|---|---|
| `DATABASE_URL` | Pooled address | The app |
| `DATABASE_URL_UNPOOLED` | Direct address | Schema changes only |

Neon's Vercel integration sets both names itself. Never commit them. Any other PostgreSQL works the same way.

On the free plan Neon sleeps after 5 minutes, so the first scan after that is slower. Consider a paid plan without
sleep before real use. In Vercel, choose the function region nearest to the database.

### This project's Neon setup

`neon.ts` declares the services (only PostgreSQL). Project `wild-brook-56465571`, AWS Singapore (`ap-southeast-1`), the same
place as the app on Vercel (`sin1`). Branches: `production` (the default) and `test`.

An older project in Ohio, `fragrant-king-55062901`, is kept until its owner decides otherwise. The app does not use it.

| File, ignored by git | Branch | Written by |
|---|---|---|
| `backend/.env`, read by the app | `test` | `neon env pull --branch test --file backend/.env` |
| `.env.local`, **not** read by the app | `production` | `neon deploy` |

So starting the app on your own computer never touches production.

## Create the tables

Put the variables in `backend/.env` (ignored by git), then from the `backend` folder:

```bash
python -m pip install -r requirements.txt
python -m alembic upgrade head
python manage.py check
```

Run the first two again after every update that adds a file to `backend/migrations/versions`, **before** deploying.
`python -m alembic downgrade base` deletes all tables and all data.

## Photo deletion

Set `CLOUDINARY_CLOUD_NAME`, `CLOUDINARY_API_KEY` and `CLOUDINARY_API_SECRET` on the server only. Without them photos
are not protected, not recorded and not deleted. To check it: scan a test QR, take a picture of a wall, delete the QR, and look in the
Cloudinary Media Library. The picture must be gone.

## Tests

They need a database whose name ends in `_test`. **All its tables are deleted.**

```bash
TEST_DATABASE_URL=postgresql://postgres@127.0.0.1:5432/jeevanqr_test python -m pytest -q
```

In PowerShell set it first: `$env:TEST_DATABASE_URL = "postgresql://..."`. Without it these tests are skipped.
Two tests make a backup. They need `pg_dump`; if it is not found, put its folder in `PG_TOOLS`, or they are skipped.

## Backup and recovery

See [BACKUP_AND_RECOVERY.md](BACKUP_AND_RECOVERY.md).
