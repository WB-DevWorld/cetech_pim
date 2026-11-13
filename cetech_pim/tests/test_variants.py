# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Variant values live on each SKU, not on the product.

Two example products are used throughout: a paint that comes in a volume and
a colour, and a screw that comes in a length and a diameter.
"""

from unittest.mock import patch

import frappe

from cetech_pim.services.attributes import format_measurement, format_number, unit_text
from cetech_pim.services.completeness import evaluate_completeness
from cetech_pim.services.form_guidance import family_attribute_query, read_specification_guidance
from cetech_pim.services.quality_presentation import destination_for
from cetech_pim.services.variants import (
	family_variant_dimensions,
	read_variant_dimensions,
	variant_dimension_query,
)
from cetech_pim.tests.base import PIMTestCase
from cetech_pim.tests.factories import (
	ensure_measured_uom,
	make_attribute,
	make_catalogue_complete,
	make_family,
	make_group,
	make_item,
	make_model,
	make_option,
	make_sku,
	make_user,
)


class TestVariants(PIMTestCase):
	def setUp(self):
		super().setUp()
		self.litre = ensure_measured_uom("PIM Test Litre", "Volume")
		frappe.db.set_value("UOM", self.litre, "symbol", "L")
		self.millimetre = ensure_measured_uom("PIM Test Millimetre", "Length")
		group = make_group("var_group", "Variants")
		self.volume = make_attribute("var_volume", "Volume", group.name, "Measurement")
		self.colour = make_attribute("var_colour", "Colour", group.name, "Select")
		self.finish = make_attribute("var_finish", "Finish", group.name, "Text")
		self.cream = make_option(self.colour.name, "cream", "Cream")
		self.grey = make_option(self.colour.name, "grey", "Grey")
		self.paint_family = make_family(
			"var_paint",
			"Variant Paint",
			[
				{"attribute": self.volume.name, "required": 1, "variant_dimension": 1, "sort_order": 10},
				{"attribute": self.colour.name, "required": 1, "variant_dimension": 1, "sort_order": 20},
				{"attribute": self.finish.name, "required": 1, "sort_order": 30},
			],
		)
		self.paint = make_model(
			"var_paint_model",
			"Variant Paint",
			self.paint_family.name,
			[{"attribute": self.finish.name, "value_text": "Matt"}],
			manufacturer_model="VP-1",
		)

	def _paint_sku(self, code, volume, colour, **kwargs):
		item = make_item(code, item_name=code)
		rows = []
		if volume is not None:
			rows.append(
				{"attribute": self.volume.name, "measurement_value": volume, "measurement_uom": self.litre}
			)
		if colour is not None:
			rows.append({"attribute": self.colour.name, "value_option": colour.name})
		return make_sku(self.paint.name, item.name, variant_values=rows, **kwargs)

	# ---- entering values

	def test_label_is_written_from_the_values_in_the_family_order(self):
		# Rows given colour first: the label still follows the family, volume then colour.
		item = make_item("VAR-4-CREAM")
		sku = make_sku(
			self.paint.name,
			item.name,
			variant_label="typed by hand",
			variant_values=[
				{"attribute": self.colour.name, "value_option": self.cream.name},
				{"attribute": self.volume.name, "measurement_value": 4, "measurement_uom": self.litre},
			],
		)
		self.assertEqual(sku.variant_label, "4 L / Cream")
		self.assertEqual(len(sku.variant_key), 64)
		self.assertEqual(
			sorted(row.display_value for row in sku.variant_values),
			["4 L", "Cream"],
		)

	def test_units_read_as_the_symbol_when_erpnext_has_one(self):
		self.assertEqual(unit_text(self.litre), "L")
		self.assertEqual(unit_text(self.millimetre), self.millimetre)
		self.assertEqual(format_measurement(4.0, self.litre), "4 L")
		self.assertEqual(format_measurement(4.5, self.litre), "4.5 L")
		self.assertEqual(format_measurement(70, self.millimetre), f"70 {self.millimetre}")
		self.assertEqual(format_number(0.25), "0.25")
		self.assertEqual(format_number(None), "")

	def test_gaps_are_allowed_and_each_combination_is_its_own_item(self):
		"""Four of six size and colour combinations, as on the real safety overall."""
		big = self._paint_sku("VAR-10-CREAM", 10, self.cream)
		made = [
			self._paint_sku("VAR-4-CREAM", 4, self.cream),
			self._paint_sku("VAR-4-GREY", 4, self.grey),
			big,
			self._paint_sku("VAR-20-GREY", 20, self.grey),
		]
		self.assertEqual(
			[sku.variant_label for sku in made],
			["4 L / Cream", "4 L / Grey", "10 L / Cream", "20 L / Grey"],
		)
		self.assertEqual(len({sku.variant_key for sku in made}), 4)

	def test_the_same_combination_twice_is_refused_in_words_staff_can_act_on(self):
		first = self._paint_sku("VAR-DUP-1", 4, self.cream)
		with self.assertRaises(frappe.ValidationError) as caught:
			self._paint_sku("VAR-DUP-2", 4.0, self.cream)
		message = str(caught.exception)
		self.assertIn(first.name, message)
		self.assertIn("VAR-DUP-1", message)
		self.assertIn("4 L / Cream", message)
		self.assertIn("cannot have the same variant values", message)
		self.assertIn("another variant dimension", message)
		self.assertEqual(frappe.db.count("PIM SKU", {"product_model": self.paint.name}), 1)
		# A disabled item does not hold the combination, so a replacement can take it.
		first.enabled = 0
		first.save()
		self.assertIsNone(frappe.db.get_value("PIM SKU", first.name, "variant_key"))
		replacement = self._paint_sku("VAR-DUP-3", 4, self.cream)
		self.assertEqual(replacement.variant_label, "4 L / Cream")
		# Switching the first one back on would repeat the combination.
		first.enabled = 1
		with self.assertRaises(frappe.ValidationError):
			first.save()

	def test_the_database_refuses_a_repeated_combination_when_two_saves_race(self):
		self._paint_sku("VAR-RACE-1", 10, self.grey)
		with patch("cetech_pim.services.variants._reject_repeated_combination", lambda doc: None):
			with self.assertRaises(frappe.ValidationError) as caught:
				self._paint_sku("VAR-RACE-2", 10, self.grey)
		self.assertIn("same variant values", str(caught.exception))
		self.assertEqual(frappe.db.count("PIM SKU", {"product_model": self.paint.name, "enabled": 1}), 1)

	def test_the_same_values_on_another_product_are_fine(self):
		other = make_model("var_paint_other", "Other Paint", self.paint_family.name, [])
		self._paint_sku("VAR-SAME-1", 4, self.cream)
		item = make_item("VAR-SAME-2")
		sku = make_sku(
			other.name,
			item.name,
			variant_values=[
				{"attribute": self.volume.name, "measurement_value": 4, "measurement_uom": self.litre},
				{"attribute": self.colour.name, "value_option": self.cream.name},
			],
		)
		self.assertEqual(sku.variant_label, "4 L / Cream")

	def test_only_the_family_variant_dimensions_can_be_entered_once_each(self):
		item = make_item("VAR-BAD-1")
		with self.assertRaises(frappe.ValidationError) as caught:
			make_sku(
				self.paint.name,
				item.name,
				variant_values=[{"attribute": self.finish.name, "value_text": "Matt"}],
			)
		self.assertIn("not a variant dimension", str(caught.exception))
		with self.assertRaises(frappe.ValidationError) as caught:
			make_sku(
				self.paint.name,
				item.name,
				variant_values=[
					{"attribute": self.colour.name, "value_option": self.cream.name},
					{"attribute": self.colour.name, "value_option": self.grey.name},
				],
			)
		self.assertIn("entered twice", str(caught.exception))
		with self.assertRaises(frappe.ValidationError):
			make_sku(self.paint.name, item.name, variant_values=[{"attribute": self.volume.name}])
		# A typed value in the wrong box for the attribute's type is refused, as on a product.
		with self.assertRaises(frappe.ValidationError):
			make_sku(
				self.paint.name,
				item.name,
				variant_values=[{"attribute": self.volume.name, "value_text": "4 L"}],
			)

	def test_a_typed_label_is_kept_where_there_are_no_values(self):
		item = make_item("VAR-LEGACY-1")
		sku = make_sku(self.paint.name, item.name, variant_label="Old free text")
		self.assertEqual(sku.variant_label, "Old free text")
		self.assertIsNone(sku.variant_key)
		second = make_sku(self.paint.name, make_item("VAR-LEGACY-2").name, variant_label="Old free text")
		self.assertIsNone(second.variant_key)

	def test_length_and_diameter_product(self):
		group = make_group("var_screw_group", "Screw")
		length = make_attribute("var_length", "Length", group.name, "Measurement")
		diameter = make_attribute("var_diameter", "Diameter", group.name, "Measurement")
		family = make_family(
			"var_screws",
			"Variant Screws",
			[
				{"attribute": diameter.name, "required": 1, "variant_dimension": 1, "sort_order": 10},
				{"attribute": length.name, "required": 1, "variant_dimension": 1, "sort_order": 20},
			],
		)
		model = make_model("var_screw_model", "Variant Screw", family.name, [])
		labels = []
		for code, wide, long in (("VAR-S-4-70", 4, 70), ("VAR-S-4-50", 4, 50), ("VAR-S-5-50", 5.2, 50)):
			sku = make_sku(
				model.name,
				make_item(code).name,
				variant_values=[
					{"attribute": length.name, "measurement_value": long, "measurement_uom": self.millimetre},
					{
						"attribute": diameter.name,
						"measurement_value": wide,
						"measurement_uom": self.millimetre,
					},
				],
			)
			labels.append(sku.variant_label)
		unit = self.millimetre
		self.assertEqual(
			labels,
			[f"4 {unit} / 70 {unit}", f"4 {unit} / 50 {unit}", f"5.2 {unit} / 50 {unit}"],
		)
		with self.assertRaises(frappe.ValidationError):
			make_sku(
				model.name,
				make_item("VAR-S-DUP").name,
				variant_values=[
					{"attribute": length.name, "measurement_value": 50.0, "measurement_uom": self.millimetre},
					{
						"attribute": diameter.name,
						"measurement_value": 4.0,
						"measurement_uom": self.millimetre,
					},
				],
			)

	# ---- what the product is asked for

	def test_the_product_is_not_asked_for_values_that_differ_by_item(self):
		technical = evaluate_completeness(self.paint).dimension("Technical")
		# Finish is answered on the product. Volume and Colour wait for a SKU.
		self.assertEqual(technical.missing, ("Volume", "Colour"))
		reasons = {
			row.key: row.missing_reason for row in evaluate_completeness(self.paint).missing_requirements
		}
		self.assertIn("no enabled SKU yet", reasons[self.volume.name])

		guidance = read_specification_guidance(self.paint_family.name, [])
		self.assertEqual([row["attribute"] for row in guidance["missing"]], [self.finish.name])
		self.assertEqual(guidance["variant_dimensions"], ["Volume", "Colour"])
		offered = [
			row[0]
			for row in family_attribute_query(
				"PIM Attribute", "", "name", 0, 20, {"product_family": self.paint_family.name}
			)
		]
		self.assertEqual(offered, [self.finish.name])

	def test_a_value_on_the_product_does_not_answer_for_the_items(self):
		self.paint.append(
			"attribute_values",
			{"attribute": self.volume.name, "measurement_value": 4, "measurement_uom": self.litre},
		)
		self.paint.save()
		self.assertIn("Volume", evaluate_completeness(self.paint).dimension("Technical").missing)

	def test_every_enabled_sku_must_hold_each_required_dimension(self):
		full = self._paint_sku("VAR-REQ-1", 4, self.cream)
		half = self._paint_sku("VAR-REQ-2", 10, None)
		self.paint.reload()
		result = evaluate_completeness(self.paint)
		self.assertEqual(result.dimension("Technical").missing, ("Colour",))
		reason = {row.key: row for row in result.missing_requirements}[self.colour.name]
		self.assertIn(half.name, reason.missing_reason)
		self.assertNotIn(full.name, reason.missing_reason)
		self.assertEqual(reason.fieldname, "variant_values")
		issue = frappe.db.get_value(
			"PIM Quality Issue",
			{
				"entity_name": self.paint.name,
				"quality_rule": "required_family_attribute_missing",
				"finding_key": self.colour.name,
				"status": "Open",
			},
			["fieldname", "message", "blocks_readiness"],
			as_dict=True,
		)
		self.assertEqual(issue.fieldname, "variant_values")
		self.assertEqual(issue.blocks_readiness, 1)
		self.assertIn(half.name, issue.message)

		half.append("variant_values", {"attribute": self.colour.name, "value_option": self.grey.name})
		half.save()
		self.paint.reload()
		self.assertEqual(evaluate_completeness(self.paint).dimension("Technical").missing, ())
		self.assertFalse(
			frappe.db.exists(
				"PIM Quality Issue",
				{
					"entity_name": self.paint.name,
					"quality_rule": "required_family_attribute_missing",
					"finding_key": self.colour.name,
					"status": "Open",
				},
			)
		)
		# A disabled item is not asked for anything.
		blank = make_sku(self.paint.name, make_item("VAR-REQ-3").name, enabled=0)
		self.paint.reload()
		self.assertEqual(evaluate_completeness(self.paint).dimension("Technical").missing, ())
		self.assertIsNone(blank.variant_key)

	def test_the_finding_sends_staff_to_the_skus(self):
		context = {
			"product_model": self.paint.name,
			"sku_names": ["PIM-SKU-1"],
			"readable": {"PIM SKU"},
			"creatable": set(),
		}
		there = destination_for(
			{"fieldname": "variant_values", "attribute": self.colour.name, "finding_key": self.colour.name},
			context,
		)
		self.assertEqual(there["kind"], "list")
		self.assertEqual(there["label"], "Enter it on each SKU")
		none_yet = destination_for(
			{"fieldname": "variant_values", "attribute": self.colour.name, "finding_key": self.colour.name},
			{
				"product_model": self.paint.name,
				"sku_names": [],
				"readable": {"PIM SKU"},
				"creatable": {"PIM SKU"},
			},
		)
		self.assertEqual(none_yet["kind"], "new")
		self.assertEqual(none_yet["label"], "Add a SKU")

	# ---- the SKU form's helpers, and who may use them

	def test_the_sku_form_is_told_the_dimensions_and_offers_only_those(self):
		dimensions = read_variant_dimensions(self.paint.name)
		self.assertEqual([row["attribute_name"] for row in dimensions], ["Volume", "Colour"])
		self.assertEqual([row["required"] for row in dimensions], [1, 1])
		offered = variant_dimension_query(
			"PIM Attribute", "", "name", 0, 20, {"product_model": self.paint.name}
		)
		self.assertEqual([row[0] for row in offered], [self.volume.name, self.colour.name])
		self.assertEqual(
			[
				row[0]
				for row in variant_dimension_query(
					"PIM Attribute", "col", "name", 0, 20, {"product_model": self.paint.name}
				)
			],
			[self.colour.name],
		)
		self.assertEqual(read_variant_dimensions("no-such-product"), [])
		self.assertEqual(
			[row.attribute for row in family_variant_dimensions(self.paint_family.name)],
			[self.volume.name, self.colour.name],
		)

	def test_an_editor_enters_variant_values_and_a_viewer_cannot(self):
		editor = make_user("var.editor@example.com", "PIM Editor")
		viewer = make_user("var.viewer@example.com", "PIM Viewer")
		item = make_item("VAR-ROLE-1")
		frappe.set_user(editor.name)
		try:
			sku = frappe.get_doc(
				{
					"doctype": "PIM SKU",
					"product_model": self.paint.name,
					"erp_item": item.name,
					"enabled": 1,
					"variant_values": [
						{
							"attribute": self.volume.name,
							"measurement_value": 20,
							"measurement_uom": self.litre,
						},
						{"attribute": self.colour.name, "value_option": self.grey.name},
					],
				}
			).insert()
			self.assertEqual(sku.variant_label, "20 L / Grey")
			self.assertEqual(
				[row["attribute_name"] for row in read_variant_dimensions(self.paint.name)],
				["Volume", "Colour"],
			)
		finally:
			frappe.set_user("Administrator")
		frappe.set_user(viewer.name)
		try:
			with self.assertRaises(frappe.PermissionError):
				frappe.get_doc(
					{
						"doctype": "PIM SKU",
						"product_model": self.paint.name,
						"erp_item": make_item_as_admin("VAR-ROLE-2"),
					}
				).insert()
		finally:
			frappe.set_user("Administrator")

	def test_changing_a_variant_value_makes_an_approved_product_stale(self):
		from frappe.model.workflow import apply_workflow

		editor = make_user("var.flow.editor@example.com", "PIM Editor")
		reviewer = make_user("var.flow.reviewer@example.com", "PIM Reviewer")
		manager = make_user("var.flow.manager@example.com", "PIM Manager")
		sku = self._paint_sku("VAR-FLOW-1", 4, self.cream)
		make_catalogue_complete(self.paint)
		self.paint.reload()
		self.assertEqual(self.paint.base_publication_readiness, "Ready")
		for action, user in (
			("Begin Enrichment", editor),
			("Submit for Review", editor),
			("Mark Reviewed", reviewer),
			("Approve", manager),
		):
			frappe.set_user(user.name)
			try:
				apply_workflow(frappe.get_doc("PIM Product Model", self.paint.name), action)
			finally:
				frappe.set_user("Administrator")
		self.assertEqual(frappe.db.get_value("PIM Product Model", self.paint.name, "approval_current"), 1)
		revision = frappe.db.get_value("PIM Product Model", self.paint.name, "editorial_revision")

		sku.reload()
		sku.save()
		self.assertEqual(
			frappe.db.get_value("PIM Product Model", self.paint.name, "editorial_revision"), revision
		)
		self.assertEqual(frappe.db.get_value("PIM Product Model", self.paint.name, "approval_current"), 1)

		for row in sku.variant_values:
			if row.attribute == self.volume.name:
				row.measurement_value = 10
		sku.save()
		self.assertEqual(sku.variant_label, "10 L / Cream")
		self.assertEqual(
			frappe.db.get_value("PIM Product Model", self.paint.name, "editorial_revision"), revision + 1
		)
		self.assertEqual(frappe.db.get_value("PIM Product Model", self.paint.name, "approval_current"), 0)


class TestVariantsReachTheStorePlan(PIMTestCase):
	"""Real records, three roles, snapshots and a plan: paint in two volumes and two colours."""

	def test_listings_are_named_and_the_plan_offers_both_choices(self):
		from frappe.model.workflow import apply_workflow

		from cetech_pim.publication.contract import build_publication_contract
		from cetech_pim.publication.snapshots import prepare_publication_snapshot
		from cetech_pim.publication.woocommerce.plan import preflight_woocommerce_plan
		from cetech_pim.tests.factories import (
			make_category,
			make_instance,
			make_listing,
			make_offer,
			make_surface,
			make_system,
		)

		litre = ensure_measured_uom("PIM Plan Litre", "Volume")
		frappe.db.set_value("UOM", litre, "symbol", "L")
		group = make_group("plan_group", "Plan")
		volume = make_attribute("plan_volume", "Volume", group.name, "Measurement")
		colour = make_attribute("plan_colour", "Colour", group.name, "Select")
		finish = make_attribute("plan_finish", "Finish", group.name, "Select")
		cream = make_option(colour.name, "cream", "Cream")
		grey = make_option(colour.name, "grey", "Grey")
		matt = make_option(finish.name, "vinyl_matt", "Vinyl matt")
		family = make_family(
			"plan_paint",
			"Plan Paint",
			[
				{"attribute": volume.name, "required": 1, "variant_dimension": 1, "sort_order": 10},
				{"attribute": colour.name, "required": 1, "variant_dimension": 1, "sort_order": 20},
				{"attribute": finish.name, "required": 1, "sort_order": 30},
			],
		)
		model = make_model(
			"plan_paint_model",
			"Plan Paint",
			family.name,
			[{"attribute": finish.name, "value_option": matt.name}],
			manufacturer_model="PP-1",
		)
		model.primary_category = make_category("plan_paint_cat", "Paint").name
		model.save()
		system = make_system("plan_system", "Plan")
		instance = make_instance("plan_instance", "Plan", system.name, environment="Staging")
		surface = make_surface("plan_surface", "Plan", instance.name, audiences=["retail"])
		editor = make_user("plan.editor@example.com", "PIM Editor")
		reviewer = make_user("plan.reviewer@example.com", "PIM Reviewer")
		manager = make_user("plan.manager@example.com", "PIM Manager")

		listings = []
		for code, litres, option in (
			("PLAN-4-CREAM", 4, cream),
			("PLAN-4-GREY", 4, grey),
			("PLAN-10-CREAM", 10, cream),
		):
			sku = make_sku(
				model.name,
				make_item(code).name,
				variant_values=[
					{"attribute": volume.name, "measurement_value": litres, "measurement_uom": litre},
					{"attribute": colour.name, "value_option": option.name},
				],
			)
			offer = make_offer(f"{code.lower()}-bucket", sku.name, "1 bucket", quantity=1)
			listings.append(make_listing(offer.name, surface.name, locale="en-GH", audiences=["retail"]))
		self.assertEqual(
			[listing.listing_title for listing in listings],
			[
				"Plan Paint - 4 L / Cream - 1 bucket",
				"Plan Paint - 4 L / Grey - 1 bucket",
				"Plan Paint - 10 L / Cream - 1 bucket",
			],
		)

		make_catalogue_complete(model)
		model.reload()
		self.assertEqual(model.base_publication_readiness, "Ready")

		def approve(doc):
			for action, user in (
				("Begin Enrichment", editor),
				("Submit for Review", editor),
				("Mark Reviewed", reviewer),
				("Approve", manager),
			):
				frappe.set_user(user.name)
				try:
					apply_workflow(frappe.get_doc(doc.doctype, doc.name), action)
				finally:
					frappe.set_user("Administrator")

		approve(model)
		for listing in listings:
			approve(listing)
			prepare_publication_snapshot(listing.name)

		payload = build_publication_contract(listings[0].name)
		self.assertEqual(payload["contract"]["contract_version"], "1.3")
		# The label inside the PIM keeps the short form of the unit.
		self.assertEqual(payload["variant"]["label"], "4 L / Cream")
		by_code = {row["attribute_code"]: row for row in payload["variant"]["values"]}
		self.assertEqual(
			[row["attribute_code"] for row in payload["variant"]["values"]], [volume.name, colour.name]
		)
		self.assertEqual(by_code[volume.name]["value"], 4.0)
		self.assertEqual(by_code[volume.name]["unit"], litre)
		self.assertEqual(by_code[volume.name]["unit_symbol"], "L")
		self.assertEqual(by_code[colour.name]["option_code"], "cream")
		self.assertEqual(by_code[colour.name]["option_label"], "Cream")
		# The product's own specification carries its label too, and no variant value is repeated there.
		self.assertEqual([row["attribute_code"] for row in payload["attributes"]], [finish.name])
		self.assertEqual(payload["attributes"][0]["option_label"], "Vinyl matt")

		profile = frappe.get_doc(
			{
				"doctype": "PIM WooCommerce Publication Profile",
				"external_instance": instance.name,
				"sales_surface": surface.name,
				"product_model": model.name,
				"locale": "en-GH",
				"topology": "Variable",
				"participating_listings": [{"listing": listing.name} for listing in listings],
			}
		).insert()
		plan = preflight_woocommerce_plan(profile.name)
		self.assertTrue(plan["transformable"])
		self.assertEqual(plan["blocking_dependencies"], [])
		self.assertEqual(plan["adapter"]["adapter_contract"], "1.3")
		parent = plan["variable_parent"]["document"]
		selectors = {row["name"]: row["options"] for row in parent["attributes"] if row["variation"]}
		# What the customer chooses from writes the unit out in full.
		self.assertEqual(selectors, {"Colour": ["Cream", "Grey"], "Volume": [f"4 {litre}", f"10 {litre}"]})
		specifications = {row["name"]: row["options"] for row in parent["attributes"] if not row["variation"]}
		self.assertEqual(specifications, {"Finish": ["Vinyl matt"]})
		chosen = [
			{row["name"]: row["option"] for row in variation["document"]["attributes"]}
			for variation in plan["variations"]
		]
		self.assertEqual(
			chosen,
			[
				{"Colour": "Cream", "Volume": f"4 {litre}"},
				{"Colour": "Grey", "Volume": f"4 {litre}"},
				{"Colour": "Cream", "Volume": f"10 {litre}"},
			],
		)
		self.assertEqual(plan["warnings"], [])

	def test_listing_title_follows_the_variant_and_the_backfill_fills_old_rows(self):
		from cetech_pim.patches.v0_9.backfill_listing_title import execute
		from cetech_pim.tests.factories import (
			make_instance,
			make_listing,
			make_offer,
			make_surface,
			make_system,
		)

		group = make_group("title_group", "Title")
		size = make_attribute("title_size", "Size", group.name, "Text")
		family = make_family(
			"title_family", "Title Family", [{"attribute": size.name, "variant_dimension": 1}]
		)
		model = make_model("title_model", "Safety Boot", family.name, [])
		sku = make_sku(
			model.name,
			make_item("TITLE-42").name,
			variant_values=[{"attribute": size.name, "value_text": "42"}],
		)
		offer = make_offer("title-42-pair", sku.name, "1 pair", quantity=1)
		system = make_system("title_system", "Title")
		instance = make_instance("title_instance", "Title", system.name, environment="Staging")
		surface = make_surface("title_surface", "Title", instance.name, audiences=["retail"])
		listing = make_listing(offer.name, surface.name, locale="en-GH", audiences=["retail"])
		self.assertEqual(listing.listing_title, "Safety Boot - 42 - 1 pair")
		self.assertEqual(listing.variant_label, "42")
		revision = listing.editorial_revision

		sku.variant_values[0].value_text = "43"
		sku.save()
		listing.reload()
		self.assertEqual(listing.listing_title, "Safety Boot - 43 - 1 pair")
		self.assertEqual(listing.variant_label, "43")
		self.assertEqual(listing.editorial_revision, revision)

		frappe.db.set_value(
			"PIM Listing", listing.name, {"listing_title": None, "variant_label": None}, update_modified=False
		)
		modified = frappe.db.get_value("PIM Listing", listing.name, "modified")
		execute()
		self.assertEqual(frappe.db.get_value("PIM Listing", listing.name, "variant_label"), "43")
		self.assertEqual(
			frappe.db.get_value("PIM Listing", listing.name, "listing_title"), "Safety Boot - 43 - 1 pair"
		)
		self.assertEqual(frappe.db.get_value("PIM Listing", listing.name, "modified"), modified)
		# A product with no variant simply has no middle part.
		plain = make_model("title_plain", "Welding Cable", family.name, [])
		plain_sku = make_sku(plain.name, make_item("TITLE-CABLE").name)
		plain_offer = make_offer("title-cable-yard", plain_sku.name, "1 yard", quantity=1)
		plain_listing = make_listing(plain_offer.name, surface.name, locale="en-GH", audiences=["retail"])
		self.assertEqual(plain_listing.listing_title, "Welding Cable - 1 yard")
		self.assertIsNone(plain_listing.variant_label)
		# The list shows what tells listings apart, and not the columns every row shares.
		columns = [df.fieldname for df in frappe.get_meta("PIM Listing").fields if df.in_list_view]
		self.assertEqual(columns[:3], ["listing_title", "variant_label", "sellable_offer"])
		self.assertNotIn("locale", columns)


def make_item_as_admin(code):
	user = frappe.session.user
	frappe.set_user("Administrator")
	try:
		return make_item(code).name
	finally:
		frappe.set_user(user)
