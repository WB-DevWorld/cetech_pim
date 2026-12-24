# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Names of specifications, choices, units and offers in another language (D20), with English as the fallback."""

import frappe

from cetech_pim.api import specification_groups
from cetech_pim.publication.contract import build_publication_contract
from cetech_pim.publication.snapshots import prepare_publication_snapshot, snapshot_is_current
from cetech_pim.services.name_translations import name_in, translated_name
from cetech_pim.tests.base import PIMTestCase, validation_errors
from cetech_pim.tests.factories import make_listing, make_user
from cetech_pim.tests.test_french import FrenchCatalogue

DOCTYPE = "PIM Name Translation"


def name_row(record_type, record_name, text, language="fr"):
	return frappe.get_doc(
		{
			"doctype": DOCTYPE,
			"record_type": record_type,
			"record_name": record_name,
			"language": language,
			"translated_name": text,
		}
	).insert()


class TestNamesInAnotherLanguage(FrenchCatalogue, PIMTestCase):
	def test_a_name_falls_back_to_english_until_it_is_written(self):
		built = self.french_catalogue("nmfall")
		voltage = built.voltage.name
		self.assertEqual(translated_name("PIM Attribute", voltage, "fr"), ("Voltage", True))
		self.assertEqual(translated_name("PIM Attribute", voltage, "en-GH"), ("Voltage", False))
		row = name_row("PIM Attribute", voltage, "  Tension  ")
		self.assertEqual((row.translated_name, row.english_name), ("Tension", "Voltage"))
		self.assertEqual(row.translation_key, f"PIM Attribute|{voltage}|fr")
		self.assertEqual(translated_name("PIM Attribute", voltage, "fr"), ("Tension", False))
		# A listing in fr-FR finds the name written for fr.
		self.assertEqual(name_in("PIM Attribute", voltage, "fr-FR"), "Tension")
		self.assertEqual(name_in("PIM Attribute Option", built.red.name, "fr"), "Red")
		name_row("PIM Attribute Option", built.red.name, "Rouge")
		self.assertEqual(name_in("PIM Attribute Option", built.red.name, "fr"), "Rouge")
		self.assertEqual(name_in("UOM", built.volt, "fr"), "Volt")
		self.assertEqual(name_in("PIM Sellable Offer", built.offer.name, "fr"), "Each")

	def test_what_cannot_be_written(self):
		built = self.french_catalogue("nmbad")
		with self.assertRaises(validation_errors()):
			name_row("PIM Attribute", built.voltage.name, "Voltage", language="en-GH")
		with self.assertRaises(validation_errors()):
			name_row("PIM Attribute", "not-an-attribute", "Tension")
		with self.assertRaises(validation_errors()):
			name_row("PIM Attribute", built.voltage.name, "   ")
		with self.assertRaises(validation_errors()):
			name_row("PIM Product Model", built.model.name, "Pompe")
		name_row("PIM Attribute", built.voltage.name, "Tension")
		with self.assertRaises(validation_errors()) as caught:
			name_row("PIM Attribute", built.voltage.name, "Voltage")
		self.assertIn("already has a name in the language fr: Tension", str(caught.exception))

	def test_who_writes_which_name(self):
		built = self.french_catalogue("nmrole")
		editor, reviewer, manager = self.people("nmrole")
		viewer = make_user("pim.viewer.nmrole@example.com", "PIM Viewer")
		for record_type, record_name in (
			("PIM Attribute", built.voltage.name),
			("PIM Attribute Group", built.voltage.attribute_group),
			("PIM Attribute Option", built.red.name),
			("UOM", built.volt),
		):
			with self.assertRaises(frappe.PermissionError):
				self.as_user(editor.name, name_row, record_type, record_name, "Nom")
			self.as_user(manager.name, name_row, record_type, record_name, "Nom")
		self.as_user(editor.name, name_row, "PIM Sellable Offer", built.offer.name, "À l'unité")
		for user in (reviewer.name, viewer.name):
			with self.assertRaises(frappe.PermissionError):
				self.as_user(
					user, name_row, "PIM Sellable Offer", built.offer.name, "Pièce", language="fr-FR"
				)
			self.assertTrue(frappe.has_permission(DOCTYPE, "read", user=user))

	def test_a_record_deleted_takes_its_names_with_it(self):
		built = self.french_catalogue("nmdel")
		blue = frappe.db.get_value(
			"PIM Attribute Option", {"attribute": built.colour.name, "option_code": "blue"}
		)
		name_row("PIM Attribute Option", blue, "Bleu")
		frappe.delete_doc("PIM Attribute Option", blue)
		self.assertFalse(frappe.db.exists(DOCTYPE, {"record_name": blue}))

	def test_a_shop_is_told_which_group_a_specification_is_in(self):
		"""D50: in the language asked for, and never from the sealed copy."""
		built = self.french_catalogue("nmgroup")
		code, group = built.voltage.attribute_code, built.voltage.attribute_group
		frappe.db.set_value("PIM Attribute Group", group, {"group_name": "Electrical", "sort_order": 30})
		english = {"code": group, "name": "Electrical", "order": 30}
		self.assertEqual(
			specification_groups([code, "not_known"], "en-GH"), {code: english, "not_known": None}
		)
		self.assertEqual(specification_groups([code], "fr")[code], english)
		name_row("PIM Attribute Group", group, "Électricité")
		self.assertEqual(specification_groups([code], "fr-FR")[code]["name"], "Électricité")
		self.assertEqual(specification_groups([code])[code]["name"], "Electrical")
		frappe.db.set_value("PIM Attribute Group", group, "enabled", 0)
		self.assertEqual(specification_groups([code]), {code: None})

	def as_user(self, user, function, *args, **kwargs):
		frappe.set_user(user)
		try:
			return function(*args, **kwargs)
		finally:
			frappe.set_user("Administrator")


