"""Steps of the PIM site's rebuild from production's backup that run inside a bench container, on one site.

Run from the bench's `sites` folder (never with bench console):

	../env/bin/python /rebuild/site_steps.py <site> <step> [argument]

Steps. Each prints one fact a line; a line starting with "FAILED" means stop.

	counts [file]        record counts as one JSON line, also written to [file]
	compare <a> <b>      compare two counts files; prints SAME or each difference
	mute [file]          before any migrate and before the scheduler runs: switch off everything that could
	                     reach outside (backups to storage, email accounts, webhooks, notifications, automatic
	                     email reports, push relays, SMS, CRM telephony and enrichment, Raven's AI, Google
	                     sync), pause and disable the scheduler, mute email, and mark mail waiting to go as
	                     not to be sent. What was on is written to [file], so it can be switched on again on
	                     purpose later.
	forget-app <app>     take an app the image does not carry off the site's list, before any migrate
	strip-chat           remove the staff chat's messages and what hangs on them, and their File records.
	                     Channels and members stay.
	quiet [since]        reading only: QUIET, or NOT QUIET with each reason. [since] is a time (UTC,
	                     "YYYY-MM-DD HH:MM:SS"); mail sent after it counts against quiet.
	layer-export <dir>   write this site's PIM layer (both CETECH apps' records and what hangs on them) to <dir>
	layer-import <dir>   load a PIM layer into this site (same versions of both CETECH apps)
	setup                after a swap: PIM Settings as agreed, 14 backups kept (decision D15), the stores
	                     and sales surfaces of decision D29 (sending Disabled), an empty store connection
	                     for the staging shop
	roles <file>         give PIM roles to the logins named in a JSON file {"email": ["PIM Editor"], ...}
	                     (only logins that exist; nothing else about a login changes)

Nothing here prints a password, a key or a customer's details.
"""

import json
import os
import shutil
import sys
from datetime import UTC, datetime, timezone

import frappe

LAYER_APPS = ("cetech_pim", "cetech_commerce_bridge")
PIM_ROLES = ("PIM Viewer", "PIM Editor", "PIM Reviewer", "PIM Manager")
SERIES_PREFIXES = ("PIM", "CT-", "CETECH", "BRIDGE", "Bridge")

# Counted before and after, to show nothing was lost on the way (handover step 4).
COUNTED = (
	"Company",
	"Item",
	"Item Group",
	"Item Price",
	"Brand",
	"UOM",
	"Supplier",
	"Customer",
	"User",
	"Employee",
	"Has Role",
	"Custom DocPerm",
	"User Permission",
	"Warehouse",
	"Price List",
	"Sales Invoice",
	"Purchase Invoice",
	"Stock Ledger Entry",
	"GL Entry",
	"Bin",
	"File",
	"Email Account",
	"Raven Channel",
	"Raven Message",
	"Raven Channel Member",
	"PIM Product Model",
	"PIM SKU",
	"PIM Sellable Offer",
	"PIM Listing",
	"PIM Publication Snapshot",
	"Bridge Store Connection",
	"Bridge Store Product",
)

# Staff chat: the messages and everything that hangs on them. Channels and members stay.
CHAT = (
	"Raven Message Reaction",
	"Raven Mention",
	"Raven Pinned Messages",
	"Raven Reminder",
	"Raven Scheduled Message",
	"Raven Poll Vote Selection",
	"Raven Poll Vote",
	"Raven Poll Option",
	"Raven Poll",
	"Raven Message Links",
	"Raven Message",
)

# Single records whose switches reach outside. Every Check field whose name has "enable" in it is
# switched off. Raven's push service is left: its relay goes through Push Notification Settings.
OUTWARD_SINGLES = (
	"S3 Backup Settings",
	"Dropbox Settings",
	"Google Drive",
	"Google Settings",
	"Push Notification Settings",
	"CRM Twilio Settings",
	"CRM Exotel Settings",
	"CRM Enrichment Settings",
	"Raven Settings",
)
OUTWARD_TABLES = (  # (record type, switch field): every row is switched off
	("Webhook", "enabled"),
	("Notification", "enabled"),
	("Auto Email Report", "enabled"),
	("Google Calendar", "enable"),
	("Google Contacts", "enable"),
	("Email Account", "enable_incoming"),
	("Email Account", "enable_outgoing"),
)

