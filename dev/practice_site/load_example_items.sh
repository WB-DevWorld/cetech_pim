#!/bin/bash
# Load the four example Items into ERPNext on pim.cetechbpa.com, so that a PIM Manager can load
# the example products from the screen. THIS CHANGES THE SITE: run it only on the owner's word.
#
#   bash -s <checks folder> < load_example_items.sh        (on the server, as root)
#
# It backs up first, loads the Items with ERPNext's own Data Import (insert only, so an Item that
# is already there is reported and not changed), and shows that nothing else changed: no price,
# no stock, no PIM record. The Items file comes from the installed app
# (cetech_pim.services.examples.items_csv). The PIM itself never creates an Item.
set -uo pipefail

CHECKS="${1:?checks folder}"
B=cetecherpnext-erpfrontend-q1zikz-backend-1
SITE=pim.cetechbpa.com
BENCH=/home/frappe/frappe-bench

[ -f "$CHECKS/check_after_migrate.py" ] || { echo "STOPPED: no check_after_migrate.py in $CHECKS"; exit 1; }
docker cp "$CHECKS/check_after_migrate.py" $B:/tmp/check_after_migrate.py
cleanup() { docker exec -u root $B rm -f /tmp/check_after_migrate.py /tmp/pim_example_items.csv /tmp/pim_status.py; }
trap cleanup EXIT

echo "== backup"
docker exec $B bash -c "cd $BENCH && bench --site $SITE backup --with-files 2>&1 | grep -i 'successfully'" || { echo "STOPPED: the backup"; exit 1; }
docker exec $B bash -c "cd $BENCH/sites/$SITE/private/backups && S=\$(ls -t | head -1 | cut -c1-15) && echo BACKUP_STAMP=\$S && sha256sum \$S-*-database.sql.gz && gzip -t \$S-*-database.sql.gz" || { echo "STOPPED: the backup does not read to the end"; exit 1; }

echo "== counts before"
docker exec $B bash -c "cd $BENCH/sites && ../env/bin/python /tmp/check_after_migrate.py $SITE counts 2>/dev/null | tail -1"

echo "== load"
docker exec -i $B bash <<'EOF'
cd /home/frappe/frappe-bench
env/bin/python - <<'PY'
from cetech_pim.services.examples import items_csv

with open("/tmp/pim_example_items.csv", "w", newline="") as handle:
    handle.write(items_csv())
PY
cat /tmp/pim_example_items.csv
bench --site pim.cetechbpa.com data-import --file /tmp/pim_example_items.csv --doctype Item --type insert --mute-emails 2>&1 | tr "\r" "\n" | tail -1
EOF

echo "== counts after"
docker exec $B bash -c "cd $BENCH/sites && ../env/bin/python /tmp/check_after_migrate.py $SITE counts 2>/dev/null | tail -1"

echo "== the example Items, and what points at them"
docker exec -i $B bash -c "cd $BENCH && bench --site $SITE mariadb --force -N" <<'SQL' 2>/dev/null
select concat(item_code, ' | ', item_name, ' | ', item_group, ' | ', stock_uom, ' | stock item ', is_stock_item, ' | valuation ', valuation_rate, ' | standard rate ', standard_rate) from tabItem where item_code like 'EXAMPLE-%' order by item_code;
select concat('prices for them: ', count(*)) from `tabItem Price` where item_code like 'EXAMPLE-%';
select concat('stock entries for them: ', count(*)) from `tabStock Ledger Entry` where item_code like 'EXAMPLE-%';
select concat('PIM items for them: ', count(*)) from `tabPIM SKU` where item_code like 'EXAMPLE-%';
select concat('example records in the PIM: ', count(*)) from `tabPIM Example Record`;
SQL

echo "== what a PIM Manager is now told (reading only)"
docker exec -i $B bash -c "cat > /tmp/pim_status.py" <<'PY'
import sys

import frappe

frappe.init(site=sys.argv[1])
frappe.connect()
managers = frappe.get_all("Has Role", filters={"role": "PIM Manager", "parenttype": "User"}, pluck="parent")
user = next((name for name in managers if name.startswith("pilot.manager@")), None)
if not user:
    print("no pilot Manager login on this site")
else:
    frappe.set_user(user)
    from cetech_pim.services.examples import example_status

    status = example_status()
    print("as the pilot Manager: loaded", status["loaded"], "| missing Items", status["missing_items"])
frappe.destroy()
PY
docker exec $B bash -c "cd $BENCH/sites && ../env/bin/python /tmp/pim_status.py $SITE 2>/dev/null | tail -1"
curl -s -o /dev/null -w "site answers: %{http_code}\n" "https://$SITE/api/method/ping"
