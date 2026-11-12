#!/bin/bash
# Nightly backup of pim.cetechbpa.com (decision D15). Runs on the server as root, from cron.
#
# Installed as /usr/local/sbin/cetech-pim-backup.sh, started by /etc/cron.d/cetech-pim-backup:
#
#   30 1 * * * root flock -n /run/cetech-pim-backup.lock /usr/local/sbin/cetech-pim-backup.sh
#
# It makes the same backup as by hand (database, public files, private files, site config) in
# the site's private/backups folder, checks that the newest database file reads to the end, and
# writes a few lines to /var/log/cetech-pim-backup.log. It copies nothing off the server.
#
# How many backups stay is decided by two settings on the site, not by this script:
#   - site config `keep_backups_for_hours` (360). Without it, every new backup first deletes
#     all backups older than 23 hours (frappe/utils/backups.py, delete_temp_backups).
#   - System Settings "backup_limit" (14). An hourly Frappe job keeps the newest that many.
#
# To stop it: delete /etc/cron.d/cetech-pim-backup.
set -uo pipefail

BACKEND=cetecherpnext-erpfrontend-q1zikz-backend-1
SITE=pim.cetechbpa.com
LOG=/var/log/cetech-pim-backup.log

{
	echo "== $(date -u +%FT%TZ) start"
	if ! docker exec "$BACKEND" bash -c "cd /home/frappe/frappe-bench && bench --site $SITE backup --with-files" | grep -i "database:\|successfully"; then
		echo "== FAILED: the backup command"
		exit 1
	fi
	if ! docker exec "$BACKEND" bash -c "cd /home/frappe/frappe-bench/sites/$SITE/private/backups && newest=\$(ls -t *-database.sql.gz | head -1) && gzip -t \"\$newest\" && echo \"newest \$newest reads to the end; backups kept: \$(ls *-database.sql.gz | wc -l)\""; then
		echo "== FAILED: the newest database file does not read to the end"
		exit 1
	fi
	echo "== $(date -u +%FT%TZ) done"
} >>"$LOG" 2>&1
