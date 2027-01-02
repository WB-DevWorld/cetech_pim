app_name = "cetech_pim"
app_title = "CETECH PIM"
app_publisher = "CETECH Ghana"
app_description = "Product Information Management and product-platform integration application for CETECH Ghana, built on Frappe and integrated natively with ERPNext."
app_email = "pim@cetechbpa.com"
app_license = "mit"

# Apps
# ------------------
# ERPNext owns items, stock, valuation, pricing, and accounting.
# HRMS is a sibling application on the CETECH site and must not be required here.
required_apps = ["erpnext"]

# Apps screen. The route is the person's own work (page `pim-home`, D36); the workspace with the
# catalogue's numbers is in the menu.
app_logo_url = "/assets/cetech_pim/images/cetech-pim-logo.svg"
app_home = "/desk/pim-home"

add_to_apps_screen = [
	{
		"name": app_name,
		"logo": app_logo_url,
		"title": app_title,
		"route": app_home,
		"has_permission": "cetech_pim.permissions.has_app_permission",
	}
]

# Includes in <head>
# ------------------

# include js, css files in header of desk.html
app_include_css = [
	"/assets/cetech_pim/css/pim_form_guidance.css",
	"/assets/cetech_pim/css/pim_every_page.css",
	# The whole way of a product and the steps of one job, on every guided page (D81).
	"/assets/cetech_pim/css/pim_journey.css",
	"/assets/cetech_pim/css/pim_text_editor.css",
]
app_include_js = [
	"/assets/cetech_pim/js/pim_form_guidance.js",
	"/assets/cetech_pim/js/pim_value_row.js",
	# A PIM form saved right after a pick in a box waits for the pick to be checked (0.20.4).
	"/assets/cetech_pim/js/pim_save_waits.js",
	# One sentence over each list, short help with More, and buttons in sight on phones, for the
	# record types an app describes. First of its kind here: the entries come after it.
	"/assets/cetech_pim/js/pim_every_page.js",
	# The whole way of a product and the steps of one job, the same in both apps (D81).
	"/assets/cetech_pim/js/pim_journey.js",
	# What the PIM reports share (public/js/pim_reports.js).
	"/assets/cetech_pim/js/pim_reports.js",
	# What each page says about itself, for pim_every_page.js.
	"/assets/cetech_pim/js/pim_pages.js",
	# Windows loaded when somebody first opens them: choosing a Google category, on the simple page,
	# the product form and the category map. Their own files are in no list here.
	"/assets/cetech_pim/js/pim_on_demand.js",
	# The text editor of the descriptions, on the simple page and on the full forms (D59).
	"/assets/cetech_pim/js/pim_text_editor.js",
	# What is used, counted without names (D67; services/use_counts.py).
	"/assets/cetech_pim/js/pim_use_counts.js",
]

# include js, css files in header of web template
# web_include_css = "/assets/cetech_pim/css/cetech_pim.css"
# web_include_js = "/assets/cetech_pim/js/cetech_pim.js"

# include custom scss in every website theme (without file extension ".scss")
# website_theme_scss = "cetech_pim/public/scss/website"

# include js, css files in header of web form
# webform_include_js = {"doctype": "public/js/doctype.js"}
# webform_include_css = {"doctype": "public/css/doctype.css"}

# include js in page
# page_js = {"page" : "public/js/file.js"}

