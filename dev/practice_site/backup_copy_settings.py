"""Read, or make ready, the site's S3 Backup Settings for the nightly copy to the bucket (plan step 10.3).

Runs inside the site's backend container as plain Python, fed on standard input:

	docker exec -i <backend> bash -c "cd /home/frappe/frappe-bench/sites && /home/frappe/frappe-bench/env/bin/python - <site> read" \
		< backup_copy_settings.py
	docker exec -i <backend> bash -c "cd /home/frappe/frappe-bench/sites && /home/frappe/frappe-bench/env/bin/python - <site> prepare <endpoint> [<bucket>]" \
		< backup_copy_settings.py

read     prints what the form holds, never the secret: switched on or off, bucket, address, folder,
         frequency, and whether a secret is stored and whether it opens on this site. Changes nothing.
prepare  makes the form ready for Frank. It removes what production's database left there (the
         PIM site was rebuilt from production's backup on 30 Nov 2026, so the form holds
         production's bucket name, its key id and a stored secret that cannot be opened on this
         site), then fills in the address, the folder (<site>/), Frequency None (the nightly script
         does the copy, so the site's own daily upload stays off), files included, the bucket name
         if given, and leaves it switched off. Nothing is sent anywhere.
         Frank then opens S3 Backup Settings and types Access Key ID, Access Key Secret, the Bucket
         Name if it is empty, and an address under Send Notifications To; ticks Enable Automatic
         Backup; saves. On saving, the form itself checks that the bucket answers to that key.
"""

import sys

import frappe

PRODUCTION_BUCKETS = {"cetech-frappe-prod-backup"}


def read(site):
	doc = frappe.get_single("S3 Backup Settings")
	from frappe.utils.password import get_decrypted_password

	row = frappe.db.sql(
		"select 1 from `__Auth` where doctype = %s and name = %s and fieldname = %s and encrypted = 1",
		("S3 Backup Settings", "S3 Backup Settings", "secret_access_key"),
	)
	stored = "none stored"
	if row:
		try:
			get_decrypted_password("S3 Backup Settings", "S3 Backup Settings", "secret_access_key")
			stored = "stored, opens on this site"
		except Exception:
			stored = "stored, but DOES NOT OPEN on this site (typed on another site); type it again"
	key_id = doc.access_key_id or ""
	print(f"S3 Backup Settings on {site}:")
	print(f"  switched {'ON' if doc.enabled else 'off'} (Enable Automatic Backup)")
	print(
		f"  bucket: {doc.bucket or '-'}"
		+ ("   <- PRODUCTION'S BUCKET" if doc.bucket in PRODUCTION_BUCKETS else "")
	)
	print(f"  address: {doc.endpoint_url or '-'}")
	print(f"  folder: {doc.backup_path or '(the top of the bucket)'}")
	print(
		f"  frequency: {doc.frequency or '-'}"
		+ ("" if (doc.frequency or "None") == "None" else "   <- the site also uploads by itself; set None")
	)
	print(f"  files included: {'yes' if doc.backup_files else 'no'}")
	print(f"  key id: {(key_id[:4] + '...') if key_id else '-'}")
	print(f"  key secret: {stored}")
	print(f"  notices to: {doc.notify_email or '-'}")


def prepare(site, endpoint, bucket=None):
	from frappe.utils.password import remove_encrypted_password

	doc = frappe.get_single("S3 Backup Settings")
	old = doc.bucket
	remove_encrypted_password("S3 Backup Settings", "S3 Backup Settings", "secret_access_key")
	for field, value in {
		"enabled": 0,
		"bucket": bucket or ("" if old in PRODUCTION_BUCKETS else old) or "",
		"access_key_id": "",
		"secret_access_key": "",
		"endpoint_url": endpoint,
		"backup_path": f"{site}/",
		"frequency": "None",
		"backup_files": 1,
		"send_email_for_successful_backup": 0,
	}.items():
		frappe.db.set_single_value("S3 Backup Settings", field, value)
	frappe.db.commit()
	print(
		f"prepared: production's leftovers removed (bucket was {old or '-'}); switched off; waiting for Frank's key"
	)
	read(site)


def main():
	site, action = sys.argv[1], sys.argv[2]
	frappe.init(site=site, sites_path=".")
	frappe.connect()
	try:
		if not frappe.db.exists("DocType", "S3 Backup Settings"):
			raise SystemExit("the site has no S3 Backup Settings: install the app offsite_backups first")
		if action == "read":
			read(site)
		elif action == "prepare":
			prepare(site, sys.argv[3], sys.argv[4] if len(sys.argv) > 4 else None)
		else:
			raise SystemExit("read or prepare")
	finally:
		frappe.destroy()


if __name__ == "__main__":
	main()