# What hangs on a PIM record in Frappe's own tables: (record type, field naming the record type).
HANGS_ON = (
	("File", "attached_to_doctype"),
	("Comment", "reference_doctype"),
	("Version", "ref_doctype"),
	("ToDo", "reference_type"),
	("Workflow Action", "reference_doctype"),
	("DocShare", "share_doctype"),
	("Tag Link", "document_type"),
	("Document Follow", "ref_doctype"),
	("Activity Log", "reference_doctype"),
)


def say(*parts):
	print(" ".join(str(p) for p in parts), flush=True)


def has_table(doctype):
	return frappe.db.table_exists(doctype)


def write_json(path, data):
	if not path:
		return
	with open(path, "w", encoding="utf-8") as f:
		json.dump(data, f, indent=1, sort_keys=True, default=str)


# ---------------------------------------------------------------- counts


def counts(path=None):
	out = {}
	for dt in COUNTED:
		if has_table(dt):
			out[dt] = frappe.db.count(dt)
	out["Enabled logins"] = frappe.db.count("User", {"enabled": 1, "user_type": "System User"})
	out["Installed apps"] = ",".join(frappe.get_installed_apps())
	write_json(path, out)
	say(json.dumps(out, sort_keys=True))


def compare(a, b):
	with open(a, encoding="utf-8") as f:
		before = json.load(f)
	with open(b, encoding="utf-8") as f:
		after = json.load(f)
	differences = []
	for key in sorted(set(before) | set(after)):
		if before.get(key) != after.get(key):
			differences.append(f"{key}: {before.get(key)} -> {after.get(key)}")
	if differences:
		for line in differences:
			say("DIFFERENT", line)
	else:
		say("SAME", len(before), "counts")


# ---------------------------------------------------------------- mute


def _check_fields(doctype):
	if not frappe.db.exists("DocType", doctype):
		return []
	return [
		f.fieldname
		for f in frappe.get_all(
			"DocField", filters={"parent": doctype, "fieldtype": "Check"}, fields=["fieldname"]
		)
		if "enabl" in f.fieldname
	]


def _offsite_backup_doctypes():
	modules = frappe.get_all("Module Def", filters={"app_name": "offsite_backups"}, pluck="name")
	if not modules:
		return []
	return frappe.get_all("DocType", filters={"module": ["in", modules]}, fields=["name", "issingle"])


def mute(path=None):
	from frappe.installer import update_site_config

	was = {
		"made_at": datetime.now(UTC).replace(tzinfo=None).isoformat(timespec="seconds"),
		"site": frappe.local.site,
	}
	update_site_config("pause_scheduler", 1)
	update_site_config("mute_emails", 1)
	say("site config: pause_scheduler 1, mute_emails 1")
	was["System Settings.enable_scheduler"] = frappe.db.get_single_value(
		"System Settings", "enable_scheduler"
	)
	frappe.db.set_single_value("System Settings", "enable_scheduler", 0)
	say("scheduler disabled in System Settings (it was", was["System Settings.enable_scheduler"], ")")

	singles = list(OUTWARD_SINGLES) + [d.name for d in _offsite_backup_doctypes() if d.issingle]
	for dt in singles:
		for field in _check_fields(dt):
			old = frappe.db.get_single_value(dt, field)
			if old:
				was[f"{dt}.{field}"] = old
				frappe.db.set_single_value(dt, field, 0)
				say("switched off:", dt, field)
	tables = list(OUTWARD_TABLES) + [
		(d.name, f) for d in _offsite_backup_doctypes() if not d.issingle for f in _check_fields(d.name)
	]
	for dt, field in tables:
		if not has_table(dt) or not frappe.db.has_column(dt, field):
			continue
		names = frappe.get_all(dt, filters={field: 1}, pluck="name")
		if names:
			was[f"{dt}.{field}"] = names
			frappe.db.sql(f"update `tab{dt}` set `{field}` = 0 where `{field}` = 1")
			say("switched off:", dt, field, "on", len(names), "record" if len(names) == 1 else "records")
	if has_table("SMS Settings") or frappe.db.exists("DocType", "SMS Settings"):
		url = frappe.db.get_single_value("SMS Settings", "sms_gateway_url")
		if url:
			was["SMS Settings.sms_gateway_url"] = url
			frappe.db.set_single_value("SMS Settings", "sms_gateway_url", "")
			say("SMS gateway address emptied (kept in the file)")
	waiting = frappe.get_all(
		"Email Queue", filters={"status": ["in", ["Not Sent", "Sending", "Partially Sent"]]}, pluck="name"
	)
	if waiting:
		frappe.db.sql(
			"""update `tabEmail Queue` set status = 'Error',
			error = 'Not sent: this site is a copy of production'
			where status in ('Not Sent', 'Sending', 'Partially Sent')"""
		)
	was["Email Queue waiting, marked Error"] = len(waiting)
	say("mail waiting to go, marked as not to be sent:", len(waiting))
	frappe.db.commit()
	write_json(path, was)
	say("MUTED; what was on is in", path or "(no file given)")


