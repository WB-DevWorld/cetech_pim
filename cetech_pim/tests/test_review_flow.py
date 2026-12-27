# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Who is told about a product in its review, approving that also makes it ready, the short menu and
what the approver is shown (D65)."""

from unittest.mock import patch

import frappe
from frappe.model.workflow import apply_workflow

from cetech_pim.publication import access, snapshots
from cetech_pim.services import menu, ready_for_shops, review_notices, simple
from cetech_pim.services.read_once import FLAG, once, one_reading
from cetech_pim.tests import test_simple_pages
from cetech_pim.tests.base import PIMTestCase
from cetech_pim.tests.factories import make_user

PRODUCT = "PIM Product Model"


class ReviewFlowCase(PIMTestCase):
	def setUp(self):
		super().setUp()
		# The same products, people and shop as the tests of the simple pages.
		self.pages = test_simple_pages.TestSimplePages("listing_states")
		self.pages.setUp()
		for name in ("editor", "reviewer", "manager", "viewer", "shop", "items"):
			setattr(self, name, getattr(self.pages, name))
		frappe.db.delete("Notification Log")

	def notes(self, user):
		return frappe.get_all(
			"Notification Log",
			filters={"for_user": user},
			fields=["subject", "document_name", "link", "from_user"],
			order_by="creation asc",
		)

	def setting(self, field, value):
		frappe.db.set_single_value("PIM Settings", field, value)

	def sent(self):
		name = self.pages.on_sale()
		simple.send_for_check(name)
		return name

	def reviewed(self):
		name = self.sent()
		self.pages.as_(self.reviewer).pass_product(name)
		return name

	def approve(self, name):
		return self.pages.as_(self.manager).pass_product(name)

	def on_form(self, user, name, action):
		"""The step as the full form and the list take it."""
		frappe.set_user(user)
		apply_workflow(frappe.get_doc(PRODUCT, name), action)


class TestNotices(ReviewFlowCase):
	def test_sending_tells_the_reviewer_once_and_not_the_sender(self):
		name = self.sent()
		notes = self.notes(self.reviewer)
		self.assertEqual(len(notes), 1)
		self.assertIn("Simple hammer", notes[0].subject)
		self.assertIn("waits for you to check it", notes[0].subject)
		self.assertEqual(notes[0].link, f"/desk/pim-home/product/{name}")
		self.assertEqual(self.notes(self.editor), [])
		# The manager's turn has not come.
		self.assertEqual(self.notes(self.manager), [])
		# Saving it again, as a background check of the product does, tells nobody again.
		frappe.set_user("Administrator")
		frappe.get_doc(PRODUCT, name).save()
		self.assertEqual(len(self.notes(self.reviewer)), 1)

	def test_the_manager_is_told_when_it_waits_for_approval(self):
		self.reviewed()
		self.assertEqual(
			[note.subject for note in self.notes(self.manager)],
			["<strong>Simple hammer</strong> waits for you to approve it"],
		)

	def test_one_press_that_takes_both_steps_asks_nobody_to_approve(self):
		both = make_user("sp.both@example.com", "PIM Manager")
		both.add_roles("PIM Reviewer")
		name = self.sent()
		self.pages.as_(both.name).pass_product(name)
		self.assertEqual(frappe.db.get_value(PRODUCT, name, "editorial_state"), "Approved")
		self.assertEqual(self.notes(self.manager), [])
		self.assertIn("is approved", self.notes(self.editor)[0].subject)

	def test_the_sender_who_may_also_check_is_not_asked_to(self):
		frappe.get_doc("User", self.editor).add_roles("PIM Reviewer", "PIM Manager")
		self.reviewed()
		self.assertEqual(self.notes(self.editor), [])

	def test_steps_taken_on_the_form_tell_the_same_people(self):
		name = self.pages.on_sale()
		self.on_form(self.editor, name, "Begin Enrichment")
		self.on_form(self.editor, name, "Submit for Review")
		self.assertEqual(len(self.notes(self.reviewer)), 1)
		self.on_form(self.reviewer, name, "Mark Reviewed")
		self.assertEqual(len(self.notes(self.manager)), 1)
		self.on_form(self.manager, name, "Request Changes")
		self.assertIn("was sent back to you", self.notes(self.editor)[0].subject)

	def test_sending_back_tells_the_editor_the_reason_once(self):
		name = self.sent()
		self.pages.as_(self.reviewer).send_back(name, "Say how heavy & big it is.")
		notes = self.notes(self.editor)
		self.assertEqual(len(notes), 1)
		self.assertIn("was sent back to you: Say how heavy &amp; big it is.", notes[0].subject)

	def test_a_note_counts_as_read_once_its_stage_is_over(self):
		def unread(user):
			return frappe.db.count("Notification Log", {"for_user": user, "read": 0})

		make_user("sp.second@example.com", "PIM Reviewer")
		name = self.sent()
		words = frappe.get_doc("Notification Log", {"for_user": self.reviewer}).as_dict()
		self.assertEqual((unread(self.reviewer), unread("sp.second@example.com")), (1, 1))
		# A note about a shop's words of the same product has an address of its own.
		frappe.get_doc(
			{
				"doctype": "Notification Log",
				"for_user": self.reviewer,
				"type": "Alert",
				"subject": "Words",
				"document_type": PRODUCT,
				"document_name": name,
				"link": f"{words.link}/step-3/one/en",
			}
		).insert(ignore_permissions=True)
		self.pages.as_(self.reviewer).pass_product(name)
		self.assertEqual((unread(self.reviewer), unread("sp.second@example.com")), (1, 0))
		self.assertEqual(unread(self.manager), 1)
		self.pages.as_(self.manager).send_back(name, "Not yet.")
		self.assertEqual((unread(self.manager), unread(self.editor)), (0, 1))

	def test_nobody_is_told_of_a_product_they_may_not_open(self):
		frappe.get_doc(
			{
				"doctype": "User Permission",
				"user": self.reviewer,
				"allow": "PIM Product Family",
				"for_value": "sp_paint",
				"apply_to_all_doctypes": 1,
			}
		).insert()
		self.sent()
		self.assertEqual(self.notes(self.reviewer), [])

	def test_the_morning_note_counts_what_waits_for_each_person_and_is_off_at_first(self):
		self.sent()
		frappe.set_user("Administrator")
		frappe.db.delete("Notification Log")
		review_notices.daily_summary()
		self.assertEqual(self.notes(self.reviewer), [])
		self.setting("daily_summary", 1)
		review_notices.daily_summary()
		notes = self.notes(self.reviewer)
		self.assertEqual(len(notes), 1)
		waiting = review_notices.waiting_for(self.reviewer)
		self.assertGreaterEqual(waiting, 1)
		self.assertTrue(notes[0].subject.startswith(f"{waiting} product"))
		self.assertEqual(frappe.session.user, "Administrator")
		self.assertEqual(review_notices.waiting_for(self.editor), 0)


class TestApprovingMakesReady(ReviewFlowCase):
	def test_the_last_approval_makes_it_ready(self):
		answer = self.approve(self.reviewed())
		self.assertEqual(answer["problems"], [])
		self.assertEqual(answer["product"]["shop_copies"], {"approved": 1, "ready": 1, "why": []})

	def test_the_setting_keeps_the_step_apart(self):
		self.setting("keep_ready_step", 1)
		name = self.reviewed()
		self.assertFalse(self.pages.as_(self.manager).product(name)["approving_readies"])
		answer = self.approve(name)
		self.assertEqual(answer["product"]["shop_copies"], {"approved": 1, "ready": 0, "why": []})
		self.assertEqual(
			simple.make_ready_for_shops(name)["product"]["shop_copies"],
			{"approved": 1, "ready": 1, "why": []},
		)

	def test_a_refusal_leaves_the_approval_and_says_why(self):
		name = self.reviewed()
		with patch.object(
			snapshots, "compute_snapshot_values", side_effect=frappe.ValidationError("No price.")
		):
			answer = self.approve(name)
		self.assertEqual(answer["product"]["stage"]["key"], "approved")
		self.assertIn("No price.", answer["problems"][0])
		self.assertEqual(self.pages.listing_states(name), ["Approved"])

	def test_a_fault_leaves_the_approval_and_says_what_to_press(self):
		name = self.reviewed()
		with patch.object(snapshots, "prepare_publication_snapshot", side_effect=RuntimeError("broken")):
			answer = self.approve(name)
		self.assertEqual(answer["product"]["stage"]["key"], "approved")
		self.assertIn("Press Make it ready for the shops", answer["problems"][0])
		self.assertEqual(answer["product"]["shop_copies"]["ready"], 0)
		self.assertEqual(simple.make_ready_for_shops(name)["product"]["shop_copies"]["ready"], 1)

	def test_the_page_says_later_what_stands_in_the_way(self):
		self.setting("keep_ready_step", 1)
		name = self.reviewed()
		self.approve(name)
		frappe.set_user("Administrator")
		surface = frappe.get_doc("PIM Sales Surface", self.shop)
		surface.enabled = 0
		surface.save()
		copies = self.pages.as_(self.manager).product(name)["shop_copies"]
		self.assertEqual(copies["ready"], 0)
		self.assertIn("Sales Surface is disabled.", copies["why"])

	def test_an_approval_on_the_form_is_made_ready_by_a_job(self):
		name = self.reviewed()
		listing = frappe.get_value("PIM Listing", {"product_model": name}, "name")
		with patch.object(ready_for_shops.frappe, "enqueue") as enqueue:
			self.on_form(self.manager, name, "Approve")
			apply_workflow(frappe.get_doc("PIM Listing", listing), "Approve")
		jobs = [call.kwargs for call in enqueue.call_args_list if "doctype_approved" in call.kwargs]
		self.assertEqual([job["name"] for job in jobs], [name, listing])
		self.assertTrue(all(job["enqueue_after_commit"] for job in jobs))
		self.assertEqual(simple.product(name)["shop_copies"]["ready"], 0)
		for job in jobs:
			self.assertEqual(ready_for_shops.seal_approved(job["doctype_approved"], job["name"]), [])
		self.assertEqual(simple.product(name)["shop_copies"]["ready"], 1)

	def test_more_places_than_one_step_takes_are_all_made_ready(self):
		asked = []

		def prepare(names):
			asked.append(len(names))
			return {"rows": [{"ok": True} for _name in names]}

		with patch.object(snapshots, "prepare_listing_snapshots", prepare):
			self.assertEqual(ready_for_shops.seal([str(number) for number in range(230)]), [])
		self.assertEqual(asked, [100, 100, 30])


class TestAdviceBeforeApproval(ReviewFlowCase):
	def test_an_empty_brand_and_title_for_google_are_advice_and_no_block(self):
		name = self.reviewed()
		worth = {row["text"] for row in self.pages.as_(self.manager).product(name)["worth"]}
		self.assertLessEqual({"Choose the brand, if it has one", "Write the title in Google"}, worth)
		product = self.approve(name)["product"]
		self.assertEqual(product["stage"]["key"], "approved")
		self.assertEqual(product["worth"], [])

	def test_what_is_filled_in_is_not_mentioned(self):
		name = self.pages.filled()
		brand = frappe.db.get_value("Brand", {}, "name")
		if not brand:
			frappe.set_user("Administrator")
			brand = frappe.get_doc({"doctype": "Brand", "brand": "SP Brand"}).insert().name
			frappe.set_user(self.editor)
		product = simple.save(name, {"product": {"brand": brand}, "text": {"seo_title": "Hammer"}})
		texts = {row["text"] for row in product["worth"]}
		self.assertFalse(texts & {"Choose the brand, if it has one", "Write the title in Google"})


class TestShortMenu(ReviewFlowCase):
	def groups(self, user):
		from frappe.desk.doctype.sidebar.sidebar import resolve_sidebar

		frappe.set_user(user)
		items = [
			{"type": item["type"], "label": item["label"], "link_to": item.get("link_to")}
			for item in resolve_sidebar("PIM", user).items
		]
		bootinfo = {"module_sidebars": {"PIM": {"items": items}}}
		menu.short_menu(bootinfo)
		return bootinfo["module_sidebars"]["PIM"]["items"]

	def test_an_editor_has_the_daily_groups_and_keeps_every_right(self):
		items = self.groups(self.editor)
		labels = [item["label"] for item in items if item["type"] == "Section Break"]
		self.assertIn("Daily", labels)
		self.assertFalse(set(labels) & {"Setup", "Channels", "Full Records"})
		self.assertNotIn("PIM Product Family", [item["link_to"] for item in items])
		self.assertTrue(frappe.has_permission("PIM Product Family", "read"))
		self.assertTrue(frappe.has_permission("PIM SKU", "read"))

	def test_whoever_does_more_than_edit_has_the_whole_menu(self):
		frappe.get_doc("User", self.editor).add_roles("PIM Reviewer")
		for user in (self.manager, self.reviewer, self.editor, self.viewer):
			labels = [item["label"] for item in self.groups(user) if item["type"] == "Section Break"]
			self.assertLessEqual({"Setup", "Channels", "Full Records"}, set(labels), user)

	def test_a_desk_without_the_menu_opens(self):
		frappe.set_user(self.editor)
		menu.short_menu({})
		menu.short_menu({"module_sidebars": {}})


class TestReadingOnce(ReviewFlowCase):
	def test_nothing_is_kept_when_the_question_is_answered(self):
		answers = iter(range(9))
		with one_reading():
			self.assertEqual([once(("x",), lambda: next(answers)) for _ in range(3)], [0, 0, 0])
			with one_reading():
				self.assertEqual(once(("x",), lambda: next(answers)), 0)
			# Another person never gets the first one's answer.
			frappe.set_user(self.editor)
			self.assertEqual(once(("x",), lambda: next(answers)), 1)
		self.assertIsNone(frappe.flags.get(FLAG))
		self.assertEqual(once(("x",), lambda: next(answers)), 2)

	def test_a_change_after_sealing_is_still_seen(self):
		name = self.reviewed()
		self.approve(name)
		frappe.set_user("Administrator")
		listing = frappe.get_value("PIM Listing", {"product_model": name}, "name")
		snapshot = snapshots.latest_snapshot(listing)
		self.assertTrue(snapshots.snapshot_is_current(snapshot))
		content = frappe.get_doc("PIM Localized Content", {"product_model": name})
		frappe.db.set_value("PIM Localized Content", content.name, "title", "Another name")
		self.assertFalse(snapshots.snapshot_is_current(snapshot))

	def test_an_approved_page_reads_each_record_of_the_sealed_copy_once(self):
		name = self.reviewed()
		self.approve(name)
		read = []
		real = access._permission_fields

		def fields(doctype):
			read.append(doctype)
			return real(doctype)

		with patch.object(access, "_permission_fields", fields):
			product = simple.product(name)
		self.assertEqual(product["shop_copies"]["ready"], 1)
		self.assertEqual(read.count(PRODUCT), 1)
		self.assertEqual(read.count("PIM Listing"), 1)
		self.assertEqual(read.count("PIM Localized Content"), 1)
