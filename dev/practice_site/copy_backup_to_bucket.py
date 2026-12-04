"""Copy a site's newest backup to its bucket, check it arrived, and keep the newest few there.

Runs inside the site's backend container as plain Python, fed on standard input by the nightly
backup script (nightly_backup.sh) right after the backup:

	docker exec -i <backend> bash -c "cd /home/frappe/frappe-bench/sites && /home/frappe/frappe-bench/env/bin/python - <site> <keep>" \
		< copy_backup_to_bucket.py

Where the bucket is and the key to it come from the site's own S3 Backup Settings (Frappe's app
offsite_backups): Endpoint URL, Bucket Name, Backup Path, Access Key ID and Access Key Secret.
The secret is a Password field on that form, typed there by Frank. It is opened here in this
process's memory only; it is never printed, never put on a command line and never written to a
file. "Enable Automatic Backup" on that form is the switch: when it is off, nothing is copied.

The steps:
1. Read S3 Backup Settings. If the copy is switched off or not filled in, say so and stop
   (exit 2). Refuse production's bucket.
2. Take the newest complete backup set in the site's backups folder: the database, the public
   files, the private files and the site config, all with one timestamp.
3. Upload the four into <Backup Path><timestamp>/ (the layout offsite_backups' own
   "Take Backup Now" uses), each with its sha256 written on it. A set already there with the same
   sizes and sha256 is not sent again.
4. Check that each of the four is in the bucket with the same size and sha256.
5. Only then: keep the newest <keep> sets under the Backup Path (14 unless given) and delete the
   older ones. Only folders named like a timestamp count; nothing else in the bucket is touched,
   and the set just copied is never deleted. On Backblaze a delete hides the file; the bucket's
   lifecycle rule "Keep only the last version" removes it a day later.
6. Exit 0 when all of that passed, 1 when anything failed, 2 when the copy is switched off.
"""

import hashlib
import os
import re
import sys

PRODUCTION_BUCKETS = {"cetech-frappe-prod-backup"}
STAMP = r"\d{8}_\d{6}"
KINDS = (
	("database", r"database(?:-enc)?\.sql\.gz"),
	("public files", r"files(?:-enc)?\.t(?:ar|gz)"),
	("private files", r"private-files(?:-enc)?\.t(?:ar|gz)"),
	("site config", r"site_config_backup(?:-enc)?\.json"),
)


def say(line):
	print(f"copy: {line}", flush=True)


def stop(code, line):
	print(line, flush=True)
	sys.exit(code)


def sha256(path):
	h = hashlib.sha256()
	with open(path, "rb") as f:
		for block in iter(lambda: f.read(1 << 20), b""):
			h.update(block)
	return h.hexdigest()


def newest_complete_set(folder, site):
	slug = re.escape(site.replace(".", "_"))
	sets = {}
	for name in os.listdir(folder):
		for kind, pattern in KINDS:
			m = re.fullmatch(rf"({STAMP})-{slug}-{pattern}", name)
			if m:
				sets.setdefault(m.group(1), {})[kind] = os.path.join(folder, name)
	complete = sorted(stamp for stamp, files in sets.items() if len(files) == len(KINDS))
	if not complete:
		return None, {}
	newest_db = max((s for s, files in sets.items() if "database" in files), default=None)
	if newest_db and newest_db != complete[-1]:
		say(f"the newest database ({newest_db}) has no complete set with files; copying {complete[-1]}")
	return complete[-1], sets[complete[-1]]


def in_bucket(s3, bucket, key):
	"""(size, sha256 written on it) of a file in the bucket, or None. Looks by listing first: asking
	for a file that is not there answers 403 rather than 404 on some stores."""
	found = s3.list_objects_v2(Bucket=bucket, Prefix=key, MaxKeys=5).get("Contents", [])
	if not any(obj["Key"] == key for obj in found):
		return None
	head = s3.head_object(Bucket=bucket, Key=key)
	return head["ContentLength"], head.get("Metadata", {}).get("sha256")


def stored_secret():
	"""The secret typed on S3 Backup Settings, and a word on its state: stored, none, or stored but
	not to be opened on this site (Frappe 16 answers None for both of the last two)."""
	import frappe
	from frappe.utils.password import get_decrypted_password

	row = frappe.db.sql(
		"select 1 from `__Auth` where doctype = %s and name = %s and fieldname = %s and encrypted = 1",
		("S3 Backup Settings", "S3 Backup Settings", "secret_access_key"),
	)
	if not row:
		return None, "none"
	try:
		return get_decrypted_password(
			"S3 Backup Settings", "S3 Backup Settings", "secret_access_key"
		), "stored"
	except Exception:
		return None, "does not open"


