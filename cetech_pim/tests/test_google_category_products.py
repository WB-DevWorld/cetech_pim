# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""A Google category on each product: proposed by the category map or by the AI, confirmed by a person."""

import frappe

from cetech_pim.services import google_categories as google
from cetech_pim.services.google_categories import confirm, propose
from cetech_pim.tests.base import PIMTestCase, validation_errors
from cetech_pim.tests.factories import make_category, make_family, make_model, make_user

# Four end categories of Google's list (D58).
HAMMERS = "2208"
GRINDERS = "1219"
ANVILS = "1169"
POWER_DRILLS = "2629"


class GoogleCategoryCase(PIMTestCase):
	def setUp(self):
		super().setUp()
		google.ensure_google_categories()
		self.family = make_family(f"{self.code}_family", "Google test family", [])
		self.editor = make_user(f"pim.editor.{self.code}@example.com", "PIM Editor")
		self.reviewer = make_user(f"pim.reviewer.{self.code}@example.com", "PIM Reviewer")
		self.manager = make_user(f"pim.manager.{self.code}@example.com", "PIM Manager")
		self.viewer = make_user(f"pim.viewer.{self.code}@example.com", "PIM Viewer")

	code = "gcat"

	def product(self, suffix, **kwargs):
		return make_model(f"{self.code}_{suffix}", f"Google test {suffix}", self.family.name, **kwargs)

	def row(self, name):
		return frappe.db.get_value(
			"PIM Product Model",
			name,
			[
				"google_category",
				"google_category_state",
				"google_category_source",
				"google_category_confirmed_by",
				"google_category_confirmed_on",
				"google_category_proposed_on",
				"editorial_revision",
				"approval_current",
			],
			as_dict=True,
		)

	def as_user(self, user, function, *args, **kwargs):
		frappe.set_user(user)
		try:
			return function(*args, **kwargs)
		finally:
			frappe.set_user("Administrator")

	def set_stage(self, name, state):
		revision = frappe.db.get_value("PIM Product Model", name, "editorial_revision")
		frappe.db.set_value(
			"PIM Product Model",
			name,
			{"editorial_state": state, "approved_revision": revision if state == "Approved" else 0},
			update_modified=False,
		)


