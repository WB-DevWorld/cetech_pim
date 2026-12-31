# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Two people, or a person and a background job, at the same record at the same moment."""

import inspect
from unittest.mock import patch

import frappe

from cetech_pim.services import ready_for_shops, simple
from cetech_pim.services.same_moment import TRIES, back_to, done_afresh
from cetech_pim.tests.base import PIMTestCase

CLASH = frappe.QueryDeadlockError("Record has changed since last read in table 'tabPIM Product Model'")


class TestAtTheSameMoment(PIMTestCase):
	def setUp(self):
		super().setUp()
		self.calls = []
		self.undone = []
		rollback = patch.object(
			frappe.db, "rollback", side_effect=lambda **kwargs: self.undone.append(kwargs.get("save_point"))
		)
		rollback.start()
		self.addCleanup(rollback.stop)

	def press(self, clashes):
		"""A press of the page that meets somebody else ``clashes`` times."""

		def pressed(name, boxes=None):
			self.calls.append(dict(boxes))
			boxes.clear()
			if len(self.calls) <= clashes:
				raise CLASH
			return name

		return done_afresh(pressed)

	def as_a_request(self, press, *args):
		inner = inspect.unwrap(press)
		cmd = f"{inner.__module__}.{inner.__qualname__}"
		had = frappe.local.form_dict
		frappe.local.form_dict = frappe._dict(cmd=cmd)
		frappe.local.request = frappe._dict(method="POST")
		try:
			return press(*args)
		finally:
			frappe.local.form_dict = had
			del frappe.local.request

	def test_a_press_that_met_somebody_else_is_done_again_with_what_the_page_sent(self):
		self.assertEqual(self.as_a_request(self.press(1), "Drill", {"name": "New"}), "Drill")
		self.assertEqual(self.calls, [{"name": "New"}, {"name": "New"}])
		self.assertEqual(self.undone, [None])

	def test_one_that_meets_somebody_each_time_says_so_and_that_nothing_was_changed(self):
		with self.assertRaisesRegex(frappe.ValidationError, "nothing was changed. Press it once more"):
			self.as_a_request(self.press(TRIES), "Drill", {"name": "New"})
		self.assertEqual(len(self.calls), TRIES)

	def test_a_script_hears_of_the_clash_because_its_own_work_is_gone_too(self):
		with self.assertRaises(frappe.QueryDeadlockError):
			self.press(1)("Drill", {"name": "New"})
		self.assertEqual((len(self.calls), self.undone), (1, []))

	def test_nobody_goes_back_to_a_savepoint_that_the_database_took_away(self):
		with self.assertRaises(frappe.QueryDeadlockError):
			back_to("a_point", CLASH)
		self.assertEqual(self.undone, [])
		back_to("a_point", ValueError("another fault"))
		self.assertEqual(self.undone, ["a_point"])

	def test_an_approval_whose_sealing_clashed_is_not_called_approved(self):
		"""The database undid the approval as well. Before, the page got a second error that hid the first."""
		with (
			patch.object(ready_for_shops, "separate_step", return_value=False),
			patch.object(ready_for_shops, "seal", side_effect=CLASH),
			self.assertRaises(frappe.QueryDeadlockError),
		):
			ready_for_shops.seal_after_approval(["a listing"])
		self.assertEqual(self.undone, [])

	def test_every_press_of_the_products_page_that_passes_it_on_is_done_afresh(self):
		for name in ("save", "send_for_check", "pass_product", "send_back", "make_ready_for_shops"):
			press = getattr(simple, name)
			self.assertTrue(hasattr(press, "__wrapped__"), name)
			# The page is still answered: Frappe looks for the very function that stands in the module.
			self.assertIn(press, frappe.whitelisted, name)
