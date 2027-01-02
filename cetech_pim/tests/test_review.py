# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

import json
from pathlib import Path

import frappe
from frappe.model.workflow import WorkflowTransitionError, apply_workflow

from cetech_pim.services.health import refresh_product
from cetech_pim.services.listings import refresh_listing
from cetech_pim.services.review import bump_product_revision, evaluate_publication_eligibility
from cetech_pim.tests.base import PIMTestCase
from cetech_pim.tests.factories import (
	ensure_language,
	make_application,
	make_attribute,
	make_catalogue_complete,
	make_family,
	make_group,
	make_instance,
	make_item,
	make_listing,
	make_localized_content,
	make_model,
	make_offer,
	make_sku,
	make_surface,
	make_system,
	make_user,
)

FORBIDDEN_REPORT_FIELDS = {
	"valuation_rate",
	"stock_qty",
	"actual_qty",
	"warehouse",
	"item_price",
	"price_list",
	"pricing_rule",
	"gl_entry",
	"debit",
	"credit",
}


class TestPIMReview(PIMTestCase):
	def test_reviewer_role_is_read_only_outside_review_documents(self):
		self.assertTrue(frappe.db.exists("Role", "PIM Reviewer"))
		reviewer = make_user("pim.reviewer@example.com", "PIM Reviewer")
		editor = make_user("pim.reviewer.editor@example.com", "PIM Editor")
		roles = set(frappe.get_roles(reviewer.name))
		for forbidden in (
			"Stock Manager",
			"Stock User",
			"Accounts Manager",
			"Accounts User",
			"HR Manager",
			"HR User",
		):
			self.assertNotIn(forbidden, roles)
		self.assertTrue(frappe.has_permission("PIM Product Model", "read", user=reviewer.name))
		self.assertTrue(frappe.has_permission("PIM Localized Content", "read", user=reviewer.name))
		self.assertTrue(frappe.has_permission("PIM Media Asset", "read", user=reviewer.name))
		self.assertTrue(frappe.has_permission("PIM Quality Issue", "read", user=reviewer.name))
		self.assertTrue(frappe.has_permission("PIM Listing", "read", user=reviewer.name))
		self.assertTrue(frappe.has_permission("PIM Product Model", "write", user=reviewer.name))
		self.assertFalse(frappe.has_permission("PIM Product Model", "create", user=reviewer.name))
		self.assertFalse(frappe.has_permission("PIM External Instance", "write", user=reviewer.name))
		self.assertFalse(frappe.has_permission("PIM External Instance", "write", user=editor.name))
		self.assertFalse(frappe.has_permission("PIM Quality Rule", "write", user=reviewer.name))
		item_perm = frappe.db.get_value(
			"Custom DocPerm",
			{"parent": "Item", "role": "PIM Reviewer", "permlevel": 0, "if_owner": 0},
			["select", "read", "write", "create", "delete", "submit"],
			as_dict=True,
		)
		self.assertEqual(item_perm.select, 1)
		self.assertEqual(item_perm.read, 0)
		self.assertEqual(item_perm.write, 0)
		self.assertEqual(item_perm.create, 0)
		self.assertEqual(item_perm.delete, 0)
		self.assertEqual(item_perm.submit, 0)
		for doctype in ("Stock Entry", "GL Entry", "Payment Entry", "Sales Invoice", "Purchase Invoice"):
			if frappe.db.exists("DocType", doctype):
				self.assertFalse(frappe.has_permission(doctype, "write", user=reviewer.name))
				self.assertFalse(frappe.has_permission(doctype, "submit", user=reviewer.name))

	def test_new_product_and_listing_start_in_draft(self):
		group = make_group("draft_group", "Draft")
		note = make_attribute("draft_note", "Note", group.name, "Text")
		family = make_family("draft_family", "Draft", [{"attribute": note.name}])
		model = make_model(
			"draft_start",
			"Silverine water pump",
			family.name,
			[{"attribute": note.name, "value_text": "Standard"}],
		)
		self.assertEqual(model.editorial_state, "Draft")
		self.assertEqual(int(model.editorial_revision), 1)
		self.assertEqual(model.approval_current, 0)
		item = make_item("DRAFT-START", item_name="Draft")
		sku = make_sku(model.name, item.name)
		offer = make_offer("draft-each", sku.name, "Each", quantity=1)
		surface = self._surface("draft_start")
		listing = make_listing(offer.name, surface.name, audiences=["retail"])
		self.assertEqual(listing.editorial_state, "Draft")
		self.assertEqual(int(listing.editorial_revision), 1)
		self.assertEqual(listing.approval_current, 0)
		forged = model.as_dict()
		forged["name"] = None
		forged["editorial_state"] = "Approved"
		forged["approval_current"] = 1
		forged["product_model_code"] = "forged_state"
		for row in forged.get("attribute_values") or []:
			row["name"] = None
		with self.assertRaises(frappe.ValidationError):
			frappe.get_doc(forged).insert()

	def test_incomplete_product_cannot_be_submitted_and_ready_product_can(self):
		editor, reviewer, manager = self._people("gate")
		thin = self._thin("water_pump")
		self._act(thin, "Begin Enrichment", editor.name)
		with self.assertRaises(frappe.ValidationError):
			self._act(thin, "Submit for Review", editor.name)
		self.assertEqual(frappe.db.get_value("PIM Product Model", thin.name, "editorial_state"), "Enrichment")
		self.assertNotEqual(
			frappe.db.get_value("PIM Product Model", thin.name, "base_publication_readiness"), "Ready"
		)

		model, _sku, _offer, item = self._ready("silverine")
		before = self._erp(item)
		reviewed = self._to_reviewed(model, editor, reviewer)
		self.assertEqual(reviewed.editorial_state, "Reviewed")
		self.assertEqual(reviewed.reviewed_by, reviewer.name)
		self.assertEqual(int(reviewed.reviewed_revision), int(reviewed.editorial_revision))
		self.assertTrue(reviewed.reviewed_on)
		with self.assertRaises(WorkflowTransitionError):
			self._act(reviewed, "Approve", editor.name)
		with self.assertRaises(WorkflowTransitionError):
			self._act(reviewed, "Approve", reviewer.name)
		approved = self._act(reviewed, "Approve", manager.name)
		self.assertEqual(approved.editorial_state, "Approved")
		self.assertEqual(approved.approval_current, 1)
		self.assertEqual(int(approved.approved_revision), int(approved.editorial_revision))
		self.assertEqual(approved.approved_by, manager.name)
		self.assertTrue(approved.approved_on)
		self.assertEqual(self._erp(item), before)

	def test_reviewer_can_request_changes_and_manager_can_reopen(self):
		editor, reviewer, manager = self._people("changes")
		model, _sku, _offer, _item = self._ready("rotary_hammer")
		submitted = self._act(
			self._act(model, "Begin Enrichment", editor.name), "Submit for Review", editor.name
		)
		returned = self._act(submitted, "Request Changes", reviewer.name)
		self.assertEqual(returned.editorial_state, "Enrichment")
		reviewed = self._to_reviewed(returned, editor, reviewer)
		returned_again = self._act(reviewed, "Request Changes", manager.name)
		self.assertEqual(returned_again.editorial_state, "Enrichment")
		approved = self._approve(returned_again, editor, reviewer, manager)
		reopened = self._act(approved, "Reopen", manager.name)
		self.assertEqual(reopened.editorial_state, "Enrichment")
		self.assertEqual(int(reopened.approved_revision), int(approved.approved_revision))
		self.assertEqual(reopened.approval_current, 0)

	def test_manager_cannot_approve_a_product_that_became_not_ready(self):
		editor, reviewer, manager = self._people("not_ready")
		model, _sku, _offer, _item = self._ready("blocked_pump")
		reviewed = self._to_reviewed(model, editor, reviewer)
		placement = frappe.get_doc(
			"PIM Product Media",
			{"product_model": model.name, "media_role": "primary_image"},
		)
		asset = frappe.get_doc("PIM Media Asset", placement.media_asset)
		asset.enabled = 0
		asset.save()
		self.assertEqual(
			frappe.db.get_value("PIM Product Model", model.name, "base_publication_readiness"), "Not Ready"
		)
		with self.assertRaises(frappe.ValidationError):
			self._act(reviewed, "Approve", manager.name)
		self.assertEqual(frappe.db.get_value("PIM Product Model", model.name, "editorial_state"), "Reviewed")

	def test_material_product_changes_increment_revision_and_health_does_not(self):
		model, sku, _offer, item = self._ready("revision")
		start = int(model.editorial_revision)
		model.product_name = "Silverine irrigation pump"
		model.save()
		self.assertEqual(int(model.editorial_revision), start + 1)

		value = model.attribute_values[0]
		value.value_decimal = 220
		model.save()
		self.assertEqual(int(model.editorial_revision), start + 2)

		content = frappe.get_doc("PIM Localized Content", {"product_model": model.name, "locale": "en-GH"})
		content.short_description = "Silverine pump for irrigation"
		content.save()
		self.assertEqual(self._revision(model.name), start + 3)

		placement = frappe.get_doc(
			"PIM Product Media", {"product_model": model.name, "media_role": "primary_image"}
		)
		asset = frappe.get_doc("PIM Media Asset", placement.media_asset)
		asset.description = "Replacement primary photograph"
		asset.save()
		self.assertEqual(self._revision(model.name), start + 4)

		other = make_item("PIM-REV-OTHER", item_name="Other Item")
		sku.erp_item = other.name
		sku.save()
		self.assertEqual(self._revision(model.name), start + 5)
		self.assertEqual(frappe.db.get_value("Item", item.name, "item_code"), item.item_code)

		application = make_application("irrigation", "Irrigation")
		model.reload()
		before_application = self._revision(model.name)
		model.append("applications", {"application": application.name})
		model.save()
		self.assertEqual(self._revision(model.name), before_application + 1)
		application.application_name = "Farm irrigation"
		application.save()
		self.assertEqual(self._revision(model.name), before_application + 2)

		category = frappe.get_doc("PIM Category", model.primary_category)
		category.category_name = "Water pumps"
		category.save()
		self.assertEqual(self._revision(model.name), before_application + 3)

		health_revision = self._revision(model.name)
		issue = frappe.db.get_value(
			"PIM Quality Issue",
			{"entity_doctype": "PIM Product Model", "entity_name": model.name},
			"name",
		)
		if issue:
			frappe.db.set_value(
				"PIM Quality Issue", issue, "last_seen", frappe.utils.now(), update_modified=False
			)
		refresh_product(model.name)
		self.assertEqual(self._revision(model.name), health_revision)

	def test_approval_goes_stale_and_reapproval_stores_the_new_revision(self):
		editor, reviewer, manager = self._people("stale")
		model, _sku, _offer, _item = self._ready("approved_copy")
		approved = self._approve(model, editor, reviewer, manager)
		approved_revision = int(approved.approved_revision)
		content = frappe.get_doc("PIM Localized Content", {"product_model": model.name, "locale": "en-GH"})
		content.short_description = "Updated en-GH short description"
		content.save()
		current = frappe.get_doc("PIM Product Model", model.name)
		self.assertEqual(current.editorial_state, "Approved")
		self.assertEqual(int(current.approved_revision), approved_revision)
		self.assertGreater(int(current.editorial_revision), approved_revision)
		self.assertEqual(current.approval_current, 0)

		reopened = self._act(current, "Reopen", manager.name)
		reopened.product_name = "INGCO rotary hammer"
		reopened.save()
		again = self._approve(reopened, editor, reviewer, manager)
		self.assertEqual(again.approval_current, 1)
		self.assertEqual(int(again.approved_revision), int(again.editorial_revision))
		self.assertGreater(int(again.approved_revision), approved_revision)

	def test_client_cannot_forge_approval_metadata(self):
		model, _sku, _offer, _item = self._ready("forge")
		model.approval_current = 1
		model.approved_by = "Administrator"
		model.approved_on = frappe.utils.now()
		model.approved_revision = 1
		model.editorial_revision = 99
		model.save()
		model.reload()
		self.assertEqual(model.editorial_state, "Draft")
		self.assertEqual(model.approval_current, 0)
		self.assertFalse(model.approved_by)
		self.assertFalse(model.approved_on)
		self.assertFalse(model.approved_revision)
		self.assertNotEqual(int(model.editorial_revision), 99)

	def test_locked_editorial_state_rejects_enrichment_edits(self):
		editor, _reviewer, _manager = self._people("lock")
		model, _sku, _offer, _item = self._ready("locked")
		submitted = self._act(
			self._act(model, "Begin Enrichment", editor.name), "Submit for Review", editor.name
		)
		submitted.product_name = "Changed during review"
		with self.assertRaises(frappe.ValidationError):
			submitted.save()

	def test_listing_approval_requires_current_product_approval(self):
		editor, reviewer, manager = self._people("listing")
		model, _sku, offer, _item = self._ready("listing_gate")
		surface = self._surface("listing_gate")
		listing = make_listing(offer.name, surface.name, audiences=["retail"])
		self.assertEqual(listing.listing_readiness, "Ready")
		self._act(listing, "Begin Enrichment", editor.name)
		submitted = self._act(listing, "Submit for Review", editor.name)
		reviewed = self._act(submitted, "Mark Reviewed", reviewer.name)
		self.assertEqual(reviewed.reviewed_by, reviewer.name)
		with self.assertRaises(frappe.ValidationError):
			self._act(reviewed, "Approve", manager.name)

		product = self._approve(model, editor, reviewer, manager)
		listing_approved = self._act(reviewed, "Approve", manager.name)
		self.assertEqual(listing_approved.editorial_state, "Approved")
		self.assertEqual(listing_approved.approval_current, 1)
		self.assertEqual(int(listing_approved.approved_revision), int(listing_approved.editorial_revision))
		self.assertEqual(listing_approved.approved_by, manager.name)
		self.assertEqual(product.approval_current, 1)

		content = frappe.get_doc("PIM Localized Content", {"product_model": model.name, "locale": "en-GH"})
		content.short_description = "Product copy changed after listing approval"
		content.save()
		listing_approved.reload()
		self.assertEqual(listing_approved.editorial_state, "Approved")
		self.assertEqual(int(listing_approved.approved_revision), int(listing_approved.editorial_revision))
		result = evaluate_publication_eligibility(listing_approved.name)
		self.assertFalse(result.eligible)
		self.assertFalse(result.product_approval_current)

	def test_not_ready_listing_cannot_be_submitted(self):
		editor, _reviewer, _manager = self._people("listing_thin")
		_model, _sku, offer, _item = self._thin_offer("thin_listing")
		surface = self._surface("thin_listing")
		listing = make_listing(offer.name, surface.name, audiences=["retail"])
		self.assertEqual(listing.listing_readiness, "Not Ready")
		self._act(listing, "Begin Enrichment", editor.name)
		with self.assertRaises(frappe.ValidationError):
			self._act(listing, "Submit for Review", editor.name)

	def test_listing_material_changes_and_runtime_readiness_stay_distinct(self):
		editor, reviewer, manager = self._people("listing_rev")
		model, _sku, offer, _item = self._ready("offer_box")
		product = self._approve(model, editor, reviewer, manager)
		surface = self._surface("offer_box", audiences=["retail", "b2b"])
		listing = make_listing(offer.name, surface.name, audiences=["retail"])
		approved = self._approve_listing(listing, editor, reviewer, manager)
		product_revision = self._revision(product.name)
		listing_revision = int(approved.editorial_revision)

		approved.append("listing_audiences", {"audience": "b2b"})
		with self.assertRaises(frappe.ValidationError):
			approved.save()
		approved.reload()
		self.assertEqual(int(approved.editorial_revision), listing_revision)
		reopened_for_audience = self._act(approved, "Reopen", manager.name)
		reopened_for_audience.append("listing_audiences", {"audience": "b2b"})
		reopened_for_audience.save()
		self.assertEqual(int(reopened_for_audience.editorial_revision), listing_revision + 1)
		approved = self._approve_listing(reopened_for_audience, editor, reviewer, manager)

		reopened = self._act(approved, "Reopen", manager.name)
		restored = self._approve_listing(reopened, editor, reviewer, manager)
		self.assertEqual(restored.approval_current, 1)

		# Since 0.9 the quantity of an offer cannot change once a listing of it was approved,
		# because the Store SKU is fixed then. The label still can, and is material.
		offer.quantity = 50
		with self.assertRaises(frappe.ValidationError):
			offer.save()
		offer.reload()
		offer.display_label = "Box of 50"
		offer.save()
		restored.reload()
		self.assertEqual(restored.approval_current, 0)
		self.assertGreater(int(restored.editorial_revision), int(restored.approved_revision))
		self.assertEqual(self._revision(product.name), product_revision)

		current_revision = int(restored.editorial_revision)
		refresh_listing(restored.name)
		restored.reload()
		self.assertEqual(int(restored.editorial_revision), current_revision)

		instance = frappe.db.get_value("PIM Sales Surface", surface.name, "external_instance")
		system = frappe.get_doc(
			"PIM External System",
			frappe.db.get_value("PIM External Instance", instance, "external_system"),
		)
		# Re-approve so the runtime toggle is observed on a current approval.
		reopened = self._act(restored, "Reopen", manager.name)
		current = self._approve_listing(reopened, editor, reviewer, manager)
		held = int(current.editorial_revision)
		system.enabled = 0
		system.save()
		current.reload()
		self.assertEqual(int(current.editorial_revision), held)
		self.assertEqual(current.listing_readiness, "Not Ready")
		self.assertEqual(current.approval_current, 0)
		system.enabled = 1
		system.save()
		current.reload()
		self.assertEqual(int(current.editorial_revision), held)
		self.assertEqual(current.listing_readiness, "Ready")
		self.assertEqual(current.approval_current, 1)

	def test_publication_eligibility_is_internal_and_does_not_call_out(self):
		editor, reviewer, manager = self._people("eligible")
		model, _sku, offer, _item = self._ready("eligible_pump")
		self._approve(model, editor, reviewer, manager)
		surface = self._surface("eligible_pump")
		listing = self._approve_listing(
			make_listing(offer.name, surface.name, audiences=["retail"]),
			editor,
			reviewer,
			manager,
		)
		import urllib.request

		calls = []
		original = urllib.request.urlopen

		def blocked(*args, **kwargs):
			calls.append(args)
			raise AssertionError("publication must not open a URL")

		urllib.request.urlopen = blocked
		try:
			result = evaluate_publication_eligibility(listing.name)
		finally:
			urllib.request.urlopen = original
		self.assertFalse(calls)
		self.assertTrue(result.eligible)
		self.assertTrue(result.product_approval_current)
		self.assertTrue(result.listing_approval_current)
		self.assertEqual(result.listing_readiness, "Ready")
		self.assertFalse(
			frappe.db.exists(
				"PIM External Entity Mapping",
				{"internal_doctype": "PIM Listing", "internal_name": listing.name},
			)
		)

		content = frappe.get_doc("PIM Localized Content", {"product_model": model.name, "locale": "en-GH"})
		content.long_description = "French readiness stays on the product revision."
		content.save()
		listing.reload()
		self.assertEqual(listing.approval_current, 1)
		self.assertFalse(evaluate_publication_eligibility(listing.name).eligible)

		ensure_language("fr-FR", "French (France)")
		make_localized_content(
			model.name,
			locale="fr-FR",
			title="Pompe",
			short_description="Courte",
			long_description="Longue description",
		)
		listing.reload()
		self.assertEqual(listing.editorial_state, "Approved")
		self.assertEqual(listing.approval_current, 1)
		stale = evaluate_publication_eligibility(listing.name)
		self.assertFalse(stale.eligible)
		self.assertFalse(stale.product_approval_current)
		reopened = self._act(listing, "Reopen", manager.name)
		submitted = self._act(reopened, "Submit for Review", editor.name)
		reviewed = self._act(submitted, "Mark Reviewed", reviewer.name)
		with self.assertRaises(frappe.ValidationError):
			self._act(reviewed, "Approve", manager.name)

	def test_listing_shows_when_its_product_approval_goes_stale(self):
		editor, reviewer, manager = self._people("prodstale")
		model, _sku, offer, _item = self._ready("prodstale_pump")
		surface = self._surface("prodstale_pump")
		listing = make_listing(offer.name, surface.name, audiences=["retail"])
		self.assertEqual(listing.product_approval_current, 0)

		self._approve(model, editor, reviewer, manager)
		listing.reload()
		self.assertEqual(listing.product_approval_current, 1)
		listing = self._approve_listing(listing, editor, reviewer, manager)
		self.assertEqual(listing.approval_current, 1)
		self.assertEqual(listing.product_approval_current, 1)
		modified = listing.modified
		revision = listing.editorial_revision

		# Customer copy belongs to the product revision: the product goes stale, the listing does not.
		content = frappe.get_doc("PIM Localized Content", {"product_model": model.name, "locale": "en-GH"})
		content.long_description = "A longer description written after approval."
		content.save()
		self.assertEqual(frappe.db.get_value("PIM Product Model", model.name, "approval_current"), 0)
		listing.reload()
		self.assertEqual(listing.editorial_state, "Approved")
		self.assertEqual(listing.approval_current, 1)
		self.assertEqual(listing.product_approval_current, 0)
		self.assertEqual(listing.editorial_revision, revision)
		self.assertEqual(listing.approved_revision, revision)
		self.assertFalse(evaluate_publication_eligibility(listing.name).eligible)

		# Approving the product again clears the flag without touching the listing's approval.
		model.reload()
		reopened = self._act(model, "Reopen", manager.name)
		self._approve(reopened, editor, reviewer, manager)
		listing.reload()
		self.assertEqual(listing.product_approval_current, 1)
		self.assertEqual(listing.approval_current, 1)
		self.assertEqual(listing.editorial_revision, revision)
		self.assertTrue(evaluate_publication_eligibility(listing.name).eligible)
		self.assertTrue(modified)

	def test_workflows_leave_the_list_status_to_the_app_indicators(self):
		from cetech_pim.services.workflows import ensure_review_workflows

		ensure_review_workflows()
		for name in ("PIM Product Review", "PIM Listing Review"):
			workflow = frappe.get_doc("Workflow", name)
			self.assertEqual(workflow.override_status, 1)
			self.assertEqual(workflow.is_active, 1)
			self.assertEqual(workflow.workflow_state_field, "editorial_state")

	def test_bumping_a_product_revision_marks_its_listings_without_a_listing_save(self):
		editor, reviewer, manager = self._people("bumpflag")
		model, _sku, offer, _item = self._ready("bumpflag_pump")
		self._approve(model, editor, reviewer, manager)
		surface = self._surface("bumpflag_pump")
		listing = self._approve_listing(
			make_listing(offer.name, surface.name, audiences=["retail"]), editor, reviewer, manager
		)
		self.assertEqual(listing.product_approval_current, 1)
		modified = frappe.db.get_value("PIM Listing", listing.name, "modified")
		bump_product_revision(model.name)
		row = frappe.db.get_value(
			"PIM Listing",
			listing.name,
			["product_approval_current", "approval_current", "modified"],
			as_dict=True,
		)
		self.assertEqual(row.product_approval_current, 0)
		self.assertEqual(row.approval_current, 1)
		self.assertEqual(row.modified, modified)

	def test_product_and_listing_workflows_do_not_invent_each_others_readiness(self):
		editor, reviewer, manager = self._people("independent")
		model, _sku, offer, _item = self._ready("independent")
		surface = self._surface("independent")
		listing = make_listing(offer.name, surface.name, audiences=["retail"])
		score = model.completeness_score
		readiness = model.base_publication_readiness
		self._act(listing, "Begin Enrichment", editor.name)
		model.reload()
		self.assertEqual(model.completeness_score, score)
		self.assertEqual(model.base_publication_readiness, readiness)
		product = self._approve(model, editor, reviewer, manager)
		listing.reload()
		self.assertEqual(listing.listing_readiness, "Ready")
		self.assertEqual(listing.editorial_state, "Enrichment")
		approved = self._approve_listing(listing, editor, reviewer, manager)
		product_state = (
			product.editorial_state,
			product.approval_current,
			product.base_publication_readiness,
		)
		frappe.delete_doc("PIM Listing", approved.name, force=1)
		product.reload()
		self.assertEqual(
			(product.editorial_state, product.approval_current, product.base_publication_readiness),
			product_state,
		)

	def test_workspace_reports_and_cards_are_app_owned(self):
		self.assertTrue(frappe.db.exists("Workspace", "Product Information Management"))
		workspace = frappe.get_doc("Workspace", "Product Information Management")
		roles = {row.role for row in workspace.roles}
		self.assertTrue(
			{"PIM Viewer", "PIM Editor", "PIM Reviewer", "PIM Manager", "System Manager"} <= roles
		)
		labels = [row.label for row in workspace.links]
		for label in (
			"Product Model",
			"Product Review Queue",
			"Catalogue Health",
			"Listing Readiness",
			"Quality Issue Summary",
			"Quality Issue Detail",
			"Listing",
		):
			self.assertIn(label, labels)
		self.assertNotIn("Commercial Intent", labels)
		self.assertNotIn("Publication", labels)
		text = Path(
			frappe.get_app_path(
				"cetech_pim",
				"pim",
				"workspace",
				"product_information_management",
				"product_information_management.json",
			)
		).read_text(encoding="utf-8")
		self.assertNotIn("cetechbpa", text.lower())
		self.assertNotIn("password", text.lower())
		self.assertNotIn("api_key", text.lower())
		sidebar_path = Path(frappe.get_app_path("cetech_pim", "pim", "sidebar", "pim", "pim.json"))
		self.assertTrue(sidebar_path.exists())
		self.assertEqual(json.loads(sidebar_path.read_text(encoding="utf-8"))["name"], "PIM")

		for name in (
			"PIM Catalogue Health",
			"PIM Product Review Queue",
			"PIM Listing Readiness",
			"PIM Quality Issue Summary",
			"PIM Quality Issue Detail",
		):
			self.assertTrue(frappe.db.exists("Report", name))
			report = frappe.get_doc("Report", name)
			self.assertEqual(report.report_type, "Script Report")

		editor, reviewer, manager = self._people("reports")
		model, _sku, offer, _item = self._ready("report_pump")
		surface = self._surface("report_pump")
		listing = make_listing(offer.name, surface.name, audiences=["retail"])
		approved = self._approve(model, editor, reviewer, manager)
		content = frappe.get_doc("PIM Localized Content", {"product_model": model.name, "locale": "en-GH"})
		content.short_description = "Stale for the queue"
		content.save()

		from cetech_pim.pim.report.pim_catalogue_health.pim_catalogue_health import execute as health
		from cetech_pim.pim.report.pim_listing_readiness.pim_listing_readiness import execute as listings
		from cetech_pim.pim.report.pim_product_review_queue.pim_product_review_queue import execute as queue
		from cetech_pim.pim.report.pim_quality_issue_summary.pim_quality_issue_summary import (
			execute as quality,
		)

		columns, rows, *_summary = health({"product_family": model.product_family})
		self.assertIn(model.name, [row.name for row in rows])
		self._assert_no_financial_columns(columns)
		_columns, stale_rows = queue({"queue": "Approved but Stale", "product_family": model.product_family})
		self.assertIn(model.name, [row.name for row in stale_rows])
		_columns, listing_rows = listings({"sales_surface": surface.name, "environment": "Staging"})
		self.assertIn(listing.name, [row.name for row in listing_rows])
		self._assert_no_financial_columns(_columns)
		self._thin("report_issue")
		# The whole queue keeps to the kind that was chosen: a draft of another kind is not in it.
		self.assertGreater(len({row.product_family for row in queue({})[1]}), 1)
		_columns, all_rows = queue({"product_family": model.product_family})
		self.assertEqual({row.product_family for row in all_rows}, {model.product_family})
		before_issues = frappe.db.count("PIM Quality Issue")
		quality_columns, quality_rows = quality({"entity_doctype": "PIM Product Model", "status": "Open"})
		self.assertTrue(quality_rows)
		self._assert_no_financial_columns(quality_columns)
		self.assertEqual(frappe.db.count("PIM Quality Issue"), before_issues)
		self.assertEqual(approved.editorial_state, "Approved")

		self.assertEqual(self._card_count("Total Product Models"), frappe.db.count("PIM Product Model"))
		self.assertEqual(
			self._card_count("Incomplete Products"),
			frappe.db.count("PIM Product Model", {"completeness_state": "Incomplete"}),
		)
		self.assertEqual(
			self._card_count("Base-Ready Products"),
			frappe.db.count("PIM Product Model", {"base_publication_readiness": "Ready"}),
		)
		self.assertEqual(
			self._card_count("Open Blocking Quality Issues"),
			frappe.db.count("PIM Quality Issue", {"status": "Open", "blocks_readiness": 1}),
		)
		self.assertEqual(
			self._card_count("Products Ready for Review"),
			frappe.db.count("PIM Product Model", {"editorial_state": "Ready for Review"}),
		)
		self.assertEqual(
			self._card_count("Stale Product Approvals"),
			frappe.db.count(
				"PIM Product Model",
				{"editorial_state": "Approved", "approval_current": 0},
			),
		)
		self.assertEqual(
			self._card_count("Listings Not Ready"),
			frappe.db.count("PIM Listing", {"listing_readiness": "Not Ready"}),
		)
		card = frappe.get_doc("Number Card", "Total Product Models")
		self.assertEqual(card.function, "Count")
		self.assertEqual(card.type, "Document Type")
		chart = frappe.get_doc("Dashboard Chart", "Products by Editorial State")
		self.assertEqual(chart.chart_type, "Group By")
		self.assertEqual(int(chart.timeseries or 0), 0)

	def test_revision_increment_uses_the_stored_value(self):
		model, _sku, _offer, _item = self._ready("atomic")
		first = self._revision(model.name)
		bump_product_revision(model.name)
		second = self._revision(model.name)
		bump_product_revision(model.name)
		third = self._revision(model.name)
		self.assertEqual(second, first + 1)
		self.assertEqual(third, second + 1)

	def _people(self, suffix):
		return (
			make_user(f"pim.editor.{suffix}@example.com", "PIM Editor"),
			make_user(f"pim.reviewer.{suffix}@example.com", "PIM Reviewer"),
			make_user(f"pim.manager.{suffix}@example.com", "PIM Manager"),
		)

	def _act(self, doc, action, user):
		frappe.set_user(user)
		try:
			apply_workflow(doc, action)
		finally:
			frappe.set_user("Administrator")
		return frappe.get_doc(doc.doctype, doc.name)

	def _to_reviewed(self, model, editor, reviewer):
		current = frappe.get_doc(model.doctype, model.name)
		if current.editorial_state == "Draft":
			current = self._act(current, "Begin Enrichment", editor.name)
		if current.editorial_state == "Enrichment":
			current = self._act(current, "Submit for Review", editor.name)
		if current.editorial_state == "Ready for Review":
			current = self._act(current, "Mark Reviewed", reviewer.name)
		return current

	def _approve(self, model, editor, reviewer, manager):
		reviewed = self._to_reviewed(model, editor, reviewer)
		return self._act(reviewed, "Approve", manager.name)

	def _approve_listing(self, listing, editor, reviewer, manager):
		current = frappe.get_doc(listing.doctype, listing.name)
		if current.editorial_state in ("Approved",):
			return current
		if current.editorial_state == "Draft":
			current = self._act(current, "Begin Enrichment", editor.name)
		if current.editorial_state == "Enrichment":
			try:
				current = self._act(current, "Submit for Review", editor.name)
			except frappe.ValidationError:
				return frappe.get_doc(listing.doctype, listing.name)
		if current.editorial_state == "Ready for Review":
			current = self._act(current, "Mark Reviewed", reviewer.name)
		if current.editorial_state == "Reviewed":
			try:
				current = self._act(current, "Approve", manager.name)
			except frappe.ValidationError:
				return frappe.get_doc(listing.doctype, listing.name)
		return current

	def _ready(self, code):
		group = make_group(f"{code}_group", "Review")
		voltage = make_attribute(f"{code}_voltage", "Voltage", group.name, "Decimal")
		family = make_family(f"{code}_family", "Review", [{"attribute": voltage.name, "required": 1}])
		model = make_model(
			code,
			"Silverine water pump",
			family.name,
			[{"attribute": voltage.name, "value_decimal": 240}],
			manufacturer_model=code.upper(),
		)
		item = make_item(code.upper(), item_name=code)
		sku = make_sku(model.name, item.name)
		offer = make_offer(f"{code}-each", sku.name, "Each", quantity=1)
		make_catalogue_complete(model)
		model.reload()
		self.assertEqual(model.base_publication_readiness, "Ready")
		return model, sku, offer, item

	def _thin(self, code):
		group = make_group(f"{code}_group", "Thin")
		note = make_attribute(f"{code}_note", "Note", group.name, "Text")
		family = make_family(f"{code}_family", "Thin", [{"attribute": note.name}])
		return make_model(
			code, "Silverine water pump", family.name, [{"attribute": note.name, "value_text": "Standard"}]
		)

	def _thin_offer(self, code):
		model = self._thin(code)
		item = make_item(code.upper(), item_name=code)
		sku = make_sku(model.name, item.name)
		offer = make_offer(f"{code}-each", sku.name, "Each", quantity=1)
		return model, sku, offer, item

	def _surface(self, code, audiences=None):
		system = make_system(f"{code}_system", code)
		instance = make_instance(f"{code}_instance", code, system.name, environment="Staging")
		return make_surface(f"{code}_surface", code, instance.name, audiences=audiences or ["retail"])

	def _revision(self, name):
		return int(frappe.db.get_value("PIM Product Model", name, "editorial_revision") or 0)

	def _erp(self, item):
		return {
			"item": frappe.db.get_value(
				"Item",
				item.name,
				["item_code", "item_group", "stock_uom"],
				as_dict=True,
			),
			"stock_ledger": frappe.db.count("Stock Ledger Entry"),
			"bin": frappe.db.count("Bin"),
			"gl_entry": frappe.db.count("GL Entry"),
			"item_price": frappe.db.count("Item Price"),
			"pricing_rule": frappe.db.count("Pricing Rule"),
			"item_group": frappe.db.count("Item Group"),
			"uom": frappe.db.count("UOM"),
			"conversion": frappe.db.count("UOM Conversion Detail"),
			"barcode": frappe.db.count("Item Barcode"),
			"warehouse": frappe.db.count("Warehouse"),
		}

	def _card_count(self, name):
		card = frappe.get_doc("Number Card", name)
		filters = {}
		for row in json.loads(card.filters_json or "[]"):
			filters[row[1]] = row[3]
		return frappe.db.count(card.document_type, filters)

	def _assert_no_financial_columns(self, columns):
		fieldnames = {column.get("fieldname") for column in columns}
		self.assertFalse(fieldnames & FORBIDDEN_REPORT_FIELDS)