# include js in doctype views
doctype_js = {
	# ItemProduct Pricing (D34): the Item's lowest selling prices, with "Use as the price".
	"Item": "itemproduct_pricing/public/itemproduct_pricing_item.js",
	"PIM Listing": "public/js/pim_listing_snapshot.js",
	# The button Confirm Google category (public/js/pim_google_category.js) and the Write-up menu (public/js/pim_ai_writeup.js).
	"PIM Product Model": [
		"public/js/pim_product_quality.js",
		"public/js/pim_google_category.js",
		"public/js/pim_ai_writeup.js",
	],
	# The Google category's path in French under the box of the category map.
	"PIM Category": "public/js/pim_google_category.js",
	# The button Names in other languages (public/js/pim_name_translations.js).
	# The choices of a specification on its own form (public/js/pim_attribute_choices.js; D62).
	"PIM Attribute": ["public/js/pim_name_translations.js", "public/js/pim_attribute_choices.js"],
	"PIM Attribute Group": "public/js/pim_name_translations.js",
	"PIM Attribute Option": "public/js/pim_name_translations.js",
	"PIM Sellable Offer": "public/js/pim_name_translations.js",
	# The button Compare with the newest list, on a family added from a ready-made kind (D56).
	"PIM Product Family": "public/js/pim_product_kind_compare.js",
	"UOM": "public/js/pim_name_translations.js",
	# Staff words for Name Of, and the line about an offer's listings (same file).
	"PIM Name Translation": "public/js/pim_name_translations.js",
}
doctype_list_js = {
	"PIM Listing": "public/js/pim_listing_prepare.js",
	# Actions > Confirm Google categories and its menu entry; Actions > Write proposals. The title
	# over the list in staff words (public/js/pim_list_words.js; the list's own script calls it).
	"PIM Product Model": [
		"public/js/pim_product_import.js",
		"public/js/pim_google_category.js",
		"public/js/pim_shop_media_list.js",
		"public/js/pim_local_words_list.js",
		"public/js/pim_ai_writeup_list.js",
		"public/js/pim_list_words.js",
	],
	# The button Ready-made kinds.
	"PIM Product Family": "public/js/pim_product_kinds.js",
	"PIM Publication Snapshot": "public/js/pim_history_list.js",
	"PIM Sync Log": "public/js/pim_history_list.js",
	# Staff words in the Name Of column and filter (public/js/pim_name_translations.js), and for
	# the empty list and its Add button (public/js/pim_list_words.js, loaded first).
	"PIM Name Translation": ["public/js/pim_list_words.js", "public/js/pim_name_translations.js"],
	# The empty runs list and the title over it in staff words (W47, B2).
	"PIM AI Run": "public/js/pim_list_words.js",
}
# doctype_tree_js = {"doctype" : "public/js/doctype_tree.js"}
# doctype_calendar_js = {"doctype" : "public/js/doctype_calendar.js"}

# Svg Icons
# ------------------
# include app icons in desk
# app_include_icons = "cetech_pim/public/icons.svg"

# The menu without set-up and full records, for people who only enter products (D65).
extend_bootinfo = [
	"cetech_pim.services.menu.short_menu",
	# The names of our pages, for counting what is used (D67).
	"cetech_pim.services.use_counts.add_to_boot",
]

# The apps whose pages, reports and buttons are counted (D67). Another app adds itself in its own hooks.
pim_counts_use_of = ["cetech_pim"]

# Home Pages
# ----------

# application home page (will override Website Settings)
# home_page = "login"

# website user home page (by Role)
# role_home_page = {
# 	"Role": "home_page"
# }

# Generators
# ----------

# automatically create page for each record of this doctype
# website_generators = ["Web Page"]

# Jinja
# ----------

# add methods and filters to jinja environment
# jinja = {
# 	"methods": "cetech_pim.utils.jinja_methods",
# 	"filters": "cetech_pim.utils.jinja_filters"
# }

# Installation
# ------------

after_install = [
	"cetech_pim.install.after_install",
	# ItemProduct Pricing (D34): its role and Item fields.
	"cetech_pim.itemproduct_pricing.setup.after_install",
]

# Uninstallation
# ------------

# before_uninstall = "cetech_pim.uninstall.before_uninstall"
# after_uninstall = "cetech_pim.uninstall.after_uninstall"

# Integration Setup
# ------------------
# To set up dependencies/integrations with other apps
# Name of the app being installed is passed as an argument

# before_app_install = "cetech_pim.utils.before_app_install"
# after_app_install = "cetech_pim.utils.after_app_install"

# Integration Cleanup
# -------------------
# To clean up dependencies/integrations with other apps
# Name of the app being uninstalled is passed as an argument

# before_app_uninstall = "cetech_pim.utils.before_app_uninstall"
# after_app_uninstall = "cetech_pim.utils.after_app_uninstall"

# Desk Notifications
# ------------------
# See frappe.core.notifications.get_notification_config

