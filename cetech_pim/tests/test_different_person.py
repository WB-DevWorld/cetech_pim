# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Whoever sends a record for review cannot also review or approve it.

The rule is on unless PIM Settings switches it off. It looks at the person,
not the role: someone who holds two roles still cannot pass their own work.
Every test acts as named users, never as Administrator.
"""

import frappe
from frappe.model.workflow import apply_workflow, get_transitions

from cetech_pim.services.form_guidance import read_review_guidance
from cetech_pim.services.review import (
	SETTING_FIELD,
	different_person_required,
	ensure_review_settings,
)
from cetech_pim.tests.base import PIMTestCase
from cetech_pim.tests.factories import (
	make_attribute,
	make_catalogue_complete,
	make_family,
	make_group,
	make_instance,
	make_item,
	make_listing,
	make_model,
	make_offer,
	make_sku,
	make_surface,
	make_system,
	make_user,
)


def _person(email, *roles):
	user = make_user(email, roles[0])
	if roles[1:]:
		user.add_roles(*roles[1:])
	return user


class TestDifferentPersonApproval(PIMTestCase):
	def setUp(self):
		super().setUp()
		frappe.db.set_single_value("PIM Settings", SETTING_FIELD, 1)
		self.editor = _person("dp.editor@example.com", "PIM Editor")
		self.reviewer = _person("dp.reviewer@example.com", "PIM Reviewer")
		self.manager = _person("dp.manager@example.com", "PIM Manager")
		# One person, two hats.
		self.editor_reviewer = _person("dp.both@example.com", "PIM Editor", "PIM Reviewer")
		self.editor_manager = _person("dp.lead@example.com", "PIM Editor", "PIM Manager")

	# ---------------------------------------------------------------- the rule on a product

	def test_the_submitter_cannot_mark_their_own_product_reviewed(self):
		model = self._product("dp_review")
		submitted = self._submit(model, self.editor_reviewer)
		self.assertEqual(submitted.submitted_by, self.editor_reviewer.name)
		self.assertIsNotNone(submitted.submitted_on)

		# The button is not offered to them, alone or in a bulk action.
		self.assertEqual(self._offered(submitted, self.editor_reviewer), ["Request Changes"])
		with self.assertRaises(frappe.ValidationError):
			self._act(submitted, "Mark Reviewed", self.editor_reviewer)
		# A save that sets the state without the button is refused in plain words.
		with self.assertRaises(frappe.ValidationError) as caught:
			self._save_state(submitted, "Reviewed", self.editor_reviewer)
		self.assertIn("You sent this product for review yourself", str(caught.exception))
		self.assertIn("Another PIM Reviewer has to do that", str(caught.exception))
		self.assertEqual(self._state(model), "Ready for Review")

		# Someone else can.
		self.assertEqual(self._offered(submitted, self.reviewer), ["Mark Reviewed", "Request Changes"])
		reviewed = self._act(submitted, "Mark Reviewed", self.reviewer)
		self.assertEqual(reviewed.editorial_state, "Reviewed")
		self.assertEqual(reviewed.reviewed_by, self.reviewer.name)
		self.assertEqual(reviewed.submitted_by, self.editor_reviewer.name)

	def test_the_submitter_cannot_approve_their_own_product(self):
		model = self._product("dp_approve")
		submitted = self._submit(model, self.editor_manager)
		reviewed = self._act(submitted, "Mark Reviewed", self.reviewer)

		self.assertEqual(self._offered(reviewed, self.editor_manager), ["Request Changes"])
		with self.assertRaises(frappe.ValidationError):
			self._act(reviewed, "Approve", self.editor_manager)
		with self.assertRaises(frappe.ValidationError) as caught:
			self._save_state(reviewed, "Approved", self.editor_manager)
		self.assertIn("you cannot also approve it", str(caught.exception))
		self.assertIn("Another PIM Manager has to do that", str(caught.exception))
		self.assertEqual(self._state(model), "Reviewed")

		approved = self._act(reviewed, "Approve", self.manager)
		self.assertEqual(approved.editorial_state, "Approved")
		self.assertEqual(approved.approved_by, self.manager.name)
		self.assertEqual(approved.approval_current, 1)
		# Reopening is not review or approval, and stays open to the same person.
		reopened = self._act(approved, "Reopen", self.editor_manager)
		self.assertEqual(reopened.editorial_state, "Enrichment")

	def test_three_different_people_pass_as_before(self):
		model = self._product("dp_three")
		submitted = self._submit(model, self.editor)
		reviewed = self._act(submitted, "Mark Reviewed", self.reviewer)
		approved = self._act(reviewed, "Approve", self.manager)
		self.assertEqual(
			(approved.submitted_by, approved.reviewed_by, approved.approved_by),
			(self.editor.name, self.reviewer.name, self.manager.name),
		)

	def test_who_submitted_cannot_be_rewritten(self):
		model = self._product("dp_forge")
		submitted = self._submit(model, self.editor_reviewer)
		frappe.set_user(self.editor_reviewer.name)
		try:
			doc = frappe.get_doc("PIM Product Model", model.name)
			doc.submitted_by = self.editor.name
			doc.editorial_state = "Reviewed"
			with self.assertRaises(frappe.ValidationError):
				doc.save()
		finally:
			frappe.set_user("Administrator")
		self.assertEqual(
			frappe.db.get_value("PIM Product Model", model.name, ["submitted_by", "editorial_state"]),
			(self.editor_reviewer.name, "Ready for Review"),
		)
		self.assertEqual(submitted.submitted_by, self.editor_reviewer.name)

	def test_the_latest_submission_is_the_one_that_counts(self):
		model = self._product("dp_again")
		submitted = self._submit(model, self.editor_reviewer)
		back = self._act(submitted, "Request Changes", self.reviewer)
		self.assertEqual(back.editorial_state, "Enrichment")
		again = self._act(back, "Submit for Review", self.editor)
		self.assertEqual(again.submitted_by, self.editor.name)
		# The first person did not send this round in, so they may review it.
		reviewed = self._act(again, "Mark Reviewed", self.editor_reviewer)
		self.assertEqual(reviewed.reviewed_by, self.editor_reviewer.name)

	def test_a_record_submitted_before_the_rule_existed_is_not_blocked(self):
		model = self._product("dp_old")
		submitted = self._submit(model, self.editor_reviewer)
		frappe.db.sql(
			"update `tabPIM Product Model` set submitted_by = null, submitted_on = null where name = %s",
			(model.name,),
		)
		reviewed = self._act(
			frappe.get_doc("PIM Product Model", model.name), "Mark Reviewed", self.editor_reviewer
		)
		self.assertEqual(reviewed.editorial_state, "Reviewed")
		self.assertEqual(submitted.editorial_state, "Ready for Review")

	# ---------------------------------------------------------------- listings

	def test_the_same_rule_holds_for_a_listing(self):
		model = self._product("dp_listing")
		self._act(
			self._act(self._submit(model, self.editor), "Mark Reviewed", self.reviewer),
			"Approve",
			self.manager,
		)
		listing = self._listing("dp_listing")
		submitted = self._submit(listing, self.editor_manager)
		self.assertEqual(submitted.submitted_by, self.editor_manager.name)
		reviewed = self._act(submitted, "Mark Reviewed", self.reviewer)
		self.assertEqual(self._offered(reviewed, self.editor_manager), ["Request Changes"])
		with self.assertRaises(frappe.ValidationError) as caught:
			self._save_state(reviewed, "Approved", self.editor_manager)
		self.assertIn("You sent this listing for review yourself", str(caught.exception))
		approved = self._act(reviewed, "Approve", self.manager)
		self.assertEqual(approved.editorial_state, "Approved")

	# ---------------------------------------------------------------- the switch

	def test_with_the_rule_switched_off_one_person_can_do_every_step(self):
		frappe.db.set_single_value("PIM Settings", SETTING_FIELD, 0)
		self.assertFalse(different_person_required())
		everything = _person("dp.solo@example.com", "PIM Editor", "PIM Reviewer", "PIM Manager")
		model = self._product("dp_solo")
		submitted = self._submit(model, everything)
		self.assertIn("Mark Reviewed", self._offered(submitted, everything))
		reviewed = self._act(submitted, "Mark Reviewed", everything)
		self.assertIn("Approve", self._offered(reviewed, everything))
		approved = self._act(reviewed, "Approve", everything)
		self.assertEqual(approved.editorial_state, "Approved")
		self.assertEqual(approved.submitted_by, everything.name)

	def test_the_rule_is_on_where_it_was_never_saved_and_a_choice_is_kept(self):
		frappe.db.sql(
			"delete from `tabSingles` where `doctype` = 'PIM Settings' and `field` = %s", (SETTING_FIELD,)
		)
		self.assertTrue(different_person_required())
		ensure_review_settings()
		self.assertEqual(int(frappe.db.get_single_value("PIM Settings", SETTING_FIELD)), 1)
		frappe.db.set_single_value("PIM Settings", SETTING_FIELD, 0)
		ensure_review_settings()
		self.assertFalse(different_person_required())
		field = frappe.get_meta("PIM Settings").get_field(SETTING_FIELD)
		self.assertEqual(field.default, "1")
		self.assertTrue(frappe.has_permission("PIM Settings", "write", user=self.manager.name))
		self.assertFalse(frappe.has_permission("PIM Settings", "write", user=self.editor.name))
		self.assertFalse(frappe.has_permission("PIM Settings", "write", user=self.reviewer.name))

	# ---------------------------------------------------------------- what the screen is told

	def test_the_form_tells_the_submitter_why_there_is_no_button(self):
		model = self._product("dp_panel")
		self._submit(model, self.editor_reviewer)
		mine = self._guidance(model.name, self.editor_reviewer)
		self.assertIs(mine["own_submission"], True)
		self.assertEqual(mine["actions"], ["Request Changes"])
		self.assertTrue(any("someone else has to" in line for line in mine["lines"]))
		theirs = self._guidance(model.name, self.reviewer)
		self.assertIs(theirs["own_submission"], False)
		self.assertEqual(theirs["actions"], ["Mark Reviewed", "Request Changes"])
		frappe.db.set_single_value("PIM Settings", SETTING_FIELD, 0)
		off = self._guidance(model.name, self.editor_reviewer)
		self.assertIs(off["own_submission"], False)
		self.assertEqual(off["actions"], ["Mark Reviewed", "Request Changes"])

	# ---------------------------------------------------------------- helpers

	def _product(self, code):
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
		self.offer = make_offer(f"{code}-each", sku.name, "Each", quantity=1)
		make_catalogue_complete(model)
		model.reload()
		self.assertEqual(model.base_publication_readiness, "Ready")
		return model

	def _listing(self, code):
		system = make_system(f"{code}_system", code)
		instance = make_instance(f"{code}_instance", code, system.name, environment="Staging")
		surface = make_surface(f"{code}_surface", code, instance.name, audiences=["retail"])
		return make_listing(self.offer.name, surface.name, locale="en-GH", audiences=["retail"])

	def _submit(self, doc, user):
		started = self._act(frappe.get_doc(doc.doctype, doc.name), "Begin Enrichment", user)
		return self._act(started, "Submit for Review", user)

	def _act(self, doc, action, user):
		frappe.set_user(user.name)
		try:
			apply_workflow(frappe.get_doc(doc.doctype, doc.name), action)
		finally:
			frappe.set_user("Administrator")
		return frappe.get_doc(doc.doctype, doc.name)

	def _save_state(self, doc, state, user):
		frappe.set_user(user.name)
		try:
			current = frappe.get_doc(doc.doctype, doc.name)
			current.editorial_state = state
			current.save()
		finally:
			frappe.set_user("Administrator")

	def _offered(self, doc, user):
		frappe.set_user(user.name)
		try:
			return sorted(row["action"] for row in get_transitions(frappe.get_doc(doc.doctype, doc.name)))
		finally:
			frappe.set_user("Administrator")

	def _guidance(self, name, user):
		frappe.set_user(user.name)
		try:
			return read_review_guidance(record_kind="product", name=name)
		finally:
			frappe.set_user("Administrator")

	def _state(self, doc):
		return frappe.db.get_value(doc.doctype, doc.name, "editorial_state")


class TestTheRuleSwitchedOnOrOff(PIMTestCase):
	"""Whoever switches the rule on or off is written down, and every System Manager is told."""

	def setUp(self):
		super().setUp()
		frappe.db.set_single_value("PIM Settings", SETTING_FIELD, 1)
		self.manager = _person("dp.switch@example.com", "PIM Manager")
		self.first = _person("dp.system1@example.com", "System Manager", "PIM Manager")
		self.second = _person("dp.system2@example.com", "System Manager")

	def _save(self, user, **values):
		with self.set_user(user.name):
			settings = frappe.get_doc("PIM Settings")
			settings.update(values)
			# Frappe writes no versions in a test unless asked to.
			settings.save(ignore_version=False)

	def _told(self, user):
		return frappe.get_all(
			"Notification Log",
			filters={"for_user": user.name, "document_type": "PIM Settings"},
			order_by="creation asc, name asc",
			pluck="subject",
		)

	def test_a_change_is_kept_and_every_system_manager_is_told(self):
		self._save(self.manager, **{SETTING_FIELD: 0})
		for person in (self.first, self.second):
			[told] = self._told(person)
			self.assertIn("switched off by", told)
			self.assertIn(self.manager.name, told)
		self.assertEqual(self._told(self.manager), [])
		version = frappe.get_last_doc("Version", filters={"ref_doctype": "PIM Settings"})
		self.assertEqual(version.owner, self.manager.name)
		self.assertIn([SETTING_FIELD, 1, 0], frappe.parse_json(version.data)["changed"])
		self._save(self.manager, **{SETTING_FIELD: 1})
		self.assertEqual(len(self._told(self.first)), 2)
		self.assertTrue(any("switched on by" in subject for subject in self._told(self.first)))

	def test_a_system_manager_who_changes_it_is_told_too(self):
		self._save(self.first, **{SETTING_FIELD: 0})
		self.assertEqual(len(self._told(self.first)), 1)
		self.assertEqual(len(self._told(self.second)), 1)

	def test_another_setting_tells_nobody(self):
		self._save(self.manager, draw_measured_sizes=1)
		self.assertEqual(self._told(self.first), [])

	def test_a_site_that_never_saved_the_rule_counts_as_on(self):
		frappe.db.delete("Singles", {"doctype": "PIM Settings", "field": SETTING_FIELD})
		frappe.clear_document_cache("PIM Settings", "PIM Settings")
		self._save(self.manager, **{SETTING_FIELD: 0})
		self.assertEqual(len(self._told(self.first)), 1)
