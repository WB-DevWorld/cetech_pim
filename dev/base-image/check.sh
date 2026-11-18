#!/usr/bin/env bash
# Compares a base image made by dev/base-image/Dockerfile with the image it was built on.
# Runs both with no network. Stops at the first difference that should not be there.
#
#   dev/base-image/check.sh <base image> <new image>
#
# Must be the same: every file (path and size) of every app that was not replaced, of the
# Python environment apart from the replaced apps' package records, of the sites folder, and
# of the built screen files outside the apps, apart from the replaced apps' entries and translations.
# Must hold for each replaced app: its version on record, the same Python dependencies as
# before (it is installed without them), and every screen file named in assets.json there.
set -euo pipefail
base="$1"
new="$2"

replaced="$(docker run --rm --network none --entrypoint cat "$new" /home/frappe/frappe-bench/cetech-base-replaced.txt)"
names="$(echo "$replaced" | awk '{print $1}' | tr '\n' ' ')"
echo "replaced: $(echo "$replaced" | tr '\n' ';')"

read -r -d '' LIST <<'EOF' || true
set -eu
cd /home/frappe/frappe-bench
skip_apps=""; skip_env=""; skip_mo=""
for a in $NAMES; do
	skip_apps="$skip_apps -e ^apps/$a/"
	skip_env="$skip_env -e ^env/lib/python3[.0-9]*/site-packages/$a-[^/]*\.dist-info/ -e ^env/lib/python3[.0-9]*/site-packages/$a\.pth$"
	skip_mo="$skip_mo -e /LC_MESSAGES/$a\.mo "
done
echo "apps $(find apps -path '*/__pycache__' -prune -o -type f -printf '%p %s\n' | grep -v $skip_apps | sort | sha256sum | cut -c1-16)"
echo "env $(find env -path '*/__pycache__' -prune -o -type f -printf '%p %s\n' | grep -v $skip_env | sort | sha256sum | cut -c1-16)"
echo "sites $(find sites -printf '%p %y %s\n' | sort | sha256sum | cut -c1-16)"
echo "assets $(find assets -path assets/assets.json -prune -o -path assets/assets-rtl.json -prune -o \( -type f -o -type l \) -printf '%p %s %l\n' | grep -v $skip_mo | sort | sha256sum | cut -c1-16)"
env/bin/python - <<PY
import json
names = "$NAMES".split()
for f in ("assets/assets.json", "assets/assets-rtl.json"):
    d = json.load(open(f))
    kept = {k: v for k, v in d.items() if not any(v.startswith(f"/assets/{a}/") for a in names)}
    print(f, len(kept), __import__("hashlib").sha256(json.dumps(kept, sort_keys=True).encode()).hexdigest()[:16])
PY
EOF

read -r -d '' REPLACED <<'EOF' || true
set -eu
cd /home/frappe/frappe-bench
env/bin/python - <<PY
import importlib, json, os, tomllib
for line in open("cetech-base-replaced.txt"):
    app, version = line.split()
    mod = importlib.import_module(app)
    importlib.import_module(app + ".hooks")
    assert mod.__version__ == version, (app, mod.__version__, version)
    deps = tomllib.load(open(f"apps/{app}/pyproject.toml", "rb"))["project"].get("dependencies", [])
    print(app, "deps", json.dumps(sorted(deps)))
    for f in ("assets/assets.json", "assets/assets-rtl.json"):
        for k, v in json.load(open(f)).items():
            if v.startswith(f"/assets/{app}/"):
                assert os.path.exists(v.lstrip("/")), (f, k, v)
    print(app, version, "on record; its screen files named in assets.json are there")
PY
EOF

read -r -d '' DEPS <<'EOF' || true
cd /home/frappe/frappe-bench
env/bin/python - <<PY
import json, tomllib
for app in "$NAMES".split():
    deps = tomllib.load(open(f"apps/{app}/pyproject.toml", "rb"))["project"].get("dependencies", [])
    print(app, "deps", json.dumps(sorted(deps)))
PY
EOF

run() { docker run --rm --network none -e NAMES="$names" --entrypoint bash "$1" -c "$2"; }

before="$(run "$base" "$LIST")"
after="$(run "$new" "$LIST")"
echo "== the base"; echo "$before"
echo "== the new image"; echo "$after"
if [ "$before" != "$after" ]; then
	echo "FAILED: something besides the replaced apps differs"
	exit 1
fi
echo "ok   every other app, the Python environment and the other screen files are the same"

deps_before="$(run "$base" "$DEPS")"
out="$(run "$new" "$REPLACED")"
echo "$out" | grep -v ' deps '
deps_after="$(echo "$out" | grep ' deps ')"
if [ "$deps_before" != "$deps_after" ]; then
	echo "FAILED: the Python dependencies changed; this recipe installs without them"
	echo "before: $deps_before"
	echo "after:  $deps_after"
	exit 1
fi
echo "ok   the replaced apps need the same Python packages as before"
echo "ALL BASE IMAGE CHECKS PASSED"