# notification_config = "cetech_pim.notifications.get_notification_config"

# Permissions
# -----------
# Permissions evaluated in scripted ways

permission_query_conditions = {
	# Deny-only, and only for a user with a PIM role and no role that reads Items.
	"Item": "cetech_pim.permissions.item_query_conditions",
}

has_permission = {
	# Deny-only, same users: Frappe accepts `print` in place of `read`, and ERPNext gives it to every desk user.
	"Item": "cetech_pim.permissions.item_has_permission",
	# Deny-only: a file on a product is not added or deleted once the product is sent for review
	# (delete 0.20.2; add, and moving a saved file onto or off the product, after 0.20.2).
	"File": "cetech_pim.services.media.file_has_permission",
}

# Sign-in
# -------
# A login whose starting app is the PIM lands on the PIM, whatever home page another app set
# for the site. See permissions.land_on_pim_after_sign_in.
on_login = "cetech_pim.permissions.land_on_pim_after_sign_in"

# Document Events
# ---------------
# Hook on document methods and events

doc_events = {
	# Catalogue-only staff land on the PIM after signing in. See permissions.pim_home_for_catalogue_staff.
	"User": {"validate": "cetech_pim.permissions.pim_home_for_catalogue_staff"},
	# The file of a private paper (D53) is never made public afterwards.
	"File": {"before_validate": "cetech_pim.services.private_papers.keep_file_private"},
	# A unit deleted in ERPNext takes its names in other languages (PIM Name Translation) with it.
	"UOM": {"on_trash": "cetech_pim.services.name_translations.delete_unit_translations"},
	# The code of an Item a PIM SKU holds is not renamed or merged in ERPNext (audit item E10).
	"Item": {
		"before_rename": "cetech_pim.services.items.refuse_rename_of_linked_item",
		# Every Item needs its shop's or business's cost centre, when PIM Settings asks (18 Dec 2026).
		"validate": "cetech_pim.services.item_cost_centre.check_item_cost_centre",
		# ItemProduct Pricing (D34): floors worked out again when the landed cost, group or owner changes.
		"on_update": "cetech_pim.itemproduct_pricing.engine.item_changed",
		"on_trash": "cetech_pim.itemproduct_pricing.engine.item_trashed",
	},
	# ItemProduct Pricing (D34): a selling price or sale below its floor is warned about or
	# refused, as ItemProduct Pricing Settings says (off, "Do nothing", to start).
	"Item Price": {
		"validate": "cetech_pim.itemproduct_pricing.engine.check_item_price",
		# Every change of a selling price is kept (Price History, D71).
		"on_update": "cetech_pim.itemproduct_pricing.history.price_saved",
		"on_trash": "cetech_pim.itemproduct_pricing.history.price_deleted",
	},
	# A new tax rate works the prices out again (D71).
	"Sales Taxes and Charges Template": {
		"on_update": "cetech_pim.itemproduct_pricing.engine.tax_template_changed"
	},
	"Currency Exchange": {
		"on_update": "cetech_pim.itemproduct_pricing.rates.rate_changed",
		"after_delete": "cetech_pim.itemproduct_pricing.rates.rate_changed",
	},
	"Quotation": {"validate": "cetech_pim.itemproduct_pricing.engine.check_sales_document"},
	"Sales Order": {"validate": "cetech_pim.itemproduct_pricing.engine.check_sales_document"},
	"Sales Invoice": {"validate": "cetech_pim.itemproduct_pricing.engine.check_sales_document"},
	"POS Invoice": {"validate": "cetech_pim.itemproduct_pricing.engine.check_sales_document"},
	# ItemProduct Pricing: the floors' cost from purchases, only when its settings say so (off).
	"Purchase Receipt": {
		"on_submit": "cetech_pim.itemproduct_pricing.purchases.receipt_submitted",
		"on_cancel": "cetech_pim.itemproduct_pricing.purchases.receipt_cancelled",
	},
	"Purchase Invoice": {
		"on_submit": "cetech_pim.itemproduct_pricing.purchases.receipt_submitted",
		"on_cancel": "cetech_pim.itemproduct_pricing.purchases.receipt_cancelled",
	},
	"Landed Cost Voucher": {
		"on_submit": "cetech_pim.itemproduct_pricing.purchases.landed_cost_voucher_changed",
		"on_cancel": "cetech_pim.itemproduct_pricing.purchases.landed_cost_voucher_changed",
	},
}

