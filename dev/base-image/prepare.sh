#!/usr/bin/env bash
# Puts the source of every app marked "replace" or "add" in APPS into <folder>/ctx/apps/<app>.
# A replaced app comes from the tag v<version> of its repository; an added app is fetched by its
# commit. Either way it stops if what it fetched is not the commit written down.
# Writes for the Dockerfile:
#   <folder>/ctx/replace.txt   "app version" per replaced app
#   <folder>/ctx/add.txt       "app version commit repository" per added app
#   <folder>/ctx/packages.txt  the lines of PACKAGES (only when an app is added)
#
#   dev/base-image/prepare.sh <folder>
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
out="$1"
rm -rf "$out/ctx"
mkdir -p "$out/ctx/apps"
src="$(mktemp -d)"
trap 'rm -rf "$src"' EXIT
: > "$out/ctx/replace.txt"
: > "$out/ctx/add.txt"
: > "$out/ctx/packages.txt"
grep -v -e '^#' -e '^[[:space:]]*$' "$here/APPS" | while read -r app version commit repo action; do
	case "$action" in
	keep) continue ;;
	replace | add) ;;
	*) echo "APPS: unknown action '$action' for $app"; exit 1 ;;
	esac
	if [ "$app" = frappe ]; then
		echo "APPS: frappe cannot be replaced by this recipe"
		exit 1
	fi
	rm -rf "$src/$app"
	if [ "$action" = replace ]; then
		git -c advice.detachedHead=false clone -q --depth 1 --branch "v$version" "https://github.com/$repo.git" "$src/$app"
	else
		git init -q "$src/$app"
		git -C "$src/$app" fetch -q --depth 1 "https://github.com/$repo.git" "$commit"
		git -C "$src/$app" -c advice.detachedHead=false checkout -q FETCH_HEAD
	fi
	got="$(git -C "$src/$app" rev-parse HEAD)"
	if [ "$got" != "$commit" ]; then
		echo "$app $version is commit $got, not $commit as written in APPS"
		exit 1
	fi
	mkdir "$out/ctx/apps/$app"
	git -C "$src/$app" -c core.autocrlf=false archive HEAD | tar -x -C "$out/ctx/apps/$app"
	if [ "$action" = replace ]; then
		echo "$app $version" >> "$out/ctx/replace.txt"
	else
		echo "$app $version $commit $repo" >> "$out/ctx/add.txt"
	fi
	echo "$app $version from $repo at $commit ($action)"
done
if [ -s "$out/ctx/add.txt" ]; then
	grep -v -e '^#' -e '^[[:space:]]*$' "$here/PACKAGES" > "$out/ctx/packages.txt" || true
	echo "packages for the added apps: $(awk '{print $1}' "$out/ctx/packages.txt" | tr '\n' ' ')"
fi
test -s "$out/ctx/replace.txt" || test -s "$out/ctx/add.txt" || { echo "APPS marks no app to replace or add"; exit 1; }
