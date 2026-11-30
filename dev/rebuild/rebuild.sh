#!/bin/bash
# Rebuild the PIM site from production's backup, with the PIM and the store app on top.
# One repeatable script for the first rebuild, for every catch-up while production moves on,
# and for the last catch-up at go-live. How each step works: dev/rebuild/README.md.
#
#   rebuild.sh fetch                    newest production backup from storage into $WORK/prod/<stamp>/
#   rebuild.sh rehearse <folder> [layer <folder>]
#                                       a throwaway copy from the backup in <folder>; with "layer", also
#                                       loads a PIM layer (to prove a catch-up keeps PIM work); removed at
#                                       the end unless KEEP=1
#   rebuild.sh swap <folder> --confirm [carry]
#                                       the same on the real site, after a fresh backup; with "carry", the
#                                       site's PIM layer is exported first and loaded again afterwards
#                                       (a catch-up). Refuses unless <folder> passed a clean rehearsal.
#
# Settings by environment (defaults for the PIM server):
#   BACKEND   the real site's backend container   (cetecherpnext-erpfrontend-q1zikz-backend-1)
#   SITE      the real site                         (pim.cetechbpa.com)
#   IMAGE     image for the copy                    (the image BACKEND runs)
#   WORK      working folder                        (/root/cetech-rebuild)
#   APP_PIM, APP_BRIDGE  folders mounted over the two CETECH apps in the copy (laptop rehearsals)
#   KEYFILE   for fetch: a file only root can read, four lines: keyID, secret, bucket, endpoint.
#             The caller writes it for this one command and removes it afterwards.
#   CHECKS    a folder holding check_after_migrate.py and check_send_list.py of the versions in the image
#             (default: the copies inside the image's apps, when the image carries them)
#   KEEP=1, PORT  keep the copy after a rehearsal and serve it on 127.0.0.1:PORT (for a look by tunnel)
#
# Rules kept here: production's server is never contacted (the source is its backup in storage);
# production's secret key is not copied (the copy keeps its own); nothing leaves the copy: the
# scheduler is paused and email muted before the restore, and the outward switches go off before
# any migrate. No key or password is printed or kept.
set -uo pipefail
export MSYS_NO_PATHCONV=1

BACKEND="${BACKEND:-cetecherpnext-erpfrontend-q1zikz-backend-1}"
SITE="${SITE:-pim.cetechbpa.com}"
WORK="${WORK:-/root/cetech-rebuild}"
HERE="$(cd "$(dirname "$0")" && pwd)"
P=pimrebuild
BENCH=/home/frappe/frappe-bench
now() { date -u +"%Y-%m-%d %H:%M:%S"; }
say() { echo "== $(date -u +%H:%M:%S) $*"; }
win() { if command -v cygpath >/dev/null 2>&1; then cygpath -m "$1"; else echo "$1"; fi; }

find_backup() { # folder -> sets DB_FILE (required) and FILES_FILE (public files, optional)
	DB_FILE="$(ls -1 "$1"/*-database.sql.gz 2>/dev/null | sort | tail -1)"
	FILES_FILE="$(ls -1 "$1"/*-files.tar 2>/dev/null | grep -v private | sort | tail -1)"
	[ -n "$DB_FILE" ] || { echo "FAILED: no *-database.sql.gz in $1"; exit 1; }
	STAMP="$(basename "$DB_FILE" | cut -c1-15)"
}

case "${1:-}" in
fetch)
	[ -n "${KEYFILE:-}" ] && [ -r "$KEYFILE" ] || { echo "FAILED: KEYFILE is not set or cannot be read"; exit 1; }
	IMAGE="${IMAGE:-$(docker inspect "$BACKEND" --format '{{.Config.Image}}')}"
	mkdir -p "$WORK/prod"
	say "fetching the newest production backup (database and public files) with $IMAGE"
	# As root: the key file is readable by root only, and the output folder is root's.
	docker run --rm --user 0 -v "$(win "$KEYFILE")":/key:ro -v "$(win "$WORK/prod")":/out -v "$(win "$HERE")":/rebuild:ro \
		--entrypoint $BENCH/env/bin/python "$IMAGE" -I /rebuild/fetch_backup.py /key /out
	exit $?
	;;
