#!/bin/bash
# Make <folder>/ctx for dev/full-base/Containerfile from APPS and TOOLS.
#
#   dev/full-base/prepare.sh <folder>
#
# It writes the app lists the build reads, a sites/apps.json that records each app's commit,
# and fetches Frappe's two start scripts at the frappe_docker commit in TOOLS, stopping if
# either is not the checksum written there. It reads nothing private and needs no sign-in.
set -euo pipefail

OUT="${1:?folder}"
HERE="$(cd "$(dirname "$0")" && pwd)"
CTX="$OUT/ctx"
rm -rf "$CTX"
mkdir -p "$CTX"

tool() { awk -v k="$1" '$1 == k { print $2 }' "$HERE/TOOLS"; }

grep -v '^#' "$HERE/APPS" | awk 'NF == 4' > "$CTX/all.txt"
test "$(head -n 1 "$CTX/all.txt" | awk '{ print $1 }')" = frappe || { echo "APPS: the first app must be frappe"; exit 1; }
head -n 1 "$CTX/all.txt" | awk '{ print $2, $3 }' > "$CTX/frappe.txt"
tail -n +2 "$CTX/all.txt" > "$CTX/apps.txt"
awk '{ print $1 }' "$CTX/all.txt" > "$CTX/apps-order.txt"
cp "$HERE/APPS" "$CTX/APPS"

"$(command -v python3 || command -v python)" - "$CTX/all.txt" "$CTX/apps.json" <<'PY'
import json, sys
rows = [line.split() for line in open(sys.argv[1], encoding="utf-8") if line.strip()]
record = {}
for idx, (app, version, commit, repo) in enumerate(rows, start=1):
	entry = {"resolution": {"commit_hash": commit, "branch": None}, "required": [], "idx": idx, "version": version}
	if app != "frappe":
		entry["is_repo"] = True
	record[app] = entry
json.dump(record, open(sys.argv[2], "w", encoding="utf-8"), indent=4)
PY

commit="$(tool frappe_docker)"
for script in main-entrypoint.sh start.sh; do
	curl -fsSL "https://raw.githubusercontent.com/frappe/frappe_docker/$commit/resources/core/$script" -o "$CTX/$script"
	got="$(sha256sum "$CTX/$script" | cut -c1-64)"
	want="$(tool "$script")"
	test "$got" = "$want" || { echo "$script: checksum $got, TOOLS says $want"; exit 1; }
done
rm "$CTX/all.txt"

echo "ctx ready in $CTX"
echo "build_image: $(tool build_image)"
echo "base_image:  $(tool base_image)"
echo "apps: $(tr '\n' ' ' < "$CTX/apps-order.txt")"
