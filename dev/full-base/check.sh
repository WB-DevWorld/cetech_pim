#!/bin/bash
# Compare a full base with the base it is to replace, with no network. Prints what differs and
# ends with ALL FULL BASE CHECKS PASSED, or stops at the first check that fails.
#
#   dev/full-base/check.sh <current base> <new full base>
#
# Checked: the image starts the same way (user, folder, start scripts, volumes, the screen files
# outside the sites folder); every app named in APPS is there at its version; nothing else is
# in apps/; sites/apps.txt has them in APPS's order; each app's screen files are linked; the
# web server's start script is the same. Shown, not judged: the Python packages that differ,
# and which Frappe settings the new version adds.
set -uo pipefail

OLD="${1:?current base}"
NEW="${2:?new full base}"
HERE="$(cd "$(dirname "$0")" && pwd)"
fail() { echo "FAILED: $*"; exit 1; }
ok() { echo "ok   $*"; }

for field in '{{json .Config.Entrypoint}}' '{{json .Config.Cmd}}' '{{.Config.User}}' '{{.Config.WorkingDir}}' '{{json .Config.Volumes}}'; do
	a="$(docker image inspect "$OLD" --format "$field")"
	b="$(docker image inspect "$NEW" --format "$field")"
	test "$a" = "$b" || fail "image setting $field: $a before, $b now"
done
ok "starts the same way: entrypoint, command, user, folder, volumes"

run() { docker run --rm --network none --entrypoint bash "$1" -c "$2"; }

scripts='sha256sum /usr/local/bin/entrypoint.sh /usr/local/bin/start.sh /usr/local/bin/nginx-entrypoint.sh | cut -c1-64'
test "$(run "$OLD" "$scripts")" = "$(run "$NEW" "$scripts")" || fail "start scripts differ"
ok "the three start scripts are byte for byte the same"

layout='cd /home/frappe/frappe-bench && test -d assets && test ! -e sites/assets && test -f assets/assets.json && echo layout'
test "$(run "$NEW" "$layout")" = layout || fail "screen files are not in assets/ outside the sites folder"
ok "screen files sit outside the sites folder, as the stack expects"

want_order="$(grep -v '^#' "$HERE/APPS" | awk 'NF == 4 { print $1 }' | tr '\n' ' ')"
got_order="$(run "$NEW" 'tr "\n" " " < /home/frappe/frappe-bench/sites/apps.txt')"
test "$got_order" = "$want_order" || fail "apps.txt: $got_order, APPS: $want_order"
ok "sites/apps.txt lists the apps in APPS's order"

got_dirs="$(run "$NEW" 'ls /home/frappe/frappe-bench/apps | sort | tr "\n" " "')"
want_dirs="$(grep -v '^#' "$HERE/APPS" | awk 'NF == 4 { print $1 }' | sort | tr '\n' ' ')"
test "$got_dirs" = "$want_dirs" || fail "apps/: $got_dirs, APPS: $want_dirs"
ok "apps/ holds exactly the apps in APPS"

grep -v '^#' "$HERE/APPS" | awk 'NF == 4 { print $1, $2 }' | while read -r app version; do
	got="$(run "$NEW" "cd /home/frappe/frappe-bench && env/bin/python -c 'import importlib, importlib.metadata as m; mod = importlib.import_module(\"$app\"); print(mod.__version__, m.version(\"$app\"))' 2>/dev/null")"
	test "$got" = "$version $version" || { echo "FAILED: $app is $got, APPS says $version"; exit 1; }
	link="$(run "$NEW" "readlink /home/frappe/frappe-bench/assets/$app")"
	test "$link" = "/home/frappe/frappe-bench/apps/$app/$app/public" || { echo "FAILED: assets/$app links to '$link'"; exit 1; }
done || exit 1
ok "every app is at the version in APPS, and its screen files are linked"

echo "== versions, before and after"
versions='cd /home/frappe/frappe-bench && for a in $(cat sites/apps.txt); do printf "%s " "$a"; env/bin/python -c "import $a; print($a.__version__)" 2>/dev/null || echo "-"; done'
paste <(run "$OLD" "$versions") <(run "$NEW" "$versions") | awk '{ printf "  %-24s %-10s %-24s %s\n", $1, $2, $3, $4 }'

echo "== Python packages that differ (name, before, after)"
pkgs='cd /home/frappe/frappe-bench && env/bin/python -m pip list --format=freeze 2>/dev/null | sort'
"$(command -v python3 || command -v python)" - <(run "$OLD" "$pkgs") <(run "$NEW" "$pkgs") <<'PY'
import sys
def read(path):
	out = {}
	for line in open(path, encoding="utf-8"):
		if "==" in line:
			name, version = line.strip().split("==", 1)
			out[name.lower()] = version
	return out
before, after = read(sys.argv[1]), read(sys.argv[2])
for name in sorted(set(before) | set(after)):
	if before.get(name) != after.get(name):
		print(f"  {name:<40} {before.get(name, '-'):<14} {after.get(name, '-')}")
PY

echo "== Python and the build tools"
tools='cd /home/frappe/frappe-bench && env/bin/python --version && cat /etc/debian_version'
paste <(run "$OLD" "$tools") <(run "$NEW" "$tools") | sed 's/^/  /'

echo "ALL FULL BASE CHECKS PASSED"