rehearse)
	SRC="${2:?folder with the backup}"
	find_backup "$SRC"
	LAYER=""
	[ "${3:-}" = "layer" ] && LAYER="${4:?layer folder}"
	IMAGE="${IMAGE:-$(docker inspect "$BACKEND" --format '{{.Config.Image}}')}"
	DBP="$(openssl rand -hex 16)"
	ADM="$(openssl rand -hex 16)"
	cleanup() {
		docker rm -f $P-bench $P-db $P-redis >/dev/null 2>&1
		docker volume rm $P-sites >/dev/null 2>&1
		docker network rm $P-net >/dev/null 2>&1
		say "cleaned up: $(docker ps -a --format '{{.Names}}' | grep -c $P) containers, $(docker volume ls --format '{{.Name}}' | grep -c $P) volumes left"
	}
	[ "${KEEP:-0}" = "1" ] || trap cleanup EXIT
	cleanup >/dev/null
	say "rehearsal of the rebuild from $(basename "$DB_FILE") on image $IMAGE"
	docker network create $P-net >/dev/null
	docker volume create $P-sites >/dev/null
	docker run -d --name $P-db --network $P-net -e MARIADB_ROOT_PASSWORD="$DBP" mariadb:11.8 \
		--character-set-server=utf8mb4 --collation-server=utf8mb4_unicode_ci --skip-character-set-client-handshake \
		--max-allowed-packet=512M >/dev/null
	docker run -d --name $P-redis --network $P-net redis:8.6-alpine >/dev/null
	for _ in $(seq 1 60); do docker exec $P-db healthcheck.sh --connect --innodb_initialized >/dev/null 2>&1 && break; sleep 2; done
	MOUNTS=(-v $P-sites:$BENCH/sites -v "$(win "$SRC")":/src:ro -v "$(win "$HERE")":/rebuild:ro)
	[ -n "${APP_PIM:-}" ] && MOUNTS+=(-v "$(win "$APP_PIM")":$BENCH/apps/cetech_pim:ro)
	[ -n "${APP_BRIDGE:-}" ] && MOUNTS+=(-v "$(win "$APP_BRIDGE")":$BENCH/apps/cetech_commerce_bridge:ro)
	[ -n "$LAYER" ] && MOUNTS+=(-v "$(win "$LAYER")":/layer:ro)
	[ -n "${CHECKS:-}" ] && MOUNTS+=(-v "$(win "$CHECKS")":/checks:ro)
	PUBLISH=()
	[ "${KEEP:-0}" = "1" ] && PUBLISH=(-p "127.0.0.1:${PORT:-8299}:8000")
	docker run -d --name $P-bench --network $P-net "${MOUNTS[@]}" "${PUBLISH[@]}" \
		--entrypoint sleep "$IMAGE" infinity >/dev/null
	docker exec -e DBP="$DBP" -e ADM="$ADM" -e DB="/src/$(basename "$DB_FILE")" \
		-e FILES="${FILES_FILE:+/src/$(basename "$FILES_FILE")}" -e LAYER="${LAYER:+/layer}" $P-bench bash -c '
