# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""A sheet changes the details of products the PIM already has, when that is asked for.

Without the tick a product the import finds is left as it is, as before. With it, a filled
cell replaces what the PIM holds and an empty cell changes nothing. Everything goes through
the product's own record, so the rules of the form hold: a reviewed product is refused until
it is reopened.
"""

from unittest.mock import patch

import frappe

from cetech_pim.services import long_sheets, product_import
from cetech_pim.services.product_export import family_sheet
from cetech_pim.services.product_import import check_sheet, import_sheet, import_template
from cetech_pim.tests.base import PIMTestCase
from cetech_pim.tests.factories import (
	ensure_measured_uom,
	make_attribute,
	make_category,
	make_family,
	make_group,
	make_localized_content,
	make_model,
	make_option,
	make_user,
)

HEADINGS = [
	"Product name",
	"Brand",
	"Manufacturer model",
	"Category",
	"Title",
	"Short description",
	"Finish",
	"Weight",
	"Weight unit",
	"Grade",
	"Uses",
	"Coats",
]


class TestSheetChanges(PIMTestCase):
	def setUp(self):
		super().setUp()
		self.kg = ensure_measured_uom("SC Kilogram", "Mass")
		self.gram = ensure_measured_uom("SC Gram", "Mass")
		group = make_group("sc_group", "Sheet changes")
		finish = make_attribute("sc_finish", "Finish", group.name, "Text")
		weight = make_attribute(
			"sc_weight",
			"Weight",
			group.name,
			"Measurement",
			allowed_units=[{"uom": self.kg}, {"uom": self.gram}],
		)
		grade = make_attribute("sc_grade", "Grade", group.name, "Select")
		uses = make_attribute("sc_uses", "Uses", group.name, "Multi Select")
		coats = make_attribute("sc_coats", "Coats", group.name, "Integer")
		self.standard = make_option(grade.name, "standard", "Standard")
		self.premium = make_option(grade.name, "premium", "Premium")
		self.inside = make_option(uses.name, "inside", "Inside")
		self.outside = make_option(uses.name, "outside", "Outside")
		self.family = make_family(
			"sc_paint",
			"Sheet change paint",
			[
				{"attribute": finish.name, "sort_order": 10},
				{"attribute": weight.name, "sort_order": 20},
				{"attribute": grade.name, "sort_order": 30},
				{"attribute": uses.name, "sort_order": 40},
				{"attribute": coats.name, "sort_order": 50},
			],
		)
		self.attributes = frappe._dict(finish=finish, weight=weight, grade=grade, uses=uses, coats=coats)
		make_category("sc_walls", "Sheet Wall Paints")
		# A category whose code and name differ in nothing but capitals.
		make_category("sc_primer", "SC Primer")
		make_category("sc_roofs", "Sheet Roof Paints")
		for brand in ("SC Azar", "SC Leyland"):
			if not frappe.db.exists("Brand", brand):
				frappe.get_doc({"doctype": "Brand", "brand": brand}).insert(ignore_permissions=True)
		self.product = make_model(
			"sc_matt",
			"Sheet Matt Paint",
			self.family.name,
			[
				{"attribute": finish.name, "value_text": "Matt"},
				{"attribute": weight.name, "measurement_value": 5, "measurement_uom": self.kg},
				{"attribute": grade.name, "value_option": self.standard.name},
				{"attribute": uses.name, "value_option": self.inside.name},
				{"attribute": coats.name, "value_integer": 2},
			],
			brand="SC Azar",
			manufacturer_model="AZ-100",
			primary_category="sc_walls",
			lifecycle_status="Draft",
		)
		make_localized_content(
			self.product.name, title="Matt paint for walls", short_description="Covers well."
		)
		self.editor = make_user("sc.editor@example.com", "PIM Editor")
		self.reviewer = make_user("sc.reviewer@example.com", "PIM Reviewer")

	def _line(self, **cells):
		by_heading = {
			"name": "Product name",
			"brand": "Brand",
			"model": "Manufacturer model",
			"category": "Category",
			"title": "Title",
			"short": "Short description",
			"finish": "Finish",
			"weight": "Weight",
			"unit": "Weight unit",
			"grade": "Grade",
			"uses": "Uses",
			"coats": "Coats",
		}
		row = [""] * len(HEADINGS)
		for key, value in cells.items():
			row[HEADINGS.index(by_heading[key])] = value
		return row

	def _run(self, rows, save, change=True, user=None):
		frappe.set_user((user or self.editor).name)
		try:
			return product_import._run(self.family.name, rows, save=save, change=change)
		finally:
			frappe.set_user("Administrator")

	def _changed(self):
		return [
			HEADINGS,
			self._line(
				name="Sheet Matt Paint",
				brand="SC Leyland",
				model="LY-200",
				category="Sheet Roof Paints",
				title="Matt paint for roofs",
				short="Covers very well.",
				finish="Silk",
				weight="750",
				unit=self.gram,
				grade="Premium",
				uses="Outside; Inside",
				coats="3",
			),
		]

	def _values(self):
		product = frappe.get_doc("PIM Product Model", self.product.name)
		held = {}
		for row in product.attribute_values:
			held.setdefault(row.attribute, []).append(row)
		return product, held

	# ---------------------------------------------------------------- without the tick

	def test_without_the_tick_a_product_already_in_the_pim_is_left_as_it_is(self):
		result = self._run(self._changed(), save=True, change=False)
		self.assertTrue(result["ok"], result)
		self.assertFalse(result["change"])
		report = result["products"][0]
		self.assertTrue(report["existing"])
		self.assertEqual(report["changes"], [])
		self.assertIn("left as they are", report["message"])
		self.assertEqual(result["counts"]["changed_products"], 0)
		product, held = self._values()
		self.assertEqual((product.brand, product.manufacturer_model), ("SC Azar", "AZ-100"))
		self.assertEqual(held[self.attributes.finish.name][0].value_text, "Matt")

	# ---------------------------------------------------------------- with the tick

	def test_a_check_lists_what_would_change_and_changes_nothing(self):
		before = frappe.db.get_value("PIM Product Model", self.product.name, "modified")
		result = self._run(self._changed(), save=False)
		self.assertTrue(result["ok"], result)
		self.assertTrue(result["change"])
		report = result["products"][0]
		self.assertEqual(report["message"], "Already in the PIM. The import would change:")
		self.assertEqual(
			[(change["label"], change["before"], change["after"]) for change in report["changes"]],
			[
				("Brand", "SC Azar", "SC Leyland"),
				("Manufacturer model", "AZ-100", "LY-200"),
				("Category", "Sheet Wall Paints", "Sheet Roof Paints"),
				("Finish", "Matt", "Silk"),
				("Weight", f"5 {self.kg}", f"750 {self.gram}"),
				("Grade", "Standard", "Premium"),
				("Uses", "Inside", "Outside; Inside"),
				("Coats", "2", "3"),
				("Title", "Matt paint for walls", "Matt paint for roofs"),
				("Short description", "Covers well.", "Covers very well."),
			],
		)
		self.assertEqual(result["counts"]["changed_products"], 1)
		self.assertEqual(result["counts"]["new_products"], 0)
		self.assertEqual(frappe.db.get_value("PIM Product Model", self.product.name, "modified"), before)
		product, held = self._values()
		self.assertEqual(product.brand, "SC Azar")
		self.assertEqual(held[self.attributes.finish.name][0].value_text, "Matt")

	def test_an_import_changes_what_the_sheet_fills_and_keeps_the_rest(self):
		result = self._run(self._changed(), save=True)
		self.assertTrue(result["ok"], result)
		self.assertEqual(result["products"][0]["message"], "Already in the PIM. Changed from the sheet:")
		self.assertEqual(len(result["products"][0]["changes"]), 10)
		product, held = self._values()
		self.assertEqual(
			(product.brand, product.manufacturer_model, product.primary_category, product.product_name),
			("SC Leyland", "LY-200", "sc_roofs", "Sheet Matt Paint"),
		)
		names = self.attributes
		self.assertEqual(held[names.finish.name][0].value_text, "Silk")
		self.assertEqual(
			(held[names.weight.name][0].measurement_value, held[names.weight.name][0].measurement_uom),
			(750, self.gram),
		)
		self.assertEqual(held[names.grade.name][0].value_option, self.premium.name)
		self.assertEqual(
			sorted(row.value_option for row in held[names.uses.name]),
			sorted([self.inside.name, self.outside.name]),
		)
		self.assertEqual(held[names.coats.name][0].value_integer, 3)
		# One value for each specification: the old row is gone, not kept beside the new one.
		self.assertEqual(len(product.attribute_values), 6)
		text = frappe.get_doc("PIM Localized Content", {"product_model": self.product.name})
		self.assertEqual((text.title, text.short_description), ("Matt paint for roofs", "Covers very well."))

		# The same sheet again finds nothing to change and saves nothing.
		modified = product.modified
		again = self._run(self._changed(), save=True)
		self.assertTrue(again["ok"], again)
		self.assertEqual(again["products"][0]["changes"], [])
		self.assertEqual(
			again["products"][0]["message"], "Already in the PIM. The sheet changes none of its details."
		)
		self.assertEqual(again["counts"]["changed_products"], 0)
		self.assertEqual(frappe.db.get_value("PIM Product Model", self.product.name, "modified"), modified)

	def test_an_empty_cell_changes_nothing_so_a_sheet_never_clears_a_value(self):
		# The brand written in other capitals is the same brand, not a change.
		rows = [HEADINGS, self._line(name="Sheet Matt Paint", brand="sc azar", finish="Gloss")]
		result = self._run(rows, save=True)
		self.assertTrue(result["ok"], result)
		self.assertEqual(
			[(change["label"], change["after"]) for change in result["products"][0]["changes"]],
			[("Finish", "Gloss")],
		)
		product, held = self._values()
		self.assertEqual((product.brand, product.manufacturer_model), ("SC Azar", "AZ-100"))
		self.assertEqual(product.primary_category, "sc_walls")
		self.assertEqual(len(product.attribute_values), 5)
		self.assertEqual(held[self.attributes.coats.name][0].value_integer, 2)
		text = frappe.get_doc("PIM Localized Content", {"product_model": self.product.name})
		self.assertEqual(text.title, "Matt paint for walls")

	def test_the_family_s_own_download_goes_back_in_and_changes_nothing(self):
		frappe.set_user(self.editor.name)
		try:
			sheet = family_sheet(self.family.name)
		finally:
			frappe.set_user("Administrator")
		rows = [sheet["headings"], *sheet["rows"]]
		result = self._run(rows, save=True)
		self.assertTrue(result["ok"], result)
		self.assertEqual(result["products"][0]["changes"], [])
		# One cell corrected in that download is the one thing that changes.
		row = list(sheet["rows"][0])
		row[sheet["headings"].index("Coats")] = "4"
		result = self._run([sheet["headings"], row], save=True)
		self.assertEqual(
			[(c["label"], c["before"], c["after"]) for c in result["products"][0]["changes"]],
			[("Coats", "2", "4")],
		)

	def test_a_category_written_in_other_capitals_is_not_a_change(self):
		"""Seen on screen on 25 Nov 2026: "Category: Paint (was Paint)" on an untouched product,
		where the category's code is paint and its name is Paint."""
		frappe.db.set_value("PIM Product Model", self.product.name, "primary_category", "sc_primer")
		for written in ("SC Primer", "sc primer", "SC_PRIMER", "sc_primer"):
			with self.subTest(written=written):
				result = self._run(
					[HEADINGS, self._line(name="Sheet Matt Paint", category=written)], save=True
				)
				self.assertTrue(result["ok"], result)
				self.assertEqual(result["products"][0]["changes"], [])
		self.assertEqual(
			frappe.db.get_value("PIM Product Model", self.product.name, "primary_category"), "sc_primer"
		)

	def test_a_product_without_a_model_number_and_a_product_without_text(self):
		rows = [HEADINGS, self._line(name="Sheet Matt Paint", model="none")]
		result = self._run(rows, save=True)
		self.assertEqual(
			[(c["label"], c["before"], c["after"]) for c in result["products"][0]["changes"]],
			[("Manufacturer model", "AZ-100", "none")],
		)
		product = frappe.get_doc("PIM Product Model", self.product.name)
		self.assertEqual((product.manufacturer_model or "", product.no_manufacturer_model), ("", 1))
		# "none" again is no change; a model number takes the tick off again.
		self.assertEqual(self._run(rows, save=True)["products"][0]["changes"], [])
		self._run([HEADINGS, self._line(name="Sheet Matt Paint", model="AZ-300")], save=True)
		product.reload()
		self.assertEqual((product.manufacturer_model, product.no_manufacturer_model), ("AZ-300", 0))

		bare = make_model("sc_bare", "Sheet Bare Paint", self.family.name, [], lifecycle_status="Draft")
		rows = [HEADINGS, self._line(name="Sheet Bare Paint", short="New words.", coats="1")]
		result = self._run(rows, save=True)
		self.assertTrue(result["ok"], result)
		self.assertEqual(
			[(c["label"], c["before"], c["after"]) for c in result["products"][0]["changes"]],
			[("Coats", "", "1"), ("Title", "", "Sheet Bare Paint"), ("Short description", "", "New words.")],
		)
		text = frappe.get_doc("PIM Localized Content", {"product_model": bare.name})
		self.assertEqual((text.title, text.short_description), ("Sheet Bare Paint", "New words."))

	def test_a_wrong_value_leaves_the_product_out_whole_and_says_why(self):
		rows = [HEADINGS, self._line(name="Sheet Matt Paint", brand="SC Leyland", grade="Luxury")]
		result = self._run(rows, save=True)
		self.assertFalse(result["ok"])
		report = result["products"][0]
		self.assertIn("Luxury is not one of the choices", report["message"])
		self.assertEqual(result["counts"]["changed_products"], 0)
		self.assertEqual(frappe.db.get_value("PIM Product Model", self.product.name, "brand"), "SC Azar")

		rows = [HEADINGS, self._line(name="Sheet Matt Paint", finish="Gloss", category="No Such Category")]
		result = self._run(rows, save=True)
		self.assertFalse(result["ok"])
		self.assertIn("There is no category", result["products"][0]["message"])
		_product, held = self._values()
		self.assertEqual(held[self.attributes.finish.name][0].value_text, "Matt")

	def test_a_reviewed_product_is_refused_until_it_is_reopened_and_the_others_are_changed(self):
		other = make_model(
			"sc_silk",
			"Sheet Silk Paint",
			self.family.name,
			[{"attribute": self.attributes.finish.name, "value_text": "Silk"}],
			lifecycle_status="Draft",
		)
		frappe.db.set_value("PIM Product Model", self.product.name, "editorial_state", "Reviewed")
		rows = [
			HEADINGS,
			self._line(name="Sheet Matt Paint", finish="Gloss"),
			self._line(name="Sheet Silk Paint", finish="Satin"),
		]
		result = self._run(rows, save=True)
		self.assertFalse(result["ok"])
		locked, free = result["products"]
		self.assertFalse(locked["ok"])
		self.assertIn("Reopen this record to Enrichment", locked["message"])
		self.assertEqual(locked["changes"], [])
		self.assertTrue(free["ok"])
		self.assertEqual(result["counts"]["changed_products"], 1)
		_product, held = self._values()
		self.assertEqual(held[self.attributes.finish.name][0].value_text, "Matt")
		self.assertEqual(
			frappe.get_doc("PIM Product Model", other.name).attribute_values[0].value_text, "Satin"
		)
		# A sheet that changes nothing of the reviewed product is not refused for it.
		quiet = self._run([HEADINGS, self._line(name="Sheet Matt Paint", finish="Matt")], save=True)
		self.assertTrue(quiet["ok"], quiet)

	def test_a_reviewed_or_approved_product_keeps_its_text_too(self):
		"""Found on 23 Nov 2026: the text is a record of its own with no lock of its own, so a
		sheet that changed only the title of an approved product went through."""
		bare = make_model("sc_notext", "Sheet Notext Paint", self.family.name, [], lifecycle_status="Draft")
		for state in ("Ready for Review", "Reviewed", "Approved"):
			with self.subTest(state=state):
				frappe.db.set_value("PIM Product Model", self.product.name, "editorial_state", state)
				frappe.db.set_value("PIM Product Model", bare.name, "editorial_state", state)
				rows = [
					HEADINGS,
					self._line(name="Sheet Matt Paint", title="A new title", short="New words."),
					self._line(name="Sheet Notext Paint", title="A first title"),
				]
				for save in (False, True):
					result = self._run(rows, save=save)
					self.assertFalse(result["ok"])
					for report in result["products"]:
						self.assertFalse(report["ok"])
						self.assertIn("Reopen this record to Enrichment", report["message"])
						self.assertEqual(report["changes"], [])
					self.assertEqual(result["counts"]["changed_products"], 0)
				text = frappe.get_doc("PIM Localized Content", {"product_model": self.product.name})
				self.assertEqual(
					(text.title, text.short_description), ("Matt paint for walls", "Covers well.")
				)
				self.assertFalse(frappe.db.exists("PIM Localized Content", {"product_model": bare.name}))
				# The same text as the PIM holds is no change, and no refusal.
				same = [HEADINGS, self._line(name="Sheet Matt Paint", title="Matt paint for walls")]
				self.assertTrue(self._run(same, save=True)["ok"])
		# Reopened, the same sheet goes through.
		frappe.db.set_value("PIM Product Model", self.product.name, "editorial_state", "Enrichment")
		result = self._run([HEADINGS, self._line(name="Sheet Matt Paint", title="A new title")], save=True)
		self.assertTrue(result["ok"], result)
		self.assertEqual(
			frappe.db.get_value("PIM Localized Content", {"product_model": self.product.name}, "title"),
			"A new title",
		)

	def test_the_tick_reaches_the_work_from_the_page_and_a_reviewer_still_cannot_import(self):
		rows = [HEADINGS, self._line(name="Sheet Matt Paint", finish="Gloss")]
		text = "\n".join(",".join(str(cell) for cell in row) for row in rows)
		file_doc = frappe.get_doc(
			{
				"doctype": "File",
				"file_name": "changes.csv",
				"content": text.encode(),
				"is_private": 1,
				"decode": False,
			}
		).insert(ignore_permissions=True)
		frappe.db.set_value("File", file_doc.name, "owner", self.editor.name, update_modified=False)
		url = file_doc.file_url
		frappe.set_user(self.editor.name)
		self.addCleanup(frappe.set_user, "Administrator")
		self.assertEqual(check_sheet(self.family.name, url)["products"][0]["changes"], [])
		checked = check_sheet(self.family.name, url, change="1")
		self.assertEqual([c["label"] for c in checked["products"][0]["changes"]], ["Finish"])
		saved = import_sheet(self.family.name, url, change=1)
		self.assertTrue(saved["saved"])
		self.assertEqual(saved["counts"]["changed_products"], 1)
		frappe.set_user(self.reviewer.name)
		with self.assertRaises(frappe.PermissionError):
			check_sheet(self.family.name, url, change=1)

	def test_a_long_sheet_carries_the_tick_into_the_background(self):
		rows = [HEADINGS, self._line(name="Sheet Matt Paint", finish="Gloss")]
		text = "\n".join(",".join(str(cell) for cell in row) for row in rows)
		file_doc = frappe.get_doc(
			{
				"doctype": "File",
				"file_name": "long.csv",
				"content": text.encode(),
				"is_private": 1,
				"decode": False,
			}
		).insert(ignore_permissions=True)
		frappe.db.set_value("File", file_doc.name, "owner", self.editor.name, update_modified=False)
		# Every sheet counts as long here.
		limit = patch.object(product_import, "LINES_AT_ONCE", 0)
		limit.start()
		self.addCleanup(limit.stop)
		self.addCleanup(frappe.cache.delete_value, long_sheets._last_key(self.editor.name))
		frappe.cache.delete_value(long_sheets._last_key(self.editor.name))
		frappe.set_user(self.editor.name)
		self.addCleanup(frappe.set_user, "Administrator")

		checked = check_sheet(self.family.name, file_doc.file_url, change=1)
		self.assertEqual((checked["state"], checked["change"], checked["saved"]), ("done", True, False))
		self.assertTrue(checked["result"]["change"])
		self.assertEqual(
			[(c["label"], c["before"], c["after"]) for c in checked["result"]["products"][0]["changes"]],
			[("Finish", "Matt", "Gloss")],
		)
		_product, held = self._values()
		self.assertEqual(held[self.attributes.finish.name][0].value_text, "Matt")

		# Without the tick the same long sheet changes nothing.
		plain = import_sheet(self.family.name, file_doc.file_url)
		self.assertEqual((plain["state"], plain["change"]), ("done", False))
		self.assertEqual(plain["result"]["products"][0]["changes"], [])
		_product, held = self._values()
		self.assertEqual(held[self.attributes.finish.name][0].value_text, "Matt")

		saved = import_sheet(self.family.name, file_doc.file_url, change=1)
		self.assertEqual((saved["state"], saved["change"], saved["saved"]), ("done", True, True))
		self.assertEqual(saved["result"]["counts"]["changed_products"], 1)
		_product, held = self._values()
		self.assertEqual(held[self.attributes.finish.name][0].value_text, "Gloss")

	def test_the_notes_of_the_sheet_say_how_a_product_is_changed(self):
		frappe.set_user(self.editor.name)
		self.addCleanup(frappe.set_user, "Administrator")
		notes = " ".join(import_template(self.family.name)["notes"])
		self.assertIn("tick Also change products that are already in the PIM", notes)
		self.assertIn("An empty cell changes nothing", notes)
