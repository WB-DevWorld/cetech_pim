# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""What the two pilot teams stumbled on, 23 to 25 Nov 2026, that was not a fault to fix at once.

- Request Changes sent a record back without a word. The form now asks what has to change,
  and the record carries it, with who asked and when, until it is sent for review again.
- A product was reviewed and its listing left waiting, twice. The product's page now counts
  its listings that wait for review and for approval.

Every test acts as named users, never as Administrator.
"""

import frappe
from frappe.model.workflow import apply_workflow

from cetech_pim.services.form_guidance import read_review_guidance
from cetech_pim.services.review import SETTING_FIELD, note_change_reason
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


class PilotFollowupCase(PIMTestCase):
	def setUp(self):
		super().setUp()
		frappe.db.set_single_value("PIM Settings", SETTING_FIELD, 1)
		self.editor = make_user("pf.editor@example.com", "PIM Editor")
		self.reviewer = make_user("pf.reviewer@example.com", "PIM Reviewer")
		self.manager = make_user("pf.manager@example.com", "PIM Manager")
		self.viewer = make_user("pf.viewer@example.com", "PIM Viewer")

	def _product(self, code, name="Followup water pump"):
		group = make_group(f"{code}_group", "Followup")
		voltage = make_attribute(f"{code}_voltage", "Voltage", group.name, "Decimal")
		family = make_family(f"{code}_family", "Followup", [{"attribute": voltage.name, "required": 1}])
		model = make_model(
			code,
			name,
			family.name,
			[{"attribute": voltage.name, "value_decimal": 240}],
			manufacturer_model=code.upper(),
		)
		item = make_item(code.upper(), item_name=code)
		self.sku = make_sku(model.name, item.name)
		self.offer = make_offer(f"{code}-each", self.sku.name, "Each", quantity=1)
		make_catalogue_complete(model)
		model.reload()
		self.assertEqual(model.base_publication_readiness, "Ready")
		return model

	def _surface(self, code):
		system = make_system(f"{code}_system", code)
		instance = make_instance(f"{code}_instance", code, system.name, environment="Staging")
		return make_surface(f"{code}_surface", code, instance.name, audiences=["retail"])

	def _listing(self, code, offer=None):
		return make_listing(
			(offer or self.offer).name, self._surface(code).name, locale="en-GH", audiences=["retail"]
		)

	def _act(self, doc, action, user):
		frappe.set_user(user.name)
		try:
			apply_workflow(frappe.get_doc(doc.doctype, doc.name), action)
		finally:
			frappe.set_user("Administrator")
		return frappe.get_doc(doc.doctype, doc.name)

	def _submit(self, doc):
		started = self._act(doc, "Begin Enrichment", self.editor)
		return self._act(started, "Submit for Review", self.editor)

	def _as(self, user, call, *args, **kwargs):
		frappe.set_user(user.name)
		try:
			return call(*args, **kwargs)
		finally:
			frappe.set_user("Administrator")

	def _guidance(self, doc, user, kind="product"):
		return self._as(user, read_review_guidance, record_kind=kind, name=doc.name)


class TestRequestChangesCarriesItsReason(PilotFollowupCase):
	def test_the_reason_is_written_on_the_product_and_read_by_the_editor(self):
		model = self._submit(self._product("pf_reason"))
		self.assertIsNone(self._guidance(model, self.editor)["change_request"])

		kept = self._as(
			self.reviewer,
			note_change_reason,
			model.doctype,
			model.name,
			"  The voltage is 230, not 240.\r\nAnd the picture shows another pump. ",
		)
		self.assertEqual(kept, {"kept": True})
		# Nothing is on the record until the step is taken.
		self.assertIsNone(frappe.db.get_value(model.doctype, model.name, "changes_requested_reason"))

		back = self._act(model, "Request Changes", self.reviewer)
		self.assertEqual(back.editorial_state, "Enrichment")
		self.assertEqual(back.changes_requested_by, self.reviewer.name)
		self.assertIsNotNone(back.changes_requested_on)
		self.assertEqual(
			back.changes_requested_reason, "The voltage is 230, not 240.\nAnd the picture shows another pump."
		)

		told = self._guidance(back, self.editor)["change_request"]
		self.assertEqual(told["by"], frappe.utils.get_fullname(self.reviewer.name))
		self.assertTrue(told["on"])
		self.assertIn("The voltage is 230, not 240.", told["reason"])

		# An ordinary save by the Editor keeps it, and it cannot be rewritten from the form.
		frappe.set_user(self.editor.name)
		try:
			working = frappe.get_doc(model.doctype, model.name)
			working.changes_requested_reason = "Nothing was wrong."
			working.changes_requested_by = self.editor.name
			working.manufacturer_model = "PF-230"
			working.save()
		finally:
			frappe.set_user("Administrator")
		working.reload()
		self.assertEqual(working.changes_requested_by, self.reviewer.name)
		self.assertIn("The voltage is 230", working.changes_requested_reason)

		# Sent for review again, it is a new round and the old request is gone.
		again = self._act(working, "Submit for Review", self.editor)
		self.assertEqual(
			(again.changes_requested_by, again.changes_requested_on, again.changes_requested_reason),
			(None, None, None),
		)
		self.assertIsNone(self._guidance(again, self.reviewer)["change_request"])

	def test_a_manager_sends_a_reviewed_listing_back_with_a_reason(self):
		model = self._product("pf_listing")
		listing = self._listing("pf_listing")
		reviewed = self._act(self._submit(model), "Mark Reviewed", self.reviewer)
		self._act(reviewed, "Approve", self.manager)
		listing = self._act(self._submit(listing), "Mark Reviewed", self.reviewer)
		self.assertEqual(listing.editorial_state, "Reviewed")

		self._as(self.manager, note_change_reason, listing.doctype, listing.name, "Wrong sales surface.")
		back = self._act(listing, "Request Changes", self.manager)
		self.assertEqual(
			(back.editorial_state, back.changes_requested_by, back.changes_requested_reason),
			("Enrichment", self.manager.name, "Wrong sales surface."),
		)
		told = self._guidance(back, self.editor, kind="listing")["change_request"]
		self.assertEqual(told["reason"], "Wrong sales surface.")

	def test_without_a_reason_the_record_still_says_who_sent_it_back(self):
		"""A step taken from a list, for several records at once, asks nothing."""
		model = self._submit(self._product("pf_noreason"))
		back = self._act(model, "Request Changes", self.reviewer)
		self.assertEqual(back.changes_requested_by, self.reviewer.name)
		self.assertIsNone(back.changes_requested_reason)
		told = self._guidance(back, self.editor)["change_request"]
		self.assertEqual((told["by"], told["reason"]), (frappe.utils.get_fullname(self.reviewer.name), ""))

	def test_a_reason_belongs_to_one_person_and_one_record_and_is_used_once(self):
		first = self._submit(self._product("pf_one", "Followup pump one"))
		second = self._submit(self._product("pf_two", "Followup pump two"))
		self._as(self.reviewer, note_change_reason, first.doctype, first.name, "For the first pump only.")

		# Another record sent back by the same person does not take it.
		other = self._act(second, "Request Changes", self.reviewer)
		self.assertIsNone(other.changes_requested_reason)
		# Nor does the same record sent back by someone else: a Manager, once it is reviewed.
		reviewed = self._act(first, "Mark Reviewed", self.reviewer)
		back = self._act(reviewed, "Request Changes", self.manager)
		self.assertIsNone(back.changes_requested_reason)
		# The reviewer's own words are still theirs, and are used once.
		again = self._act(self._act(back, "Submit for Review", self.editor), "Request Changes", self.reviewer)
		self.assertEqual(again.changes_requested_reason, "For the first pump only.")
		once_more = self._act(
			self._act(again, "Submit for Review", self.editor), "Request Changes", self.reviewer
		)
		self.assertIsNone(once_more.changes_requested_reason)

	def test_an_empty_reason_a_record_that_is_not_there_and_another_kind_of_record_are_refused(self):
		model = self._submit(self._product("pf_refuse"))
		frappe.set_user(self.reviewer.name)
		self.addCleanup(frappe.set_user, "Administrator")
		with self.assertRaises(frappe.ValidationError) as caught:
			note_change_reason(model.doctype, model.name, "   ")
		self.assertIn("Write what has to change", str(caught.exception))
		with self.assertRaises(frappe.ValidationError):
			note_change_reason(model.doctype, "no-such-product", "Something.")
		with self.assertRaises(frappe.ValidationError):
			note_change_reason("User", self.editor.name, "Something.")
		# A long text is cut, not refused.
		note_change_reason(model.doctype, model.name, "x" * 3000)
		frappe.set_user("Administrator")
		back = self._act(model, "Request Changes", self.reviewer)
		self.assertEqual(len(back.changes_requested_reason), 1000)

	def test_reopening_an_approved_product_is_not_a_request_for_changes(self):
		model = self._submit(self._product("pf_reopen"))
		approved = self._act(self._act(model, "Mark Reviewed", self.reviewer), "Approve", self.manager)
		reopened = self._act(approved, "Reopen", self.manager)
		self.assertEqual(reopened.editorial_state, "Enrichment")
		self.assertIsNone(reopened.changes_requested_by)
		self.assertIsNone(self._guidance(reopened, self.editor)["change_request"])


class TestProductNamesItsWaitingListings(PilotFollowupCase):
	def test_the_product_counts_its_listings_that_wait_for_review_and_for_approval(self):
		model = self._product("pf_wait")
		first = self._listing("pf_wait_a")
		box = make_offer("pf_wait-box", self.sku.name, "Box of 10", quantity=10, pack_unit="Box")
		second = self._listing("pf_wait_b", offer=box)
		third = self._listing("pf_wait_c")
		self.assertEqual(
			self._guidance(model, self.reviewer)["listings_waiting"], {"review": 0, "approval": 0}
		)

		model = self._submit(model)
		self._submit(first)
		self._submit(second)
		# A draft listing is nobody's turn yet and is not counted.
		self.assertEqual(third.editorial_state, "Draft")
		self.assertEqual(
			self._guidance(model, self.reviewer)["listings_waiting"], {"review": 2, "approval": 0}
		)

		# The pilot's gap: the product is reviewed and approved, a listing is left behind.
		model = self._act(self._act(model, "Mark Reviewed", self.reviewer), "Approve", self.manager)
		self._act(first, "Mark Reviewed", self.reviewer)
		for person in (self.reviewer, self.manager, self.editor):
			with self.subTest(person=person.name):
				self.assertEqual(
					self._guidance(model, person)["listings_waiting"], {"review": 1, "approval": 1}
				)
		# A listing that is switched off is not waiting for anyone.
		frappe.db.set_value("PIM Listing", second.name, "enabled", 0)
		self.assertEqual(
			self._guidance(model, self.reviewer)["listings_waiting"], {"review": 0, "approval": 1}
		)
		# The listing's own page has no such count.
		self.assertIsNone(self._guidance(first, self.reviewer, kind="listing")["listings_waiting"])

	def test_a_new_product_has_no_count(self):
		frappe.set_user(self.editor.name)
		self.addCleanup(frappe.set_user, "Administrator")
		told = read_review_guidance(record_kind="product", is_new=1)
		self.assertIsNone(told["listings_waiting"])
		self.assertIsNone(told["change_request"])


class TestSealedCopiesForSeveralListings(PIMTestCase):
	"""One step from the Listing list prepares the sealed copy of every ticked listing."""

	def _helper(self):
		from cetech_pim.tests.test_publication import TestPublicationContract

		return TestPublicationContract.__new__(TestPublicationContract)

	def _events(self, listing):
		return frappe.db.get_all(
			"PIM Sync Log",
			filters={"listing": listing},
			pluck="event_type",
			order_by="creation asc, name asc",
		)

	def test_each_listing_is_prepared_on_its_own_and_one_that_cannot_be_is_left_out_with_its_reason(self):
		from cetech_pim.publication.snapshots import prepare_listing_snapshots
		from cetech_pim.tests.factories import make_listing

		helper = self._helper()
		first = helper._approved("pfseal_a")
		second = helper._approved("pfseal_b")
		waiting = helper._catalogue("pfseal_c")
		draft = make_listing(
			waiting["offer"].name, waiting["surface"].name, locale="fr-FR", audiences=["dealer", "retail"]
		)
		manager = first["people"][2]
		ticked = [first["listing"].name, draft.name, second["listing"].name, first["listing"].name]

		frappe.set_user(manager.name)
		self.addCleanup(frappe.set_user, "Administrator")
		result = prepare_listing_snapshots(frappe.as_json(ticked))
		self.assertEqual(
			result["counts"], {"listings": 3, "prepared": 2, "already_prepared": 0, "left_out": 1}
		)
		by_listing = {row["listing"]: row for row in result["rows"]}
		self.assertEqual([row["listing"] for row in result["rows"]], ticked[:3])
		for built in (first, second):
			row = by_listing[built["listing"].name]
			self.assertTrue(row["ok"])
			self.assertFalse(row["reused"])
			self.assertEqual(
				frappe.db.get_value("PIM Publication Snapshot", row["snapshot"], "listing"),
				built["listing"].name,
			)
			self.assertEqual(self._events(built["listing"].name)[-1], "Snapshot Prepared")
		refused = by_listing[draft.name]
		self.assertFalse(refused["ok"])
		self.assertIn(
			"This listing is not approved, or it was changed after it was approved", refused["message"]
		)
		self.assertIn("Send it for review and have it approved first", refused["message"])
		self.assertNotIn("waiting for review or approval", refused["message"])
		self.assertEqual(refused["title"], frappe.db.get_value("PIM Listing", draft.name, "listing_title"))
		self.assertFalse(frappe.db.exists("PIM Publication Snapshot", {"listing": draft.name}))
		self.assertEqual(self._events(draft.name), ["Validation Failed"])

		# The same step again makes nothing new: both are still current.
		again = prepare_listing_snapshots([first["listing"].name, second["listing"].name])
		self.assertEqual(
			again["counts"], {"listings": 2, "prepared": 0, "already_prepared": 2, "left_out": 0}
		)
		self.assertTrue(all(row["reused"] for row in again["rows"]))
		self.assertEqual(frappe.db.count("PIM Publication Snapshot", {"listing": first["listing"].name}), 1)

	def test_a_listing_that_waits_for_review_or_approval_is_not_told_to_be_sent_for_review(self):
		from cetech_pim.publication.snapshots import prepare_listing_snapshots

		helper = self._helper()
		built = helper._approved("pfseal_e")
		editor, reviewer, manager = built["people"]
		listing = helper._act(built["listing"], "Reopen", manager.name)
		for action, person, state in (
			("Submit for Review", editor, "Ready for Review"),
			("Mark Reviewed", reviewer, "Reviewed"),
		):
			listing = helper._act(listing, action, person.name)
			self.assertEqual(listing.editorial_state, state)
			frappe.set_user(manager.name)
			try:
				result = prepare_listing_snapshots([listing.name])
			finally:
				frappe.set_user("Administrator")
			with self.subTest(state=state):
				self.assertEqual(result["counts"]["left_out"], 1)
				message = result["rows"][0]["message"]
				self.assertIn(
					"This listing is waiting for review or approval. Have it reviewed and approved first.",
					message,
				)
				self.assertNotIn("Send it for review", message)
				self.assertFalse(frappe.db.exists("PIM Publication Snapshot", {"listing": listing.name}))

	def test_only_a_manager_prepares_and_the_step_needs_listings_and_not_too_many(self):
		from cetech_pim.publication.snapshots import LISTINGS_AT_ONCE, prepare_listing_snapshots

		helper = self._helper()
		built = helper._approved("pfseal_d")
		editor, reviewer, manager = built["people"]
		listing = built["listing"].name
		for person in (editor, reviewer):
			frappe.set_user(person.name)
			with self.assertRaises(frappe.PermissionError):
				prepare_listing_snapshots([listing])
		frappe.set_user(manager.name)
		self.addCleanup(frappe.set_user, "Administrator")
		self.assertFalse(frappe.db.exists("PIM Publication Snapshot", {"listing": listing}))
		for nothing in ([], "[]", None, "not a list"):
			with self.subTest(sent=nothing):
				with self.assertRaises(Exception):
					prepare_listing_snapshots(nothing)
		with self.assertRaises(frappe.ValidationError) as caught:
			prepare_listing_snapshots([f"PIM-LIST-{number:05d}" for number in range(LISTINGS_AT_ONCE + 1)])
		self.assertIn("Prepare at most 100 listings in one step. 101 are ticked.", str(caught.exception))
		with self.assertRaises(frappe.ValidationError):
			prepare_listing_snapshots([listing, " "])
		# A listing that is not there is left out, and the real one is still prepared.
		result = prepare_listing_snapshots(["PIM-LIST-no-such", listing])
		self.assertEqual((result["counts"]["prepared"], result["counts"]["left_out"]), (1, 1))
		self.assertEqual(result["rows"][0]["title"], "PIM-LIST-no-such")


class TestTextIsNotChangedDuringReview(PilotFollowupCase):
	"""A product's text keeps still while someone reads the product to pass it on."""

	def _text(self, model):
		return frappe.get_doc("PIM Localized Content", {"product_model": model.name, "locale": "en-GH"})

	def _change(self, model, user, **values):
		frappe.set_user(user.name)
		try:
			text = self._text(model)
			text.update(values)
			text.save()
		finally:
			frappe.set_user("Administrator")

	def test_text_is_refused_while_the_product_waits_for_review_or_approval(self):
		from cetech_pim.tests.factories import ensure_language, make_localized_content

		model = self._submit(self._product("pf_text"))
		before = self._text(model).short_description
		for state_now, mover in (("Ready for Review", None), ("Reviewed", self.reviewer)):
			if mover:
				model = self._act(model, "Mark Reviewed", mover)
			self.assertEqual(model.editorial_state, state_now)
			with self.subTest(state=state_now):
				for person in (self.editor, self.manager):
					with self.assertRaises(frappe.ValidationError) as caught:
						self._change(model, person, short_description="Changed while it is being read.")
					self.assertIn(f"This product is at the stage {state_now}", str(caught.exception))
					# The Reviewer sends it back while it waits for review, a Manager once reviewed.
					who = "a PIM Reviewer" if state_now == "Ready for Review" else "a PIM Manager"
					if state_now == "Reviewed" and person is self.manager:
						# The Manager may send it back at this stage, so is told to (W53).
						sends = "To change it, send the product back with Actions > Request Changes"
					else:
						sends = f"ask {who} to send the product back with Actions > Request Changes"
					self.assertIn(sends, str(caught.exception))
				# A second language cannot be slipped in either, and the text is not deleted.
				ensure_language("fr-FR", "French (France)")
				frappe.set_user(self.editor.name)
				try:
					with self.assertRaises(frappe.ValidationError):
						make_localized_content(
							model.name, locale="fr-FR", title="Pompe", short_description="Courte"
						)
				finally:
					frappe.set_user("Administrator")
				frappe.set_user(self.manager.name)
				try:
					with self.assertRaises(frappe.ValidationError):
						frappe.delete_doc("PIM Localized Content", self._text(model).name)
				finally:
					frappe.set_user("Administrator")
				# A save that changes none of the words is not a change.
				self._change(model, self.editor)
				self.assertEqual(self._text(model).short_description, before)

		# Sent back, the text can be changed again.
		self._as(self.manager, note_change_reason, model.doctype, model.name, "Say what the pump is for.")
		back = self._act(model, "Request Changes", self.manager)
		self.assertEqual(back.editorial_state, "Enrichment")
		self._change(back, self.editor, short_description="For irrigation and for filling tanks.")
		self.assertEqual(self._text(back).short_description, "For irrigation and for filling tanks.")

	def test_after_approval_a_change_to_the_text_still_goes_through_and_makes_the_approval_out_of_date(self):
		"""Unchanged: this is how an approved product has always been caught when its words change."""
		model = self._submit(self._product("pf_text_ok"))
		approved = self._act(self._act(model, "Mark Reviewed", self.reviewer), "Approve", self.manager)
		self.assertEqual(approved.approval_current, 1)
		self._change(approved, self.editor, short_description="New words after approval.")
		approved.reload()
		self.assertEqual(approved.editorial_state, "Approved")
		self.assertEqual(approved.approval_current, 0)

	def test_text_of_a_draft_product_is_changed_as_before(self):
		model = self._product("pf_text_draft")
		self._change(model, self.editor, short_description="Draft words.")
		self.assertEqual(self._text(model).short_description, "Draft words.")
