# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""French beside Ghana English: offered for text and listings, never required."""

import frappe
from frappe.model.workflow import apply_workflow

from cetech_pim.publication.contract import build_publication_contract
from cetech_pim.publication.snapshots import prepare_publication_snapshot
from cetech_pim.services import locales
from cetech_pim.tests.base import PIMTestCase, validation_errors
from cetech_pim.tests.factories import (
	make_attribute,
	make_catalogue_complete,
	make_family,
	make_group,
	make_instance,
	make_item,
	make_listing,
	make_localized_content,
	make_model,
	make_offer,
	make_option,
	make_sku,
	make_surface,
	make_system,
	make_user,
)


class FrenchCatalogue:
	"""A product with English and French text, an item, an offer and a sales surface.

	Shared with the tests of translated names. Not a test class itself.
	"""

	def people(self, suffix):
		return (
			make_user(f"pim.editor.{suffix}@example.com", "PIM Editor"),
			make_user(f"pim.reviewer.{suffix}@example.com", "PIM Reviewer"),
			make_user(f"pim.manager.{suffix}@example.com", "PIM Manager"),
		)

	def act(self, doc, action, user):
		frappe.set_user(user)
		try:
			apply_workflow(frappe.get_doc(doc.doctype, doc.name), action)
		finally:
			frappe.set_user("Administrator")
		return frappe.get_doc(doc.doctype, doc.name)

	def approve(self, doc, editor, reviewer, manager):
		current = frappe.get_doc(doc.doctype, doc.name)
		for state, action, user in (
			("Draft", "Begin Enrichment", editor),
			("Enrichment", "Submit for Review", editor),
			("Ready for Review", "Mark Reviewed", reviewer),
			("Reviewed", "Approve", manager),
		):
			if current.editorial_state == state:
				current = self.act(current, action, user.name)
		return current

	def french_catalogue(self, code, french_text=True):
		locales.ensure_french_language()
		group = make_group(f"{code}_group", "French")
		voltage = make_attribute(f"{code}_voltage", "Voltage", group.name, "Measurement")
		colour = make_attribute(f"{code}_colour", "Colour", group.name, "Select")
		red = make_option(colour.name, "red", "Red")
		make_option(colour.name, "blue", "Blue")
		family = make_family(
			f"{code}_family",
			"French",
			[
				{"attribute": voltage.name, "required": 1, "sort_order": 10},
				{"attribute": colour.name, "sort_order": 20},
			],
		)
		volt = _uom("Volt")
		model = make_model(
			code,
			"Silverine water pump",
			family.name,
			[
				{"attribute": voltage.name, "measurement_value": 240, "measurement_uom": volt},
				{"attribute": colour.name, "value_option": red.name},
			],
			manufacturer_model=code.upper(),
		)
		item = make_item(code.upper(), item_name=code)
		sku = make_sku(model.name, item.name)
		offer = make_offer(f"{code}-each", sku.name, "Each", quantity=1)
		make_catalogue_complete(model)
		model.reload()
		french = None
		if french_text:
			french = make_localized_content(
				model.name,
				locale="fr",
				title="Pompe à eau Silverine",
				short_description="Pompe de surface",
				long_description="Une pompe de surface pour la maison.",
				seo_title="Pompe Silverine",
				meta_description="Pompe de surface",
				slug=f"{code}-pompe",
			)
		system = make_system(f"{code}_system", code)
		instance = make_instance(f"{code}_instance", code, system.name, environment="Staging")
		surface = make_surface(f"{code}_surface", code, instance.name, audiences=["retail"])
		return frappe._dict(
			model=frappe.get_doc("PIM Product Model", model.name),
			french=french,
			voltage=voltage,
			colour=colour,
			red=red,
			volt=volt,
			offer=offer,
			sku=sku,
			surface=surface,
		)


def _uom(name):
	if not frappe.db.exists("UOM", name):
		frappe.get_doc({"doctype": "UOM", "uom_name": name}).insert(ignore_permissions=True)
	return name


