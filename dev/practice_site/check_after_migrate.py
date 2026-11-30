"""Checks after `bench migrate` on a site that is already in use. Reads only.

    ../env/bin/python check_after_migrate.py <site>            the checks
    ../env/bin/python check_after_migrate.py <site> counts     one line of counts, nothing else

Run from the bench `sites` folder. Take `counts` before the migrate and again after it and
compare the two lines: the migrate must not change how many records there are. The checks
themselves follow the code that is installed, so the same file serves every version.
"""

import json
import sys

import frappe

SITE = sys.argv[1]
COUNTS_ONLY = len(sys.argv) > 2 and sys.argv[2] == "counts"
frappe.init(site=SITE)
frappe.connect()
frappe.set_user("Administrator")

import cetech_pim
from cetech_pim.publication import CONTRACT_VERSION

COUNTED = (
	"Item",
	"Item Price",
	"Stock Ledger Entry",
	"Sales Invoice",
	"User",
	"PIM Product Model",
	"PIM SKU",
	"PIM Sellable Offer",
	"PIM Listing",
	"PIM Localized Content",
	"PIM Product Media",
	"PIM Publication Snapshot",
	"PIM Attribute",
	"PIM Product Family",
	"PIM Category",
)


def one(sql, values=None):
	rows = frappe.db.sql(sql, values or ())
	return rows[0][0] if rows else None


def counts():
	out = {doctype: frappe.db.count(doctype) for doctype in COUNTED if frappe.db.table_exists(doctype)}
	out["approved products"] = frappe.db.count("PIM Product Model", {"editorial_state": "Approved"})
	out["approved listings"] = frappe.db.count("PIM Listing", {"editorial_state": "Approved"})
	out["highest PIM code number"] = one("select `current` from tabSeries where name = 'CETECH-PIM-SKU-CODE'")
	# The other apps' versions too, so that comparing the two lines also shows a change to one of them.
	out["other apps"] = other_apps()
	return out


def other_apps():
	"""The apps other than the two CETECH ones, with the version the site records for each."""
	return dict(
		frappe.db.sql(
			"select app_name, app_version from `tabInstalled Application`"
			" where app_name not in ('cetech_pim', 'cetech_commerce_bridge') order by app_name"
		)
	)


if COUNTS_ONLY:
	print(json.dumps(counts(), sort_keys=True))
	frappe.destroy()
	sys.exit(0)

failed = []


def check(label, ok, detail=""):
	print(("ok   " if ok else "FAIL ") + label + (f"  [{detail}]" if detail != "" else ""))
	if not ok:
		failed.append(label)


version = cetech_pim.__version__
recorded = one("select app_version from `tabInstalled Application` where app_name = 'cetech_pim'")
check(f"the site records the installed version, {version}", recorded == version, recorded)
listed = [
	line.strip()
	for line in open(frappe.get_app_path("cetech_pim", "patches.txt"), encoding="utf-8")
	if line.strip().startswith("cetech_pim.patches.")
]
done = set(frappe.db.sql_list("select patch from `tabPatch Log` where patch like 'cetech_pim.%%'"))
missing = [patch for patch in listed if patch not in done]
check(f"all {len(listed)} PIM patches are recorded", not missing, missing or "")
check(
	"the review rule is as it was set (stored)",
	one("select value from tabSingles where doctype='PIM Settings' and field='different_person_approval'")
	in ("0", "1"),
)
cards = frappe.get_all(
	"Workspace Number Card", filters={"parent": "Product Information Management"}, pluck="number_card_name"
)
check("the home page has eight counts", len(cards) == 8, len(cards))
flows = frappe.get_all(
	"Workflow", filters={"name": ["like", "PIM %"]}, fields=["is_active", "override_status"]
)
check(
	"both review workflows are active",
	len(flows) == 2 and all(f.is_active and f.override_status for f in flows),
)
perms = frappe.get_all(
	"Custom DocPerm",
	filters={"parent": "Item", "role": ["like", "PIM %"]},
	fields=["read", "select", "report", "print"],
)
check(
	"PIM roles can pick an Item and not read one",
	bool(perms)
	and all(int(p.select) == 1 and not int(p.read) and not int(p.report) and not int(p.print) for p in perms),
	len(perms),
)
others = other_apps()
# The store app is the second CETECH app. It is checked by itself, here and not among the others.
STORE_TYPES = (
	"PIM WooCommerce Publication Profile",
	"PIM WooCommerce Profile Listing",
	"PIM WooCommerce Plan Snapshot",
	"PIM WooCommerce Plan Snapshot Source",
)
store_app = one(
	"select app_version from `tabInstalled Application` where app_name = 'cetech_commerce_bridge'"
)
owners = {name: frappe.db.get_value("DocType", name, "module") for name in STORE_TYPES}
if store_app:
	import cetech_commerce_bridge

	check(
		f"the site records the store app's installed version, {cetech_commerce_bridge.__version__}",
		store_app == cetech_commerce_bridge.__version__,
		store_app,
	)
	check(
		"the store plan record types belong to the store app",
		all(module == "Commerce Bridge" for module in owners.values()),
		owners,
	)
	store_listed = [
		line.strip()
		for line in open(frappe.get_app_path("cetech_commerce_bridge", "patches.txt"), encoding="utf-8")
		if line.strip().startswith("cetech_commerce_bridge.patches.")
	]
	store_done = set(
		frappe.db.sql_list("select patch from `tabPatch Log` where patch like 'cetech_commerce_bridge.%%'")
	)
	store_missing = [patch for patch in store_listed if patch not in store_done]
	check(f"all {len(store_listed)} store app patches are recorded", not store_missing, store_missing or "")
	# From store app 0.1.2: a profile has a name, and a new one starts in the catalogue's language.
	if frappe.db.has_column("PIM WooCommerce Publication Profile", "profile_title"):
		from cetech_pim.services.locales import primary_locale

		unnamed = frappe.db.count(
			"PIM WooCommerce Publication Profile", {"profile_title": ["in", ["", None]]}
		)
		check("every store profile has its name", unnamed == 0, unnamed)
		starts = frappe.get_meta("PIM WooCommerce Publication Profile").get_field("locale").default
		check(
			f"a new store profile starts in the catalogue's main language, {primary_locale()}",
			starts == primary_locale(),
			starts,
		)
