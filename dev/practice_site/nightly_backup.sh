#!/bin/bash
# Nightly backup of pim.cetechbpa.com (decision D15), and its copy to the bucket off the server
# (plan step 10.3). Runs on the server as root, from cron.
#
# Installed as /usr/local/sbin/cetech-pim-backup.sh, started by /etc/cron.d/cetech-pim-backup:
#
#   30 1 * * * root flock -n /run/cetech-pim-backup.lock /usr/local/sbin/cetech-pim-backup.sh
#
# It makes the same backup as by hand (database, public files, private files, site config) in
# the site's private/backups folder, checks that the newest database file reads to the end, then
# copies that backup to the bucket with copy_backup_to_bucket.py (installed beside this script as
# /usr/local/sbin/cetech-pim-backup-copy.py) and writes a few lines to /var/log/cetech-pim-backup.log.
#
# The copy takes the bucket and its key from the site's own S3 Backup Settings (the app
# offsite_backups); the key's secret is a Password field there, typed by Frank. No key is kept in a
# file on the server. Turning "Enable Automatic Backup" off on that form stops the copy; the
# backup itself goes on. Without the copy script beside this one, only the backup is made.
#
# How many backups stay on the server is decided by two settings on the site, not by this script:
#   - site config `keep_backups_for_hours` (360). Without it, every new backup first deletes
#     all backups older than 23 hours (frappe/utils/backups.py, delete_temp_backups).
#   - System Settings "backup_limit" (14). An hourly Frappe job keeps the newest that many.
# How many stay in the bucket: KEEP_IN_BUCKET below (the copy script deletes older sets there).
#
# To stop it all: delete /etc/cron.d/cetech-pim-backup.
#
# The names below can be given from outside for a rehearsal on a copy or on the laptop, for example
#   BACKEND=pim-b2-bench SITE=b2.localhost LOG=./backup.log COPY=./copy_backup_to_bucket.py nightly_backup.sh
set -uo pipefail

BACKEND="${BACKEND:-cetecherpnext-erpfrontend-q1zikz-backend-1}"
SITE="${SITE:-pim.cetechbpa.com}"
LOG="${LOG:-/var/log/cetech-pim-backup.log}"
COPY="${COPY:-/usr/local/sbin/cetech-pim-backup-copy.py}"
KEEP_IN_BUCKET="${KEEP_IN_BUCKET:-14}"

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
	if [ -f "$COPY" ]; then
		docker exec -i "$BACKEND" bash -c "cd /home/frappe/frappe-bench/sites && /home/frappe/frappe-bench/env/bin/python - $SITE $KEEP_IN_BUCKET" < "$COPY"
		rc=$?
		case $rc in
		0) ;;
		2) echo "== the copy to the bucket is not set up or is switched off on the site; the backup is made" ;;
		*) echo "== FAILED: the copy to the bucket (the backup itself is made)"; exit 1 ;;
		esac
	fi
	echo "== $(date -u +%FT%TZ) done"
} >>"$LOG" 2>&1
