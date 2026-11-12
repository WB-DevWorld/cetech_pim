"""Create the three pilot logins on one named site: one PIM role each, no welcome email.

Run from the bench `sites` folder. The passwords come from the environment and are stored
nowhere else: PILOT_EDITOR_PASSWORD, PILOT_REVIEWER_PASSWORD, PILOT_MANAGER_PASSWORD.
The site is fixed below on purpose, so this cannot be pointed at another site by accident.
"""

import os
import sys

import frappe

SITE = "pim.cetechbpa.com"
PILOT_USERS = (
	("PILOT_EDITOR_PASSWORD", "pilot.editor@cetech-pilot.test", "Editor", "PIM Editor"),
	("PILOT_REVIEWER_PASSWORD", "pilot.reviewer@cetech-pilot.test", "Reviewer", "PIM Reviewer"),
	("PILOT_MANAGER_PASSWORD", "pilot.manager@cetech-pilot.test", "Manager", "PIM Manager"),
)

missing = [key for key, *_ in PILOT_USERS if not os.environ.get(key)]
if missing:
	sys.exit("Missing in the environment: " + ", ".join(missing))

frappe.init(site=SITE)
frappe.connect()
frappe.set_user("Administrator")
try:
	from frappe.utils.password import check_password, update_password

	frappe.flags.mute_emails = True
	for key, email, last_name, role in PILOT_USERS:
		if not frappe.db.exists("Role", role):
			sys.exit(f"Role {role} does not exist on this site.")
		if frappe.db.exists("User", email):
			user = frappe.get_doc("User", email)
			user.roles = []
			made = "updated"
		else:
			user = frappe.new_doc("User")
			user.email = email
			user.first_name = "Pilot"
			user.last_name = last_name
			made = "created"
		user.send_welcome_email = 0
		user.enabled = 1
		user.append("roles", {"role": role})
		user.flags.no_welcome_mail = True
		user.save(ignore_permissions=True)
		update_password(email, os.environ[key])
		check_password(email, os.environ[key])
		pim_roles = sorted(r for r in frappe.get_roles(email) if r.startswith("PIM "))
		print(f"{made}: {email} | PIM roles: {', '.join(pim_roles)} | password set and checked")
	frappe.db.commit()
	queued = frappe.db.count("Email Queue", {"status": ["in", ["Not Sent", "Sending"]]})
	print("emails waiting to be sent on this site:", queued)
finally:
	frappe.destroy()