# ---------------------------------------------------------------- staff chat


def _remove_blob(file_url, is_private):
	if not file_url or "/files/" not in file_url:
		return False
	if frappe.db.count("File", {"file_url": file_url}) > 0:
		return False  # another File record still uses it
	folder = frappe.get_site_path("private" if is_private else "public", "files")
	path = os.path.join(folder, file_url.rsplit("/files/", 1)[1])
	if os.path.isfile(path):
		os.remove(path)
		return True
	return False


def strip_chat():
	if not has_table("Raven Message"):
		say("no staff chat on this site")
		return
	files_removed = blobs_removed = 0
	for dt in CHAT:
		if not has_table(dt):
			continue
		n = frappe.db.count(dt)
		files = frappe.get_all(
			"File", filters={"attached_to_doctype": dt}, fields=["name", "file_url", "is_private"]
		)
		for f in files:
			frappe.db.delete("File", {"name": f.name})
			files_removed += 1
			blobs_removed += _remove_blob(f.file_url, f.is_private)
		for ref_dt, field in (("Comment", "reference_doctype"), ("Version", "ref_doctype")):
			frappe.db.delete(ref_dt, {field: dt})
		frappe.db.delete(dt)
		say("removed", n, dt)
	frappe.db.commit()
	say("removed", files_removed, "File records of the chat and", blobs_removed, "files on disk")
	for dt in ("Raven Channel", "Raven Channel Member"):
		if has_table(dt):
			say("kept", frappe.db.count(dt), dt)


# ---------------------------------------------------------------- quiet


