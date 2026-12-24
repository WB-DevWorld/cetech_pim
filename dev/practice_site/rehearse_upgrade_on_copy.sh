#!/bin/bash
# Rehearse the 0.8.2 -> 0.9.0 upgrade on a throwaway copy of pim.cetechbpa.com.
# Everything made here is named pimrehearse-*, has no published port, sits on its own
# network, and is removed at the end, also when a step fails. The live stack is only
# read: its sites volume is mounted read-only to reach the backup file.
set -uo pipefail

NEW=ghcr.io/wb-devworld/cetech-frappe-suite-pim:pim-0.9.0-on-0557b4dd
LIVE_SITES=cetecherpnext-erpfrontend-q1zikz_suite-sites
BACKUP=/livesites/pim.cetechbpa.com/private/backups/20261112_132221-pim_cetechbpa_com-database.sql.gz
IMPORT=/root/cetech-pim-image-0.9.0/import
DBP="$(openssl rand -hex 16)"
ADM="$(openssl rand -hex 16)"

cleanup() {
	docker rm -fv pimrehearse-db pimrehearse-redis >/dev/null 2>&1
	docker volume rm pimrehearse-sites >/dev/null 2>&1
	docker network rm pimrehearse-net >/dev/null 2>&1
	echo "== cleaned up: $(docker ps -a --format '{{.Names}}' | grep -c pimrehearse) containers, $(docker volume ls --format '{{.Name}}' | grep -c pimrehearse) volumes, $(docker network ls --format '{{.Name}}' | grep -c pimrehearse) networks left"
}
trap cleanup EXIT
cleanup >/dev/null

docker network create pimrehearse-net >/dev/null
docker volume create pimrehearse-sites >/dev/null
docker run -d --name pimrehearse-db --network pimrehearse-net -e MARIADB_ROOT_PASSWORD="$DBP" mariadb:11.8 \
	--character-set-server=utf8mb4 --collation-server=utf8mb4_unicode_ci --skip-character-set-client-handshake >/dev/null
docker run -d --name pimrehearse-redis --network pimrehearse-net redis:8.6-alpine >/dev/null
for _ in $(seq 1 40); do
	docker exec pimrehearse-db healthcheck.sh --connect --innodb_initialized >/dev/null 2>&1 && break
	sleep 2
done

docker run --rm --name pimrehearse-bench --network pimrehearse-net \
	-v pimrehearse-sites:/home/frappe/frappe-bench/sites \
	-v "$LIVE_SITES":/livesites:ro -v "$IMPORT":/import:ro \
	-e DBP="$DBP" -e ADM="$ADM" -e BACKUP="$BACKUP" \
	--entrypoint bash "$NEW" -c '
set -uo pipefail
cd /home/frappe/frappe-bench
quiet() { tr "\r" "\n" | grep -v "^Updating\|^Importing\|^$\|SyntaxWarning\|analyzer = \|def __init__\|RuntimeWarning"; }
ls -1 apps > sites/apps.txt
bench set-config -g db_host pimrehearse-db
bench set-config -gp db_port 3306
bench set-config -g redis_cache redis://pimrehearse-redis:6379
bench set-config -g redis_queue redis://pimrehearse-redis:6379
bench set-config -g redis_socketio redis://pimrehearse-redis:6379
echo "== 1. empty site"
bench new-site rehearse.local --db-root-password "$DBP" --admin-password "$ADM" --mariadb-user-host-login-scope=% 2>&1 | quiet | tail -2
echo "== 2. restore the backup of pim.cetechbpa.com into it"
bench --site rehearse.local restore "$BACKUP" --db-root-password "$DBP" --force 2>&1 | quiet | tail -3
bench --site rehearse.local list-apps 2>/dev/null | grep -E "cetech_pim|erpnext|frappe "
echo "== 3. migrate with the 0.9.0 image"
START=$(date +%s)
bench --site rehearse.local migrate > /tmp/migrate.log 2>&1
echo "migrate exit code: $? after $(( $(date +%s) - START )) seconds"
grep -n -i "error\|traceback\|exception\|failed" /tmp/migrate.log | head -12
tail -4 /tmp/migrate.log | quiet
bench --site rehearse.local list-apps 2>/dev/null | grep -E "cetech_pim|erpnext|frappe "
echo "== 4. checks after the upgrade"
cd sites && ../env/bin/python /import/check_after_upgrade.py rehearse.local 2>&1 | quiet; cd ..
echo "== 5. load the setup files (with the optional unit symbols)"
bash apps/cetech_pim/dev/pilot/load_import_files.sh rehearse.local /import --with-symbols 2>&1 | quiet | grep -v "^Successfully"
echo "== 6. load them a second time"
bash apps/cetech_pim/dev/pilot/load_import_files.sh rehearse.local /import 2>&1 | quiet | grep -c "^=="
cd sites && ../env/bin/python /import/check_after_upgrade.py rehearse.local loaded 2>&1 | quiet
'
echo "== bench container exit code: $?"
