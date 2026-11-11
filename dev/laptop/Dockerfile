# Laptop bench for cetech_pim. Same versions as .github/workflows/ci.yml:
# Frappe v16.52.0, ERPNext v16.51.1, Python 3.14, Node 24 (all inside the base image).
ARG BASE=frappe/erpnext:v16.51.1
FROM ${BASE}

USER frappe
WORKDIR /home/frappe/frappe-bench

# Packages Frappe lists for developer benches; `bench run-tests` needs them.
RUN env/bin/python -c "import subprocess, sys, tomllib; \
deps = tomllib.load(open('apps/frappe/pyproject.toml', 'rb'))['tool']['bench']['dev-dependencies']; \
subprocess.check_call([sys.executable, '-m', 'pip', 'install', '--no-cache-dir', *[f'{k}{v}' for k, v in deps.items()]])"

# Register cetech_pim as an editable package. Only the packaging stub is copied;
# at run time the working tree is mounted over apps/cetech_pim.
COPY --chown=frappe:root pyproject.toml README.md license.txt apps/cetech_pim/
COPY --chown=frappe:root cetech_pim/__init__.py apps/cetech_pim/cetech_pim/__init__.py
RUN env/bin/python -m pip install --no-cache-dir -e apps/cetech_pim \
	&& ln -s /home/frappe/frappe-bench/apps/cetech_pim/cetech_pim/public assets/cetech_pim

ENV PYTHONDONTWRITEBYTECODE=1