class TestTheCategoryMap(GoogleCategoryCase):
	code = "gmap"

	def test_a_new_product_gets_its_category_s_google_category_as_a_proposal(self):
		tools = make_category("gmap_tools", "Tools", google_category=GRINDERS)
		self.assertEqual(tools.google_category, GRINDERS)
		product = self.product("drill", primary_category=tools.name)
		row = self.row(product.name)
		self.assertEqual((row.google_category, row.google_category_state), (GRINDERS, "Proposed"))
		self.assertEqual(row.google_category_source, "Category map")
		self.assertIsNone(row.google_category_confirmed_by)
		self.assertTrue(row.google_category_proposed_on)
		self.assertEqual(row.editorial_revision, 1)
		self.assertIsNone(google.confirmed_google_category(frappe.get_doc("PIM Product Model", product.name)))

	def test_a_product_without_a_map_entry_gets_nothing(self):
		plain = make_category("gmap_plain", "Plain")
		product = self.product("plain", primary_category=plain.name)
		self.assertIsNone(self.row(product.name).google_category)
		self.assertIsNone(self.product("nocat").google_category)

	def test_changing_the_map_moves_the_map_s_proposals_and_nothing_else(self):
		tools = make_category("gmap_tools2", "Tools")
		empty = self.product("empty", primary_category=tools.name)
		from_map = self.product("frommap", primary_category=tools.name)
		frappe.db.set_value(
			"PIM Product Model",
			from_map.name,
			{
				"google_category": HAMMERS,
				"google_category_state": "Proposed",
				"google_category_source": "Category map",
			},
		)
		by_ai = self.product("byai", primary_category=tools.name)
		propose(by_ai.name, ANVILS, "AI proposal")
		chosen = self.product("chosen", primary_category=tools.name, google_category=POWER_DRILLS)
		self.assertEqual(self.row(chosen.name).google_category_state, "Confirmed")

		tools.reload()
		tools.google_category = GRINDERS
		tools.save()
		self.assertEqual(
			(self.row(empty.name).google_category, self.row(empty.name).google_category_state),
			(GRINDERS, "Proposed"),
		)
		self.assertEqual(self.row(from_map.name).google_category, GRINDERS)
		self.assertEqual(
			(self.row(by_ai.name).google_category, self.row(by_ai.name).google_category_source),
			(ANVILS, "AI proposal"),
		)
		self.assertEqual(
			(self.row(chosen.name).google_category, self.row(chosen.name).google_category_state),
			(POWER_DRILLS, "Confirmed"),
		)
		# Emptied in the map: the map's proposals go, the others stay.
		tools.reload()
		tools.google_category = None
		tools.save()
		self.assertIsNone(self.row(empty.name).google_category)
		self.assertIsNone(self.row(from_map.name).google_category_state)
		self.assertEqual(self.row(by_ai.name).google_category, ANVILS)
		self.assertEqual(self.row(chosen.name).google_category, POWER_DRILLS)

	def test_a_new_primary_category_brings_its_map_entry_with_it(self):
		tools = make_category("gmap_tools3", "Tools", google_category=GRINDERS)
		hardware = make_category("gmap_hardware", "Hardware", google_category=HAMMERS)
		bare = make_category("gmap_bare", "Bare")
		product = self.product("moving", primary_category=tools.name)
		doc = frappe.get_doc("PIM Product Model", product.name)
		doc.primary_category = hardware.name
		doc.save()
		self.assertEqual(self.row(product.name).google_category, HAMMERS)
		doc.reload()
		doc.primary_category = bare.name
		doc.save()
		self.assertIsNone(self.row(product.name).google_category)

	def test_the_bulk_step_proposes_for_every_product_without_one(self):
		tools = make_category("gmap_tools4", "Tools")
		plain = make_category("gmap_plain4", "Plain")
		first = self.product("bulk1", primary_category=tools.name)
		second = self.product("bulk2", primary_category=tools.name)
		left = self.product("bulk3", primary_category=plain.name)
		chosen = self.product("bulk4", primary_category=tools.name, google_category=HAMMERS)
		# The map entry is written behind the record's back, as an import of categories might.
		frappe.db.set_value("PIM Category", tools.name, "google_category", GRINDERS, update_modified=False)
		result = self.as_user(self.editor.name, google.propose_from_category_map)
		self.assertGreaterEqual(result["proposed"], 2)
		for name in (first.name, second.name):
			row = self.row(name)
			self.assertEqual(
				(row.google_category, row.google_category_state, row.google_category_source),
				(GRINDERS, "Proposed", "Category map"),
			)
		self.assertIsNone(self.row(left.name).google_category)
		self.assertGreaterEqual(result["without"], 1)
		self.assertEqual(self.row(chosen.name).google_category, HAMMERS)
		# A second run finds nothing more to do for these.
		again = self.as_user(self.editor.name, google.propose_missing_from_map)
		self.assertEqual(again["proposed"], 0)
		with self.assertRaises(frappe.PermissionError) as refused:
			self.as_user(self.reviewer.name, google.propose_from_category_map)
		# The refusal speaks of proposing, the step that was asked for (checker's W30).
		self.assertIn("can propose Google categories. Ask one of them.", str(refused.exception))
		self.assertNotIn("confirm", str(refused.exception))

	def test_the_map_accepts_only_google_s_current_list(self):
		with self.assertRaises(validation_errors()):
			make_category("gmap_wrong", "Wrong", google_category="99999999")


