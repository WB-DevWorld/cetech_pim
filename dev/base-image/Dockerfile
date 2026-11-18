# syntax=docker/dockerfile:1
# The base under the CETECH apps: an existing suite image, named by digest, with the apps
# marked "replace" in APPS put in again from their releases. Every other app, Frappe and the
# Python environment stay the layers of the base.
#
#   dev/base-image/prepare.sh <folder>
#   docker build -f dev/base-image/Dockerfile \
#     --build-arg BASE="$(cat dev/base-image/BASE)" \
#     -t ghcr.io/wb-devworld/cetech-frappe-suite-pim:base-<what changed>-on-<first 8 of the digest> \
#     <folder>
#   dev/base-image/check.sh <base> <new image>
#
# For each app: the old folder and its package record go, the release's source comes in, the
# package is installed again without its dependencies (check.sh stops if those changed),
# its screen packages are installed from its lock file (as bench get-app does), then Frappe's
# own build makes the app's screen files and translations again (bench build --apps <apps>:
# it runs the app's own build step and writes only its entries in assets.json). The build
# writes through sites/assets, which the stack links to the bench's assets folder when it
# starts; the image has no such link, so it is made for the build and taken away after it.
# The replaced apps' old entries in assets.json are taken out first: the build adds and
# replaces entries but keeps one for a screen file the new release no longer has.
# .github/workflows/base-image.yml does all of this.
ARG BASE
FROM ${BASE}
USER frappe
WORKDIR /home/frappe/frappe-bench
RUN --mount=type=bind,source=ctx,target=/ctx \
	set -eu; \
	apps=""; \
	while read -r app version; do \
		test -d "apps/$app"; \
		rm -rf "apps/$app" env/lib/python3.*/site-packages/"$app"-*.dist-info env/lib/python3.*/site-packages/"$app".pth; \
		cp -r "/ctx/apps/$app" "apps/$app"; \
		env/bin/python -m pip install --no-cache-dir --no-deps -e "apps/$app"; \
		env/bin/python -c "import importlib, importlib.metadata as m; a, want = '$app', '$version'; mod = importlib.import_module(a); assert mod.__version__ == want, (mod.__version__, want); assert m.version(a) == want; assert mod.__file__.startswith('/home/frappe/frappe-bench/apps/' + a + '/')"; \
		if [ -f "apps/$app/package.json" ]; then (cd "apps/$app" && yarn install --frozen-lockfile --non-interactive); fi; \
		apps="$apps${apps:+,}$app"; \
	done < /ctx/replace.txt; \
	env/bin/python -c "import json; apps = '$apps'.split(','); [json.dump({k: v for k, v in json.load(open(f)).items() if not any(v.startswith('/assets/' + a + '/') for a in apps)}, open(f + '.new', 'w'), indent=4) for f in ('assets/assets.json', 'assets/assets-rtl.json')]"; \
	mv assets/assets.json.new assets/assets.json; \
	mv assets/assets-rtl.json.new assets/assets-rtl.json; \
	test ! -e sites/assets; \
	ln -s /home/frappe/frappe-bench/assets sites/assets; \
	bench build --apps "$apps" --production --force; \
	rm sites/assets; \
	cp /ctx/replace.txt /home/frappe/frappe-bench/cetech-base-replaced.txt
LABEL org.opencontainers.image.title="cetech-frappe-suite-pim"
