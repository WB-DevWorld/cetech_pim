# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""What is used is counted without names, and counting never gets in anybody's way (D67)."""

import json
from unittest import mock

import frappe
from frappe.utils import add_days, getdate, today

from cetech_pim.pim.report.pim_what_is_used.pim_what_is_used import execute
from cetech_pim.services import use_counts
from cetech_pim.tests.base import PIMTestCase
from cetech_pim.tests.factories import make_user

COUNT = use_counts.COUNT


class TestUseCounts(PIMTestCase):
	def setUp(self):
		super().setUp()
		frappe.db.delete(COUNT)
		frappe.cache.delete_keys(use_counts.MARKS)
		self.editor = make_user("use-count-editor@example.com", "PIM Editor").name
		self.manager = make_user("use-count-manager@example.com", "PIM Manager").name
		self.addCleanup(frappe.set_user, "Administrator")

	def use(self, user, *lines):
		frappe.set_user(user)
		self.assertIsNone(use_counts.add(json.dumps(lines)))
		frappe.set_user("Administrator")

	def lines(self):
		return {
			(row.kind, row.what, row.detail or ""): (row.times, row.people)
			for row in frappe.get_all(COUNT, fields=["kind", "what", "detail", "times", "people"])
		}

	def test_uses_are_added_up_and_each_person_counted_once_a_day(self):
		self.use(self.editor, ["Page", "pim-home", "products", 2], ["Button", "pim-home", "Add a product", 1])
		self.use(self.editor, ["Page", "pim-home", "products", 3])
		self.use(self.manager, ["Page", "pim-home", "products", 1])
		self.assertEqual(
			self.lines(),
			{("Page", "pim-home", "products"): (6, 2), ("Button", "pim-home", "Add a product"): (1, 1)},
		)

	def test_no_login_is_kept_anywhere(self):
		self.use(self.editor, ["Page", "pim-home", "", 1])
		row = frappe.db.sql(f"select * from `tab{COUNT}`", as_dict=True)[0]
		self.assertNotIn(self.editor, json.dumps(row, default=str))
		self.assertEqual((row.owner, row.modified_by), ("Administrator", "Administrator"))
		marks = [*frappe.cache.get_keys(use_counts.MARKS)]
		self.assertEqual(len(marks), 2)
		for key in marks:
			held = (
				frappe.cache.execute_command("SMEMBERS", key)
				if frappe.cache.type(key) == b"set"
				else [frappe.cache.get(key)]
			)
			self.assertNotIn(self.editor, str(held))
			self.assertGreater(frappe.cache.ttl(key), 0)

	def test_only_our_own_pages_and_fixed_words_are_kept(self):
		self.use(
			self.editor,
			["Page", "pim-home", "PIM-PM-00001", 1],
			["Page", "user-profile", "", 1],
			["List", "Sales Invoice", "", 1],
			["Form", "PIM Product Model", "PIM-PM-00001", 1],
			["Button", "pim-home", "Kwame Mensah", 1],
			["Switch", "PIM Settings", "voice_notes", 1],
			["Page", "pim-home", "", 0],
			["Page", "pim-home", "", -5],
		)
		self.assertEqual(self.lines(), {})

	def test_what_cannot_be_counted_is_forgotten_quietly(self):
		for sent in ("", "not json", "{}", '[["Page"]]', "[1]", "null"):
			self.assertIsNone(use_counts.add(sent))
		with mock.patch.object(use_counts, "_write", side_effect=frappe.db.OperationalError):
			self.use(self.editor, ["Page", "pim-home", "", 1])
		run = frappe.cache.execute_command

		def no_marks(command, *args, **options):
			if command == "SADD":
				raise ConnectionError
			return run(command, *args, **options)

		with mock.patch.object(frappe.cache, "execute_command", side_effect=no_marks):
			self.use(self.editor, ["Page", "pim-home", "", 1])
		self.assertEqual(self.lines(), {("Page", "pim-home", ""): (1, 0)})

	def test_the_desk_opens_when_the_names_cannot_be_read(self):
		boot = {}
		use_counts.add_to_boot(boot)
		self.assertIn("pim-home", boot["pim_counted_things"]["pages"])
		self.assertIn("PIM AI Answers", boot["pim_counted_things"]["reports"])
		boot = {}
		with mock.patch.object(use_counts, "ours", side_effect=frappe.db.OperationalError):
			use_counts.add_to_boot(boot)
		self.assertEqual(boot, {})

	def test_a_switch_that_is_on_gets_one_line_a_day(self):
		frappe.db.set_single_value("PIM Settings", "voice_notes", 1)
		use_counts.note_switches()
		use_counts.note_switches()
		self.assertEqual(self.lines()[("Switch", "PIM Settings", "voice_notes")], (1, 0))
		rows = {(row["place"], row["what"]): row for row in execute({"kind": "Switch"})[1]}
		self.assertEqual(rows[("PIM Settings", "Voice Notes with Photos")]["now"], "On")
		self.assertEqual(rows[("PIM Settings", "Voice Notes with Photos")]["days"], 1)

	def test_the_report_adds_days_up_and_lists_what_nobody_opened(self):
		self.use(self.editor, ["Report", "PIM Catalogue Health", "", 4], ["Form", "PIM Listing", "", 1])
		use_counts._write(add_days(today(), -1), "Report", "PIM Catalogue Health", "", 2, 2)
		use_counts._write(add_days(today(), -200), "Report", "PIM AI Answers", "", 2, 2)
		since = {"from_date": add_days(today(), -90)}
		rows = {(row["kind"], row["record"]): row for row in execute(since)[1] if row["kind"] != "Switch"}
		health = rows[("Report", "PIM Catalogue Health")]
		self.assertEqual((health["times"], health["people"], health["days"]), (6, 2, 2))
		self.assertEqual(health["last_day"], getdate(today()))
		self.assertEqual(rows[("Report", "PIM AI Answers")]["times"], 0)
		self.assertNotIn(("List", "PIM Listing"), rows)
		self.assertEqual(rows[("List", "PIM Place")]["times"], 0)
		self.assertEqual(rows[("Page", "pim-home")]["times"], 0)
		unused = {row["record"] for row in execute({**since, "not_used": 1, "kind": "Report"})[1]}
		self.assertIn("PIM AI Answers", unused)
		self.assertNotIn("PIM Catalogue Health", unused)

	def test_the_report_is_for_managers(self):
		frappe.set_user(self.editor)
		self.assertRaises(frappe.PermissionError, execute)
		frappe.set_user(self.manager)
		self.assertTrue(execute()[1])
		self.assertFalse(frappe.has_permission(COUNT, "write"))

	def test_old_counts_go_after_a_year(self):
		use_counts._write(add_days(today(), -401), "Page", "pim-home", "", 1, 1)
		use_counts._write(add_days(today(), -399), "Page", "pim-home", "", 1, 1)
		frappe.get_doc({"doctype": COUNT}).clear_old_logs(400)
		self.assertEqual(frappe.get_all(COUNT, pluck="day"), [getdate(add_days(today(), -399))])