def sets_in_bucket(s3, bucket, prefix):
	found = {}
	pattern = re.compile(rf"{re.escape(prefix)}({STAMP})/[^/]+")
	for page in s3.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=prefix):
		for obj in page.get("Contents", []):
			m = pattern.fullmatch(obj["Key"])
			if m:
				found.setdefault(m.group(1), []).append(obj["Key"])
	return found


def main():
	if len(sys.argv) < 2:
		stop(1, "FAILED: give the site, for example: python - pim.cetechbpa.com 14")
	site = sys.argv[1]
	keep = int(sys.argv[2]) if len(sys.argv) > 2 else 14
	if keep < 1:
		stop(1, "FAILED: keep at least 1 set in the bucket")

	import frappe

	frappe.init(site=site, sites_path=".")
	frappe.connect()
	try:
		run(site, keep)
	finally:
		frappe.destroy()


def run(site, keep):
	import boto3
	import frappe
	from botocore.config import Config

	if not frappe.db.exists("DocType", "S3 Backup Settings"):
		stop(2, "NOT SET UP: the site has no S3 Backup Settings (the app offsite_backups is not installed)")
	doc = frappe.get_single("S3 Backup Settings")
	if not doc.enabled:
		stop(2, "SWITCHED OFF: Enable Automatic Backup is off on S3 Backup Settings; nothing copied")
	missing = [
		label
		for label, value in (("Bucket Name", doc.bucket), ("Access Key ID", doc.access_key_id))
		if not value
	]
	if missing:
		stop(2, f"NOT SET UP: S3 Backup Settings has no {' and no '.join(missing)}; nothing copied")
	if doc.bucket in PRODUCTION_BUCKETS:
		stop(
			1,
			f"FAILED: {doc.bucket} is production's bucket; the PIM site's backups never go there. Change Bucket Name on S3 Backup Settings",
		)
	secret, state = stored_secret()
	if state == "does not open":
		stop(
			1,
			"FAILED: the stored Access Key Secret cannot be opened on this site; type it again on S3 Backup Settings",
		)
	if not secret:
		stop(2, "NOT SET UP: S3 Backup Settings has no Access Key Secret; nothing copied")
	if (doc.frequency or "None") != "None":
		say(f"note: Backup Frequency is {doc.frequency}, so the site also uploads by itself; set it to None")

	prefix = doc.backup_path or ""
	if prefix and not prefix.endswith("/"):
		prefix += "/"
	endpoint = doc.endpoint_url or "https://s3.amazonaws.com"
	say(f"bucket {doc.bucket} at {endpoint}, folder '{prefix}', keep {keep}")

	folder = frappe.utils.get_backups_path()
	stamp, files = newest_complete_set(folder, site)
	if not stamp:
		stop(
			1,
			f"FAILED: no complete backup set (database, public files, private files, site config) in {folder}",
		)
	sizes = {kind: os.path.getsize(path) for kind, path in files.items()}
	say(f"newest backup set {stamp}: " + ", ".join(f"{k} {sizes[k] / 1e6:.1f} MB" for k, _ in KINDS))

	s3 = boto3.client(
		"s3",
		endpoint_url=endpoint,
		aws_access_key_id=doc.access_key_id,
		aws_secret_access_key=secret,
		config=Config(
			signature_version="s3v4",
			retries={"max_attempts": 5, "mode": "standard"},
			request_checksum_calculation="when_required",
			response_checksum_validation="when_required",
		),
	)
	del secret

	sent = 0
	for kind, _ in KINDS:
		path = files[kind]
		key = f"{prefix}{stamp}/{os.path.basename(path)}"
		digest = sha256(path)
		if in_bucket(s3, doc.bucket, key) == (sizes[kind], digest):
			continue
		s3.upload_file(path, doc.bucket, key, ExtraArgs={"Metadata": {"sha256": digest}})
		sent += 1
		got = in_bucket(s3, doc.bucket, key)
		if got != (sizes[kind], digest):
			stop(1, f"FAILED: {key} is not in the bucket as sent (size and sha256 there: {got})")
	say(f"{sent} of 4 files sent to {prefix}{stamp}/; all 4 are there with the same size and sha256")

	sets = sets_in_bucket(s3, doc.bucket, prefix)
	stamps = sorted(sets)
	old = [s for s in stamps[:-keep] if s != stamp] if len(stamps) > keep else []
	for s in old:
		for key in sets[s]:
			s3.delete_object(Bucket=doc.bucket, Key=key)
	left = [s for s in stamps if s not in old]
	say(
		f"sets in the bucket now: {len(left)} (oldest {left[0]}, newest {left[-1]})"
		+ (f"; removed {len(old)} older: {', '.join(old)}" if old else "; none removed")
	)
	print(f"COPIED {stamp} to {doc.bucket}", flush=True)


if __name__ == "__main__":
	main()