def quiet(since=None):
	reasons = []
	conf = frappe.get_site_config()
	if not conf.get("pause_scheduler"):
		reasons.append("pause_scheduler is not set in the site config")
	if not conf.get("mute_emails"):
		reasons.append("mute_emails is not set in the site config")
	if frappe.db.get_single_value("System Settings", "enable_scheduler"):
		reasons.append("the scheduler is enabled in System Settings")
	singles = list(OUTWARD_SINGLES) + [d.name for d in _offsite_backup_doctypes() if d.issingle]
	for dt in singles:
		for field in _check_fields(dt):
			if frappe.db.get_single_value(dt, field):
				reasons.append(f"{dt}: {field} is on")
	for dt, field in OUTWARD_TABLES:
		if has_table(dt) and frappe.db.has_column(dt, field):
			n = frappe.db.count(dt, {field: 1})
			if n:
				reasons.append(f"{dt}: {field} is on for {n}")
	waiting = frappe.db.count("Email Queue", {"status": ["in", ["Not Sent", "Sending", "Partially Sent"]]})
	if waiting:
		reasons.append(f"{waiting} mails are waiting to be sent")
	if since:
		sent = frappe.db.count("Email Queue", {"status": "Sent", "modified": [">", since]})
		say("mail sent since", since, ":", sent)
		if sent:
			reasons.append(f"{sent} mails were sent since {since}")
		errors = frappe.db.count("Error Log", {"creation": [">", since]})
		say("Error Log entries since", since, ":", errors)
	if has_table("Bridge Store Connection"):
		for c in frappe.get_all(
			"Bridge Store Connection",
			fields=["name", "sending_allowed", "send_stock", "send_prices", "read_orders_hourly"],
		):
			on = [
				k for k in ("sending_allowed", "send_stock", "send_prices", "read_orders_hourly") if c.get(k)
			]
			if on:
				reasons.append(f"store connection {c.name}: {', '.join(on)} on")
		say("store connections:", frappe.db.count("Bridge Store Connection"))
	if has_table("PIM External Instance"):
		live = frappe.get_all(
			"PIM External Instance", filters={"outbound_mode": ["!=", "Disabled"]}, pluck="name"
		)
		if live:
			reasons.append(f"stores not Disabled: {', '.join(live)}")
	if reasons:
		say("NOT QUIET")
		for r in reasons:
			say("  -", r)
	else:
		say("QUIET")


# ---------------------------------------------------------------- apps the image does not carry


def forget_app(app):
	"""Take an app off the site's list of installed apps, before any migrate.

	Frappe's own `remove-from-installed-apps` also refreshes Installed Applications, which needs the
	newer schema and fails on a database that is not migrated yet (met with production's backup of
	6 November 2026 on Frappe 16.60: the change was rolled back). Here only the three lists change:
	the global default, the Installed Application rows and the site config's copy. The app's tables
	and records stay; a migrate then drops only its record types from the list, not their data.
	"""
	import orjson
	from frappe.installer import update_site_config

	apps = orjson.loads(frappe.db.get_global("installed_apps") or "[]")
	if app in apps:
		apps.remove(app)
		# Plain SQL: frappe.db.set_global saves a document, whose hooks (Frappe 16.60's Flow Trigger)
		# need record types the older database does not have yet.
		frappe.db.sql(
			"update `tabDefaultValue` set defvalue = %s where defkey = 'installed_apps' and parent = '__global'",
			(orjson.dumps(apps).decode(),),
		)
	if has_table("Installed Application"):
		frappe.db.delete("Installed Application", {"app_name": app})
	frappe.db.commit()
	if "installed_apps" in frappe.get_site_config():
		update_site_config("installed_apps", apps)
	frappe.clear_cache()
	say("taken off the list of installed apps:", app, "; the list now:", ", ".join(apps))


# ---------------------------------------------------------------- the PIM layer


def _layer_doctypes():
	modules = frappe.get_all("Module Def", filters={"app_name": ["in", list(LAYER_APPS)]}, pluck="name")
	rows = frappe.get_all(
		"DocType", filters={"module": ["in", modules], "is_virtual": 0}, fields=["name", "issingle"]
	)
	tables = sorted(r.name for r in rows if not r.issingle and has_table(r.name))
	singles = sorted(r.name for r in rows if r.issingle)
	return tables, singles


def _versions():
	return {
		app: frappe.get_attr(f"{app}.__version__") for app in LAYER_APPS if app in frappe.get_installed_apps()
	}


def _rows(sql, values=None):
	# frappe.db.sql treats an explicit None as one value, so pass values only when there are some.
	if values is None:
		return frappe.db.sql(sql, as_dict=True)
	return frappe.db.sql(sql, values, as_dict=True)


def _dump(path, rows):
	with open(path, "w", encoding="utf-8") as f:
		for r in rows:
			f.write(json.dumps(r, default=str, ensure_ascii=False) + "\n")
	return len(rows)


def _load(path):
	with open(path, encoding="utf-8") as f:
		return [json.loads(line) for line in f if line.strip()]


def _in(values):
	return ", ".join(frappe.db.escape(v) for v in values) or "''"


