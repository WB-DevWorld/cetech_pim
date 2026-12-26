"""The mark by which the staff page tells that a browser still runs an older script.

The browser works the same mark out in `scriptMark` (pim_home_list.js); the samples here are the
ones `tests/js/test_pim_home_publish.js` holds, so the two stay one formula.
"""

import frappe
from frappe.tests.utils import FrappeTestCase

from cetech_pim.services import page_script, simple


class TestPageScript(FrappeTestCase):
	def test_the_mark_is_the_length_and_two_sums_of_the_script(self):
		self.assertEqual(page_script.mark_of(""), "0.0.0")
		self.assertEqual(page_script.mark_of("abc"), "3.294.590")
		# Counted as a browser counts: a sign outside the first plane is two units.
		self.assertEqual(page_script.mark_of("Step 3 of 4 · “é” 😀"), "20.129966.2463449")
		self.assertEqual(page_script.mark_of("x" * 600), "600.72000.8172360")

	def test_two_letters_that_changed_places_give_another_mark(self):
		self.assertEqual(page_script.mark_of("acb"), "3.294.589")
		self.assertNotEqual(page_script.mark_of("abc"), page_script.mark_of("acb"))

	def test_the_mark_is_of_the_script_the_server_hands_out(self):
		page = frappe.get_doc("Page", page_script.PAGE)
		page.load_assets()
		self.assertTrue(page.script)
		self.assertEqual(page_script.mark(), page_script.mark_of(page.script))
		# Asked twice, it is worked out once and stays the same.
		self.assertEqual(page_script.mark(), page_script.mark())

	def test_my_work_carries_the_mark(self):
		self.assertEqual(simple.home()["page_mark"], page_script.mark())
