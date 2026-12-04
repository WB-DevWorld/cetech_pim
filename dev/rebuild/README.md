# Rebuilding the PIM site from production's backup

The PIM site (`pim.cetechbpa.com`) is rebuilt from a backup of today's production (`cloud.cetechbpa.com`), with the PIM and the store app on top. Production keeps moving while the build is made ready, so the rebuild has to be repeatable: the first rebuild, every catch-up after it, and the last catch-up at go-live are the same steps. Frank's decisions behind it: `Claude outputs/go_live_72h_2026-11-27/01_HANDOVER_REBUILD.md` and the brief of 28 November 2026 (Lane 1).

Nothing here contacts production. The source is its backup in storage (bucket `cetech-frappe-prod-backup`, read with a read-only key). Production's secret key is not copied: the copy keeps a key of its own, so production's stored passwords cannot be opened on it.

## The files

| File | What it does |
| --- | --- |
| `rebuild.sh` | The steps, run on the PIM server as root (or on the laptop for a rehearsal) |
| `fetch_backup.py` | Lists the bucket and fetches the newest backup set: the database and the public files only |
| `site_steps.py` | The steps that run inside a bench on one site: counts, switching off what reaches outside, removing the staff chat, the quiet check, the PIM layer out and in, the set-up after a swap, roles |

## The order

1. **Fetch.** `KEYFILE=<root-only file> rebuild.sh fetch` writes `$WORK/prod/<stamp>/` with the database, the public files and `MANIFEST.txt` (sizes, sha256, whether the database reads to the end). The private files (staff chat attachments, import sheets) and production's site config stay in storage on purpose. The key file is written for this one command and removed after it.
2. **Rehearse.** `rebuild.sh rehearse $WORK/prod/<stamp>` on a throwaway copy with its own network, database and cache:
   1. an empty site, with the scheduler paused and email muted in its config before anything is restored;
   2. the database and public files restored;
   3. counted (these are "the counts read from the backup");
   4. everything that reaches outside switched off, before any migrate (list below), and what was on written to `muted.json`;
   5. the staff chat's messages and everything hanging on them removed, with their File records; channels and members stay;
   6. apps the backup lists but the image does not carry taken off the list (production's `offsite_backups`, which is also the app that uploads production's backups; without its code nothing on the copy can upload). From the base that adds `offsite_backups` (plan step 10.3, 4 Dec 2026) the image carries it, so it stays: what stops an upload to production's bucket is then step 4's switch-off, a stored secret that cannot be opened on the copy (it was made with production's encryption key), and the nightly copy's refusal of production's bucket. After a catch-up or a swap, S3 Backup Settings holds production's values again: run `dev/practice_site/backup_copy_settings.py prepare` and Frank types the backup key again;
   7. migrate to the image's versions; the PIM and the store app installed;
   8. counted twice more and compared;
   9. the PIM's checks and the store app's checks;
   10. the quiet check, and mail sent and errors since the restore.
   A clean rehearsal leaves `$WORK/rehearsals/<stamp>/`; the swap refuses a backup without one.
3. **Swap.** On the real site, the same steps after a fresh backup of it (copied to the laptop), then the set-up after a swap (`site_steps.py <site> setup`: PIM Settings, 14 backups kept as decision D15 says (production's System Settings keep 3), the stores and sales surfaces of decision D29 with sending Disabled, an empty store connection for the staging shop), the PIM roles for the logins Frank names, and the scheduler started only after the quiet check passes. Email stays muted until Frank decides otherwise.

## What "switched off" covers

Site config `pause_scheduler` and `mute_emails`; the scheduler in System Settings; every switch with "enable" in its name on S3 Backup Settings, Dropbox Settings, Google Drive, Google Settings, Push Notification Settings, CRM Twilio, CRM Exotel, CRM Enrichment, Raven Settings (its AI) and on `offsite_backups`' own records; every Webhook, Notification, Auto Email Report, Google Calendar and Google Contacts sync; incoming and outgoing on every Email Account; the SMS gateway address; mail waiting to go is marked as not to be sent. `muted.json` holds what was on, so each can be switched on again on purpose when the build becomes production.

## How PIM work done on the new site survives a catch-up

The rebuild replaces the whole database with production's. Production has no PIM records, so before a catch-up the site's **PIM layer** is written out, and after the new copy is migrated and both CETECH apps are installed it is loaded back (`site_steps.py <site> layer-export <dir>` and `layer-import <dir>`; `rebuild.sh rehearse <folder> layer <dir>` proves it on a copy). The PIM layer is:

- every record of every record type of the two CETECH apps (products, items, offers, listings, sealed copies, settings, the store app's records), including their single settings and their stored passwords (opened with the site's own key, which a catch-up keeps);
- the ERPNext Items the PIM's items point at, with their child rows. On loading, only the Items the new copy lacks are made (the Items the PIM made itself, with CT codes); Items production has are kept as production has them;
- what hangs on PIM records in Frappe's tables: files (and the files on disk), comments, versions, to-dos, workflow actions, shares, tags, follows, activity;
- the PIM roles of logins that exist in production (a login that is not in production is listed, not made);
- the PIM's number counters (CT codes, record codes), never moved backwards.

After loading, it checks that every table holds what was exported and that every PIM item still has its ERPNext Item. An Item production deleted or renamed since the last copy shows up there by name, for a person.

What does not survive a catch-up: anything done on the new site outside the PIM layer (an ERPNext record typed there by hand, a login made there). During the build period those belong in production, which is copied again; once the build becomes production, nothing is copied any more.

## Not done yet

- The swap is written above step by step and is run by hand, with its output kept, on its first use; `rebuild.sh swap` refuses until then.
- The rehearsal on the server waits for Frank's yes to run commands as root there (28 November).