def layer_export(folder):
	tables, singles = _layer_doctypes()
	every = tables + singles
	os.makedirs(os.path.join(folder, "tables"), exist_ok=True)
	manifest = {
		"site": frappe.local.site,
		"made_at": datetime.now(UTC).replace(tzinfo=None).isoformat(timespec="seconds"),
		"versions": _versions(),
		"tables": {},
		"hangs_on": {},
	}
	for dt in tables:
		manifest["tables"][dt] = _dump(
			os.path.join(folder, "tables", f"{dt}.jsonl"), _rows(f"select * from `tab{dt}`")
		)
	manifest["singles"] = _dump(
		os.path.join(folder, "singles.jsonl"),
		_rows(f"select * from `tabSingles` where doctype in ({_in(singles)})"),
	)
	manifest["auth"] = _dump(
		os.path.join(folder, "auth.jsonl"), _rows(f"select * from `__Auth` where doctype in ({_in(every)})")
	)
	# ERPNext Items the PIM's items link to, with their child rows. On import only those the target
	# lacks are made (the Items the PIM made itself); production's own Items are kept as production has them.
	items = (
		sorted(set(frappe.get_all("PIM SKU", filters={"erp_item": ["is", "set"]}, pluck="erp_item")))
		if has_table("PIM SKU")
		else []
	)
	os.makedirs(os.path.join(folder, "items"), exist_ok=True)
	manifest["items"] = _dump(
		os.path.join(folder, "items", "Item.jsonl"),
		_rows(f"select * from `tabItem` where name in ({_in(items)})"),
	)
	manifest["item_children"] = {}
	for df in frappe.get_meta("Item").get_table_fields():
		child = df.options
		manifest["item_children"][child] = _dump(
			os.path.join(folder, "items", f"{child}.jsonl"),
			_rows(f"select * from `tab{child}` where parenttype = 'Item' and parent in ({_in(items)})"),
		)
	os.makedirs(os.path.join(folder, "hangs_on"), exist_ok=True)
	media_files = []
	if has_table("PIM Media Asset") and frappe.db.has_column("PIM Media Asset", "file"):
		media_files = frappe.get_all("PIM Media Asset", filters={"file": ["is", "set"]}, pluck="file")
	for dt, field in HANGS_ON:
		if not has_table(dt):
			continue
		sql = f"select * from `tab{dt}` where `{field}` in ({_in(every)})"
		if dt == "File" and media_files:
			sql += f" or name in ({_in(media_files)})"
		manifest["hangs_on"][dt] = _dump(os.path.join(folder, "hangs_on", f"{dt}.jsonl"), _rows(sql))
	manifest["roles"] = _dump(
		os.path.join(folder, "roles.jsonl"),
		_rows(
			f"select parent, role from `tabHas Role` where parenttype = 'User' and role in ({_in(PIM_ROLES)})"
		),
	)
	like = " or ".join(f"name like {frappe.db.escape(p + '%')}" for p in SERIES_PREFIXES)
	manifest["series"] = _dump(
		os.path.join(folder, "series.jsonl"), _rows(f"select name, current from `tabSeries` where {like}")
	)
	# The files themselves.
	copied = 0
	for row in (
		_load(os.path.join(folder, "hangs_on", "File.jsonl")) if "File" in manifest["hangs_on"] else []
	):
		url = row.get("file_url") or ""
		if "/files/" not in url or row.get("is_folder"):
			continue
		kind = "private" if row.get("is_private") else "public"
		src = frappe.get_site_path(kind, "files", url.rsplit("/files/", 1)[1])
		if os.path.isfile(src):
			dst = os.path.join(folder, "blobs", kind, url.rsplit("/files/", 1)[1])
			os.makedirs(os.path.dirname(dst), exist_ok=True)
			shutil.copy2(src, dst)
			copied += 1
	manifest["blobs"] = copied
	write_json(os.path.join(folder, "manifest.json"), manifest)
	say("EXPORTED the PIM layer of", frappe.local.site, "to", folder)
	say(
		"  tables:",
		len(tables),
		"with",
		sum(manifest["tables"].values()),
		"rows; singles rows:",
		manifest["singles"],
	)
	say(
		"  linked ERPNext Items:",
		manifest["items"],
		"; files:",
		manifest["hangs_on"].get("File", 0),
		"records,",
		copied,
		"on disk",
	)
	say(
		"  logins with PIM roles:",
		len({r["parent"] for r in _load(os.path.join(folder, "roles.jsonl"))}),
		"; counters:",
		manifest["series"],
	)