# doc_events = {
# 	"*": {
# 		"on_update": "method",
# 		"on_cancel": "method",
# 		"on_trash": "method"
# 	}
# }

# Scheduled Tasks
# ---------------

scheduler_events = {
	"cron": {
		# Runs that wait for a busy AI provider carry on by themselves. No run waits, nothing is done.
		"*/5 * * * *": ["cetech_pim.services.ai.waiting.carry_on"],
		# How many products wait for each person, where PIM Settings asks for the note (D65; off).
		"30 7 * * *": ["cetech_pim.services.review_notices.daily_summary"],
	},
	"daily": [
		# A rate entered for a coming day begins on that day (D83). No list in another currency, nothing is done.
		"cetech_pim.itemproduct_pricing.rates.look_again_daily",
		# Which switches are on, for the report What Is Used (D67).
		"cetech_pim.services.use_counts.note_switches",
	],
}

# The daily counts of use are kept for 400 days: a year, and a little of the one before (D67).
default_log_clearing_doctypes = {"PIM Use Count": 400}

# Testing
# -------

# before_tests = "cetech_pim.install.before_tests"

# Overriding Methods
# ------------------------------
#
# Three ERPNext routes that would give catalogue staff an item's cost or stock. Each guard refuses
# them and passes everyone else to ERPNext's route. See permissions.CLOSED_STOCK_ROUTES.
override_whitelisted_methods = {
	"erpnext.stock.utils.get_incoming_rate": "cetech_pim.permissions.get_incoming_rate",
	"erpnext.stock.doctype.stock_entry.stock_entry.get_warehouse_details": "cetech_pim.permissions.get_warehouse_details",
	"erpnext.stock.get_item_details.get_bin_details": "cetech_pim.permissions.get_bin_details",
	# Decision D27 before Frappe 16.60's "Delete All" (services/deleting.py).
	"frappe.desk.form.linked_with.get_linked_docs_to_delete": (
		"cetech_pim.services.deleting.get_linked_docs_to_delete"
	),
	"frappe.desk.form.linked_with.delete_all_linked_docs": "cetech_pim.services.deleting.delete_all_linked_docs",
}
#
# each overriding function accepts a `data` argument;
# generated from the base implementation of the doctype dashboard,
# along with any modifications made in other Frappe apps
# override_doctype_dashboards = {
# 	"Task": "cetech_pim.task.get_dashboard_data"
# }

# exempt linked doctypes from being automatically cancelled
#
# auto_cancel_exempted_doctypes = ["Auto Repeat"]

# Ignore links to specified DocTypes when deleting documents
# -----------------------------------------------------------

# ignore_links_on_delete = ["Communication", "ToDo"]

# User Data Protection
# --------------------

# user_data_fields = [
# 	{
# 		"doctype": "{doctype_1}",
# 		"filter_by": "{filter_by}",
# 		"redact_fields": ["{field_1}", "{field_2}"],
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_2}",
# 		"filter_by": "{filter_by}",
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_3}",
# 		"strict": False,
# 	},
# 	{
# 		"doctype": "{doctype_4}"
# 	}
# ]

# Authentication and authorization
# --------------------------------

# auth_hooks = [
# 	"cetech_pim.auth.validate"
# ]

# Translation
# ------------
# List of apps whose translatable strings should be excluded from this app's translations.
# ignore_translatable_strings_from = []

after_migrate = [
	"cetech_pim.install.after_migrate",
	# ItemProduct Pricing (D34): its role and Item fields, made again on every migrate.
	"cetech_pim.itemproduct_pricing.setup.after_migrate",
]

# Where a long sheet stands (services/long_sheets.py) is kept in the cache, and stays there
# when the cache is cleared: a migrate must not lose the report of an import that is running.
# So are the marks that keep one person from being counted twice in a day (services/use_counts.py).
persistent_cache_keys = ["pim_long_sheet", "pim_used_by"]