class TestTheFrenchSnapshot(FrenchCatalogue, PIMTestCase):
	def test_a_french_listing_carries_french_names_and_says_which_fell_back(self):
		editor, reviewer, manager = self.people("nmsnap")
		built = self.french_catalogue("nmsnap")
		name_row("PIM Attribute", built.voltage.name, "Tension")
		name_row("PIM Attribute Option", built.red.name, "Rouge")
		name_row("PIM Sellable Offer", built.offer.name, "À l'unité")
		self.approve(built.model, editor, reviewer, manager)
		french = self.approve(
			make_listing(built.offer.name, built.surface.name, locale="fr", audiences=["retail"]),
			editor,
			reviewer,
			manager,
		)
		english = self.approve(
			make_listing(built.offer.name, built.surface.name, locale="en-GH", audiences=["retail"]),
			editor,
			reviewer,
			manager,
		)
		payload = build_publication_contract(french.name)
		entries = {row["attribute_code"]: row for row in payload["attributes"]}
		voltage = entries[built.voltage.attribute_code]
		colour = entries[built.colour.attribute_code]
		self.assertEqual(voltage["attribute_name"], "Tension")
		self.assertEqual((voltage["unit"], voltage["unit_name"]), ("Volt", "Volt"))
		self.assertEqual(colour["attribute_name"], "Colour")
		self.assertEqual((colour["option_code"], colour["option_label"]), ("red", "Rouge"))
		self.assertEqual(payload["offer"]["display_label"], "À l'unité")
		self.assertEqual(payload["names"]["language"], "fr")
		self.assertEqual(payload["names"]["fallback_language"], "en-GH")
		self.assertEqual(
			payload["names"]["fell_back"],
			[
				{"kind": "attribute", "code": built.colour.attribute_code, "name": "Colour"},
				{"kind": "unit", "code": "Volt", "name": "Volt"},
			],
		)
		# The same offer in English: the names on the records, and nothing fell back.
		payload_en = build_publication_contract(english.name)
		entries_en = {row["attribute_code"]: row for row in payload_en["attributes"]}
		self.assertEqual(entries_en[built.voltage.attribute_code]["attribute_name"], "Voltage")
		self.assertEqual(entries_en[built.colour.attribute_code]["option_label"], "Red")
		self.assertEqual(entries_en[built.voltage.attribute_code]["unit_name"], "Volt")
		self.assertEqual(payload_en["offer"]["display_label"], "Each")
		self.assertEqual(
			payload_en["names"], {"language": "en-GH", "fallback_language": "en-GH", "fell_back": []}
		)

		sealed = prepare_publication_snapshot(french.name)
		sealed_en = prepare_publication_snapshot(english.name)
		self.assertIn('"attribute_name":"Tension"', sealed.canonical_payload)
		# A unit's French name reaches the next snapshot: the sealed one is out of date, no approval is lost.
		self.as_manager(name_row, "UOM", "Volt", "Volt (V)")
		self.assertFalse(snapshot_is_current(sealed))
		self.assertTrue(snapshot_is_current(sealed_en))
		self.assertEqual(frappe.db.get_value("PIM Listing", french.name, "approval_current"), 1)
		again = build_publication_contract(french.name)
		self.assertEqual(
			{row["attribute_code"]: row for row in again["attributes"]}[built.voltage.attribute_code][
				"unit_name"
			],
			"Volt (V)",
		)
		self.assertEqual([entry["kind"] for entry in again["names"]["fell_back"]], ["attribute"])
		# The offer's French name is shown with the French listing: its approval goes out of date,
		# the English listing's does not.
		offer_name = frappe.get_doc(
			DOCTYPE, {"record_type": "PIM Sellable Offer", "record_name": built.offer.name}
		)
		offer_name.translated_name = "La pièce"
		offer_name.save()
		self.assertEqual(frappe.db.get_value("PIM Listing", french.name, "approval_current"), 0)
		self.assertEqual(frappe.db.get_value("PIM Listing", english.name, "approval_current"), 1)

	def test_the_listing_panel_names_what_stays_in_english_and_a_new_offer_name_says_whom_it_affects(self):
		"""Checker's W27 and W28 (30 Nov 2026), read as staff read them."""
		from cetech_pim.services.form_guidance import read_listing_status

		editor, reviewer, manager = self.people("nmpanel")
		built = self.french_catalogue("nmpanel")
		name_row("PIM Attribute", built.voltage.name, "Tension")
		self.approve(built.model, editor, reviewer, manager)
		french = self.approve(
			make_listing(built.offer.name, built.surface.name, locale="fr", audiences=["retail"]),
			editor,
			reviewer,
			manager,
		)
		english = self.approve(
			make_listing(built.offer.name, built.surface.name, locale="en-GH", audiences=["retail"]),
			editor,
			reviewer,
			manager,
		)
		# W27: the panel, before any snapshot is prepared, as the Editor reads it. Specifications
		# come first, then choices, units and the offer, as the panel names them.
		frappe.set_user(editor.name)
		try:
			left = read_listing_status(french.name)["names_in_english"]
			self.assertEqual(read_listing_status(english.name)["names_in_english"], [])
		finally:
			frappe.set_user("Administrator")
		self.assertEqual(
			left,
			[
				{"kind": "attribute", "name": "Colour"},
				{"kind": "option", "name": "Red"},
				{"kind": "unit", "name": "Volt"},
				{"kind": "offer", "name": "Each"},
			],
		)
		# The snapshot leaves the same names in English.
		payload = build_publication_contract(french.name)
		self.assertEqual(
			sorted((entry["kind"], entry["name"]) for entry in payload["names"]["fell_back"]),
			sorted((row["kind"], row["name"]) for row in left),
		)

		# W28: the Editor's French offer name says which approved listing it put out of date, and who acts.
		# The sentence comes back with the saved record, as Frappe's save hands it to the form
		# (savedocs: save, then run_onload); a fresh load of the record does not carry it.
		from frappe.desk.form.load import run_onload

		frappe.set_user(editor.name)
		try:
			saved = name_row("PIM Sellable Offer", built.offer.name, "À l'unité")
			run_onload(saved)
			said = saved.get("__onload").get("listings_out_of_date")
		finally:
			frappe.set_user("Administrator")
		self.assertEqual(frappe.db.get_value("PIM Listing", french.name, "approval_current"), 0)
		self.assertEqual(frappe.db.get_value("PIM Listing", english.name, "approval_current"), 1)
		title = frappe.db.get_value("PIM Listing", french.name, "listing_title")
		self.assertEqual(
			said,
			f"The approved listing {frappe.utils.escape_html(title)} uses the offer's name in this language, so it was approved, then changed. A PIM Manager reopens it with Actions → Reopen, so that it is reviewed and approved again.",
		)
		fresh = frappe.get_doc(DOCTYPE, saved.name)
		run_onload(fresh)
		self.assertNotIn("listings_out_of_date", fresh.get("__onload"))
		# Changed again while already out of date: nothing more to say.
		fresh.translated_name = "La pièce"
		fresh.save()
		run_onload(fresh)
		self.assertNotIn("listings_out_of_date", fresh.get("__onload"))
		# Several listings at once are counted and named, in the plural.
		from cetech_pim.services.name_translations import listings_out_of_date_message

		self.assertEqual(
			listings_out_of_date_message(["Pump - Each", "Pump <b>Box</b>"]),
			"2 approved listings use the offer's name in this language, so each was approved, then changed: Pump &lt;b&gt;Box&lt;/b&gt;, Pump - Each. A PIM Manager reopens each with Actions → Reopen, so that it is reviewed and approved again.",
		)

	def as_manager(self, function, *args):
		manager = make_user("pim.manager.nmsnap2@example.com", "PIM Manager")
		frappe.set_user(manager.name)
		try:
			return function(*args)
		finally:
			frappe.set_user("Administrator")
