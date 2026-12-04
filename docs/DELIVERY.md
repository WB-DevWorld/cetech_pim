# How a change reaches the practice site

This is the route every change takes, from an idea to `pim.cetechbpa.com`. It is written so that the
work can stop at any point and still be usable, and so that someone else can pick it up.

The rule behind it: **`main` always works.** Work is done in small slices. A slice is one improvement
with its tests, its line in the changelog and, where staff see it, its line in the staff guide.
A slice is finished or it is not on `main`. Nothing half-built is merged.

## The route

| Step | What happens | Who or what does it |
|------|--------------|---------------------|
| 1. Build | One slice on a branch cut from `main`. Tests are written with it. | Developer |
| 2. Test on the laptop | Python suite in a real bench, JS tests, lint, and a look in the browser as Editor, Reviewer or Manager. New on-screen text is listed with `dev/wording/list_new_text.py` and read against the wording rules (`CLAUDE.md`, rule 12). | Developer (`dev/laptop/README.md`) |
| 3. Check on GitHub | Every push to a pull request, and every push to `main`, runs lint, the JS tests and the full Python suite on a fresh install. | Automatic (`.github/workflows/ci.yml`) |
| 4. Merge | The branch is moved onto `main` on both remotes, only when step 3 is green. | Developer, on the owner's word |
| 5. Release | The version in `cetech_pim/__init__.py`, the changelog section and a tag `vX.Y.Z` on both remotes. | Developer |
| 6. Image | The suite image with that version in it: the pinned base image with only `apps/cetech_pim` replaced. | Automatic on a version tag, on the base named in `dev/image/BASE_IMAGE` (`.github/workflows/suite-image.yml`). In use since 0.11.0. The same recipe can still be run by hand on the server (`dev/image/Dockerfile`) |
| 7. Rehearse | The upgrade is run on a throwaway copy of the site made from a fresh backup. | `dev/practice_site/rehearse_migrate_on_copy.sh` |
| 8. Deploy | The image name is set in Dokploy and Deploy is pressed. | The owner |
| 9. Upgrade | Backup, `bench migrate`, record counts before and after, checks. | `dev/practice_site/upgrade_site.sh`, on the owner's word |

Steps 1 to 7 change nothing that staff use. Steps 8 and 9 do, and happen only when the owner says so.

Step 6 relies on a one-time setting the owner made on 12 Nov 2026 (decision D17): GitHub, package
`cetech-frappe-suite-pim`, Package settings, Manage Actions access, repository `cetech_pim` with the
role Write. Without that setting the workflow stops with a notice instead of an error.

## Two apps, one image (from 0.14)

The store app, `cetech_commerce_bridge`, is a second repository with the same route (`cetech_commerce_bridge/docs/DELIVERY.md`). The site runs one image that holds every app, built in two layers: this repository's workflow builds the suite image with the PIM in it, and the store app's workflow adds the store app on top of that image. A release of the PIM is therefore followed by a rebuild of the store app's image on the new base, and it is that second image the site runs once the store app is on it.

## The other eleven apps (from 18 Nov 2026)

Frappe, ERPNext and the nine other apps sit in a base image under the CETECH apps. The first one
was built in October from branches, so building it again would have taken whatever those branches
held that day. From now on they are updated like this:

1. `dev/base-image/APPS` lists each app with its version and its release's commit. To update an
   app, change its line and mark it `replace`. Frappe itself cannot be replaced this way.
2. The workflow `Base image` (`.github/workflows/base-image.yml`, started by hand) takes the image
   named in `dev/base-image/BASE`, puts each marked app in again from its release tag (and stops
   if the tag is not the commit written down), rebuilds that app's screen files and translations,
   and checks that every other app, the Python environment and the other screen files are the
   same before it publishes. The same steps run on the laptop with `dev/base-image/prepare.sh`,
   `docker build -f dev/base-image/Dockerfile` and `dev/base-image/check.sh`.
