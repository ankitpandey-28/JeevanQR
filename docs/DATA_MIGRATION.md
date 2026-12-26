# Moving the JSON data to PostgreSQL

Status: the tool is ready and tested with invented data. **It has not been run on real data.**

From the `backend` folder, with `DATABASE_URL` set and the tables created:

```bash
python manage.py import-json            # dry run, saves nothing
python manage.py import-json --apply    # copies the files to backups/, then imports
```

`--folder` reads another folder, `--backups` changes where the copies go.

- Reads `users.json`, `revoked.json`, `accident_logs.json` and `photos.json`. They are never changed or deleted.
- Shows imported, skipped and failed records by their number in the file, never by name or phone number.
- Safe to run again. A QR that is already known is skipped, never overwritten, and a deleted one is not brought back.
- A record with an invalid number or missing name fails alone. A file that cannot be read stops everything.
- Everything is one transaction: if the connection drops, nothing is saved.
- Old delete codes keep working.

Stop the old server first, so that nobody registers during the import. Keep `revoked.json` where it is: the app
still reads it, so QR codes deleted earlier stay off even before the import.

QR codes made on Vercel were never stored anywhere, so they cannot be imported. They keep opening.

## Going back

Remove `DATABASE_URL` and the app uses the JSON files again. **QR codes made with PostgreSQL then stop working**, and
deletions made there are not known. After the first new QR is printed, repair PostgreSQL instead of going back.