class TestFrenchIsALanguageOfThePIM(FrenchCatalogue, PIMTestCase):
	def test_french_is_offered_and_english_stays_the_only_required_language(self):
		locales.ensure_french_language()
		self.assertEqual(frappe.db.get_value("Language", "fr", "enabled"), 1)
		self.assertEqual(locales.required_locales(), ("en-GH",))
		self.assertEqual(locales.pim_locales(), ("en-GH", "fr"))
		# Settings seeded again leave the required list as it is.
		locales.ensure_pim_settings()
		self.assertEqual(locales.required_locales(), ("en-GH",))

	def test_french_switched_off_is_switched_on_once(self):
		frappe.db.set_value("Language", "fr", "enabled", 0)
		frappe.db.set_default(locales.FRENCH_DONE_KEY, "")
		self.assertTrue(locales.ensure_french_language())
		self.assertEqual(frappe.db.get_value("Language", "fr", "enabled"), 1)
		# Switched off later on purpose, it stays off at the next migrate.
		frappe.db.set_value("Language", "fr", "enabled", 0)
		self.assertFalse(locales.ensure_french_language())
		self.assertEqual(frappe.db.get_value("Language", "fr", "enabled"), 0)
		frappe.db.set_value("Language", "fr", "enabled", 1)

	def test_a_product_without_french_text_is_still_ready(self):
		built = self.french_catalogue("frnone", french_text=False)
		self.assertEqual(built.model.base_publication_readiness, "Ready")
		self.assertEqual(built.model.completeness_state, "Complete")


class TestFrenchTextThroughApproval(FrenchCatalogue, PIMTestCase):
	def test_french_text_is_reviewed_and_approved_and_reaches_a_french_listing(self):
		editor, reviewer, manager = self.people("frtext")
		built = self.french_catalogue("frtext")
		self.assertEqual(built.model.base_publication_readiness, "Ready")
		product = self.act(built.model, "Begin Enrichment", editor.name)
		product = self.act(product, "Submit for Review", editor.name)
		# While the product is read for review, its French text keeps still, as English does.
		french = frappe.get_doc("PIM Localized Content", built.french.name)
		french.title = "Pompe changée"
		frappe.set_user(editor.name)
		try:
			with self.assertRaises(validation_errors()) as caught:
				french.save()
		finally:
			frappe.set_user("Administrator")
		self.assertIn("its text cannot be changed now", str(caught.exception))
		product = self.act(product, "Mark Reviewed", reviewer.name)
		product = self.act(product, "Approve", manager.name)
		self.assertEqual((product.editorial_state, product.approval_current), ("Approved", 1))

		listing = make_listing(built.offer.name, built.surface.name, locale="fr", audiences=["retail"])
		self.assertEqual(listing.locale, "fr")
		listing = self.approve(listing, editor, reviewer, manager)
		self.assertEqual((listing.editorial_state, listing.approval_current), ("Approved", 1))
		snapshot = prepare_publication_snapshot(listing.name)
		payload = frappe.parse_json(snapshot.canonical_payload)
		self.assertEqual(snapshot.locale, "fr")
		self.assertEqual(payload["target"]["locale"], "fr")
		self.assertEqual(payload["content"]["locale"], "fr")
		self.assertEqual(payload["content"]["title"], "Pompe à eau Silverine")
		self.assertEqual(payload["content"]["slug"], "frtext-pompe")

		# A change to the French text after approval makes the approval out of date, as English does.
		french.reload()
		french.title = "Pompe à eau Silverine 240 V"
		frappe.set_user(editor.name)
		try:
			french.save()
		finally:
			frappe.set_user("Administrator")
		self.assertEqual(frappe.db.get_value("PIM Product Model", product.name, "approval_current"), 0)

	def test_a_french_listing_without_french_text_says_what_is_missing(self):
		editor, reviewer, manager = self.people("frmiss")
		built = self.french_catalogue("frmiss", french_text=False)
		self.approve(built.model, editor, reviewer, manager)
		listing = make_listing(
			built.offer.name, built.surface.name, locale="fr", audiences=["retail"], listing_readiness=None
		)
		with self.assertRaises(validation_errors()) as caught:
			build_publication_contract(listing.name)
		self.assertIn("has no text in that language", str(caught.exception))