else:
	print(
		f"note: the store app is not installed on this site; store plan record types are owned by: {owners}"
	)
# From 0.14.2: a login that starts on the PIM is sent there by the sign-in page too, and a
# product's record code cannot be retyped.
import cetech_pim.permissions as pim_permissions

if hasattr(pim_permissions, "land_on_pim_after_sign_in"):
	check(
		"the sign-in rule for catalogue logins is in force",
		"cetech_pim.permissions.land_on_pim_after_sign_in" in frappe.get_hooks("on_login"),
	)
	check(
		"Rename is off for a product's record code",
		not int(frappe.get_meta("PIM Product Model").allow_rename or 0),
	)
# From 0.14.4: the ERPNext routes that would give catalogue staff an item's cost or stock are
# answered by the PIM's guards, and ERPNext still has each route under its name.
if hasattr(pim_permissions, "CLOSED_STOCK_ROUTES"):
	open_routes = [
		route
		for route in pim_permissions.CLOSED_STOCK_ROUTES
		if not frappe.override_whitelisted_method(route).startswith("cetech_pim.permissions.")
	]
	check(
		"the routes to an item's cost and stock are closed to catalogue staff",
		not open_routes,
		open_routes or "",
	)
	missing_routes = []
	for route in pim_permissions.CLOSED_STOCK_ROUTES:
		try:
			frappe.get_attr(route)
		except Exception:
			missing_routes.append(route)
	check("ERPNext still has each of those routes", not missing_routes, missing_routes or "")
# From 0.18.1: Frappe's two Delete All routes go through the PIM first, and every sales surface
# shows the name of its store.
try:
	from cetech_pim.services import deleting as pim_deleting
except ImportError:
	pim_deleting = None
if pim_deleting:
	delete_routes = [
		"frappe.desk.form.linked_with.get_linked_docs_to_delete",
		"frappe.desk.form.linked_with.delete_all_linked_docs",
	]
	unguarded = [
		route
		for route in delete_routes
		if not frappe.override_whitelisted_method(route).startswith("cetech_pim.services.deleting.")
	]
	check("Delete All asks the PIM first about approved records", not unguarded, unguarded or "")
	missing_delete_routes = []
	for route in delete_routes:
		try:
			frappe.get_attr(route)
		except Exception:
			missing_delete_routes.append(route)
	check("Frappe still has both Delete All routes", not missing_delete_routes, missing_delete_routes or "")
if frappe.db.has_column("PIM Sales Surface", "store_name"):
	no_store_name = frappe.db.sql_list(
		"""
		select surface.name from `tabPIM Sales Surface` surface
		join `tabPIM External Instance` store on store.name = surface.external_instance
		where coalesce(surface.store_name, '') != coalesce(store.instance_name, '')
		"""
	)
	check("every sales surface shows its store's name", not no_store_name, no_store_name or "")
# Which other apps a site has differs (the pilot site had eleven, production nine): each one the
# site records must be at the version the image carries. That they are the versions they were
# before the migrate is in the `counts` lines, which name them.
image_versions = {}
for app in others:
	try:
		image_versions[app] = frappe.get_attr(f"{app}.__version__")
	except Exception:
		image_versions[app] = None
