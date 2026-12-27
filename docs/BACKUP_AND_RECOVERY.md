# Backup and recovery

**A daily encrypted backup of production is set up on the owner's computer.** A run started by the schedule passed on
27 December 2026 at 12:31. A second copy of the key and of the files does not exist yet.

## Two ways

| | Neon: go back in time | Own backup file |
|---|---|---|
| Protects against | A mistake noticed quickly | A mistake noticed late, or loss of the Neon account |
| Reaches back | 6 hours on the free plan | As long as you keep files |
| Tried on 27 December 2026, invented data | PASS: 3 of 3 profiles back after emptying the tables | PASS: made in 16 s, restored in 20 s, deleted QR stayed deleted. Encrypted ones: PASS, 24 s |

## Set up the daily backup

On a Windows computer with PostgreSQL 18's tools, and `.env.local` holding the production address:

```bash
powershell -ExecutionPolicy Bypass -File scripts/schedule-backup.ps1
```

| What | Where |
|---|---|
| Encrypted backups | `C:\Users\YOU\JeevanQR-backups`, or `-Folder` |
| Key and log | `%LOCALAPPDATA%\JeevanQR` |
| Task | "JeevanQR backup" in Task Scheduler, daily at 13:00, or `-At` |

It only reads the database. If the computer is off at 13:00, it runs when it is on again and you are signed in.

**Keep a second copy of `backup.key`** in a password manager. Whoever loses it loses all backups; whoever has it and a backup can read
everybody's details. Never keep both together, and never in git, chat or e-mail.
Also copy the backup folder to a second place every week: a broken or stolen computer takes its backups along.

To stop: `Unregister-ScheduledTask -TaskName "JeevanQR backup"` in PowerShell.

## How long backups are kept

**30 days**, then the daily run deletes them. It does so only after a new backup was made and read back, never keeps fewer than
7, and touches no other files. This limit is a proposal for the lawyer, see [PRIVACY.md](PRIVACY.md).

## Look after it

- Weekly: the last line of `backup.log` must say PASS with a recent date. Nothing sends an alarm.
- Monthly: a test restore, as below.

## Make one by hand

From `backend`, with the packages of `requirements-backup.txt`:

```bash
python manage.py backup --folder FOLDER --key-file KEY --keep-days 30 --env-file ../.env.local --tools "C:/Program Files/PostgreSQL/18/bin"
```

`--env-file ../.env.local` is **production**. Without it, the database in `backend/.env` is used, which is the test branch.
The copy is encrypted (AES-128 with a check against changes, "Fernet") before it reaches the disk.

## Restore

Always into a **new, empty** database, never over the one in use; the command refuses both.

1. In Neon, make a new database or branch, and put its **direct** address in `RESTORE_DATABASE_URL` for this window only.
2. `python manage.py restore FILE --key-file KEY --tools "C:/Program Files/PostgreSQL/18/bin"`. A damaged file or a wrong key is refused.
3. Compare the counts it prints with what you expect.
4. **Delete again** whoever deleted their data after the backup: compare `audit_logs` in both databases, and use
   `python manage.py revoke LINK`, or ask the owners.
5. Run `python -m alembic upgrade head` and `python manage.py check` against it.
6. Put the new addresses in Vercel, deploy, scan a test QR. Keep the old database until all is confirmed.

## Go back in time with Neon

Neon console > Branches > New branch, parent `production`, from a time just before the mistake. Check it, then do steps 4 to 6.
A deliberate return to an earlier time brings back people who deleted their data since then.

## Targets, not measured in a real incident

| | Target |
|---|---|
| Most data lost | A few minutes within Neon's 6 hours, otherwise 24 hours |
| Site back | 2 hours after someone starts |

During an outage new QR codes show the 112 button but no details. A paid Neon plan has a longer history and no sleep.
