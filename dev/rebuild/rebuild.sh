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
		docker rm -fv $P-bench $P-db $P-redis >/dev/null 2>&1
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
MIG=$?
echo "migrate exit code $MIG after $(( $(date +%s) - START )) seconds"
grep -n -i "traceback\|exception\|error:" /tmp/migrate.log | head -8
say "7. the PIM and the store app"
for app in cetech_pim cetech_commerce_bridge; do
	if bench --site copy.local list-apps 2>/dev/null | grep -q "^$app "; then echo "$app already installed"; else
		bench --site copy.local install-app $app > /tmp/install_$app.log 2>&1; rc=$?; echo "install $app exit code $rc"; [ $rc -eq 0 ] || INST_FAIL=1; fi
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
step quiet "$RESTORED_AT" | tee /tmp/quiet.txt
mkdir -p /tmp/out && cp /tmp/c*.json /tmp/muted*.json /tmp/out/ 2>/dev/null
if [ "$MIG" -eq 0 ] && [ -z "${INST_FAIL:-}" ] && grep -q "^QUIET" /tmp/quiet.txt; then
	touch /tmp/out/CLEAN; echo "REHEARSAL CLEAN (migrate, installs, quiet); read the checks above before a swap"
else
	echo "REHEARSAL NOT CLEAN: migrate $MIG, an install failed: ${INST_FAIL:-no}, quiet: $(head -1 /tmp/quiet.txt)"
fi
'
	echo "== bench steps exit code: $?"
	mkdir -p "$WORK/rehearsals/$STAMP"
	docker cp $P-bench:/tmp/out/. "$(win "$WORK/rehearsals/$STAMP")/" >/dev/null 2>&1 && say "counts and the list of what was switched off: $WORK/rehearsals/$STAMP/"
	if [ "${KEEP:-0}" = "1" ]; then
		docker exec -d $P-bench bash -c "cd $BENCH/sites && ../env/bin/python -m frappe.utils.bench_helper frappe --site copy.local serve --port 8000 --noreload > /tmp/serve.log 2>&1"
		say "kept: the copy is served on 127.0.0.1:${PORT:-8299}. Remove it with: docker rm -fv $P-bench $P-db $P-redis; docker volume rm $P-sites; docker network rm $P-net"
	fi
	;;
