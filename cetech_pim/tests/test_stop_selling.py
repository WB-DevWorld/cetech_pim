# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Stop selling this, and Sell it again (D64), pressed by the people who may."""

from unittest.mock import patch

import frappe

from cetech_pim.publication.snapshots import latest_snapshot, snapshot_is_current
from cetech_pim.services import simple, stop_selling
from cetech_pim.services.where_sold import sale_bar
from cetech_pim.tests import test_simple_pages

PRODUCT = "PIM Product Model"


class StopCase(test_simple_pages.TestSimplePages):
	pass


# Only the helpers of the simple pages' tests are wanted here, not their tests again.
for _name in dir(test_simple_pages.TestSimplePages):
	if _name.startswith("test_"):
		setattr(StopCase, _name, None)


class TestStopSelling(StopCase):
	def approved(self):
		name = self.on_sale()
		simple.send_for_check(name)
		self.as_(self.reviewer).pass_product(name)
		self.as_(self.manager).pass_product(name)
		simple.make_ready_for_shops(name)
		return name

	def sealed(self, name):
		frappe.set_user("Administrator")
		listing = frappe.db.get_value("PIM Listing", {"product_model": name}, "name")
		return snapshot_is_current(latest_snapshot(listing))

	def review(self, name):
		return frappe.db.get_value(
			PRODUCT,
			name,
			["editorial_state", "editorial_revision", "approved_revision", "approval_current", "approved_by"],
		)

	def test_stop_and_sell_again_leave_the_approval_and_the_sealed_copy_as_they_were(self):
		name = self.approved()
		before = self.review(name)
		self.assertTrue(self.sealed(name))
		for user in (self.reviewer, self.manager):
			frappe.set_user(user)
			self.assertTrue(simple.product(name)["selling"]["can_stop"])
			page = stop_selling.stop_selling(name, " Loose head ")["selling"]
			self.assertTrue(page["stopped"] and page["can_sell_again"] and page["on"])
			self.assertFalse(page["can_stop"])
			self.assertEqual((page["reason"], page["by"]), ("Loose head", frappe.utils.get_fullname(user)))
			self.assertIn("Loose head", sale_bar(name, self.shop))
			self.assertFalse(self.sealed(name))
			self.assertEqual(self.review(name), before)
			frappe.set_user(user)
			page = stop_selling.sell_again(name, "Mended")["selling"]
			self.assertFalse(page["stopped"] or page["reason"] or page["on"])
			self.assertIsNone(sale_bar(name, self.shop))
			self.assertTrue(self.sealed(name))
			self.assertEqual(self.review(name), before)

	def test_each_press_is_kept_in_the_history_once(self):
		name = self.approved()
		stop_selling.stop_selling(name, "Recall <b>")
		stop_selling.stop_selling(name, "Pressed twice")
		stop_selling.sell_again(name, "Mended")
		notes = frappe.get_all(
			"Comment",
			filters={"reference_doctype": PRODUCT, "reference_name": name, "comment_type": "Comment"},
			fields=["content", "owner"],
			order_by="creation asc",
		)
		self.assertEqual(len(notes), 2)
		self.assertIn("Recall &lt;b&gt;", notes[0].content)
		self.assertIn("Mended", notes[1].content)
		self.assertEqual({note.owner for note in notes}, {self.manager})

	def test_it_needs_a_reason_and_the_right_person(self):
		name = self.approved()
		with self.assertRaises(frappe.ValidationError):
			stop_selling.stop_selling(name, "  ")
		for user in (self.editor, self.viewer):
			frappe.set_user(user)
			selling = simple.product(name)["selling"]
			self.assertFalse(selling["can_stop"] or selling["can_sell_again"])
			for press in (stop_selling.stop_selling, stop_selling.sell_again):
				with self.assertRaises(frappe.PermissionError):
					press(name, "Because")
		self.assertFalse(frappe.db.get_value(PRODUCT, name, "not_sold_online"))

	def test_something_else_wrong_with_the_product_does_not_hold_a_stop_up(self):
		name = self.approved()
		frappe.db.set_value(PRODUCT, name, "brand", "A brand that is gone", update_modified=False)
		frappe.db.delete("PIM Family Attribute", {"parent": "sp_tool"})
		frappe.clear_document_cache("PIM Product Family", "sp_tool")
		frappe.set_user("Administrator")
		with self.assertRaises(frappe.ValidationError):
			frappe.get_doc(PRODUCT, name).save()
		frappe.set_user(self.reviewer)
		self.assertTrue(stop_selling.stop_selling(name, "Recall")["selling"]["stopped"])

	def test_opening_a_stopped_product_shows_no_error_and_nothing_to_make_ready(self):
		name = self.approved()
		self.assertEqual(simple.product(name)["shop_copies"], {"approved": 1, "ready": 1, "why": []})
		stop_selling.stop_selling(name, "Recall")
		frappe.clear_messages()
		listing = frappe.db.get_value("PIM Listing", {"product_model": name}, "name")
		self.assertFalse(snapshot_is_current(latest_snapshot(listing)))
		self.assertEqual(frappe.get_message_log(), [])
		self.assertIsNone(simple.product(name)["shop_copies"])
		self.assertEqual(frappe.get_message_log(), [])

	def test_a_draft_no_shop_has_needs_no_stop_and_a_retired_one_has_no_button(self):
		name = self.filled()
		frappe.set_user(self.manager)
		self.assertFalse(simple.product(name)["selling"]["can_stop"])
		rows = [{"key": "there", "title": "Shop", "label": "The shop has it", "tone": "green", "note": ""}]
		with patch.object(simple, "in_shops", return_value=rows):
			self.assertTrue(simple.product(name)["selling"]["can_stop"])
		frappe.db.set_value(PRODUCT, name, "lifecycle_status", "Discontinued")
		selling = simple.product(name)["selling"]
		self.assertEqual((selling["retired"], selling["can_stop"]), ("Discontinued", False))

	def test_the_page_asks_again_where_it_stands(self):
		name = self.filled()
		rows = [{"key": "off_sale", "title": "Shop"}]
		with patch.object(stop_selling, "in_shops", return_value=rows):
			self.assertEqual(stop_selling.shops_now(name), rows)