def _columns(dt):
	return {c for c in frappe.db.get_table_columns(dt)}


def _literal(value):
	"""A value read back from the export, written as SQL: numbers as numbers, text escaped."""
	if value is None:
		return "NULL"
	if isinstance(value, bool):
		return "1" if value else "0"
	if isinstance(value, int | float):
		return repr(value)
	return frappe.db.escape(str(value))


def _replace(table, rows, columns_of, strict=True):
	"""Write rows into a table. The PIM's own tables must match exactly (strict). Frappe's and ERPNext's
	shared tables (Item, File, Comment and the like) may have columns another app added on one site and not
	on the other; there only the columns both have are written, and the others are named."""
	if not rows:
		return 0
	cols = [c for c in rows[0] if c in columns_of]
	missing = [c for c in rows[0] if c not in columns_of]
	if missing and strict:
		raise SystemExit(f"FAILED: {table} lacks columns {missing}; are both apps at the export's versions?")
	if missing:
		say("  note:", table, "on this site has no column", ", ".join(missing), "- left out")
	sql = f"replace into `{table}` ({', '.join('`' + c + '`' for c in cols)}) values "
	for i in range(0, len(rows), 300):
		chunk = rows[i : i + 300]
		values = ", ".join("(" + ", ".join(_literal(r.get(c)) for c in cols) + ")" for r in chunk)
		frappe.db.sql(sql + values)
	return len(rows)