3. Its digest goes into `dev/image/BASE_IMAGE`; the GitHub checks of both CETECH apps are moved
   to the same versions; then the PIM image and the store app's image are built on it as usual,
   rehearsed, deployed and upgraded (steps 6 to 9). The rehearsal then also runs the updated
   app's own upgrade steps on a copy of the site.

The first such update moves ERPNext from 16.51.1 to 16.53.0, which closes the twelve security
advisories GitHub listed for 16.51.1 on 6 Nov 2026.

### Adding an app the base does not have (from 4 Dec 2026)

`dev/base-image/APPS` also takes the action `add`: an app the base lacks, fetched by its commit
(some of Frappe's apps have no release tags) and installed without its dependencies. The Python
packages it needs and the base lacks are the lines of `dev/base-image/PACKAGES`, each pinned with
its sha256 from PyPI and installed with `--no-deps --require-hashes`. `check.sh` proves that only
the added app, those packages and the two app lists in `sites/` differ from the base, that the base
had none of them, and that the added app's code imports. The first such app is Frappe's
`offsite_backups`, for the nightly copy of the site's backups to Backblaze (plan step 10.3); its own
pins would have moved `boto3` and `google-api-python-client` under Frappe, which is why it goes in
without them. When the full base is built again (Frappe moves), each `add` line is run again on it.

### When Frappe itself moves (from 19 Nov 2026)

The recipe above cannot change Frappe: Frappe builds every app's screen files and sets the shared
Python environment. `dev/full-base/` builds the whole base from nothing instead: Frappe and each
app at the commit written in `dev/full-base/APPS`, with Frappe's own build images named in
`dev/full-base/TOOLS`. The workflow `Full base` (`.github/workflows/full-base.yml`) runs on a push
to a branch named `base/full-...` that changes those files, builds on GitHub (it needs about
45 GB of disk), compares the result with the base in `dev/image/BASE_IMAGE` (`check.sh`) and
publishes it as `full-base-frappe-<version>-<commit>`. Its digest then goes into
`dev/image/BASE_IMAGE`, the GitHub checks of both apps move to the same Frappe and ERPNext, and
the rest is steps 6 to 9 as usual. Apps that build their screens with Frappe's own interface
library (CRM, Learning, Insights) must move to their releases for the same Frappe.

## What a version number means

- `0.10.0` to `0.10.1`: fixes only. No new patch for the site, no contract change.
- `0.10.x` to `0.11.0`: something new for staff or the site. The changelog has an "Upgrading" note.
- Every version can be installed fresh, and upgraded to from the version before it with `bench migrate`.

## If the work stops

Whatever is on `main` is a working version. To see where things stand:

- `CLAUDE.md`: the rules, the decisions (D1 and up), what is built, and a dated progress log.
- `CHANGELOG.md`: what each version changed and what an upgrade needs.
- `docs/PILOT_STAFF_GUIDE.md`: what staff are told.
- `dev/practice_site/README.md`: every script used on the practice site and whether it changes the site.
- The site itself: `check_after_migrate.py <site>` prints the version on record and the state of the checks.

To carry on: read `CLAUDE.md`, bring up the laptop stack (`dev/laptop/README.md`), run the suite, cut a branch from `main`.

## What is not automatic yet, and why

| Thing | State | What it waits for |
|-------|-------|-------------------|
| Deploy and upgrade of the practice site | By hand, scripted | The owner presses Deploy and gives the word for each change (rule 3). Decision D18 |
| Nightly backup of the practice site | Installed 18 Nov 2026 (decision D15), 01:30 UTC, 14 kept on the server | - |
| Nightly copy of that backup to Backblaze (plan step 10.3) | Written and proven on the laptop against a stand-in bucket, 4 Dec 2026: `offsite_backups` added to the base (below), `dev/practice_site/copy_backup_to_bucket.py` run by `nightly_backup.sh`, 14 sets kept in the bucket | The owner's bucket and key, typed by him on the site's S3 Backup Settings; the new base and images, his Deploy, and his word for the server step |
| Upgrade rehearsal in the GitHub check | Not built. The rehearsal runs on the server, on a copy of the real site | Would need a copy of site data on GitHub, which is not wanted |
| Sending to a store | Not built | Decision D13 |