class TestProposeAndConfirm(GoogleCategoryCase):
	code = "gprop"

	def test_an_ai_proposal_takes_the_place_of_a_proposal_and_changes_nothing_else(self):
		tools = make_category("gprop_tools", "Tools", google_category=GRINDERS)
		product = self.product("ai", primary_category=tools.name)
		self.set_stage(product.name, "Approved")
		frappe.db.set_value("PIM Product Model", product.name, "approval_current", 1, update_modified=False)
		answer = self.as_user(self.editor.name, propose, product.name, 1169, "AI proposal")
		self.assertEqual(
			answer,
			{
				"product": product.name,
				"changed": True,
				"google_category": ANVILS,
				"state": "Proposed",
				"source": "AI proposal",
			},
		)
		row = self.row(product.name)
		self.assertEqual((row.google_category, row.google_category_source), (ANVILS, "AI proposal"))
		# A proposal is not a change of the product: no new revision, the approval still holds.
		self.assertEqual((row.editorial_revision, row.approval_current), (1, 1))
		# The same proposal again changes nothing.
		self.assertFalse(self.as_user(self.editor.name, propose, product.name, "1169", "ai")["changed"])

	def test_a_confirmed_category_is_not_replaced_by_a_proposal(self):
		product = self.product("kept", google_category=HAMMERS)
		answer = propose(product.name, GRINDERS, "AI proposal")
		self.assertEqual(
			(answer["changed"], answer["state"], answer["google_category"]), (False, "Confirmed", HAMMERS)
		)
		self.assertEqual(self.row(product.name).google_category, HAMMERS)

	def test_propose_refuses_what_is_not_google_s_or_not_a_proposal(self):
		product = self.product("refused")
		for wrong in ("99999999", "drills", "", None):
			with self.assertRaises(validation_errors()):
				propose(product.name, wrong, "AI proposal")
		with self.assertRaises(validation_errors()):
			propose(product.name, GRINDERS, "a person")
		with self.assertRaises(validation_errors()):
			propose("PIM-PM-NOT-THERE", GRINDERS, "AI proposal")
		frappe.db.set_value("PIM Google Category", ANVILS, "in_current_list", 0, update_modified=False)
		with self.assertRaises(validation_errors()):
			propose(product.name, ANVILS, "AI proposal")
		with self.assertRaises(frappe.PermissionError):
			self.as_user(self.viewer.name, propose, product.name, GRINDERS, "AI proposal")
		self.assertIsNone(self.row(product.name).google_category)

	def test_an_editor_and_a_manager_confirm_and_the_revision_moves(self):
		tools = make_category("gprop_tools2", "Tools", google_category=GRINDERS)
		for user in (self.editor.name, self.manager.name):
			product = self.product(f"confirm_{user.split('.')[1]}", primary_category=tools.name)
			self.set_stage(product.name, "Enrichment")
			answer = self.as_user(user, confirm, product.name)
			self.assertEqual(answer, {"product": product.name, "google_category": GRINDERS, "changed": True})
			row = self.row(product.name)
			self.assertEqual(
				(row.google_category_state, row.google_category_confirmed_by), ("Confirmed", user)
			)
			self.assertEqual(row.google_category_source, "Category map")
			self.assertTrue(row.google_category_confirmed_on)
			self.assertEqual(row.editorial_revision, 2)
			doc = frappe.get_doc("PIM Product Model", product.name)
			self.assertEqual(google.confirmed_google_category(doc), GRINDERS)
			# Confirming again leaves it as it is.
			self.assertFalse(self.as_user(user, confirm, product.name)["changed"])
			self.assertEqual(self.row(product.name).editorial_revision, 2)

	def test_a_reviewer_and_a_viewer_cannot_confirm(self):
		tools = make_category("gprop_tools3", "Tools", google_category=GRINDERS)
		product = self.product("noreview", primary_category=tools.name)
		for user in (self.reviewer.name, self.viewer.name):
			with self.assertRaises(frappe.PermissionError):
				self.as_user(user, confirm, product.name)
			# Passing another person's name does not help.
			with self.assertRaises(frappe.PermissionError):
				confirm(product.name, user=user)
		self.assertEqual(self.row(product.name).google_category_state, "Proposed")
		# Nor by choosing on the form: the product's own rule refuses the change.
		frappe.set_user(self.reviewer.name)
		try:
			doc = frappe.get_doc("PIM Product Model", product.name)
			doc.google_category = HAMMERS
			with self.assertRaises(validation_errors()):
				doc.save()
		finally:
			frappe.set_user("Administrator")
		self.assertEqual(self.row(product.name).google_category, GRINDERS)

	def test_confirming_waits_while_the_product_is_in_review_or_approved(self):
		tools = make_category("gprop_tools4", "Tools", google_category=GRINDERS)
		for state in ("Ready for Review", "Reviewed", "Approved"):
			product = self.product(f"locked_{state.split()[0].lower()}", primary_category=tools.name)
			self.set_stage(product.name, state)
			with self.assertRaises(validation_errors()) as caught:
				self.as_user(self.editor.name, confirm, product.name)
			self.assertIn("Reopen this record to Enrichment", str(caught.exception))
			self.assertEqual(self.row(product.name).google_category_state, "Proposed")

	def test_nothing_to_confirm_says_what_to_do(self):
		product = self.product("nothing")
		with self.assertRaises(validation_errors()) as caught:
			self.as_user(self.editor.name, confirm, product.name)
		self.assertIn("Choose one under Google Category", str(caught.exception))