def layer_import(folder, force=False):
	with open(os.path.join(folder, "manifest.json"), encoding="utf-8") as f:
		manifest = json.load(f)
	here = _versions()
	if manifest["versions"] != here and not force:
		raise SystemExit(f"FAILED: versions differ: export {manifest['versions']}, this site {here}")
	tables, _singles = _layer_doctypes()
	loaded = {}
	for dt in manifest["tables"]:
		if dt not in tables:
			raise SystemExit(f"FAILED: this site has no table for {dt}")
		loaded[dt] = _replace(f"tab{dt}", _load(os.path.join(folder, "tables", f"{dt}.jsonl")), _columns(dt))
	srows = _load(os.path.join(folder, "singles.jsonl"))
	for dt in {r["doctype"] for r in srows}:
		frappe.db.delete("Singles", {"doctype": dt})
	for r in srows:
		frappe.db.sql(
			"insert into `tabSingles` (doctype, field, value) values (%s, %s, %s)",
			(r["doctype"], r["field"], r["value"]),
		)
	arows = _load(os.path.join(folder, "auth.jsonl"))
	if arows:
		_replace("__Auth", arows, set(arows[0]))
	# Items: only those this site lacks.
	item_rows = _load(os.path.join(folder, "items", "Item.jsonl"))
	present = set(
		frappe.get_all("Item", filters={"name": ["in", [r["name"] for r in item_rows] or [""]]}, pluck="name")
	)
	new_items = [r for r in item_rows if r["name"] not in present]
	_replace("tabItem", new_items, _columns("Item"), strict=False)
	new_names = {r["name"] for r in new_items}
	for child in manifest.get("item_children", {}):
		rows = [r for r in _load(os.path.join(folder, "items", f"{child}.jsonl")) if r["parent"] in new_names]
		_replace(f"tab{child}", rows, _columns(child), strict=False)
	for dt in manifest["hangs_on"]:
		_replace(
			f"tab{dt}", _load(os.path.join(folder, "hangs_on", f"{dt}.jsonl")), _columns(dt), strict=False
		)
	# Roles: only for logins that exist here; nothing else about a login changes.
	missing_logins, given = set(), 0
	for r in _load(os.path.join(folder, "roles.jsonl")):
		if not frappe.db.exists("User", r["parent"]):
			missing_logins.add(r["parent"])
			continue
		if not frappe.db.exists("Has Role", {"parent": r["parent"], "role": r["role"], "parenttype": "User"}):
			frappe.get_doc("User", r["parent"]).add_roles(r["role"])
			given += 1
	for r in _load(os.path.join(folder, "series.jsonl")):
		# tabSeries has no creation column, so frappe.db.get_value (which sorts by it) cannot read it.
		row = frappe.db.sql("select `current` from `tabSeries` where name = %s", (r["name"],))
		current = row[0][0] if row else None
		if current is None:
			frappe.db.sql(
				"insert into `tabSeries` (name, current) values (%s, %s)", (r["name"], r["current"])
			)
		elif int(current) < int(r["current"]):
			frappe.db.sql("update `tabSeries` set current = %s where name = %s", (r["current"], r["name"]))
	copied = 0
	for kind in ("public", "private"):
		base = os.path.join(folder, "blobs", kind)
		for root, _dirs, files in os.walk(base):
			for name in files:
				src = os.path.join(root, name)
				dst = frappe.get_site_path(kind, "files", os.path.relpath(src, base))
				os.makedirs(os.path.dirname(dst), exist_ok=True)
				shutil.copy2(src, dst)
				copied += 1
	frappe.db.commit()
	frappe.clear_cache()
	say("IMPORTED the PIM layer of", manifest["site"], "made", manifest["made_at"], "into", frappe.local.site)
	say(
		"  tables:",
		len(loaded),
		"with",
		sum(loaded.values()),
		"rows; Items made:",
		len(new_items),
		"; Items kept as this site has them:",
		len(present),
		"; files on disk:",
		copied,
	)
	say("  PIM roles given:", given, "; logins not on this site:", len(missing_logins))
	for login in sorted(missing_logins):
		say("    not here:", login)
	# Check: every table holds at least what was exported, and every PIM item's Item exists.
	short = [dt for dt, n in manifest["tables"].items() if frappe.db.count(dt) < n]
	broken = []
	if has_table("PIM SKU"):
		for sku, item in frappe.get_all(
			"PIM SKU", filters={"erp_item": ["is", "set"]}, fields=["name", "erp_item"], as_list=True
		):
			if not frappe.db.exists("Item", item):
				broken.append(f"{sku} -> {item}")
	if short or broken:
		say("FAILED: after the import")
		for dt in short:
			say("  fewer rows than exported:", dt)
		for b in broken:
			say("  item without its ERPNext Item:", b)
	else:
		say("CHECKED: every table holds what was exported; every PIM item has its ERPNext Item")


# ---------------------------------------------------------------- after a swap


