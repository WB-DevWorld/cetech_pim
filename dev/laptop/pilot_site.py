"""Prepare the laptop pilot site. Local stack only; never run against the practice site.

Run inside the backend container, from the bench `sites` directory:

    ../env/bin/python ../apps/cetech_pim/dev/laptop/pilot_site.py setup
    ../env/bin/python ../apps/cetech_pim/dev/laptop/pilot_site.py users

`users` reads the three passwords from the environment and stores nothing on disk:
PILOT_EDITOR_PASSWORD, PILOT_REVIEWER_PASSWORD, PILOT_MANAGER_PASSWORD.
"""

import os
import sys

import frappe

SITE = os.environ.get("PILOT_SITE", "pilot.localhost")
LOCAL_SITES = ("pilot.localhost", "rehearsal.localhost", "test_site")

PILOT_USERS = (
	("PILOT_EDITOR_PASSWORD", "pilot.editor@cetech-pilot.test", "Editor", "PIM Editor"),
	("PILOT_REVIEWER_PASSWORD", "pilot.reviewer@cetech-pilot.test", "Reviewer", "PIM Reviewer"),
	("PILOT_MANAGER_PASSWORD", "pilot.manager@cetech-pilot.test", "Manager", "PIM Manager"),
)


def setup():
	"""Finish the ERPNext setup wizard so the desk opens: company, units, Item Group tree."""
	if frappe.is_setup_complete():
		print("setup already complete")
		return
	from frappe.desk.page.setup_wizard.setup_wizard import setup_complete

	result = setup_complete(
		{
			"language": "English",
			"country": "Ghana",
			"currency": "GHS",
			"timezone": "Africa/Accra",
			"company_name": "CETECH Pilot",
			"company_abbr": "CTP",
			"chart_of_accounts": "Standard",
			"fy_start_date": "2026-01-01",
			"fy_end_date": "2026-12-31",
			"enable_telemetry": 0,
		}
	)
	frappe.db.commit()
	print("setup:", result, "| complete:", bool(frappe.is_setup_complete()))


def users():
	"""Create the three pilot logins, one PIM role each, welcome email off."""
	from frappe.utils.password import update_password

	missing = [key for key, *_ in PILOT_USERS if not os.environ.get(key)]
	if missing:
		sys.exit("Set these environment variables first: " + ", ".join(missing))

	for key, email, last_name, role in PILOT_USERS:
		if frappe.db.exists("User", email):
			user = frappe.get_doc("User", email)
			user.roles = []
		else:
			user = frappe.new_doc("User")
			user.email = email
			user.first_name = "Pilot"
			user.last_name = last_name
		user.send_welcome_email = 0
		user.enabled = 1
		user.append("roles", {"role": role})
		user.flags.no_welcome_mail = True
		user.save(ignore_permissions=True)
		update_password(email, os.environ[key])
		print(f"{email}: {', '.join(frappe.get_roles(email))}")
	frappe.db.commit()


if __name__ == "__main__":
	if SITE not in LOCAL_SITES:
		sys.exit(f"Refusing to run on {SITE}: this script is for the laptop stack only.")
	command = sys.argv[1] if len(sys.argv) > 1 else ""
	if command not in ("setup", "users"):
		sys.exit(__doc__)
	frappe.init(site=SITE)
	frappe.connect()
	frappe.set_user("Administrator")
	try:
		{"setup": setup, "users": users}[command]()
	finally:
		frappe.destroy()