class TestThePersonOnTheForm(GoogleCategoryCase):
	code = "gform"

	def test_a_choice_on_the_form_is_confirmed_in_that_person_s_name(self):
		product = self.as_user(self.editor.name, self.product, "form")
		frappe.set_user(self.editor.name)
		try:
			doc = frappe.get_doc("PIM Product Model", product.name)
			doc.google_category = GRINDERS
			doc.save()
		finally:
			frappe.set_user("Administrator")
		row = self.row(product.name)
		self.assertEqual(
			(
				row.google_category,
				row.google_category_state,
				row.google_category_source,
				row.google_category_confirmed_by,
			),
			(GRINDERS, "Confirmed", "Chosen by a person", self.editor.name),
		)
		self.assertEqual(row.editorial_revision, 2)
		# A change of a confirmed category is a change of the product: a new revision.
		doc.reload()
		doc.google_category = ANVILS
		doc.save()
		self.assertEqual(self.row(product.name).editorial_revision, 3)
		# Emptying the box clears the status too, and is a change as well.
		doc.reload()
		doc.google_category = None
		doc.save()
		row = self.row(product.name)
		self.assertEqual(
			(row.google_category, row.google_category_state, row.google_category_confirmed_by),
			(None, None, None),
		)
		self.assertEqual(row.editorial_revision, 4)

	def test_the_status_cannot_be_written_from_the_form(self):
		tools = make_category("gform_tools", "Tools", google_category=GRINDERS)
		product = self.product("forged", primary_category=tools.name)
		doc = frappe.get_doc("PIM Product Model", product.name)
		doc.google_category_state = "Confirmed"
		doc.google_category_confirmed_by = self.manager.name
		doc.save()
		row = self.row(product.name)
		self.assertEqual((row.google_category_state, row.google_category_confirmed_by), ("Proposed", None))
		self.assertEqual(row.editorial_revision, 1)
		created = self.product("forged_new", google_category_state="Confirmed")
		self.assertIsNone(self.row(created.name).google_category_state)

	def test_a_category_google_took_out_cannot_be_chosen(self):
		frappe.db.set_value("PIM Google Category", ANVILS, "in_current_list", 0, update_modified=False)
		with self.assertRaises(validation_errors()):
			self.product("withdrawn", google_category=ANVILS)


class TestManyAtOnceAndTheCounts(GoogleCategoryCase):
	code = "gbulk"

	def test_ticked_products_are_confirmed_each_on_its_own(self):
		tools = make_category("gbulk_tools", "Tools", google_category=GRINDERS)
		ready = self.product("ready", primary_category=tools.name)
		done = self.product("done", google_category=HAMMERS)
		locked = self.product("locked", primary_category=tools.name)
		self.set_stage(locked.name, "Approved")
		empty = self.product("empty")
		result = self.as_user(
			self.editor.name,
			google.confirm_google_categories,
			frappe.as_json([ready.name, done.name, locked.name, empty.name, ready.name]),
		)
		self.assertEqual(
			result["counts"], {"products": 4, "confirmed": 1, "already_confirmed": 1, "left_out": 2}
		)
		rows = {row["product"]: row for row in result["rows"]}
		self.assertTrue(rows[ready.name]["ok"])
		self.assertTrue(rows[done.name]["already"])
		self.assertIn("Reopen this record to Enrichment", rows[locked.name]["message"])
		self.assertIn("no Google category to confirm", rows[empty.name]["message"])
		self.assertEqual(rows[ready.name]["title"], "Google test ready")
		self.assertEqual(self.row(ready.name).google_category_state, "Confirmed")
		with self.assertRaises(frappe.PermissionError):
			self.as_user(self.reviewer.name, google.confirm_google_categories, [ready.name])
		with self.assertRaises(validation_errors()):
			self.as_user(self.editor.name, google.confirm_google_categories, [])
		too_many = [f"PIM-PM-{index:05d}" for index in range(101)]
		with self.assertRaises(validation_errors()):
			self.as_user(self.editor.name, google.confirm_google_categories, too_many)

	def test_catalogue_health_counts_the_missing_and_the_proposed(self):
		from cetech_pim.pim.report.pim_catalogue_health.pim_catalogue_health import execute

		tools = make_category("gbulk_tools2", "Tools", google_category=GRINDERS)
		self.product("count1", primary_category=tools.name)
		self.product("count2", primary_category=tools.name)
		self.product("count3", google_category=HAMMERS)
		self.product("count4")
		before = google.counts()
		columns, rows, _message, _chart, summary = execute({"product_family": self.family.name})
		self.assertIn("google_category", [column["fieldname"] for column in columns])
		self.assertEqual(len(rows), 4)
		found = {item["label"]: item["value"] for item in summary}
		self.assertEqual(found["Products without a Google category"], 1)
		self.assertEqual(found["Google category proposed, not confirmed"], 2)
		self.assertEqual(found["In an exact Google category"], 1)
		states = sorted(row.google_category_state for row in rows)
		self.assertEqual(states, ["Confirmed", "Not chosen", "Proposed", "Proposed"])
		_columns, proposed_rows, *_rest = execute(
			{"product_family": self.family.name, "google_category_state": "Proposed"}
		)
		self.assertEqual(len(proposed_rows), 2)
		_columns, missing_rows, *_rest = execute(
			{"product_family": self.family.name, "google_category_state": "Not chosen"}
		)
		self.assertEqual(len(missing_rows), 1)
		self.assertGreaterEqual(before["without"], 1)
		self.assertGreaterEqual(before["proposed"], 2)
		self.assertGreaterEqual(before["confirmed"], 1)
