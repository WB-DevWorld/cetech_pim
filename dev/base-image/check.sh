#!/usr/bin/env bash
# Compares a base image made by dev/base-image/Dockerfile with the image it was built on.
# Runs both with no network. Stops at the first difference that should not be there.
#
#   dev/base-image/check.sh <base image> <new image>
#
# Must be the same: every file (path and size) of every app that was not replaced or added, of
# the Python environment apart from the replaced and added apps' package records and the files
# of the packages in PACKAGES, of the sites folder apart from the added apps' lines in apps.txt
# and apps.json, and of the built screen files outside the apps, apart from the replaced and
# added apps' entries, links and translations.
# Must hold for each replaced app: its version on record, the same Python dependencies as
# before (it is installed without them), and every screen file named in assets.json there.
# Must hold for each added app: the base does not have it; its version on record; it and each
# of its record types' code can be imported (so what it needs is there); each package in
# PACKAGES is missing from the base and at its version in the new image. Shown, not judged:
# what pip says about the added apps' own pins (they are installed without them on purpose).
set -euo pipefail
base="$1"
new="$2"

replaced="$(docker run --rm --network none --entrypoint cat "$new" /home/frappe/frappe-bench/cetech-base-replaced.txt)"
added="$(docker run --rm --network none --entrypoint sh "$new" -c 'cat /home/frappe/frappe-bench/cetech-base-added.txt 2>/dev/null || true')"
packages="$(docker run --rm --network none --entrypoint sh "$new" -c 'cat /home/frappe/frappe-bench/cetech-base-packages.txt 2>/dev/null || true')"
replaced_names="$(echo "$replaced" | awk 'NF {print $1}' | tr '\n' ' ')"
added_names="$(echo "$added" | awk 'NF {print $1}' | tr '\n' ' ')"
names="$replaced_names $added_names"
pkgs="$(echo "$packages" | awk 'NF {split($1, a, "=="); print a[1] "==" a[2]}' | tr '\n' ' ')"
echo "replaced: $(echo "$replaced" | tr '\n' ';')"
echo "added: $(echo "$added" | tr '\n' ';')"
echo "packages: $pkgs"

read -r -d '' LIST <<'EOF' || true
set -eu
cd /home/frappe/frappe-bench
cat > /tmp/cetech_skip_packages.py <<'PY'
# Reads "path size" lines and leaves out the files that belong to the packages named in PKGS.
import importlib.metadata as m, os, sys
bench = "/home/frappe/frappe-bench"
skip = set()
for spec in os.environ.get("PKGS", "").split():
    try:
        dist = m.distribution(spec.split("==")[0])
    except m.PackageNotFoundError:
        continue
    for f in dist.files or []:
        skip.add(os.path.relpath(os.path.normpath(str(dist.locate_file(f))), bench))
for line in sys.stdin:
    if line.rsplit(" ", 1)[0] not in skip:
        sys.stdout.write(line)
PY
skip_apps=""; skip_env=""; skip_mo=""; skip_links=""
for a in $NAMES; do
	skip_apps="$skip_apps -e ^apps/$a/"
	skip_env="$skip_env -e ^env/lib/python3[.0-9]*/site-packages/$a-[^/]*\.dist-info/ -e ^env/lib/python3[.0-9]*/site-packages/$a\.pth[[:space:]]"
	skip_mo="$skip_mo -e /LC_MESSAGES/$a\.mo "
done
for a in $ADDED; do skip_links="$skip_links -e ^assets/$a "; done
echo "apps $(find apps -path '*/__pycache__' -prune -o -type f -printf '%p %s\n' | grep -v $skip_apps | sort | sha256sum | cut -c1-16)"
echo "env $(find env -path '*/__pycache__' -prune -o -type f -printf '%p %s\n' | grep -v $skip_env | env/bin/python /tmp/cetech_skip_packages.py | sort | sha256sum | cut -c1-16)"
echo "sites $(find sites -path sites/apps.txt -prune -o -path sites/apps.json -prune -o -printf '%p %y %s\n' | sort | sha256sum | cut -c1-16)"
echo "assets $(find assets -path assets/assets.json -prune -o -path assets/assets-rtl.json -prune -o \( -type f -o -type l \) -printf '%p %s %l\n' | grep -v $skip_mo -e '^$' | { if [ -n "$skip_links" ]; then grep -v $skip_links; else cat; fi; } | sort | sha256sum | cut -c1-16)"
env/bin/python - <<PY
import hashlib, json
names = "$NAMES".split()
added = "$ADDED".split()
for f in ("assets/assets.json", "assets/assets-rtl.json"):
    d = json.load(open(f))
    kept = {k: v for k, v in d.items() if not any(v.startswith(f"/assets/{a}/") for a in names)}
    print(f, len(kept), hashlib.sha256(json.dumps(kept, sort_keys=True).encode()).hexdigest()[:16])
