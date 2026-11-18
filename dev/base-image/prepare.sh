#!/usr/bin/env bash
# Puts the source of every app marked "replace" in APPS into <folder>/ctx/apps/<app>, from the
# tag v<version> of its repository, and stops if the tag is not the commit written down.
# Writes <folder>/ctx/replace.txt ("app version" per line) for the Dockerfile.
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
grep -v -e '^#' -e '^[[:space:]]*$' "$here/APPS" | while read -r app version commit repo action; do
	case "$action" in
	keep) continue ;;
	replace) ;;
	*) echo "APPS: unknown action '$action' for $app"; exit 1 ;;
	esac
	if [ "$app" = frappe ]; then
		echo "APPS: frappe cannot be replaced by this recipe"
		exit 1
	fi
	rm -rf "$src/$app"
	git -c advice.detachedHead=false clone -q --depth 1 --branch "v$version" "https://github.com/$repo.git" "$src/$app"
	got="$(git -C "$src/$app" rev-parse HEAD)"
	if [ "$got" != "$commit" ]; then
		echo "$app v$version is commit $got, not $commit as written in APPS"
		exit 1
	fi
	mkdir "$out/ctx/apps/$app"
	git -C "$src/$app" -c core.autocrlf=false archive HEAD | tar -x -C "$out/ctx/apps/$app"
	echo "$app $version" >> "$out/ctx/replace.txt"
	echo "$app $version from $repo at $commit"
done
test -s "$out/ctx/replace.txt" || { echo "APPS marks no app to replace"; exit 1; }
