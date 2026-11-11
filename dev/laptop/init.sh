#!/bin/bash
# First run: create test_site (for the suite) and pilot.localhost (for browser work).
# Later runs: refresh bench config only. Safe to run again.
set -euo pipefail
cd /home/frappe/frappe-bench

ls -1 apps > sites/apps.txt
[ -e sites/assets ] || ln -s /home/frappe/frappe-bench/assets sites/assets

bench set-config -g db_host db
bench set-config -gp db_port 3306
bench set-config -g redis_cache redis://redis-cache:6379
bench set-config -g redis_queue redis://redis-queue:6379
bench set-config -g redis_socketio redis://redis-queue:6379
bench set-config -gp socketio_port 9000

new_site() {
	local site="$1"
	if [ -f "sites/${site}/site_config.json" ]; then
		echo "site ${site} exists"
		return
	fi
	bench new-site "${site}" \
		--db-root-password "${DB_ROOT_PASSWORD}" \
		--admin-password "${ADMIN_PASSWORD}" \
		--mariadb-user-host-login-scope=%
	bench --site "${site}" install-app erpnext
	bench --site "${site}" install-app cetech_pim
}

new_site test_site
bench --site test_site set-config allow_tests true

new_site pilot.localhost
# No outgoing mail from the laptop.
bench --site pilot.localhost set-config mute_emails 1
