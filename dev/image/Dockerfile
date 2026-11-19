# The CETECH suite image with one version of cetech_pim put into it.
#
# It is built on an existing suite image, named by digest, and replaces only
# apps/cetech_pim. frappe, erpnext and the other apps stay the layers of the base,
# so they cannot move by accident.
#
#   docker build -f dev/image/Dockerfile \
#     --build-arg BASE=ghcr.io/wb-devworld/cetech-frappe-suite-pim@sha256:<digest> \
#     --build-arg PIM_VERSION=0.10.0 \
#     -t ghcr.io/wb-devworld/cetech-frappe-suite-pim:pim-0.10.0-on-<first 8 of the digest> \
#     <folder that holds ctx/>
#
# ctx/ is `git archive <tag>` of this repository without CLAUDE.md, .github,
# dev/laptop, dev/walk and dev/practice_site. .github/workflows/suite-image.yml does all of this.
# The base that workflow uses on a version tag is the one line in dev/image/BASE_IMAGE.
ARG BASE
FROM ${BASE}
ARG PIM_VERSION
USER frappe
WORKDIR /home/frappe/frappe-bench
# The old version's package record goes too, so only one version is on record.
RUN rm -rf apps/cetech_pim env/lib/python3.*/site-packages/cetech_pim-*.dist-info && mkdir apps/cetech_pim
COPY --chown=frappe:root ctx/ apps/cetech_pim/
# A full base (dev/full-base) has no cetech_pim yet: the screen files' link and the app's line in
# sites/apps.txt are made here when missing. On a base that has them, nothing changes.
RUN env/bin/python -m pip install --no-cache-dir --no-deps -e apps/cetech_pim \
 && { test -L assets/cetech_pim || ln -s /home/frappe/frappe-bench/apps/cetech_pim/cetech_pim/public assets/cetech_pim; } \
 && { grep -qx cetech_pim sites/apps.txt || echo cetech_pim >> sites/apps.txt; } \
 && env/bin/python -c "import cetech_pim, importlib.metadata as m; want='${PIM_VERSION}'; assert cetech_pim.__version__ == want, (cetech_pim.__version__, want); assert m.version('cetech_pim') == want; assert cetech_pim.__file__.startswith('/home/frappe/frappe-bench/apps/cetech_pim/')" \
 && test -f assets/cetech_pim/js/pim_form_guidance.js
LABEL org.opencontainers.image.title="cetech-frappe-suite-pim" \
      cetech.pim.version="${PIM_VERSION}"