set -uo pipefail
cd /home/frappe/frappe-bench
quiet() { tr "\r" "\n" | grep -v "^Updating\|^Importing\|^$\|SyntaxWarning\|analyzer = \|def __init__\|RuntimeWarning\|^Successfully\|^Executing\|^Syncing"; }
step() { (cd sites && ../env/bin/python /rebuild/site_steps.py copy.local "$@" 2>&1 | quiet); }
say() { echo "== $(date -u +%H:%M:%S) $*"; }
ls -1 apps > sites/apps.txt
# An app folder mounted over the image (laptop rehearsals) is not installed in the image'"'"'s Python;
# make it importable the way an editable install does.
SP="$(env/bin/python -c "import sysconfig; print(sysconfig.get_paths()[\"purelib\"])")"
for app in $(cat sites/apps.txt); do
	env/bin/python -c "import $app" 2>/dev/null || { echo "/home/frappe/frappe-bench/apps/$app" > "$SP/zz_rebuild_$app.pth"; echo "made importable: $app"; }
done
bench set-config -g db_host '"$P"'-db >/dev/null
bench set-config -gp db_port 3306 >/dev/null
for r in redis_cache redis_queue redis_socketio; do bench set-config -g $r redis://'"$P"'-redis:6379 >/dev/null; done
say "1. an empty site, scheduler paused and email muted before anything is restored"
bench new-site copy.local --db-root-password "$DBP" --admin-password "$ADM" --mariadb-user-host-login-scope=% 2>&1 | quiet | tail -1
bench --site copy.local set-config -p pause_scheduler 1 >/dev/null
bench --site copy.local set-config -p mute_emails 1 >/dev/null
say "2. restore the database$( [ -n "$FILES" ] && echo " and the public files")"
RESTORED_AT="$(date -u +"%Y-%m-%d %H:%M:%S")"
if [ -n "$FILES" ]; then
	bench --site copy.local restore "$DB" --with-public-files "$FILES" --db-root-password "$DBP" --force 2>&1 | quiet | tail -2
else
	bench --site copy.local restore "$DB" --db-root-password "$DBP" --force 2>&1 | quiet | tail -2
fi
step counts /tmp/c1_restored.json | tail -1
say "3. switch off everything that reaches outside, before any migrate"
step mute /tmp/muted.json
say "4. remove the staff chat messages"
step strip-chat
step counts /tmp/c2_stripped.json >/dev/null
say "5. apps the copy has on its list but the image does not carry"
for app in $(bench --site copy.local list-apps 2>/dev/null | awk "{print \$1}"); do
	if [ ! -d "apps/$app" ]; then
		echo "not in the image: $app"
		step forget-app "$app"
	fi
done
say "6. migrate to the image versions"
START=$(date +%s)
bench --site copy.local migrate > /tmp/migrate.log 2>&1
echo "migrate exit code $? after $(( $(date +%s) - START )) seconds"
grep -n -i "traceback\|exception\|error:" /tmp/migrate.log | head -8
say "7. the PIM and the store app"
for app in cetech_pim cetech_commerce_bridge; do
	if bench --site copy.local list-apps 2>/dev/null | grep -q "^$app "; then echo "$app already installed"; else
		bench --site copy.local install-app $app > /tmp/install_$app.log 2>&1; echo "install $app exit code $?"; fi
done
bench --site copy.local list-apps 2>/dev/null
say "7a. switch off again what the migrate and the installs switched on (new standard notifications and the like)"
step mute /tmp/muted_after_migrate.json
step counts /tmp/c3_final.json >/dev/null
say "8. counts: restored against chat removed; chat removed against the end"
step compare /tmp/c1_restored.json /tmp/c2_stripped.json
step compare /tmp/c2_stripped.json /tmp/c3_final.json
if [ -n "$LAYER" ]; then say "8a. a PIM layer loaded, as a catch-up would"; step layer-import "$LAYER"; fi
say "9. checks"
CHECK=/checks/check_after_migrate.py; [ -f "$CHECK" ] || CHECK=$PWD/apps/cetech_pim/dev/practice_site/check_after_migrate.py
SEND=/checks/check_send_list.py; [ -f "$SEND" ] || SEND=$PWD/apps/cetech_commerce_bridge/dev/practice_site/check_send_list.py
if [ -f "$CHECK" ]; then (cd sites && ../env/bin/python "$CHECK" copy.local 2>&1 | quiet | tail -25); else echo "FAILED: no check_after_migrate.py (give CHECKS=<folder>)"; fi
if [ -f "$SEND" ]; then (cd sites && ../env/bin/python "$SEND" copy.local try 2>&1 | quiet | tail -8); else echo "note: no check_send_list.py"; fi
say "10. is it quiet? (mail sent and errors since the restore at $RESTORED_AT)"
step quiet "$RESTORED_AT"
mkdir -p /tmp/out && cp /tmp/c*.json /tmp/muted*.json /tmp/out/ 2>/dev/null
'
	echo "== bench steps exit code: $?"
	mkdir -p "$WORK/rehearsals/$STAMP"
	docker cp $P-bench:/tmp/out/. "$(win "$WORK/rehearsals/$STAMP")/" >/dev/null 2>&1 && say "counts and the list of what was switched off: $WORK/rehearsals/$STAMP/"
	if [ "${KEEP:-0}" = "1" ]; then
		docker exec -d $P-bench bash -c "cd $BENCH/sites && ../env/bin/python -m frappe.utils.bench_helper frappe --site copy.local serve --port 8000 --noreload > /tmp/serve.log 2>&1"
		say "kept: the copy is served on 127.0.0.1:${PORT:-8299}. Remove it with: docker rm -f $P-bench $P-db $P-redis; docker volume rm $P-sites; docker network rm $P-net"
	fi
	;;
swap)
	SRC="${2:?folder with the backup}"
	[ "${3:-}" = "--confirm" ] || { echo "FAILED: swap changes the real site; add --confirm"; exit 1; }
	find_backup "$SRC"
	[ -f "$WORK/rehearsals/$STAMP/c3_final.json" ] || { echo "FAILED: backup $STAMP has not passed a rehearsal (no $WORK/rehearsals/$STAMP/)"; exit 1; }
	CARRY="${4:-}"
	echo "FAILED: the swap is written in README.md step by step and is run by hand on its first use, with the output kept; it is not automated until it has run once."
	exit 1
	;;
*)
	sed -n '2,30p' "$0"
	exit 1
	;;
esac
