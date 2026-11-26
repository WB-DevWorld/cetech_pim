# Practice site: pim.cetechbpa.com

What was used on 12 Nov 2026 to take the site from cetech_pim 0.8.2 to 0.9.0. Every change to that site needs Frank's go-ahead (rule 3 in `CLAUDE.md`). Nothing here holds a password or a token.

The site runs on 49.12.212.170 as the Dokploy compose `cetecherpnext-erpfrontend-q1zikz` (project Cetech-Erpnext-PIM, service erp-frontend). The server also runs other projects; leave them alone. The image name comes from the Dokploy Environment value `FRAPPE_SUITE_IMAGE`.

| File | What it is for | Changes the live site |
| --- | --- | --- |
| `Dockerfile.pim-0.9.0` | The 0.9.0 image: the running image by digest, with only `apps/cetech_pim` replaced. Build context is a folder `ctx/` holding `git archive v0.9.0` without `CLAUDE.md`, `.github`, `dev/laptop`, `dev/walk` | No |
| `rehearse_upgrade_on_copy.sh` | On the server: restore a backup into a throwaway site on its own network, migrate with the new image, run the checks, load the setup files twice, remove everything | No |
| `rehearse_migrate_on_copy.sh` | On the server, for any later version: restore a backup into a throwaway site on its own network, count the records, migrate with the new image, count again, run `check_after_migrate.py`, remove everything | No |
| `upgrade_site.sh` | After the owner's Deploy: checks that the containers hold the version named, backs up, migrates, compares the record counts before and after, runs `check_after_migrate.py` | Yes |
| `nightly_backup.sh` | The nightly backup for decision D15, to be started by cron on the server. Installed on 18 Nov 2026 as `/usr/local/sbin/cetech-pim-backup.sh`, started by `/etc/cron.d/cetech-pim-backup` at 01:30 UTC (see `CLAUDE.md`, D15 and item 18). To stop it, delete the cron file | Yes, once installed |
| `load_example_items.sh` | Backs up, then loads the four example Items into the site's ERPNext with Data Import, and shows that no price, stock or PIM record changed | Yes |
| `try_examples_on_copy.py` | Used by `rehearse_migrate_on_copy.sh ... examples`: on the throwaway copy, loads the example products and removes them, and says whether everything is as before. Refuses the real site | No |
| `rehearse_three_logins_on_copy.sh` | The same throwaway copy, then one product from nothing to a store plan as the three pilot logins | No |
| `check_after_upgrade.py` | The checks used for the first upgrade, 0.8.2 to 0.9.0, on a site with no PIM data. Reads only | No |
| `check_after_migrate.py` | Checks after any later `bench migrate` on a site in use. Reads only. With `counts` it prints one line of record counts, to take before and after | No |
| `flow_as_three_logins.py` | One product through Editor, Reviewer and Manager by the document rules. Creates records, so it refuses to run on the real site | Refuses |
| `live_readonly_checks.py` | What each of the three logins may and may not do. Reads only | No |
| `pilot_users_site.py` | Creates the three pilot logins, one role each, no welcome email. Passwords come from the environment | Yes |
| `named_users_site.py` | Do not run it again on the site: since 18 Nov 2026 the three logins it made carry their owners' real addresses, and it would make new ones on the test domain. Created the three named pilot logins (Amanda, Juan, Jeremy), one role each, no welcome email and no password. With `link` it prints the address of the site's own set-password page for one of them, good once; the person types the password there | Yes |
| `second_team_logins.sh` | The second team of testers of 23 Nov 2026: Wisdom, Richmond and Enoch (PIM Editor each) and the two shared logins All4One (PIM Reviewer) and Joint (PIM Manager). `status` reads only; `create` backs up the database and makes the five, no welcome email and no password; `links` prints the site's own set-password address for each, good once. Switch the two shared logins off after the test | `create` and `links`: yes |
| `third_team_logins.sh` | The third team of testers of 26 Nov 2026: Nasira, Lucky and Daniel (PIM Editor each, new), who use the second team's two shared logins All4One and Joint. `status` reads only; `create` backs up the database, makes the three, and makes sure the two shared logins are switched on, hold their one role and may be signed in at six places; `links` prints the site's own set-password address for each of the three, good once (`links all` for the two shared ones as well, which otherwise keep their passwords) | `create` and `links`: yes |
| `land_on_pim.py` | Saves named catalogue logins once, so that the rule from 0.11 gives them the PIM as their starting page. Prints, for each, that roles, stored password and enabled are unchanged | Yes |

## The order that was followed

1. Backup: `bench --site pim.cetechbpa.com backup --with-files`, and a copy off the server into a private folder outside the project.
2. Pilot logins: `pilot_users_site.py`, with the three passwords passed on the input stream into the environment.
3. Build the image on the server from `Dockerfile.pim-0.9.0`. Check it in a container with no network.
4. Rehearse: `rehearse_upgrade_on_copy.sh`.
5. Publish the image to GHCR. The server's own sign-in can only download, so the owner signs the server in with a token that may publish, and it is signed out again afterwards.
6. The owner sets `FRAPPE_SUITE_IMAGE` to the published digest in Dokploy and presses Deploy.
7. A fresh backup, then `bench --site pim.cetechbpa.com migrate`, then `check_after_upgrade.py`.
8. Load the setup files with `dev/pilot/load_import_files.sh`, then `check_after_upgrade.py pim.cetechbpa.com loaded`.
9. `rehearse_three_logins_on_copy.sh` and `live_readonly_checks.py`.

Send queries and scripts to the server as a file on standard input. Table names in backticks inside nested quotes are run by the shell as commands.

## Going back

Set `FRAPPE_SUITE_IMAGE` to the earlier digest, Deploy, and restore the backup taken in step 7 with `bench --site pim.cetechbpa.com restore`. The digests are in the progress log in `CLAUDE.md`.
