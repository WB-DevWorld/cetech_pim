#!/bin/bash
# Upgrade pim.cetechbpa.com after a Deploy: backup, migrate, compare record counts, run the checks.
# THIS CHANGES THE SITE. Run it only on the owner's go-ahead, after he has pressed Deploy.
#
#   bash -s <version> <checks folder> < upgrade_site.sh        (on the server, as root)
#
#   <version>        the cetech_pim version the new image holds, e.g. 0.11.0
#   <checks folder>  a folder on the server that holds check_after_migrate.py
#
# It stops before changing anything if the app containers do not all run one image, or if the
# code in the container is not the version named. It prints the backup's date stamp: copy that
# backup off the server straight away (dev/practice_site/README.md says how).
#
# Know this about backups on this site: every new backup first deletes all backups older than
# 23 hours unless the site config sets keep_backups_for_hours, and an hourly job keeps only the
# newest few (System Settings, backup_limit).
set -uo pipefail

VERSION="${1:?version, e.g. 0.11.0}"
CHECKS="${2:?checks folder}"
PROJECT=cetecherpnext-erpfrontend-q1zikz
B=$PROJECT-backend-1
SITE=pim.cetechbpa.com
BENCH=/home/frappe/frappe-bench

fail() { echo "STOPPED: $*"; exit 1; }
[ -f "$CHECKS/check_after_migrate.py" ] || fail "no check_after_migrate.py in $CHECKS"

echo "== the stack"
images="$(for c in $(docker ps --filter "name=$PROJECT" --format '{{.Names}}' | grep -v -e '-db-' -e redis); do docker inspect --format '{{.Image}}' "$c"; done | sort -u)"
[ "$(echo "$images" | wc -l)" = "1" ] || fail "the app containers run different images: $images"
echo "all app containers run image ${images:7:12}"
code="$(docker exec $B bash -c "cd $BENCH && env/bin/python -c 'import cetech_pim; print(cetech_pim.__version__)'")"
[ "$code" = "$VERSION" ] || fail "the containers hold cetech_pim $code, not $VERSION. Has Deploy been pressed?"
echo "code in the containers: $code"
docker exec $B bash -c "cd $BENCH && bench --site $SITE list-apps 2>/dev/null | grep cetech_pim"

docker cp "$CHECKS/check_after_migrate.py" $B:/tmp/check_after_migrate.py
cleanup() { docker exec -u root $B rm -f /tmp/check_after_migrate.py /tmp/pim_before.json /tmp/pim_after.json /tmp/pim_migrate.log; }
trap cleanup EXIT

echo "== backup"
docker exec $B bash -c "cd $BENCH && bench --site $SITE backup --with-files 2>&1 | grep -i 'database:\|successfully'" || fail "the backup"
docker exec $B bash -c "cd $BENCH/sites/$SITE/private/backups && S=\$(ls -t | head -1 | cut -c1-15) && echo BACKUP_STAMP=\$S && sha256sum \$S-* && gzip -t \$S-*-database.sql.gz" || fail "the backup does not read to the end"

echo "== counts before"
docker exec $B bash -c "cd $BENCH/sites && ../env/bin/python /tmp/check_after_migrate.py $SITE counts 2>/dev/null | tail -1 | tee /tmp/pim_before.json"

echo "== migrate"
docker exec $B bash -c "cd $BENCH && START=\$(date +%s) && bench --site $SITE migrate > /tmp/pim_migrate.log 2>&1; code=\$?; echo \"migrate exit code: \$code after \$(( \$(date +%s) - START )) seconds\"; grep -n -i 'error\|traceback\|exception\|failed' /tmp/pim_migrate.log | head -10; exit \$code" || fail "the migrate. The site is as the migrate left it; the backup above is from just before."

echo "== counts after"
docker exec $B bash -c "cd $BENCH/sites && ../env/bin/python /tmp/check_after_migrate.py $SITE counts 2>/dev/null | tail -1 | tee /tmp/pim_after.json; if cmp -s /tmp/pim_before.json /tmp/pim_after.json; then echo 'record counts: the same before and after'; else echo 'record counts: DIFFERENT before and after'; fi"

echo "== checks"
docker exec $B bash -c "cd $BENCH/sites && ../env/bin/python /tmp/check_after_migrate.py $SITE 2>&1 | grep '^ok\|^FAIL\|^note\|^ALL\|^FAILED'"
curl -s -o /dev/null -w "site answers: %{http_code}\n" "https://$SITE/api/method/ping"
