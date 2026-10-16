# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

import frappe

from cetech_pim.services.completeness import evaluate_completeness
from cetech_pim.tests.base import PIMTestCase
from cetech_pim.tests.factories import (
	ensure_language,
	make_application,
	make_attribute,
	make_category,
	make_family,
	make_group,
	make_localized_content,
	make_model,
)


class TestPIMLocalizedContent(PIMTestCase):
	def test_primary_locale_content_completeness_and_optional_translation(self):
		model = self._model("silverine_surface", "Silverine Surface Water Pump")
		pumps = make_category("content_pumps", "Water Pumps", is_group=1)
		surface = make_category("content_surface", "Surface Pumps", parent=pumps.name)
		for code, label in (
			("content_transfer", "Water Transfer"),
			("content_agriculture", "Agriculture"),
			("content_construction", "Construction"),
		):
			application = make_application(code, label)
			model.append("applications", {"application": application.name})
		model.primary_category = surface.name
		model.manufacturer_model = "SIL-SURFACE"
		model.save()
		self.assertTrue(self._open(model.name, "missing_localized_title", "en-GH:title"))
		self.assertFalse(self._open(model.name, "missing_seo_title", "en-GH:seo_title"))

		content = make_localized_content(
			model.name,
			title="Silverine Surface Water Pump",
			short_description="Surface pump for farms and sites.",
			long_description="<p>Moves clean water from a surface source.</p>",
			applications_text="Ideal for farms, irrigation systems and general water-transfer applications.",
			slug="Silverine Surface Pump",
			benefits=[
				{"benefit_text": "Moves water over distance", "sort_order": 1},
				{"benefit_text": "Suitable for irrigation", "sort_order": 2},
			],
		)
		self.assertEqual(content.name, "silverine_surface-en-GH")
		self.assertEqual(content.slug, "silverine-surface-pump")
		self.assertEqual(len(content.benefits), 2)
		self.assertNotEqual(content.title, "")
		model.reload()
		self.assertTrue(self._open(model.name, "missing_seo_title", "en-GH:seo_title"))
		self.assertEqual(self._issue(model.name, "missing_seo_title", "en-GH:seo_title").blocks_readiness, 0)
		self.assertEqual(model.base_publication_readiness, "Ready")
		content_score = evaluate_completeness(model).dimension("Content")
		self.assertAlmostEqual(content_score.score, 100.0, places=2)

		ensure_language("fr", "French")
		french = make_localized_content(model.name, locale="fr", title="", slug="pompe-de-surface")
		self.assertEqual(french.locale, "fr")
		model.reload()
		self.assertEqual(model.base_publication_readiness, "Ready")
		self.assertFalse(self._open(model.name, "missing_localized_title", "fr:title"))

		long_title = "S" * 300
		content.reload()
		content.seo_title = long_title
		content.meta_description = "M" * 300
		content.title = "Renamed customer title"
		content.save()
		content.reload()
		self.assertEqual(content.seo_title, long_title)
		self.assertEqual(len(content.meta_description), 300)
		self.assertEqual(content.slug, "silverine-surface-pump")
		model.reload()
		self.assertFalse(self._open(model.name, "missing_seo_title", "en-GH:seo_title"))
		self.assertFalse(self._open(model.name, "missing_meta_description", "en-GH:meta_description"))

	def test_locale_slug_and_content_issue_lifecycle(self):
		first = self._classified("slug_one", "Slug One")
		second = self._classified("slug_two", "Slug Two")
		make_localized_content(
			first.name,
			title="Slug One",
			short_description="Short",
			long_description="Long",
			slug="shared-slug",
		)
		with self.assertRaises((frappe.ValidationError, frappe.DuplicateEntryError)):
			make_localized_content(
				first.name,
				title="Again",
				short_description="Short",
				long_description="Long",
				slug="other-slug",
			)
		with self.assertRaises(frappe.ValidationError):
			make_localized_content(
				second.name,
				title="Slug Two",
				short_description="Short",
				long_description="Long",
				slug="Shared Slug",
			)
		ensure_language("fr-FR", "French (France)")
		other_locale = make_localized_content(
			second.name,
			locale="fr-FR",
			title="Slug Two",
			short_description="Court",
			long_description="Long",
			slug="shared-slug",
		)
		self.assertEqual(other_locale.slug, "shared-slug")
		with self.assertRaises(frappe.ValidationError):
			make_localized_content(second.name, locale="not a locale", title="Bad")
		disabled = ensure_language("zz-ZZ", "Disabled Test Locale", enabled=0)
		with self.assertRaises(frappe.ValidationError):
			make_localized_content(second.name, locale=disabled, title="German")
		with self.assertRaises(frappe.ValidationError):
			make_localized_content(second.name, title="Bad slug", slug="###")

		sparse = make_localized_content(second.name, title="Slug Two", short_description="Short")
		issue_name = self._issue(second.name, "missing_long_description", "en-GH:long_description").name
		sparse.save()
		self.assertEqual(
			frappe.db.get_value("PIM Quality Issue", issue_name, "status"),
			"Open",
		)
		sparse.long_description = "Now complete"
		sparse.save()
		self.assertEqual(frappe.db.get_value("PIM Quality Issue", issue_name, "status"), "Resolved")
		sparse.long_description = ""
		sparse.save()
		reopened = frappe.get_doc("PIM Quality Issue", issue_name)
		self.assertEqual(reopened.status, "Open")
		self.assertEqual(reopened.finding_key, "en-GH:long_description")

	def test_adding_a_required_locale_changes_only_completeness_policy(self):
		model = self._classified("required_locale", "Required Locale Pump")
		make_localized_content(
			model.name,
			title="Required Locale Pump",
			short_description="Short",
			long_description="Long",
			seo_title="Required Locale Pump",
			meta_description="Meta",
			slug="required-locale-pump",
		)
		model.reload()
		self.assertEqual(model.completeness_state, "Complete")
		ensure_language("fr", "French")
		settings = frappe.get_doc("PIM Settings")
		settings.append("required_locales", {"locale": "fr"})
		settings.save()
		model.reload()
		self.assertEqual(model.completeness_state, "Incomplete")
		self.assertTrue(self._open(model.name, "missing_localized_title", "fr:title"))
		self.assertEqual(model.base_publication_readiness, "Not Ready")
		settings = frappe.get_doc("PIM Settings")
		for row in list(settings.required_locales):
			if row.locale != "en-GH":
				settings.remove(row)
		settings.save()
		model.reload()
		self.assertEqual(model.completeness_state, "Complete")
		self.assertEqual(model.base_publication_readiness, "Ready")

	def test_content_refresh_does_not_touch_another_product_or_erp(self):
		first = self._classified("content_refresh", "Content Refresh")
		second = self._classified("content_other", "Content Other")
		before_other = frappe.db.get_value("PIM Product Model", second.name, "last_quality_evaluation")
		item_groups = frappe.db.count("Item Group")
		stock_ledger = frappe.db.count("Stock Ledger Entry")
		content = make_localized_content(
			first.name,
			title="Content Refresh",
			short_description="Short",
			long_description="Long",
		)
		self.assertNotEqual(
			frappe.db.get_value("PIM Product Model", first.name, "last_quality_evaluation"),
			None,
		)
		self.assertEqual(
			frappe.db.get_value("PIM Product Model", second.name, "last_quality_evaluation"),
			before_other,
		)
		self.assertEqual(frappe.db.count("Item Group"), item_groups)
		self.assertEqual(frappe.db.count("Stock Ledger Entry"), stock_ledger)
		content.short_description = "Revised short"
		content.save()
		self.assertEqual(
			frappe.db.get_value("PIM Product Model", second.name, "last_quality_evaluation"),
			before_other,
		)

	def test_rotary_hammer_uses_category_path_not_a_second_taxonomy(self):
		power = make_category("hammer_power", "Power Tools", is_group=1)
		cordless = make_category("hammer_cordless", "Cordless Power Tools", parent=power.name, is_group=1)
		hammers = make_category("hammer_rotary", "Cordless Rotary Hammers", parent=cordless.name)
		model = self._model("ingco_crhli222085", "INGCO CRHLI222085")
		for code, label in (
			("hammer_construction", "Construction"),
			("hammer_masonry", "Masonry"),
			("hammer_installation", "Installation"),
		):
			model.append("applications", {"application": make_application(code, label).name})
		model.primary_category = hammers.name
		model.save()
		self.assertEqual(
			[hammers.parent_pim_category, cordless.parent_pim_category],
			[cordless.name, power.name],
		)
		self.assertEqual(len(model.applications), 3)
		self.assertFalse(frappe.db.exists("Item Group", "Cordless Rotary Hammers"))

	def _classified(self, code, product_name):
		model = self._model(code, product_name)
		category = make_category(f"{code}_cat", product_name)
		model.primary_category = category.name
		model.manufacturer_model = code.upper()
		model.save()
		return model

	def _model(self, code, product_name):
		group = make_group(f"{code}_group", "Content")
		note = make_attribute(f"{code}_note", "Note", group.name, "Text")
		family = make_family(f"{code}_family", "Content Family", [{"attribute": note.name}])
		return make_model(
			code, product_name, family.name, [{"attribute": note.name, "value_text": "Standard"}]
		)

	def _open(self, product, rule, finding_key):
		return bool(self._issue(product, rule, finding_key))

	def _issue(self, product, rule, finding_key):
		name = frappe.db.get_value(
			"PIM Quality Issue",
			{
				"entity_name": product,
				"quality_rule": rule,
				"finding_key": finding_key,
				"status": "Open",
			},
			"name",
		)
		return frappe.get_doc("PIM Quality Issue", name) if name else None