def setup():
	frappe.set_user("Administrator")
	settings = frappe.get_single("PIM Settings")
	if frappe.db.exists("Language", "en-GH"):
		settings.primary_locale = "en-GH"
	settings.different_person_approval = 1
	settings.save()
	say("PIM Settings: main language", settings.primary_locale, "; different-person approval on")
	# Decision D15: the nightly backup keeps 14. Production's System Settings say 3, and Frappe's
	# hourly clean-up keeps only that many, so a swap would otherwise leave 3 (met 4 Dec 2026).
	frappe.db.set_single_value("System Settings", "backup_limit", 14)
	say("System Settings: backups kept 14 (decision D15)")
	if not frappe.db.exists("PIM External System", "woocommerce"):
		frappe.get_doc(
			{
				"doctype": "PIM External System",
				"system_code": "woocommerce",
				"system_name": "WooCommerce",
				"system_kind": "Commerce",
				"enabled": 1,
			}
		).insert()
	stores = (
		("CETECH online shop", "Production", "https://cetechbpa.com", "Retail"),
		("CETECH staging shop", "Staging", "https://staging.cetechbpa.com", "Retail (staging)"),
	)
	for name, env, url, surface in stores:
		instance = frappe.db.get_value("PIM External Instance", {"instance_name": name})
		if not instance:
			doc = frappe.get_doc(
				{
					"doctype": "PIM External Instance",
					"instance_name": name,
					"external_system": "woocommerce",
					"environment": env,
					"base_url": url,
					"outbound_mode": "Disabled",
					"enabled": 1,
				}
			).insert()
			instance = doc.name
		if not frappe.db.exists("PIM Sales Surface", {"surface_name": surface}):
			frappe.get_doc(
				{
					"doctype": "PIM Sales Surface",
					"surface_name": surface,
					"external_instance": instance,
					"surface_kind": "Ecommerce",
					"transactional": 1,
					"enabled": 1,
					"allowed_audiences": [{"audience": "Retail"}]
					if frappe.db.exists("PIM Audience", "Retail")
					else [],
				}
			).insert()
		say("store", instance, name, env, "sending Disabled; sales surface", surface)
	staging = frappe.db.get_value("PIM External Instance", {"instance_name": "CETECH staging shop"})
	if frappe.db.exists("DocType", "Bridge Store Connection") and not frappe.db.exists(
		"Bridge Store Connection", staging
	):
		frappe.get_doc(
			{
				"doctype": "Bridge Store Connection",
				"external_instance": staging,
				"store_address": "https://staging.cetechbpa.com",
				"key_access": "Read Only",
			}
		).insert()
		say("store connection for the staging shop made, with no key: Frank types it on its page")
	frappe.db.commit()


def roles(path):
	"""Give PIM roles from a JSON file: {"email": {"first_name": "...", "roles": ["PIM Editor"]}}.

	A login that is not on the site is made, with no password and no welcome email; its owner gets a
	set-password link from Frank. A plain list of roles in place of the object only gives roles to
	logins that exist. Nothing else about an existing login changes.
	"""
	frappe.set_user("Administrator")
	with open(path, encoding="utf-8") as f:
		wanted = json.load(f)
	for email, spec in wanted.items():
		role_list = spec["roles"] if isinstance(spec, dict) else spec
		bad = [r for r in role_list if r not in PIM_ROLES]
		if bad:
			raise SystemExit(f"FAILED: not PIM roles: {bad}")
		if not frappe.db.exists("User", email):
			if not isinstance(spec, dict) or not spec.get("first_name"):
				say(
					"not on this site, and no first name to make the login with:",
					email.split("@")[0] + "@...",
				)
				continue
			user = frappe.get_doc(
				{
					"doctype": "User",
					"email": email,
					"first_name": spec["first_name"],
					"send_welcome_email": 0,
					"user_type": "System User",
					"enabled": 1,
				}
			)
			user.flags.no_welcome_mail = True
			user.insert(ignore_permissions=True)
			say("login made (no password, no email):", spec["first_name"])
		user = frappe.get_doc("User", email)
		user.add_roles(*role_list)
		say(
			"roles given to",
			spec.get("first_name") if isinstance(spec, dict) else email.split("@")[0],
			":",
			", ".join(role_list),
		)
	frappe.db.commit()


def main():
	if len(sys.argv) < 3:
		raise SystemExit(__doc__)
	site, step, args = sys.argv[1], sys.argv[2], sys.argv[3:]
	frappe.init(site=site, sites_path=".")
	frappe.connect()
	try:
		if step == "counts":
			counts(*args)
		elif step == "compare":
			compare(*args)
		elif step == "mute":
			mute(*args)
		elif step == "forget-app":
			forget_app(args[0])
		elif step == "strip-chat":
			strip_chat()
		elif step == "quiet":
			quiet(" ".join(args) if args else None)
		elif step == "layer-export":
			layer_export(args[0])
		elif step == "layer-import":
			layer_import(args[0], force="--force" in args)
		elif step == "setup":
			setup()
		elif step == "roles":
			roles(args[0])
		else:
			raise SystemExit(f"unknown step {step}\n{__doc__}")
	finally:
		frappe.destroy()


if __name__ == "__main__":
	main()
