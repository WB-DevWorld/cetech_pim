"""Fetch production's newest backup from storage: the database and the public files only.

	python -I fetch_backup.py <key file> <output folder> [--list]

The key file has four lines: keyID, secret, bucket, endpoint (Backblaze's S3 address, with or without
https://). It is read here and nowhere else; nothing of it is printed.

Not fetched, on purpose: the private files (staff chat attachments and import sheets, decided on
27 November) and the site config backup (it holds production's secret key and database password,
which the copy must not have). With --list it only lists the newest backup sets.

Writes <output folder>/<stamp>/ with the two files and MANIFEST.txt (names, sizes, sha256, and whether
the database file reads to the end). Uses boto3, which the Frappe image carries.
"""

import gzip
import hashlib
import os
import re
import sys
from collections import defaultdict

import boto3
from botocore.config import Config

STAMP = re.compile(r"(\d{8}_\d{6})-[^/]*$")


def read_key(path):
	with open(path, encoding="utf-8") as f:
		lines = [line.strip() for line in f if line.strip()]
	if len(lines) < 4:
		raise SystemExit("FAILED: the key file needs four lines: keyID, secret, bucket, endpoint")
	key_id, secret, bucket, endpoint = lines[:4]
	if not endpoint.startswith("http"):
		endpoint = "https://" + endpoint
	return key_id, secret, bucket, endpoint


def kind_of(name):
	if name.endswith("-database.sql.gz") or name.endswith("-database.sql"):
		return "database"
	if name.endswith("-private-files.tar"):
		return "private files"
	if name.endswith("-files.tar"):
		return "public files"
	if name.endswith("site_config_backup.json"):
		return "site config"
	return None


def sha256(path):
	h = hashlib.sha256()
	with open(path, "rb") as f:
		for block in iter(lambda: f.read(1 << 20), b""):
			h.update(block)
	return h.hexdigest()


def reads_to_the_end(path):
	if not path.endswith(".gz"):
		return "not compressed"
	try:
		with gzip.open(path, "rb") as f:
			while f.read(1 << 20):
				pass
		return "reads to the end"
	except Exception as e:
		return f"DOES NOT READ: {type(e).__name__}"


def main():
	if len(sys.argv) < 3:
		raise SystemExit(__doc__)
	key_path, out = sys.argv[1], sys.argv[2]
	only_list = "--list" in sys.argv
	key_id, secret, bucket, endpoint = read_key(key_path)
	s3 = boto3.client(
		"s3",
		endpoint_url=endpoint,
		aws_access_key_id=key_id,
		aws_secret_access_key=secret,
		config=Config(retries={"max_attempts": 5}, signature_version="s3v4"),
	)
	sets = defaultdict(dict)
	paginator = s3.get_paginator("list_objects_v2")
	count = 0
	for page in paginator.paginate(Bucket=bucket):
		for obj in page.get("Contents", []):
			count += 1
			m = STAMP.search(obj["Key"])
			kind = kind_of(obj["Key"])
			if m and kind:
				sets[m.group(1)][kind] = (obj["Key"], obj["Size"])
	print(f"objects in the bucket: {count}; backup sets found: {len(sets)}")
	complete = [s for s in sorted(sets) if "database" in sets[s]]
	for stamp in complete[-5:]:
		parts = ", ".join(f"{k} {v[1] / 1e6:.1f} MB" for k, v in sorted(sets[stamp].items()))
		print(f"  {stamp}: {parts}")
	if not complete:
		raise SystemExit("FAILED: no backup set with a database file")
	if only_list:
		return
	newest = complete[-1]
	folder = os.path.join(out, newest)
	os.makedirs(folder, exist_ok=True)
	lines = [f"production backup {newest}, fetched from bucket {bucket}"]
	for kind in ("database", "public files"):
		if kind not in sets[newest]:
			lines.append(f"{kind}: not in this backup set")
			continue
		key, size = sets[newest][kind]
		target = os.path.join(folder, os.path.basename(key))
		print(f"downloading the {kind} ({size / 1e6:.1f} MB)", flush=True)
		s3.download_file(bucket, key, target)
		got = os.path.getsize(target)
		if got != size:
			raise SystemExit(f"FAILED: {kind} is {got} bytes here and {size} in storage")
		check = reads_to_the_end(target) if kind == "database" else "-"
		lines.append(f"{kind}: {os.path.basename(key)} {got} bytes sha256 {sha256(target)} {check}")
	for kind in ("private files", "site config"):
		if kind in sets[newest]:
			lines.append(f"{kind}: left in storage on purpose")
	with open(os.path.join(folder, "MANIFEST.txt"), "w", encoding="utf-8") as f:
		f.write("\n".join(lines) + "\n")
	print("\n".join(lines))
	print(f"FETCHED into {folder}")


if __name__ == "__main__":
	main()
