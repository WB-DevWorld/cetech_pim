# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

import json
import unittest
from pathlib import Path

from cetech_pim.services.catalogue_guidance import (
	PREFILL_DEFERRED,
	listing_status_lines,
	missing_required,
	review_lines,
)

ROOT = Path(__file__).resolve().parents[1]


class TestCatalogueGuidance(unittest.TestCase):
	def test_missing_required_skips_optional_duplicates_and_answered(self):
		rows = [
			{"attribute": "optional", "required": 0, "attribute_name": "Optional"},
			{"attribute": "answered", "required": 1, "attribute_name": "Answered", "data_type": "Text", "enabled": 1},
			{"attribute": "answered", "required": 1, "attribute_name": "Answered", "data_type": "Text", "enabled": 1},
			{"attribute": "open", "required": 1, "attribute_name": "Open", "data_type": "Integer", "enabled": 0},
		]
		missing = missing_required(rows, ["answered"])
		self.assertEqual([row["attribute"] for row in missing], ["open"])
		self.assertEqual(missing[0]["enabled"], 0)
		self.assertNotIn("value", missing[0])

	def test_reviewer_is_not_told_to_reopen_during_review(self):
		text = " ".join(review_lines("Ready for Review", ["PIM Reviewer"]))
		self.assertIn("Request Changes", text)
		self.assertIn("Reopen is not the action", text)

	def test_manager_reopens_an_approved_record(self):
		text = " ".join(review_lines("Approved", ["PIM Manager"]))
		self.assertIn("Reopen", text)
		self.assertIn("Request Changes is not the action", text)

	def test_editor_keeps_a_draft_working_copy(self):
		text = " ".join(review_lines("Draft", ["PIM Editor"]))
		self.assertIn("working copy", text)
		self.assertIn("not a private draft", text)
		self.assertIn("Lifecycle Draft", text)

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
		self.assertIn("product approval is missing or stale", text)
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

	def test_prefill_explains_why_a_blank_row_is_unsafe(self):
		self.assertIn("zero", PREFILL_DEFERRED)
		self.assertIn("false", PREFILL_DEFERRED)

	def test_listing_product_cache_stays_data_and_searchable(self):
		payload = json.loads((ROOT / "pim" / "doctype" / "pim_listing" / "pim_listing.json").read_text(encoding="utf-8"))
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
