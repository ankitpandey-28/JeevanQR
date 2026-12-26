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

## Backup and recovery

Neon's free plan can go back at most 6 hours; paid plans keep more. Also make your own copies, over the direct address:

```bash
pg_dump --format=custom --file=jeevanqr.dump "$DATABASE_URL_UNPOOLED"
pg_restore --clean --if-exists --dbname="$DATABASE_URL_UNPOOLED" jeevanqr.dump
```

`pg_dump` must be at least as new as the server. This was practised with PostgreSQL 17 on this computer, not with Neon.

Dumps contain personal data: encrypt them and delete them after a fixed time. **Restoring an old copy brings back people
who deleted their data since then.** Before going online again, compare `audit_logs` and delete them again.
