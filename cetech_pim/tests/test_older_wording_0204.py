# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Older wording noted for the next change of those forms (readiness note of 5 Dec 2026, item 10).

- The product text's box was labelled Slug, web jargon; its line and its messages already said
  web path. It is Web Path now, and the message for a web path that is taken says so too.
- The runs list and a run's page showed the login of the person who started it, where staff read
  names. They show the name now; the login stays behind it.
"""

import frappe

from cetech_pim.pim.doctype.pim_ai_run.pim_ai_run import WRITER_FLAG
from cetech_pim.tests.base import PIMTestCase
from cetech_pim.tests.factories import make_family, make_localized_content, make_model, make_user


class TestTheTextSaysWebPath(PIMTestCase):
	def test_the_box_is_web_path_and_names_no_store(self):
		meta = frappe.get_meta("PIM Localized Content")
		slug = meta.get_field("slug")
		self.assertEqual(slug.label, "Web Path")
		self.assertIn("The web path for this product in this language", slug.description)
		self.assertNotIn("WooCommerce", slug.description)
		product = meta.get_field("product_model").description
		self.assertEqual(
			product,
			"The product this text belongs to. The product keeps its own name; this title is what customers read.",
		)
		# One word for one thing (rule 12): a place to sell is a sales surface, not a "channel".
		self.assertEqual(
			meta.get_field("locale").description,
			"The language of this text, such as en-GH or fr. It says nothing about where the product is sold.",
		)

	def test_a_web_path_that_is_taken_is_called_a_web_path(self):
		family = make_family("ow_family", "Older Wording", [])
		first = make_model("ow_first", "Older Wording Pump", family.name)
		second = make_model("ow_second", "Older Wording Hose", family.name)
		make_localized_content(first.name, title="Pump", slug="garden-pump")
		with self.assertRaises(frappe.ValidationError) as refused:
			make_localized_content(second.name, title="Hose", slug="garden-pump")
		message = str(refused.exception)
		self.assertIn(
			"The web path garden-pump is already used in the language en-GH. Give this text another web path.",
			message,
		)
		self.assertNotRegex(message, r"(?i)slug")


class TestRunsShowNames(PIMTestCase):
	def setUp(self):
		super().setUp()
		self.editor = make_user("ow.editor@example.com", "PIM Editor")
		self.editor.first_name = "Ama"
		self.editor.last_name = "Mensah"
		self.editor.save(ignore_permissions=True)
		# Frappe keeps each full name it has read for the rest of the request (frappe.utils.get_fullname);
		# in a test run that is the whole run, so the name it read before the rename is dropped.
		getattr(frappe.local, "fullnames", {}).pop(self.editor.name, None)

	def _run(self, **values):
		run = frappe.get_doc(
			{
				"doctype": "PIM AI Run",
				"status": "Finished",
				"started_by": self.editor.name,
				"started_on": frappe.utils.now_datetime(),
				"product_count": 0,
				**values,
			}
		)
		run.flags[WRITER_FLAG] = True
		return run.insert(ignore_permissions=True)

	def test_a_run_keeps_the_name_of_who_started_it(self):
		run = self._run()
		self.assertEqual(run.started_by, self.editor.name)
		self.assertEqual(run.started_by_name, "Ama Mensah")

	def test_the_list_and_the_page_show_the_name_not_the_login(self):
		meta = frappe.get_meta("PIM AI Run")
		name = meta.get_field("started_by_name")
		self.assertEqual((name.label, name.fieldtype), ("Started By", "Data"))
		self.assertTrue(name.in_list_view and name.in_standard_filter and name.read_only)
		login = meta.get_field("started_by")
		self.assertTrue(login.hidden)
		self.assertFalse(login.in_list_view or login.in_standard_filter)
		order = [field.fieldname for field in meta.fields]
		self.assertEqual(order.index("started_by_name"), order.index("started_by") + 1)

	def test_the_runs_made_before_get_the_name(self):
		from cetech_pim.patches.v0_20 import run_started_by_name

		run = self._run()
		frappe.db.set_value("PIM AI Run", run.name, "started_by_name", None, update_modified=False)
		modified = frappe.db.get_value("PIM AI Run", run.name, "modified")
		run_started_by_name.execute()
		self.assertEqual(frappe.db.get_value("PIM AI Run", run.name, "started_by_name"), "Ama Mensah")
		self.assertEqual(frappe.db.get_value("PIM AI Run", run.name, "modified"), modified)
		# Again: nothing changes.
		run_started_by_name.execute()
		self.assertEqual(frappe.db.get_value("PIM AI Run", run.name, "started_by_name"), "Ama Mensah")
