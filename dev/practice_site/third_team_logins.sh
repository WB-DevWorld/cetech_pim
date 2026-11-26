#!/bin/bash
# Logins for the third team of testers on pim.cetechbpa.com (Frank, 26 Nov 2026):
#   Nasira, Lucky and Daniel, each a PIM Editor with a login of their own (new);
#   All4One (PIM Reviewer) and Joint (PIM Manager), the two shared logins the second team
#   used (second_team_logins.sh), used again by these three.
# One PIM role each, no welcome email, no password.
#
#   bash -s status    < third_team_logins.sh   reads only: are the five logins there, switched on
#   bash -s create    < third_team_logins.sh   THIS CHANGES THE SITE: backup, then makes the three
#   bash -s links     < third_team_logins.sh   THIS CHANGES THE SITE: a set-password address for each of the three
#   bash -s links all < third_team_logins.sh   the same, for the two shared logins as well
#
# (on the server, as root). Run create and links only on the owner's word.
#
# create makes the three new logins. A login that is already there is left alone, apart from
# making sure it is switched on and holds its one PIM role; that goes for All4One and Joint too,
# whose passwords are not touched. Running it again changes nothing. The two shared logins may then
# be signed in at six places at once (Frappe's own limit for a login is two; the second team's
# script set three), so that three people can use them while the second team's sign-ins are still
# open.
#
# links prints the address of the site's own set-password page. An address works once, and for as
# long as the site's System Settings say (twenty minutes unless changed), so make them when the
# person who will type the passwords is ready. Whoever opens the address types the password. No
# password passes through this script. Making a new address for a login cancels its older one, and
# does not sign anyone out or change a password that is already set until it is used. That is why
# plain "links" leaves the two shared logins out: their passwords were set on 23 Nov 2026.
#
# The addresses are on the test domain, like the earlier pilot logins. The two shared logins are for
# the tests: switch them off when the last team has finished.
set -uo pipefail

ACTION="${1:?status, create or links}"
WHICH="${2:-new}"
B="${B:-cetecherpnext-erpfrontend-q1zikz-backend-1}"
SITE="${SITE:-pim.cetechbpa.com}"
BENCH=/home/frappe/frappe-bench

case "$ACTION" in status|create|links) ;; *) echo "STOPPED: say status, create or links"; exit 1 ;; esac
case "$WHICH" in new|all) ;; *) echo "STOPPED: after links say nothing, or all"; exit 1 ;; esac

cleanup() { docker exec -u root "$B" rm -f /tmp/third_team_logins.py; }
trap cleanup EXIT

docker exec -i "$B" bash -c "cat > /tmp/third_team_logins.py" <<'PY'
import sys

import frappe

SITES = ("pim.cetechbpa.com", "pilot.localhost")
# address, first name, the one PIM role, places it may be signed in at once, new with this team
TEAM = (
	("nasira@cetech-pilot.test", "Nasira", "PIM Editor", 2, True),
	("lucky@cetech-pilot.test", "Lucky", "PIM Editor", 2, True),
	("daniel@cetech-pilot.test", "Daniel", "PIM Editor", 2, True),
	("all4one@cetech-pilot.test", "All4One", "PIM Reviewer", 6, False),
	("joint@cetech-pilot.test", "Joint", "PIM Manager", 6, False),
)

site, action, which = sys.argv[1], sys.argv[2], sys.argv[3]
if site not in SITES:
	sys.exit(f"STOPPED: this script runs only on {' or '.join(SITES)}")


def say(text):
	# The shell keeps only these lines, so Python's start-up warnings stay out of the report.
	print("LOGINS: " + text)


def has_password(email):
	return bool(
		frappe.db.sql(
			"select 1 from `__Auth` where doctype = 'User' and name = %s and fieldname = 'password'",
			(email,),
		)
	)


def describe(email, first_name, note):
	user = frappe.get_doc("User", email)
	pim_roles = sorted(r for r in frappe.get_roles(email) if r.startswith("PIM "))
	say(
		f"{note}: {first_name} | signs in as {email} | switched on: {'yes' if user.enabled else 'no'} | "
		f"PIM roles: {', '.join(pim_roles) or 'none'} | lands on: {user.default_app or 'the apps screen'} | "
		f"signed in at once: up to {user.simultaneous_sessions} | password set: {'yes' if has_password(email) else 'no'}"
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
		for email, first_name, _role, _places, _new in TEAM:
			if frappe.db.exists("User", email):
				describe(email, first_name, "there")
			else:
				say(f"not there: {first_name} | {email}")
	elif action == "create":
		for _email, _first_name, role, _places, _new in TEAM:
			if not frappe.db.exists("Role", role):
				sys.exit(f"STOPPED: role {role} does not exist on this site.")
		for email, first_name, role, places, _new in TEAM:
			if frappe.db.exists("User", email):
				user = frappe.get_doc("User", email)
				before = (user.enabled, user.simultaneous_sessions, sorted(r.role for r in user.roles))
				user.roles = []
				note = "already there"
			else:
				user = frappe.new_doc("User")
				user.email = email
				user.first_name = first_name
				before = None
				note = "created"
			user.send_welcome_email = 0
			user.enabled = 1
			user.simultaneous_sessions = places
			user.append("roles", {"role": role})
			user.flags.no_welcome_mail = True
			user.save(ignore_permissions=True)
			if before and before != (1, places, [role]):
				note = "already there, put right"
				say(
					f"before: {first_name} | switched on: {'yes' if before[0] else 'no'} | "
					f"signed in at once: up to {before[1]} | roles: {', '.join(before[2]) or 'none'}"
				)
			describe(email, first_name, note)
		frappe.db.commit()
		waiting = frappe.db.count("Email Queue", {"status": ["in", ["Not Sent", "Sending"]]})
		say(f"emails waiting to be sent on this site: {waiting}")
	else:
		wanted = [row for row in TEAM if row[4] or which == "all"]
		missing = [email for email, _n, _r, _p, _new in wanted if not frappe.db.exists("User", email)]
		if missing:
			sys.exit("STOPPED: not there yet, run create first: " + ", ".join(missing))
		seconds = frappe.utils.cint(frappe.get_system_settings("reset_password_link_expiry_duration"))
		say(f"each address works once, for {seconds // 60 if seconds else 'unlimited'} minutes from now")
		for email, first_name, role, _places, _new in wanted:
			link = frappe.get_doc("User", email)._reset_password(send_email=False)
			say(f"{first_name} ({role}) | signs in as {email} | https://{site}{link[link.index('/update-password') :]}")
		if which != "all":
			say("All4One and Joint keep the passwords they have. For new addresses for them too: links all")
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
out="$(docker exec "$B" bash -c "cd $BENCH/sites && ../env/bin/python /tmp/third_team_logins.py $SITE $ACTION $WHICH 2>&1")"
code=$?
if [ $code -ne 0 ]; then
	# Something went wrong: show everything the script said.
	echo "$out"
	echo "STOPPED: exit code $code"
	exit $code
fi
echo "$out" | grep '^LOGINS: ' | cut -c9-
