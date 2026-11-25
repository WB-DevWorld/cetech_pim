# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

import ast
import json
import unittest
from pathlib import Path

from cetech_pim.services.catalogue_guidance import (
	PREFILL_DEFERRED,
	WORKFLOW_ACTIONS,
	listing_status_lines,
	missing_required,
	offered_actions,
	review_lines,
	specification_assessment,
)

ROOT = Path(__file__).resolve().parents[1]


class TestCatalogueGuidance(unittest.TestCase):
	def test_missing_required_skips_optional_duplicates_and_answered(self):
		rows = [
			{"attribute": "optional", "required": 0, "attribute_name": "Optional"},
			{
				"attribute": "answered",
				"required": 1,
				"attribute_name": "Answered",
				"data_type": "Text",
				"enabled": 1,
			},
			{
				"attribute": "answered",
				"required": 1,
				"attribute_name": "Answered",
				"data_type": "Text",
				"enabled": 1,
			},
			{
				"attribute": "open",
				"required": 1,
				"attribute_name": "Open",
				"data_type": "Integer",
				"enabled": 0,
			},
		]
		missing = missing_required(rows, ["answered"])
		self.assertEqual([row["attribute"] for row in missing], ["open"])
		self.assertEqual(missing[0]["enabled"], 0)
		self.assertNotIn("value", missing[0])

	def test_offered_actions_follow_the_workflow_source(self):
		source = (ROOT / "services" / "workflows.py").read_text(encoding="utf-8")
		tree = ast.parse(source)
		transitions = None
		listing_alias = False
		for node in tree.body:
			if not isinstance(node, ast.Assign):
				continue
			for target in node.targets:
				if isinstance(target, ast.Name) and target.id == "PRODUCT_TRANSITIONS":
					transitions = ast.literal_eval(node.value)
				if (
					isinstance(target, ast.Name)
					and target.id == "LISTING_TRANSITIONS"
					and isinstance(node.value, ast.Name)
					and node.value.id == "PRODUCT_TRANSITIONS"
				):
					listing_alias = True
		self.assertTrue(listing_alias)
		self.assertEqual(WORKFLOW_ACTIONS, tuple(transitions))
		role_sets = (
			["PIM Viewer"],
			["PIM Editor"],
			["PIM Reviewer"],
			["PIM Manager"],
			["PIM Editor", "PIM Reviewer"],
			["PIM Editor", "PIM Manager"],
			["PIM Reviewer", "PIM Manager"],
			["System Manager"],
			["Administrator"],
			["PIM Editor", "System Manager"],
		)
		states = ("Draft", "Enrichment", "Ready for Review", "Reviewed", "Approved")
		known_actions = []
		for _source, action, _next_state, _role in WORKFLOW_ACTIONS:
			if action not in known_actions:
				known_actions.append(action)
		for state in states:
			for roles in role_sets:
				expected = []
				for source_state, action, _next_state, role in WORKFLOW_ACTIONS:
					if source_state == state and role in roles and action not in expected:
						expected.append(action)
				self.assertEqual(offered_actions(state, roles), expected)
				lines = review_lines(state, roles)
				if expected:
					self.assertIn(f"Your actions in {state}: {', '.join(expected)}.", lines)
				else:
					self.assertIn(f"You have no workflow action in {state} with these roles.", lines)
				for action in known_actions:
					if action not in expected:
						self.assertIn(f"{action} is not your action from {state}.", lines)
				for line in lines:
					if line.startswith("Your actions"):
						named = line.split(": ", 1)[1].removesuffix(".").split(", ")
						self.assertEqual(named, expected)

	def test_draft_editor_begins_enrichment_and_manager_only_does_not(self):
		editor = review_lines("Draft", ["PIM Editor"])
		self.assertIn("Your actions in Draft: Begin Enrichment.", editor)
		self.assertIn("working copy", " ".join(editor))
		self.assertIn("not a private draft", " ".join(editor))
		self.assertIn("Lifecycle Draft", " ".join(editor))
		self.assertNotIn("Your actions in Draft: Submit for Review.", editor)
		manager = review_lines("Draft", ["PIM Manager"])
		self.assertIn("You have no workflow action in Draft with these roles.", manager)
		self.assertNotIn("Your actions in Draft:", " ".join(manager))
		enrichment = review_lines("Enrichment", ["PIM Editor"])
		self.assertIn("Your actions in Enrichment: Submit for Review.", enrichment)
		self.assertNotIn("Begin Enrichment.", " ".join(enrichment).split("Your actions")[0])

	def test_reviewer_request_changes_and_manager_reopen_stay_distinct(self):
		reviewer = review_lines("Ready for Review", ["PIM Reviewer"])
		self.assertIn("Your actions in Ready for Review: Mark Reviewed, Request Changes.", reviewer)
		self.assertIn("Reopen is not your action from Ready for Review.", reviewer)
		self.assertNotIn("Your actions in Ready for Review: Reopen", " ".join(reviewer))
		manager = review_lines("Reviewed", ["PIM Manager"])
		self.assertIn("Your actions in Reviewed: Approve, Request Changes.", manager)
		self.assertIn("Reopen is not your action from Reviewed.", manager)
		approved = review_lines("Approved", ["PIM Manager"])
		self.assertIn("Your actions in Approved: Reopen.", approved)
		self.assertIn("Request Changes is not your action from Approved.", approved)
		self.assertNotIn("current", " ".join(approved).lower())

	def test_listing_and_unsaved_records_do_not_borrow_product_claims(self):
		listing = " ".join(review_lines("Draft", ["PIM Editor"], record_kind="listing"))
		self.assertIn("no catalogue lifecycle", listing)
		self.assertNotIn("Lifecycle", listing)
		self.assertNotIn("lifecycle_status", listing)
		unsaved = " ".join(review_lines("Draft", ["PIM Editor"], is_new=True))
		self.assertIn("not saved yet", unsaved)
		saved = " ".join(review_lines("Draft", ["PIM Editor"], is_new=False))
		self.assertNotIn("not saved yet", saved)
		current = " ".join(review_lines("Approved", ["PIM Manager"], approval_current=True))
		self.assertIn("stored approval flag says this approval is current", current)
		self.assertIn("related content can make it stale", current)
		stale = " ".join(review_lines("Approved", ["PIM Manager"], approval_current=False))
		self.assertIn("stored approval flag says this approval is not current", stale)
		unknown = " ".join(review_lines("Approved", ["PIM Manager"], approval_current=None))
		self.assertNotIn("stored approval flag", unknown)

	def test_review_reader_does_not_accept_client_roles(self):
		source = (ROOT / "services" / "form_guidance.py").read_text(encoding="utf-8")
		body = source.split("def read_review_guidance", 1)[1].split("def read_listing_status", 1)[0]
		signature = body.split("(", 1)[1].split(")", 1)[0]
		self.assertNotIn("roles", signature)
		self.assertIn("frappe.get_roles()", body)

	def test_listing_audiences_sit_outside_the_review_record(self):
		payload = json.loads(
			(ROOT / "pim" / "doctype" / "pim_listing" / "pim_listing.json").read_text(encoding="utf-8")
		)
		order = payload["field_order"]
		audiences = order.index("listing_audiences")
		review = order.index("review_record_section")
		derived = order.index("derived_section")
		self.assertLess(audiences, review)
		audit = order[review + 1 : derived]
		self.assertEqual(
			audit,
			[
				"editorial_revision",
				"submitted_by",
				"submitted_on",
				"reviewed_revision",
				"reviewed_by",
				"reviewed_on",
				"approved_revision",
				"approved_by",
				"approved_on",
				# Who sent the record back with Request Changes, when and why (25 Nov 2026).
				"changes_requested_by",
				"changes_requested_on",
				"changes_requested_reason",
			],
		)
		fields = {row["fieldname"]: row for row in payload["fields"]}
		self.assertEqual(fields["listing_audiences"]["fieldtype"], "Table")
		self.assertEqual(fields["listing_audiences"]["options"], "PIM Listing Audience")
		self.assertEqual(fields["audiences_section"]["fieldtype"], "Section Break")
		self.assertNotEqual(fields["audiences_section"].get("collapsible"), 1)
		self.assertEqual(fields["review_record_section"].get("collapsible"), 1)

	def test_listing_status_keeps_claims_separate(self):
		text = " ".join(
			listing_status_lines(
				{
					"editorial_state": "Approved",
					"listing_approval_current": True,
					"listing_readiness": "Ready",
					"product_approval_current": False,
					"eligible": False,
					"reasons": ["Product approval is missing or stale."],
				}
			)
		)
		self.assertIn("own approval is current", text)
		self.assertIn("the product is not approved, or it was changed after it was approved", text)
		self.assertIn("Combined preparation is not allowed", text)
		self.assertNotIn("Published", text)

	def test_unreadable_product_does_not_claim_eligibility(self):
		text = " ".join(
			listing_status_lines(
				{
					"product_unreadable": True,
					"listing_approval_current": True,
					"listing_readiness": "Ready",
				}
			)
		)
		self.assertIn("could not be read", text)
		self.assertNotIn("Combined preparation is allowed", text)

	def test_unreadable_definitions_are_not_reported_as_complete(self):
		visible = {
			"attribute": "visible",
			"required": 1,
			"attribute_name": "Visible",
			"data_type": "Integer",
			"enabled": 1,
		}
		partial = specification_assessment([visible], [], ["visible", "restricted"], ["visible"])
		encoded = json.dumps(partial)
		self.assertFalse(partial["assessed"])
		self.assertEqual([row["attribute"] for row in partial["missing"]], ["visible"])
		self.assertNotIn("restricted", encoded)
		answered = specification_assessment([visible], ["visible"], ["visible"], ["visible"])
		self.assertTrue(answered["assessed"])
		self.assertEqual(answered["missing"], [])
		unanswered = specification_assessment([visible], [], ["visible"], ["visible"])
		self.assertTrue(unanswered["assessed"])
		self.assertEqual([row["attribute"] for row in unanswered["missing"]], ["visible"])

	def test_prefill_explains_why_a_blank_row_is_unsafe(self):
		self.assertIn("zero", PREFILL_DEFERRED)
		self.assertIn("false", PREFILL_DEFERRED)

	def test_listing_product_cache_stays_data_and_searchable(self):
		payload = json.loads(
			(ROOT / "pim" / "doctype" / "pim_listing" / "pim_listing.json").read_text(encoding="utf-8")
		)
		fields = {row["fieldname"]: row for row in payload["fields"]}
		self.assertEqual(fields["product_model"]["fieldtype"], "Data")
		self.assertEqual(fields["item_code"]["fieldtype"], "Data")
		self.assertIn("product_model", payload["search_fields"])
		self.assertIn("item_code", payload["search_fields"])
		self.assertCountEqual(payload["field_order"], [row["fieldname"] for row in payload["fields"]])

	def test_changed_forms_keep_every_field_in_order(self):
		for relative in (
			"pim/doctype/pim_product_model/pim_product_model.json",
			"pim/doctype/pim_publication_snapshot/pim_publication_snapshot.json",
			"pim/doctype/pim_sync_log/pim_sync_log.json",
			"pim/doctype/pim_media_asset/pim_media_asset.json",
		):
			payload = json.loads((ROOT / relative).read_text(encoding="utf-8"))
			self.assertCountEqual(
				payload["field_order"],
				[row["fieldname"] for row in payload["fields"]],
				relative,
			)
