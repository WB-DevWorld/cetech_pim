# Laptop stack

A local bench in Docker for running the suite and looking at screens. It never points at the practice site or a store.

These versions are older than the ones CI tests now (Frappe 16.60.2, ERPNext 16.60.0 on 24 December 2026); moving the stack up is still to do. It is built on Frappe 16.52.0 and ERPNext 16.51.1 from the official `frappe/erpnext:v16.51.1` image (Python 3.14, Node 24), MariaDB 11.8, Redis 8.6.

## What it creates

| Thing | Purpose |
| --- | --- |
| Compose project `cetech-pilot09` | db, redis-cache, redis-queue, backend, worker, websocket, frontend |
| Site `test_site` | The Python suite. `allow_tests` is on |
| Site `pilot.localhost` | Browser work at http://localhost:8090 (bound to 127.0.0.1 only). Outgoing mail is muted |
| Image `cetech-pim-laptop:f16.52.0-e16.51.1` | The base image plus Frappe's test packages and an editable install of this app |

The working tree is mounted read-only over `apps/cetech_pim`, so Python and JS edits are live and the stack cannot change the repository. After a Python edit, restart `backend` and `worker`.

## Passwords

`DB_ROOT_PASSWORD` and `ADMIN_PASSWORD` come from an env file that lives outside the project folder, for example `C:\Users\<you>\CETECH-Private\pilot09\stack.env`. Generate both values yourself. Do not put that file, or any password, in this repository or the project folder.

## Start

From the repository root:

```bash
docker compose --env-file <private>/stack.env -f dev/laptop/compose.yml up -d --build
```

The first start creates both sites and takes several minutes. Later starts only refresh the bench config.

## Run the tests

```bash
docker compose --env-file <private>/stack.env -f dev/laptop/compose.yml exec backend bench --site test_site run-tests --app cetech_pim
```

```bash
node --test cetech_pim/tests/js/*.js
```

## After a change to a DocType, a patch, or a built-in rule

```bash
docker compose --env-file <private>/stack.env -f dev/laptop/compose.yml exec backend bench --site test_site migrate
```

Run the same command with `--site pilot.localhost` before a browser check, then restart `backend` and `worker`.

## Pilot site and the three test logins

`pilot_site.py` finishes the ERPNext setup wizard and creates the pilot logins on `pilot.localhost`. It refuses any other site. The three passwords are read from the environment and are not stored anywhere by the script:

```bash
docker compose --env-file <private>/stack.env -f dev/laptop/compose.yml exec -w /home/frappe/frappe-bench/sites backend ../env/bin/python ../apps/cetech_pim/dev/laptop/pilot_site.py setup
```

```bash
docker compose --env-file <private>/stack.env -f dev/laptop/compose.yml exec -w /home/frappe/frappe-bench/sites -e PILOT_EDITOR_PASSWORD -e PILOT_REVIEWER_PASSWORD -e PILOT_MANAGER_PASSWORD backend ../env/bin/python ../apps/cetech_pim/dev/laptop/pilot_site.py users
```

Set the three variables in your shell first. Each login gets exactly one PIM role, and the welcome email is off.

## A fresh site for a rehearsal

`frontend-rehearsal` is a second address, http://localhost:8091, onto a site called `rehearsal.localhost`. The site is not created by the stack. Create it when a clean install is wanted, inside the backend container:

```bash
bench new-site rehearsal.localhost --db-root-password "$DB_ROOT_PASSWORD" --admin-password "$ADMIN_PASSWORD" --mariadb-user-host-login-scope=%
```

```bash
bench --site rehearsal.localhost install-app erpnext
```

```bash
bench --site rehearsal.localhost install-app cetech_pim
```

Then finish the ERPNext setup and create the logins with `pilot_site.py`, with `PILOT_SITE=rehearsal.localhost` in the environment, load the setup data (`dev/pilot/README.md`), and run `dev/walk/steps/30_rehearsal.js` with `PILOT_BASE=http://localhost:8091`. To start again, drop the site with `bench drop-site rehearsal.localhost`.

## Upgrade check from 0.8.2

`upgrade_check/` holds two scripts for proving that a site on 0.8.2 upgrades in one step.

1. Put the 0.8.2 code in a scratch folder: `git archive main | tar -x -C <scratch>/cetech_pim_082`.
2. Start a one-off container from the laptop image on the stack's network, with the sites volume and with that folder mounted over `apps/cetech_pim`. In it, create `upgrade082.localhost`, install ERPNext and the app, and run `seed_082.py` from the `sites` folder.
3. In the normal backend container, which has the current code: `bench --site upgrade082.localhost migrate`, then run `verify_upgrade.py` from the `sites` folder. It prints one line per check and ends with ALL CHECKS PASSED.

## Stop, and start over

```bash
docker compose --env-file <private>/stack.env -f dev/laptop/compose.yml stop
```

`down -v` on the same project deletes both sites and their data. Nothing outside this project is touched.

## Notes

- Services do not restart with Docker Desktop. Start them when you need them.
- The network uses the fixed subnet 10.209.9.0/24, because Docker's default address pools were used up on the laptop this was first built on.
- There is no scheduler service. The app's one scheduled job (AI work that waits, every five minutes) does not run here by itself.
- If the site answers 502 after `backend` was restarted, restart `frontend` as well: its proxy keeps the backend's old address.
- Realtime is not wired for this stack: the browser console shows a refused socket connection (HTTP 400) on each page. Forms, lists, reports, and workflow actions work without it.
