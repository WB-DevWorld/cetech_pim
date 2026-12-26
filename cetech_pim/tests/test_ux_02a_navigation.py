# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Static checks for catalogue navigation and quality presentation.

These tests do not boot Frappe, open a site, or touch a preview.
"""

import hashlib
import json
import unittest
from pathlib import Path

from cetech_pim.services.quality_presentation import destination_for, present_findings

ROOT = Path(__file__).resolve().parents[1]
# See test_a_change_to_the_menu_or_the_home_page_moves_its_date.
SIDEBAR_FINGERPRINT = "f2cc9a46ccc47ac8"
WORKSPACE_FINGERPRINT = "e9f01aa388b91f49"


def load(relative):
	return json.loads((ROOT / relative).read_text(encoding="utf-8"))


class TestQualityPresentation(unittest.TestCase):
	def test_copy_finding_opens_existing_content_or_a_constrained_new_form(self):
		row = {
			"severity": "Error",
			"message": "Localized Title (en-GH) is missing.",
			"blocks_readiness": 1,
			"fieldname": "title",
			"finding_key": "en-GH:title",
		}
		editor = destination_for(
			row,
			{
				"product_model": "pilot-pump",
				"content_by_locale": {},
				"creatable": {"PIM Localized Content"},
				"readable": {"PIM Localized Content"},
			},
		)
		self.assertEqual(editor["kind"], "new")
		self.assertEqual(editor["doctype"], "PIM Localized Content")
		self.assertEqual(editor["defaults"], {"product_model": "pilot-pump", "locale": "en-GH"})

		opened = destination_for(
			row,
			{
				"product_model": "pilot-pump",
				"content_by_locale": {"en-GH": "pilot-pump-en-GH"},
				"readable": {"PIM Localized Content"},
				"creatable": set(),
			},
		)
		self.assertEqual(
			opened,
			{
				"kind": "form",
				"doctype": "PIM Localized Content",
				"name": "pilot-pump-en-GH",
				"label": "Open the words",
			},
		)

		viewer = destination_for(
			row,
			{
				"product_model": "pilot-pump",
				"content_by_locale": {},
				"readable": {"PIM Localized Content"},
				"creatable": set(),
			},
		)
		self.assertEqual(viewer["kind"], "list")
		self.assertNotIn("javascript", json.dumps(viewer))

	def test_messages_stay_plain_text_and_the_list_is_bounded(self):
		note = present_findings(
			[
				{
					"severity": "Info",
					"message": "Note <script>",
					"finding_key": "manufacturer_model",
					"fieldname": "manufacturer_model",
				}
			],
			{"product_model": "pilot-pump", "readable": set(), "creatable": set()},
		)
		self.assertEqual(note["findings"][0]["message"], "Note <script>")
		self.assertEqual(note["findings"][0]["destination"]["kind"], "here")
		rows = [
			{
				"severity": "Error",
				"message": "Localized Title (en-GH) is missing.",
				"blocks_readiness": 1,
				"fieldname": "title",
				"finding_key": "en-GH:title",
			}
		]
		rows.extend(
			{
				"severity": "Warning",
				"message": f"Extra {index}",
				"fieldname": "manufacturer_model",
				"finding_key": "manufacturer_model",
			}
			for index in range(25)
		)
		payload = present_findings(
			rows, {"product_model": "pilot-pump", "readable": set(), "creatable": set()}
		)
		self.assertTrue(payload["truncated"])
		self.assertEqual(len(payload["findings"]), 20)
		self.assertEqual(payload["findings"][0]["severity"], "Error")
		self.assertEqual(payload["findings"][0]["blocks_readiness"], 1)

	def test_bad_locale_and_unknown_doctype_do_not_become_links(self):
		bad = destination_for(
			{
				"fieldname": "title",
				"finding_key": "en-GH<script>:title",
				"message": "bad",
			},
			{"product_model": "pilot-pump", "creatable": {"PIM Localized Content"}},
		)
		self.assertEqual(bad["kind"], "here")
		media = destination_for(
			{
				"fieldname": "media",
				"finding_key": "media:primary_image",
				"message": "Primary image is missing.",
			},
			{"product_model": "pilot-pump", "creatable": {"PIM Product Media"}},
		)
		self.assertEqual(media["defaults"], {"product_model": "pilot-pump", "media_role": "primary_image"})
		self.assertNotIn("message", media["defaults"])

	def test_missing_offer_returns_to_the_sku(self):
		destination = destination_for(
			{
				"finding_key": "sellable_offer",
				"fieldname": "product_model",
				"message": "No enabled sellable offer.",
			},
			{
				"product_model": "pilot-tape",
				"sku_names": ["PIM-SKU-00001"],
				"readable": {"PIM SKU"},
				"creatable": {"PIM Sellable Offer"},
			},
		)
		self.assertEqual(destination["kind"], "form")
		self.assertEqual(destination["doctype"], "PIM SKU")
		self.assertEqual(destination["name"], "PIM-SKU-00001")


class TestNavigationMetadata(unittest.TestCase):
	def test_sidebar_is_organized_and_not_a_global_hide(self):
		sidebar = load("pim/sidebar/pim/pim.json")
		self.assertEqual(sidebar["doctype"], "Sidebar")
		self.assertEqual(sidebar["name"], "PIM")
		self.assertEqual(sidebar["module"], "PIM")
		self.assertEqual(sidebar["app"], "cetech_pim")
		self.assertEqual(sidebar["header_icon"], "retail")
		labels = [item["label"] for item in sidebar["items"]]
		self.assertEqual(
			[label for label in labels if label in ("Daily", "Review", "Setup", "Channels", "History")],
			["Daily", "Review", "Setup", "Channels", "History"],
		)
		# The person's own work comes first, and only that group starts open (D36).
		self.assertEqual(sidebar["items"][1]["link_to"], "pim-home")
		self.assertEqual(sidebar["items"][1]["link_type"], "Page")
		# A page and not an address: Frappe opens an address in a new tab, which lost staff their way (D62).
		self.assertEqual(sidebar["items"][2]["link_type"], "Page")
		self.assertEqual(sidebar["items"][2]["link_to"], "pim-home")
		self.assertEqual(sidebar["items"][2]["route"], "products")
		groups = [item for item in sidebar["items"] if item["type"] == "Section Break"]
		self.assertEqual([item["label"] for item in groups if not item.get("keep_closed")], ["Daily"])
		for item in sidebar["items"]:
			self.assertEqual(item["hidden"], 0)
			self.assertNotIn("roles", item)
		linked = {item.get("link_to") for item in sidebar["items"]}
		for name in (
			"Product Information Management",
			"PIM Product Model",
			"PIM SKU",
			"PIM Sellable Offer",
			"PIM Listing",
			"PIM Localized Content",
			"PIM Product Media",
			"PIM Media Asset",
			"PIM Attribute Option",
			"PIM Publication Snapshot",
			"PIM Sync Log",
			"PIM Quality Issue Detail",
		):
			self.assertIn(name, linked)
		for name in ("PIM SKU Logistics", "PIM Offer Logistics"):
			self.assertNotIn(name, linked)

	def test_the_write_up_screens_are_in_the_menu_and_on_the_home_page(self):
		"""The checker found no menu leading to them on 30 Nov 2026 (fault 1 of lane 4's look).

		Frappe drops a row the person may not read, so the Manager sees all three, an Editor
		and a Reviewer the proposals and the runs, a Viewer the proposals.
		"""
		sidebar = load("pim/sidebar/pim/pim.json")
		labels = [item["label"] for item in sidebar["items"]]
		start = labels.index("Write-ups by AI")
		self.assertEqual(sidebar["items"][start]["type"], "Section Break")
		self.assertEqual(labels.index("Review") < start < labels.index("Setup"), True)
		self.assertEqual(
			[(item["label"], item["link_to"]) for item in sidebar["items"][start + 1 : start + 4]],
			[("Proposals", "PIM AI Proposal"), ("Runs", "PIM AI Run"), ("AI Settings", "PIM AI Settings")],
		)
		workspace = load("pim/workspace/product_information_management/product_information_management.json")
		links = {row["label"]: row.get("link_to") for row in workspace["links"]}
		self.assertEqual(links["Proposals"], "PIM AI Proposal")
		self.assertEqual(links["Runs"], "PIM AI Run")
		self.assertEqual(links["AI Settings"], "PIM AI Settings")
		cards = [block["data"].get("card_name") for block in json.loads(workspace["content"])]
		self.assertIn("Write-ups by AI", cards)
		# Only a PIM Manager or a System Manager may open the settings.
		settings = load("pim/doctype/pim_ai_settings/pim_ai_settings.json")
		self.assertEqual(
			{row["role"] for row in settings["permissions"] if row.get("read")},
			{"System Manager", "PIM Manager"},
		)

	def test_a_change_to_the_menu_or_the_home_page_moves_its_date(self):
		"""Frappe loads the sidebar and the home page from their files only when the file's
		`modified` is newer than the site's (`frappe/modules/import_file.py`). A row added without
		moving that date never reaches a site that already has them, as the counts on the home
		page did not on 11 Nov 2026. Each pair below is (date, fingerprint of the rest). When the
		rows change, the fingerprint changes: move the file's date, then write both here."""

		def fingerprint(relative):
			doc = load(relative)
			body = {key: value for key, value in doc.items() if key not in ("modified", "modified_by")}
			digest = hashlib.sha256(json.dumps(body, sort_keys=True).encode("utf-8")).hexdigest()[:16]
			return doc["modified"], digest

		self.assertEqual(
			fingerprint("pim/sidebar/pim/pim.json"),
			("2026-12-26 10:00:00.000000", SIDEBAR_FINGERPRINT),
		)
		self.assertEqual(
			fingerprint("pim/workspace/product_information_management/product_information_management.json"),
			("2026-12-23 23:50:00", WORKSPACE_FINGERPRINT),
		)

	def test_only_the_setup_records_can_be_loaded_with_data_import(self):
		"""Attributes, families and categories can be loaded from files. Products cannot:
		entering them is the catalogue work itself, with its checks and its review."""
		importable = set()
		for path in sorted((ROOT / "pim" / "doctype").glob("*/*.json")):
			meta = json.loads(path.read_text(encoding="utf-8"))
			if meta.get("doctype") == "DocType" and int(meta.get("allow_import") or 0):
				importable.add(meta["name"])
		self.assertEqual(
			importable,
			{
				"PIM Attribute Group",
				"PIM Attribute",
				"PIM Attribute Option",
				"PIM Product Family",
				"PIM Category",
			},
		)

	def test_workspace_landing_prioritises_daily_work(self):
		workspace = load("pim/workspace/product_information_management/product_information_management.json")
		labels = [row["label"] for row in workspace["links"]]
		self.assertEqual(
			labels,
			[
				"Products",
				"Product Model",
				"Needs attention",
				"Catalogue Health",
				"Quality Issue Summary",
				"Quality Issue Detail",
				"Review",
				"Product Review Queue",
				"Listing Readiness",
				"Listings",
				"Listing",
				"Write-ups by AI",
				"Proposals",
				"Runs",
				"AI Settings",
			],
		)
		self.assertNotIn("Commercial Intent", labels)
		self.assertNotIn("Publication", labels)
		self.assertEqual(workspace["charts"], [])
		cards = [row["number_card_name"] for row in workspace["number_cards"]]
		self.assertEqual(
			cards,
			[
				# What waits for somebody first, then what has to be put right.
				"Products Ready for Review",
				"Products Waiting for Approval",
				"Listings Ready for Review",
				"Listings Waiting for Approval",
				"Incomplete Products",
				"Open Blocking Quality Issues",
				"Stale Product Approvals",
				"Listings Not Ready",
			],
		)
		self.assertNotIn("Listings Ready", cards)
		# Frappe reloads a workspace from its file only when the file's `modified` is newer than
		# the stored one. A card added to the file without moving that date never reaches a site
		# that already has the workspace. Found in the browser on 11 Nov 2026.
		newest_card = max(
			load(
				f"pim/number_card/{name.lower().replace(' ', '_').replace('-', '_')}/"
				f"{name.lower().replace(' ', '_').replace('-', '_')}.json"
			)["creation"]
			for name in cards
		)
		self.assertGreaterEqual(workspace["modified"], newest_card)
		blocks = [
			block["data"]["number_card_name"]
			for block in json.loads(workspace["content"])
			if block["type"] == "number_card"
		]
		# The page finds a card by the label in its own list, not by the card's name.
		self.assertEqual(blocks, [row["label"] for row in workspace["number_cards"]])
		self.assertNotIn("Base-Ready Products", cards)
		roles = {row["role"] for row in workspace["roles"]}
		self.assertEqual(
			roles,
			{"PIM Viewer", "PIM Editor", "PIM Reviewer", "PIM Manager", "System Manager"},
		)

	def test_connections_use_real_link_fields_and_history_has_no_new_action(self):
		product = load("pim/doctype/pim_product_model/pim_product_model.json")
		sku = load("pim/doctype/pim_sku/pim_sku.json")
		offer = load("pim/doctype/pim_sellable_offer/pim_sellable_offer.json")
		listing = load("pim/doctype/pim_listing/pim_listing.json")
		self.assertEqual(
			[(row["link_doctype"], row["link_fieldname"]) for row in product["links"]],
			[
				("PIM Localized Content", "product_model"),
				("PIM Product Media", "product_model"),
				("PIM SKU", "product_model"),
			],
		)
		self.assertEqual(
			[(row["link_doctype"], row["link_fieldname"]) for row in sku["links"]],
			[("PIM Sellable Offer", "sku"), ("PIM SKU Logistics", "sku")],
		)
		self.assertEqual(
			[(row["link_doctype"], row["link_fieldname"]) for row in offer["links"]],
			[("PIM Listing", "sellable_offer"), ("PIM Offer Logistics", "sellable_offer")],
		)
		self.assertEqual(listing["links"], [])
		product_model = next(field for field in listing["fields"] if field["fieldname"] == "product_model")
		self.assertEqual(product_model["fieldtype"], "Data")
		dashboard = (ROOT / "pim/doctype/pim_listing/pim_listing_dashboard.py").read_text(encoding="utf-8")
		self.assertIn('HISTORY = ("PIM Publication Snapshot", "PIM Sync Log")', dashboard)
		self.assertIn('"fieldname": "listing"', dashboard)
		self.assertNotIn("internal_links", dashboard.split("def get_data", 1)[1])
		self.assertIn('"label": "History"', dashboard)
		for doctype, filename in (
			("pim_publication_snapshot", "pim_publication_snapshot.json"),
			("pim_sync_log", "pim_sync_log.json"),
		):
			meta = load(f"pim/doctype/{doctype}/{filename}")
			listing = next(field for field in meta["fields"] if field["fieldname"] == "listing")
			self.assertEqual(listing["fieldtype"], "Link")
			self.assertEqual(listing["options"], "PIM Listing")
		script = (ROOT / "public/js/pim_listing_snapshot.js").read_text(encoding="utf-8")
		self.assertIn('PREPARATION_GROUP = "Local preparation"', script)
		self.assertIn("prepare_listing_snapshot", script)
		self.assertNotIn('translate("Publication")', script)
		history = (ROOT / "public/js/pim_history_list.js").read_text(encoding="utf-8")
		hooks = (ROOT / "hooks.py").read_text(encoding="utf-8")
		self.assertIn("clear_primary_action", history)
		self.assertIn("can_create = false", history)
		self.assertNotIn("frappe.new_doc", history)
		self.assertNotIn("make_new_doc", history)
		self.assertIn('"PIM Publication Snapshot": "public/js/pim_history_list.js"', hooks)
		self.assertIn('"PIM Sync Log": "public/js/pim_history_list.js"', hooks)

	def test_labels_keep_fieldnames_and_separate_states(self):
		product = load("pim/doctype/pim_product_model/pim_product_model.json")
		field = next(row for row in product["fields"] if row["fieldname"] == "base_publication_readiness")
		self.assertEqual(field["label"], "Base Catalogue Readiness")
		self.assertEqual(field["options"], "Not Ready\nReady")
		self.assertIn("not a live publication", field["description"])
		html = next(row for row in product["fields"] if row["fieldname"] == "open_quality_findings")
		self.assertEqual(html["fieldtype"], "HTML")
		self.assertIn("open_quality_findings", product["field_order"])

	def test_the_long_product_form_opens_a_rare_section_only_when_it_needs_someone(self):
		product = load("pim/doctype/pim_product_model/pim_product_model.json")
		fields = {row["fieldname"]: row for row in product["fields"]}
		for name, opens_on in (
			("google_category_section", "google_category_state"),
			("health_section", "blocking_quality_issue_count"),
		):
			self.assertEqual(fields[name]["collapsible"], 1)
			self.assertIn(opens_on, fields[name]["collapsible_depends_on"])

	def test_reader_is_scoped_and_does_not_write(self):
		source = (ROOT / "services/quality_findings.py").read_text(encoding="utf-8")
		for forbidden in (
			"ignore_permissions",
			"frappe.db.sql",
			".save(",
			".insert(",
			".delete(",
			"persist_product_findings",
			"apply_product_health",
			"sync_findings",
		):
			self.assertNotIn(forbidden, source)
		self.assertIn('"entity_doctype": PRODUCT', source)
		self.assertIn('"entity_name": product_model', source)
		self.assertIn('"status": "Open"', source)
		self.assertIn("has_permission", source)
		presentation = (ROOT / "services/quality_presentation.py").read_text(encoding="utf-8")
		self.assertNotIn("import frappe", presentation)

	def test_summary_stays_grouped_and_readiness_exposes_its_summary(self):
		summary = (ROOT / "pim/report/pim_quality_issue_summary/pim_quality_issue_summary.py").read_text(
			encoding="utf-8"
		)
		detail = (ROOT / "pim/report/pim_quality_issue_detail/pim_quality_issue_detail.py").read_text(
			encoding="utf-8"
		)
		readiness = (ROOT / "pim/report/pim_listing_readiness/pim_listing_readiness.py").read_text(
			encoding="utf-8"
		)
		self.assertIn("group by entity_doctype, quality_rule, severity, status, blocks_readiness", summary)
		self.assertNotIn("message", summary.split("select", 1)[1].split("from", 1)[0])
		self.assertIn("message", detail)
		self.assertNotIn("group by", detail)
		self.assertNotIn("frappe.db.sql", detail)
		self.assertIn("frappe.get_list", detail)
		self.assertIn("read_detail", detail)
		self.assertIn("listing.readiness_summary", readiness)
		self.assertIn("require_report", detail)


class TestQualityIssueReading(unittest.TestCase):
	def test_restricted_entity_is_omitted_and_a_further_readable_row_is_signalled(self):
		from cetech_pim.services.quality_issue_reading import read_detail

		pages = {
			"Blocking": [
				_issue("hidden", "PIM Product Model", "secret-product", "Secret message"),
				_issue("shown", "PIM Product Model", "allowed-product", "Allowed message"),
				_issue("later", "PIM Product Model", "allowed-product", "Later message"),
			]
		}

		def fetch_page(severity, start, limit):
			rows = pages.get(severity, [])
			return rows[start : start + limit]

		visible, more_readable, stopped_early = read_detail(
			fetch_page,
			lambda doctype, name: name == "allowed-product",
			lambda name: True,
			("Blocking",),
			show_limit=1,
			examine_limit=10,
			page_size=2,
		)
		self.assertEqual([row["name"] for row in visible], ["shown"])
		self.assertNotIn("secret-product", str(visible))
		self.assertNotIn("Secret message", str(visible))
		self.assertTrue(more_readable)
		self.assertFalse(stopped_early)

	def test_an_exhausted_scan_does_not_claim_more_readable_rows(self):
		from cetech_pim.services.quality_issue_reading import read_detail

		def fetch_page(severity, start, limit):
			if severity != "Error" or start:
				return []
			return [_issue("only", "PIM Listing", "listing-a", "Listing needs a locale")][:limit]

		visible, more_readable, stopped_early = read_detail(
			fetch_page,
			lambda doctype, name: True,
			lambda name: name == "only",
			("Error",),
			show_limit=5,
			examine_limit=10,
			page_size=5,
		)
		self.assertEqual(visible[0]["message"], "Listing needs a locale")
		self.assertFalse(more_readable)
		self.assertFalse(stopped_early)


def _issue(name, doctype, entity, message):
	return {
		"name": name,
		"entity_doctype": doctype,
		"entity_name": entity,
		"severity": "Error",
		"message": message,
		"fieldname": "",
		"attribute": None,
		"status": "Open",
		"blocks_readiness": 0,
		"quality_rule": "rule",
	}


if __name__ == "__main__":
	unittest.main()