swap)
	SRC="${2:?folder with the backup}"
	[ "${3:-}" = "--confirm" ] || { echo "FAILED: swap changes the real site; add --confirm"; exit 1; }
	find_backup "$SRC"
	[ -f "$WORK/rehearsals/$STAMP/CLEAN" ] || { echo "FAILED: backup $STAMP has no clean rehearsal ($WORK/rehearsals/$STAMP/CLEAN)"; exit 1; }
	CARRY="${4:-}"
	DBC="${DBC:-cetecherpnext-erpfrontend-q1zikz-db-1}"
	PROJECT="${BACKEND%-backend-1}"
	WORKERS=("$PROJECT-scheduler-1" "$PROJECT-queue-short-1" "$PROJECT-queue-long-1")
	OUT="$WORK/swaps/$(date -u +%Y%m%d_%H%M%S)"
	mkdir -p "$OUT"
	exec > >(tee -a "$OUT/swap.log") 2>&1
	run() { docker exec "$BACKEND" bash -c "cd $BENCH && $1"; }
	stp() { docker exec "$BACKEND" bash -c "cd $BENCH/sites && ../env/bin/python /tmp/rebuild/site_steps.py $SITE $*" 2>&1 | grep -v "Warning\|utcnow"; }
	say "swap of $SITE with production's backup $STAMP (carry the PIM layer: ${CARRY:-no})"
	say "0. read first"
	docker inspect "$BACKEND" --format 'image {{.Config.Image}} ({{.Image}})'
	docker exec "$BACKEND" rm -rf /tmp/rebuild
	docker exec "$BACKEND" mkdir -p /tmp/rebuild/src /tmp/rebuild/checks
	docker cp "$HERE/site_steps.py" "$BACKEND:/tmp/rebuild/site_steps.py" >/dev/null
	docker cp "$DB_FILE" "$BACKEND:/tmp/rebuild/src/" >/dev/null
	[ -n "$FILES_FILE" ] && docker cp "$FILES_FILE" "$BACKEND:/tmp/rebuild/src/" >/dev/null
	[ -n "${CHECKS:-}" ] && for f in "$CHECKS"/*.py; do docker cp "$f" "$BACKEND:/tmp/rebuild/checks/" >/dev/null; done
	docker exec -u 0 "$BACKEND" chown -R frappe /tmp/rebuild
	stp counts /tmp/rebuild/s0_before.json | tail -1
	say "1. a fresh backup of $SITE (the way back)"
	flock -n /run/cetech-pim-backup.lock /usr/local/sbin/cetech-pim-backup.sh
	tail -3 /var/log/cetech-pim-backup.log
	WAYBACK="$(docker exec "$BACKEND" bash -c "ls -t $BENCH/sites/$SITE/private/backups/*-database.sql.gz | head -1")"
	echo "way back: restore $WAYBACK with its files, on image $(docker inspect "$BACKEND" --format '{{.Config.Image}}')"
	if [ "$CARRY" = "carry" ]; then
		say "1a. the PIM layer out"
		stp layer-export /tmp/rebuild/layer
		docker cp "$BACKEND:/tmp/rebuild/layer" "$OUT/layer" >/dev/null && echo "layer kept in $OUT/layer"
	fi
	say "2. maintenance page on, scheduler paused, email muted, background workers stopped"
	run "bench --site $SITE set-maintenance-mode on" >/dev/null && echo "maintenance page on"
	run "bench --site $SITE set-config -p pause_scheduler 1" >/dev/null
	run "bench --site $SITE set-config -p mute_emails 1" >/dev/null
	docker stop "${WORKERS[@]}" >/dev/null && echo "stopped: ${WORKERS[*]}"
	say "3. restore production's backup into $SITE"
	RESTORED_AT="$(date -u +"%Y-%m-%d %H:%M:%S")"
	R="$(docker inspect "$DBC" --format '{{range .Config.Env}}{{println .}}{{end}}' | sed -n 's/^MYSQL_ROOT_PASSWORD=//p')"
	FILESARG=""
	[ -n "$FILES_FILE" ] && FILESARG="--with-public-files /tmp/rebuild/src/$(basename "$FILES_FILE")"
	docker exec -e R="$R" "$BACKEND" bash -c "cd $BENCH && bench --site $SITE restore /tmp/rebuild/src/$(basename "$DB_FILE") $FILESARG --db-root-password \"\$R\" --force 2>&1 | tail -2; exit \${PIPESTATUS[0]}"
	RRC=$?
	unset R
	[ $RRC -eq 0 ] || { echo "FAILED: the restore (exit $RRC); the site is in maintenance; way back: $WAYBACK"; exit 1; }
	stp counts /tmp/rebuild/s1_restored.json | tail -1
	say "4. switch off what reaches outside; staff chat; apps the image does not carry"
	stp mute /tmp/rebuild/muted.json
	stp strip-chat
	for app in $(run "bench --site $SITE list-apps 2>/dev/null" | awk '{print $1}'); do
		docker exec "$BACKEND" test -d "$BENCH/apps/$app" || stp forget-app "$app"
	done
	say "5. migrate"
	START=$(date +%s)
	run "bench --site $SITE migrate" > "$OUT/migrate.log" 2>&1
	MIG=$?
	echo "migrate exit code $MIG after $(( $(date +%s) - START )) seconds"
	[ $MIG -eq 0 ] || { grep -n -i "traceback\|error" "$OUT/migrate.log" | head -8; echo "FAILED: the migrate; the site is in maintenance; way back: $WAYBACK"; exit 1; }
	say "6. the PIM and the store app"
	for app in cetech_pim cetech_commerce_bridge; do
		if run "bench --site $SITE list-apps 2>/dev/null" | grep -q "^$app "; then echo "$app already installed"; else
			run "bench --site $SITE install-app $app" > "$OUT/install_$app.log" 2>&1 || { echo "FAILED: install $app; the site is in maintenance; way back: $WAYBACK"; exit 1; }
			echo "installed $app"; fi
	done
	stp mute /tmp/rebuild/muted_after_migrate.json
	if [ "$CARRY" = "carry" ]; then say "6a. the PIM layer in"; stp layer-import /tmp/rebuild/layer; fi
	say "7. set-up after the swap"
	stp setup
	if [ -n "${ROLES:-}" ]; then docker cp "$ROLES" "$BACKEND:/tmp/rebuild/roles.json" >/dev/null; docker exec -u 0 "$BACKEND" chown frappe /tmp/rebuild/roles.json; stp roles /tmp/rebuild/roles.json; fi
	stp counts /tmp/rebuild/s2_final.json >/dev/null
	stp compare /tmp/rebuild/s1_restored.json /tmp/rebuild/s2_final.json
	say "8. checks"
	[ -f "${CHECKS:-}/check_after_migrate.py" ] && docker exec "$BACKEND" bash -c "cd $BENCH/sites && ../env/bin/python /tmp/rebuild/checks/check_after_migrate.py $SITE 2>&1 | tail -30"
	[ -f "${CHECKS:-}/check_send_list.py" ] && docker exec "$BACKEND" bash -c "cd $BENCH/sites && ../env/bin/python /tmp/rebuild/checks/check_send_list.py $SITE 2>&1 | tail -8"
	say "9. is it quiet? (since the restore at $RESTORED_AT)"
	stp quiet "$RESTORED_AT" | tee "$OUT/quiet.txt"
	docker exec "$BACKEND" rm -rf /tmp/rebuild/src /tmp/rebuild/layer
	docker cp "$BACKEND:/tmp/rebuild/." "$OUT/site_steps_out" >/dev/null 2>&1
	if grep -q "^QUIET" "$OUT/quiet.txt"; then
		run "bench --site $SITE clear-cache" >/dev/null
		run "bench --site $SITE set-config -p pause_scheduler 0" >/dev/null
		run "bench --site $SITE scheduler enable" 2>&1 | tail -1
		docker start "${WORKERS[@]}" >/dev/null && echo "started: ${WORKERS[*]}"
		run "bench --site $SITE set-maintenance-mode off" >/dev/null && echo "maintenance page off; email stays muted"
		say "SWAP DONE. Read the checks above. Output: $OUT"
	else
		echo "NOT QUIET: the site stays in maintenance with the scheduler paused and the workers stopped. Switch off what is listed, then: bench --site $SITE set-config -p pause_scheduler 0; bench --site $SITE scheduler enable; docker start ${WORKERS[*]}; bench --site $SITE set-maintenance-mode off. Way back: $WAYBACK"
	fi
	;;
*)
	sed -n '2,30p' "$0"
	exit 1
	;;
esac