behind = {app: (others[app], image_versions[app]) for app in others if others[app] != image_versions[app]}
check(
	f"the other {len(others)} apps are at the versions the image carries",
	bool(others) and not behind,
	behind or ", ".join(f"{app} {version}" for app, version in sorted(others.items())),
)
check("no SKU is without a PIM code", frappe.db.count("PIM SKU", {"sku_code": ["in", ["", None]]}) == 0)
check(
	"no offer is without a Store SKU",
	frappe.db.count("PIM Sellable Offer", {"store_sku": ["in", ["", None]]}) == 0,
)
try:
	from cetech_pim.services.sku_codes import is_plain_code, is_single_unit
except ImportError:
	# Before 0.13 a pack's Store SKU spelt the pack in letters, and there is nothing to check.
	is_plain_code = None
if is_plain_code:
	offers = frappe.db.sql(
		"""
		select offer.name, offer.quantity, offer.store_sku, sku.sku_code
		from `tabPIM Sellable Offer` offer join `tabPIM SKU` sku on sku.name = offer.sku
		""",
		as_dict=True,
	)
	lettered = [row.store_sku for row in offers if not is_plain_code(row.store_sku)]
	check("every Store SKU is a plain code, with no letters for a pack", not lettered, lettered[:5] or "")
	wrong_unit = [row.name for row in offers if is_single_unit(row) and row.store_sku != row.sku_code]
	check("one unit of an item carries the item's own code", not wrong_unit, wrong_unit[:5] or "")
	packs = [row.store_sku for row in offers if not is_single_unit(row)]
	item_codes = set(frappe.db.sql_list("select sku_code from `tabPIM SKU`"))
	clash = [code for code in packs if code in item_codes] + [
		code for code in set(packs) if packs.count(code) > 1
	]
	check("every pack has a code of its own", not clash, clash[:5] or "")

if frappe.db.has_column("PIM Listing", "store_sku"):
	behind = one(
		"""
		select count(*) from `tabPIM Listing` listing
		join `tabPIM Sellable Offer` offer on offer.name = listing.sellable_offer
		where ifnull(listing.store_sku, '') != ifnull(offer.store_sku, '')
		"""
	)
	check("every listing shows the Store SKU of its offer", behind == 0, behind)
	check("measurements can list their units", bool(frappe.db.table_exists("PIM Attribute Unit")))
	check(
		"products can be marked as having no manufacturer model",
		frappe.db.has_column("PIM Product Model", "no_manufacturer_model"),
	)

# 0.16: the PIM may make the ERPNext Item for a new item (D14). Only when switched on.
if frappe.db.has_column("PIM SKU", "item_made_by_pim"):

	def stored(field):
		row = frappe.db.sql(
			"select `value` from `tabSingles` where `doctype` = 'PIM Settings' and `field` = %s", (field,)
		)
		return row[0][0] if row else None

	switched_on = str(stored("make_erp_items") or "0") == "1"
	check(
		"New Items Are Stock Items is stored (ticked unless someone unticked it)",
		stored("new_items_are_stock_items") is not None,
		stored("new_items_are_stock_items"),
	)
	print(f"note: The PIM Makes ERPNext Items is {'ON' if switched_on else 'off'}")
	made = frappe.db.count("PIM SKU", {"item_made_by_pim": 1})
	check(
		"no Item was made by the PIM while the switch is off",
		switched_on or made == 0,
		made,
	)

# 0.19: each family carries the item group its new Items go in.
if frappe.db.has_column("PIM Product Family", "erp_item_group"):
	heading_groups = frappe.db.sql(
		"""
		select family.name from `tabPIM Product Family` family
		join `tabItem Group` grp on grp.name = family.erp_item_group
		where grp.is_group = 1
		"""
	)
	check(
		"no family points at an item group with groups under it",
		not heading_groups,
		[row[0] for row in heading_groups][:5] or "",
	)
	without = frappe.db.count("PIM Product Family", {"erp_item_group": ["in", ["", None]]})
	print(
		f"note: families with an item group: {frappe.db.count('PIM Product Family') - without}; without one: {without}"
	)

if frappe.db.table_exists("PIM Google Category"):
	google_count = frappe.db.count(
		"PIM Google Category", {"in_current_list": 1, "taxonomy_version": "2021-09-21"}
	)
	check("Google's 5,595 product categories of 2021-09-21 are loaded", google_count == 5595, google_count)
	french_paths = frappe.db.count("PIM Google Category", {"path_fr": ["not in", ["", None]]})
	check("each Google category has its French path", french_paths >= 5595, french_paths)
	check("French (fr) is a language of the site", frappe.db.get_value("Language", "fr", "enabled") == 1)

stale = 0
if frappe.db.table_exists("PIM Publication Snapshot"):
	stale = frappe.db.count("PIM Publication Snapshot", {"contract_version": ["!=", CONTRACT_VERSION]})
print(
	f"note: publication contract is {CONTRACT_VERSION}; snapshots made under an earlier one: {stale} (prepare those listings again)"
)
print("counts: " + json.dumps(counts(), sort_keys=True))
frappe.destroy()
print("FAILED: " + "; ".join(failed) if failed else "ALL CHECKS PASSED")
sys.exit(1 if failed else 0)
