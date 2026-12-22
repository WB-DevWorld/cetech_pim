"""Create the named pilot logins on one site: one PIM role each, no welcome email, no password.

Run from the bench `sites` folder:

    ../env/bin/python named_users_site.py <site> create
    ../env/bin/python named_users_site.py <site> link <email>

`create` makes the logins below, or brings an existing one back to its one role. It sets no
password and sends no email. Running it again changes nothing.

`link` prints the address of the site's own set-password page for one of these logins. The
address works once and for as long as the site's System Settings say (twenty minutes unless
changed). The person who opens it types the password. No password passes through this script,
the developer, or a chat.

The sites it may run on are named below on purpose, so it cannot be pointed at another by accident.
"""

import sys

import frappe

SITES = ("pim.cetechbpa.com", "pilot.localhost")
# Placeholders: this repository is public. Put the real first names in before a run, and do not commit them.
NAMED_USERS = (
	("pilot-editor@cetech-pilot.test", "Pilot Editor", "PIM Editor"),
	("pilot-reviewer@cetech-pilot.test", "Pilot Reviewer", "PIM Reviewer"),
	("pilot-manager@cetech-pilot.test", "Pilot Manager", "PIM Manager"),
)

if len(sys.argv) < 3 or sys.argv[1] not in SITES or sys.argv[2] not in ("create", "link"):
	sys.exit(f"usage: named_users_site.py <{' | '.join(SITES)}> create | link <email>")
site, action = sys.argv[1], sys.argv[2]

frappe.init(site=site)
frappe.connect()
frappe.set_user("Administrator")
try:
	frappe.flags.mute_emails = True
	if action == "create":
		for email, first_name, role in NAMED_USERS:
			if not frappe.db.exists("Role", role):
				sys.exit(f"Role {role} does not exist on this site.")
			if frappe.db.exists("User", email):
				user = frappe.get_doc("User", email)
				user.roles = []
				made = "already there"
			else:
				user = frappe.new_doc("User")
				user.email = email
				user.first_name = first_name
				made = "created"
			user.send_welcome_email = 0
			user.enabled = 1
			user.append("roles", {"role": role})
			user.flags.no_welcome_mail = True
			user.save(ignore_permissions=True)
			pim_roles = sorted(r for r in frappe.get_roles(email) if r.startswith("PIM "))
			has_password = bool(
				frappe.db.sql(
					"select 1 from `__Auth` where doctype = 'User' and name = %s and fieldname = 'password'",
					(email,),
				)
			)
			print(
				f"{made}: {first_name} | {email} | PIM roles: {', '.join(pim_roles)} | "
				f"lands on: {user.default_app or 'the apps screen'} | password set: {'yes' if has_password else 'no'}"
			)
		frappe.db.commit()
		queued = frappe.db.count("Email Queue", {"status": ["in", ["Not Sent", "Sending"]]})
		print("emails waiting to be sent on this site:", queued)
	else:
		email = sys.argv[3] if len(sys.argv) > 3 else ""
		if email not in [row[0] for row in NAMED_USERS]:
			sys.exit("link is only for: " + ", ".join(row[0] for row in NAMED_USERS))
		link = frappe.get_doc("User", email)._reset_password(send_email=False)
		frappe.db.commit()
		minutes = frappe.utils.cint(frappe.get_system_settings("reset_password_link_expiry_duration")) // 60
		print(f"valid once, for {minutes or 'unlimited'} minutes")
		print(link[link.index("/update-password") :])
finally:
	frappe.destroy()
