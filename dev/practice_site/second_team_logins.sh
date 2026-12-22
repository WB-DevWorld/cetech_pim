#!/bin/bash
# Logins for the second team of testers on pim.cetechbpa.com (Frank, 23 Nov 2026):
#   three testers, each a PIM Editor with a login of their own;
#   All4One, one PIM Reviewer login the three share;
#   Joint, one PIM Manager login the three share.
# One PIM role each, no welcome email, no password.
#
#   bash -s status < second_team_logins.sh     reads only: are the five logins there
#   bash -s create < second_team_logins.sh     THIS CHANGES THE SITE: backup, then makes the five
#   bash -s links  < second_team_logins.sh     THIS CHANGES THE SITE: one set-password address each
#
# (on the server, as root). Run create and links only on the owner's word.
#
# create leaves a login that is already there alone, apart from making sure it is switched on and
# holds its one PIM role. Running it again changes nothing. The two shared logins may be signed in
# in three places at once (Frappe's own limit for a login is two), because three people use them.
#
# links prints, for each of the five, the address of the site's own set-password page. An address
# works once, and for as long as the site's System Settings say (twenty minutes unless changed), so
# make them when the testers are at their laptops. Whoever opens the address types the password.
# No password passes through this script. Making a new address for a login cancels its older one,
# and does not sign anyone out or change a password that is already set until it is used.
#
# The addresses are on the test domain, like the first pilot logins were before 18 Nov 2026. A
# login can be renamed to a person's real address later, as was done for the first three. The two
# shared logins are for the test: switch them off when it is over.
set -uo pipefail

ACTION="${1:?status, create or links}"
B="${B:-cetecherpnext-erpfrontend-q1zikz-backend-1}"
SITE="${SITE:-pim.cetechbpa.com}"
BENCH=/home/frappe/frappe-bench

case "$ACTION" in status|create|links) ;; *) echo "STOPPED: say status, create or links"; exit 1 ;; esac

cleanup() { docker exec -u root "$B" rm -f /tmp/second_team_logins.py; }
trap cleanup EXIT

docker exec -i "$B" bash -c "cat > /tmp/second_team_logins.py" <<'PY'
import sys

import frappe

SITES = ("pim.cetechbpa.com", "pilot.localhost")
# Placeholders for the three testers: this repository is public. Put the real first names in before a
# run, and do not commit them.
# address, first name, the one PIM role, places it may be signed in at once
TEAM = (
	("tester1@cetech-pilot.test", "Tester 1", "PIM Editor", 2),
	("tester2@cetech-pilot.test", "Tester 2", "PIM Editor", 2),
	("tester3@cetech-pilot.test", "Tester 3", "PIM Editor", 2),
	("all4one@cetech-pilot.test", "All4One", "PIM Reviewer", 3),
	("joint@cetech-pilot.test", "Joint", "PIM Manager", 3),
)

site, action = sys.argv[1], sys.argv[2]
if site not in SITES:
	sys.exit(f"STOPPED: this script runs only on {' or '.join(SITES)}")


def say(text):
	# The shell keeps only these lines, so Python's start-up warnings stay out of the report.
	print("LOGINS: " + text)


def describe(email, first_name, note):
	user = frappe.get_doc("User", email)
	pim_roles = sorted(r for r in frappe.get_roles(email) if r.startswith("PIM "))
	has_password = bool(
		frappe.db.sql(
			"select 1 from `__Auth` where doctype = 'User' and name = %s and fieldname = 'password'",
			(email,),
		)
	)
	say(
		f"{note}: {first_name} | signs in as {email} | switched on: {'yes' if user.enabled else 'no'} | "
		f"PIM roles: {', '.join(pim_roles) or 'none'} | lands on: {user.default_app or 'the apps screen'} | "
		f"signed in at once: up to {user.simultaneous_sessions} | password set: {'yes' if has_password else 'no'}"
	)


frappe.init(site=site)
frappe.connect()
frappe.set_user("Administrator")
try:
	frappe.flags.mute_emails = True
	import cetech_pim

	say(f"site: {site} | cetech_pim in this container: {cetech_pim.__version__}")
	if frappe.utils.cint(frappe.get_system_settings("deny_multiple_sessions")):
		say("note: this site allows a login in one place at a time (System Settings), so a shared login will not work for three people")
	if action == "status":
		for email, first_name, _role, _places in TEAM:
			if frappe.db.exists("User", email):
				describe(email, first_name, "there")
			else:
				say(f"not there: {first_name} | {email}")
	elif action == "create":
		for _email, _first_name, role, _places in TEAM:
			if not frappe.db.exists("Role", role):
				sys.exit(f"STOPPED: role {role} does not exist on this site.")
		for email, first_name, role, places in TEAM:
			if frappe.db.exists("User", email):
				user = frappe.get_doc("User", email)
				user.roles = []
				note = "already there"
			else:
				user = frappe.new_doc("User")
				user.email = email
				user.first_name = first_name
				note = "created"
			user.send_welcome_email = 0
			user.enabled = 1
			user.simultaneous_sessions = places
			user.append("roles", {"role": role})
			user.flags.no_welcome_mail = True
			user.save(ignore_permissions=True)
			describe(email, first_name, note)
		frappe.db.commit()
		waiting = frappe.db.count("Email Queue", {"status": ["in", ["Not Sent", "Sending"]]})
		say(f"emails waiting to be sent on this site: {waiting}")
	else:
		missing = [email for email, _n, _r, _p in TEAM if not frappe.db.exists("User", email)]
		if missing:
			sys.exit("STOPPED: not there yet, run create first: " + ", ".join(missing))
		seconds = frappe.utils.cint(frappe.get_system_settings("reset_password_link_expiry_duration"))
		say(f"each address works once, for {seconds // 60 if seconds else 'unlimited'} minutes from now")
		for email, first_name, role, _places in TEAM:
			link = frappe.get_doc("User", email)._reset_password(send_email=False)
			say(f"{first_name} ({role}) | signs in as {email} | https://{site}{link[link.index('/update-password') :]}")
		frappe.db.commit()
finally:
	frappe.destroy()
PY

if [ "$ACTION" = "create" ]; then
	echo "== backup before the change"
	docker exec "$B" bash -c "cd $BENCH && bench --site $SITE backup 2>&1 | grep -i 'database:\|successfully'" || { echo "STOPPED: the backup"; exit 1; }
	docker exec "$B" bash -c "cd $BENCH/sites/$SITE/private/backups && S=\$(ls -t | head -1 | cut -c1-15) && echo BACKUP_STAMP=\$S && gzip -t \$S-*-database.sql.gz" || { echo "STOPPED: the backup does not read to the end"; exit 1; }
fi

echo "== $ACTION"
out="$(docker exec "$B" bash -c "cd $BENCH/sites && ../env/bin/python /tmp/second_team_logins.py $SITE $ACTION 2>&1")"
code=$?
if [ $code -ne 0 ]; then
	# Something went wrong: show everything the script said.
	echo "$out"
	echo "STOPPED: exit code $code"
	exit $code
fi
echo "$out" | grep '^LOGINS: ' | cut -c9-
