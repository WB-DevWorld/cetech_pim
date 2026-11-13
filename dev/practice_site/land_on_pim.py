"""Save named catalogue logins once, so that they land on the PIM after signing in.

Run from the bench `sites` folder:

    ../env/bin/python land_on_pim.py <site> <email> [<email> ...]

Since 0.11 a login whose only roles are PIM roles gets the PIM as its Default App when its
user record is saved and that box is empty. An upgrade saves no login, so logins made before
the rule could apply to them (0.14.1 on a site with the Learning app) keep landing on the apps
screen until they are saved. This saves each named login once and changes nothing else by hand:
the rule in `cetech_pim.permissions.pim_home_for_catalogue_staff` does the rest.

It sends no email. For each login it prints the roles before and after, whether the stored
password is the same before and after, and where the login now lands. A login that the rule
does not apply to (it has a role from another app, or a starting page already) is saved and
left where it was, and the line says so.

The sites it may run on are named below on purpose.
"""

import hashlib
import sys

import frappe

SITES = ("pim.cetechbpa.com", "pilot.localhost")

if len(sys.argv) < 3 or sys.argv[1] not in SITES:
	sys.exit(f"usage: land_on_pim.py <{' | '.join(SITES)}> <email> [<email> ...]")
site, emails = sys.argv[1], sys.argv[2:]


def password_mark(email):
	"""A fingerprint of the stored password hash. The hash itself is never printed."""
	row = frappe.db.sql(
		"select `password` from `__Auth` where doctype = 'User' and name = %s and fieldname = 'password'",
		(email,),
	)
	return hashlib.sha256((row[0][0] if row else "").encode()).hexdigest()[:12] if row else "none"


frappe.init(site=site)
frappe.connect()
frappe.set_user("Administrator")
try:
	frappe.flags.mute_emails = True
	for email in emails:
		if not frappe.db.exists("User", email):
			print(f"{email}: no such login, skipped")
			continue
		user = frappe.get_doc("User", email)
		roles_before = sorted(row.role for row in user.roles)
		mark_before = password_mark(email)
		start_before = user.default_app
		enabled_before = user.enabled
		user.flags.no_welcome_mail = True
		user.save(ignore_permissions=True)
		user.reload()
		roles_after = sorted(row.role for row in user.roles)
		print(
			f"{email}: lands on {user.default_app or 'the apps screen'}"
			f" (before: {start_before or 'the apps screen'})"
			f" | roles unchanged: {roles_before == roles_after}"
			f" | password unchanged: {mark_before == password_mark(email)}"
			f" | enabled unchanged: {enabled_before == user.enabled}"
		)
	frappe.db.commit()
	queued = frappe.db.count("Email Queue", {"status": ["in", ["Not Sent", "Sending"]]})
	print("emails waiting to be sent on this site:", queued)
finally:
	frappe.destroy()
