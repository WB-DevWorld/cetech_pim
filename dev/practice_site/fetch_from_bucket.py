"""Fetch one backup set of the PIM site from its bucket, for a restore.

	python -I fetch_from_bucket.py <key file or -> <output folder> [--prefix pim.cetechbpa.com/] [--stamp 20261204_013002] [--list]

The key file has four lines: keyID, secret, bucket, endpoint (Backblaze's S3 address, with or
without https://), the same form as dev/rebuild/fetch_backup.py reads. Give - instead of a file to
read the same four lines from standard input, so that no file holds the key at all (for example
piped from the laptop's key tool through ssh). It is read here and nowhere else; nothing of it is
printed. A key file on a server lives only for this one command, in a file only root can read, and
is removed afterwards (shred -u). A key that can read the bucket is enough.

Unlike the rebuild's fetch of production's backup, this fetches the whole set: the database, the
public files, the private files and the site config. The site config holds the site's encryption
key, which a restored copy needs to open the passwords stored on the site.

With --list it only lists the sets under the prefix. Without --stamp it fetches the newest set.
Writes <output folder>/<stamp>/ with the four files and MANIFEST.txt (names, sizes, sha256, whether
each matches the sha256 written on it at upload, and whether the database reads to the end).
Uses boto3, which the Frappe image carries.
"""

import gzip
import hashlib
import os
import re
import sys

import boto3
from botocore.config import Config

STAMP = r"\d{8}_\d{6}"


def read_key(path):
	if path == "-":
		lines = [line.strip() for line in sys.stdin if line.strip()]
	else:
		with open(path, encoding="utf-8") as f:
			lines = [line.strip() for line in f if line.strip()]
	if len(lines) < 4:
		raise SystemExit("FAILED: the key file needs four lines: keyID, secret, bucket, endpoint")
	key_id, secret, bucket, endpoint = lines[:4]
	if not endpoint.startswith("http"):
		endpoint = "https://" + endpoint
	return key_id, secret, bucket, endpoint


def kind_of(name):
	if re.search(r"-database(-enc)?\.sql\.gz$", name):
		return "database"
	if re.search(r"-private-files(-enc)?\.t(ar|gz)$", name):
		return "private files"
	if re.search(r"-files(-enc)?\.t(ar|gz)$", name):
		return "public files"
	if re.search(r"site_config_backup(-enc)?\.json$", name):
		return "site config"
	return None


def sha256(path):
	h = hashlib.sha256()
	with open(path, "rb") as f:
		for block in iter(lambda: f.read(1 << 20), b""):
			h.update(block)
	return h.hexdigest()


def reads_to_the_end(path):
	try:
		with gzip.open(path, "rb") as f:
			while f.read(1 << 20):
				pass
		return "reads to the end"
	except Exception as e:
		return f"DOES NOT READ: {type(e).__name__}"


def arg(name, default=None):
	if name in sys.argv:
		i = sys.argv.index(name)
		if i + 1 < len(sys.argv):
			return sys.argv[i + 1]
	return default


def main():
	if len(sys.argv) < 3:
		raise SystemExit(__doc__)
	key_path, out = sys.argv[1], sys.argv[2]
	prefix = arg("--prefix", "pim.cetechbpa.com/")
	if prefix and not prefix.endswith("/"):
		prefix += "/"
	want = arg("--stamp")
	key_id, secret, bucket, endpoint = read_key(key_path)
	s3 = boto3.client(
		"s3",
		endpoint_url=endpoint,
		aws_access_key_id=key_id,
		aws_secret_access_key=secret,
		config=Config(
			signature_version="s3v4",
			retries={"max_attempts": 5, "mode": "standard"},
			request_checksum_calculation="when_required",
			response_checksum_validation="when_required",
		),
	)
	del secret
	sets = {}
	pattern = re.compile(rf"{re.escape(prefix)}({STAMP})/([^/]+)")
	for page in s3.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=prefix):
		for obj in page.get("Contents", []):
			m = pattern.fullmatch(obj["Key"])
			kind = kind_of(obj["Key"])
			if m and kind:
				sets.setdefault(m.group(1), {})[kind] = (obj["Key"], obj["Size"])
	print(f"bucket {bucket}, folder '{prefix}': {len(sets)} backup sets")
	for stamp in sorted(sets)[-20:]:
		parts = ", ".join(f"{k} {v[1] / 1e6:.1f} MB" for k, v in sorted(sets[stamp].items()))
		print(f"  {stamp}: {parts}")
	if "--list" in sys.argv:
		return
	complete = [s for s in sorted(sets) if len(sets[s]) == 4]
	if not complete:
		raise SystemExit(
			"FAILED: no complete backup set (database, public files, private files, site config)"
		)
	stamp = want or complete[-1]
	if stamp not in complete:
		raise SystemExit(f"FAILED: {stamp} is not a complete set in the bucket")
	folder = os.path.join(out, stamp)
	os.makedirs(folder, exist_ok=True)
	lines = [f"backup set {stamp} of the folder '{prefix}', fetched from bucket {bucket}"]
	bad = False
	for kind in ("database", "public files", "private files", "site config"):
		key, size = sets[stamp][kind]
		target = os.path.join(folder, os.path.basename(key))
		print(f"downloading the {kind} ({size / 1e6:.1f} MB)", flush=True)
		s3.download_file(bucket, key, target)
		got = os.path.getsize(target)
		digest = sha256(target)
		written = s3.head_object(Bucket=bucket, Key=key).get("Metadata", {}).get("sha256")
		same = "same sha256 as at upload" if written == digest else f"SHA256 DIFFERS FROM UPLOAD ({written})"
		check = reads_to_the_end(target) if kind == "database" else "-"
		if got != size or written != digest or check.startswith("DOES NOT"):
			bad = True
		lines.append(f"{kind}: {os.path.basename(key)} {got} bytes sha256 {digest} {same} {check}")
	if os.name == "posix":
		os.chmod(folder, 0o700)
	with open(os.path.join(folder, "MANIFEST.txt"), "w", encoding="utf-8") as f:
		f.write("\n".join(lines) + "\n")
	print("\n".join(lines))
	if bad:
		raise SystemExit(f"FAILED: the set in {folder} is not as it was uploaded")
	print(f"FETCHED into {folder}")


if __name__ == "__main__":
	main()