order = [line.strip() for line in open("sites/apps.txt") if line.strip() and line.strip() not in added]
print("sites/apps.txt without the added apps:", " ".join(order))
record = {k: v for k, v in json.load(open("sites/apps.json")).items() if k not in added}
print("sites/apps.json without the added apps:", len(record), hashlib.sha256(json.dumps(record, sort_keys=True).encode()).hexdigest()[:16])
PY
EOF

read -r -d '' REPLACED <<'EOF' || true
set -eu
cd /home/frappe/frappe-bench
env/bin/python - <<PY
import importlib, json, os, tomllib
for line in open("cetech-base-replaced.txt"):
    if not line.strip():
        continue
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
for app in "$REPLACED_NAMES".split():
    deps = tomllib.load(open(f"apps/{app}/pyproject.toml", "rb"))["project"].get("dependencies", [])
    print(app, "deps", json.dumps(sorted(deps)))
PY
EOF

read -r -d '' ADDED_CHECK <<'EOF' || true
set -eu
cd /home/frappe/frappe-bench
env/bin/python - <<PY
import glob, importlib, importlib.metadata as m, os
for line in open("cetech-base-added.txt"):
    if not line.strip():
        continue
    app, version, commit, repo = line.split()
    mod = importlib.import_module(app)
    importlib.import_module(app + ".hooks")
    assert mod.__version__ == version and m.version(app) == version, (app, mod.__version__, version)
    assert app in [x.strip() for x in open("sites/apps.txt")], (app, "not in sites/apps.txt")
    assert os.readlink(f"assets/{app}") == f"/home/frappe/frappe-bench/apps/{app}/{app}/public", (app, "screen files not linked")
    modules = []
    for path in sorted(glob.glob(f"apps/{app}/{app}/**/doctype/*/*.py", recursive=True)):
        folder, name = os.path.split(path)
        if name == os.path.basename(folder) + ".py":
            dotted = os.path.splitext(os.path.relpath(path, "apps/" + app))[0].replace(os.sep, ".")
            importlib.import_module(dotted)
            modules.append(dotted.rsplit(".", 1)[1])
    print(app, version, "at", commit[:8], "from", repo, "on record and linked; record type code imports:", ", ".join(modules))
for spec in "$PKGS".split():
    name, want = spec.split("==")
    got = m.version(name)
    assert got == want, (name, got, want)
    print(name, got, "as in PACKAGES")
PY
EOF

read -r -d '' ABSENT <<'EOF' || true
cd /home/frappe/frappe-bench
for a in $ADDED; do test ! -e "apps/$a" || echo "the base already has $a"; done
env/bin/python - <<PY
import importlib.metadata as m
for spec in "$PKGS".split():
    name = spec.split("==")[0]
    try:
        print("the base already has", name, m.version(name))
    except m.PackageNotFoundError:
        pass
PY
EOF

run() { docker run --rm --network none -e NAMES="$names" -e ADDED="$added_names" -e REPLACED_NAMES="$replaced_names" -e PKGS="$pkgs" --entrypoint bash "$1" -c "$2"; }

before="$(run "$base" "$LIST")"
after="$(run "$new" "$LIST")"
echo "== the base"; echo "$before"
echo "== the new image"; echo "$after"
if [ "$before" != "$after" ]; then
	echo "FAILED: something besides the replaced and added apps differs"
	exit 1
fi
echo "ok   every other app, the Python environment and the other screen files are the same"

if [ -n "$replaced_names" ]; then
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
fi

if [ -n "$added_names" ]; then
	absent="$(run "$base" "$ABSENT")"
	if [ -n "$absent" ]; then
		echo "FAILED: $absent"
		exit 1
	fi
	echo "ok   the base has none of the added apps and none of the packages in PACKAGES"
	run "$new" "$ADDED_CHECK" || { echo "FAILED: an added app or package is not as written"; exit 1; }
	echo "ok   the added apps are on record and their code imports; the packages are at their versions"
	echo "== shown, not judged: what pip says about the added apps' own pins"
	# pip writes a package's name with hyphens (offsite-backups).
	run "$new" "cd /home/frappe/frappe-bench && env/bin/python -m pip check 2>/dev/null | grep -i -E \"^($(echo "$added_names" | xargs | tr ' _' '|.')) \" || echo '  nothing'" | sed 's/^/  /'
fi
echo "ALL BASE IMAGE CHECKS PASSED"
