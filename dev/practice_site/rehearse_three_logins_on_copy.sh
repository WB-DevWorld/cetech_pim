#!/bin/bash
# The three-login check on a throwaway copy of pim.cetechbpa.com, made from the backup taken
# right before the upgrade (it holds the three pilot logins). Everything made here is named
# pimrehearse-*, has no published port, sits on its own network, and is removed at the end.
# The live stack is only read: its sites volume is mounted read-only to reach the backup.
set -uo pipefail

NEW=ghcr.io/wb-devworld/cetech-frappe-suite-pim@sha256:be2ddcb9f29804d19439bf9d1073fed7664b45061f6c86357dc8829ebd4166b0
LIVE_SITES=cetecherpnext-erpfrontend-q1zikz_suite-sites
BACKUP=/livesites/pim.cetechbpa.com/private/backups/20261112_134603-pim_cetechbpa_com-database.sql.gz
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
quiet() { tr "\r" "\n" | grep -v "^Updating\|^Importing\|^$\|SyntaxWarning\|analyzer = \|def __init__\|RuntimeWarning\|^Successfully"; }
ls -1 apps > sites/apps.txt
bench set-config -g db_host pimrehearse-db
bench set-config -gp db_port 3306
bench set-config -g redis_cache redis://pimrehearse-redis:6379
bench set-config -g redis_queue redis://pimrehearse-redis:6379
bench set-config -g redis_socketio redis://pimrehearse-redis:6379
bench new-site rehearse.local --db-root-password "$DBP" --admin-password "$ADM" --mariadb-user-host-login-scope=% 2>&1 | quiet | tail -1
bench --site rehearse.local restore "$BACKUP" --db-root-password "$DBP" --force 2>&1 | quiet | tail -1
bench --site rehearse.local migrate > /tmp/migrate.log 2>&1; echo "migrate exit code: $?"
bash apps/cetech_pim/dev/pilot/load_import_files.sh rehearse.local /import 2>&1 | quiet | tail -1
echo "== one product through the three logins"
cd sites && ../env/bin/python /import/flow_as_three_logins.py rehearse.local 2>&1 | quiet
'
echo "== bench container exit code: $?"
