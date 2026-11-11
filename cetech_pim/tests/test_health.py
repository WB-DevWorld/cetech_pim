# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

import inspect

import frappe

import cetech_pim.services.quality as quality
from cetech_pim.services.completeness import evaluate_completeness
from cetech_pim.services.health import refresh_product
from cetech_pim.services.readiness import assert_base_publication_ready, evaluate_base_readiness
from cetech_pim.tests.base import PIMTestCase
from cetech_pim.tests.factories import (
	make_attribute,
	make_catalogue_complete,
	make_family,
	make_group,
	make_item,
	make_model,
	make_offer,
	make_option,
	make_sku,
)


class TestPIMHealth(PIMTestCase):
	def test_incomplete_product_can_save(self):
		"""One of four required specifications is still a valid product."""
		group, voltage, horsepower, flow, head = self._pump_attributes("save")
		family = make_family(
			"save_pumps",
			"Water Pumps",
			[
				{"attribute": voltage.name, "required": 1, "sort_order": 1},
				{"attribute": horsepower.name, "required": 1, "sort_order": 2},
				{"attribute": flow.name, "required": 1, "sort_order": 3},
				{"attribute": head.name, "required": 1, "sort_order": 4},
			],
		)
		model = make_model(
			"example_water_pump",
			"Example Water Pump",
			family.name,
			[{"attribute": voltage.name, "value_decimal": 240}],
			manufacturer_model="EX-240",
		)
		result = evaluate_completeness(model)
		technical = result.dimension("Technical")
		self.assertEqual(model.product_name, "Example Water Pump")
		self.assertAlmostEqual(technical.score, 25.0, places=2)
		self.assertEqual(technical.missing, ("Horsepower", "Maximum Flow", "Maximum Head"))
		self.assertAlmostEqual(result.dimension("Identity").score, 100.0, places=2)
		self.assertAlmostEqual(result.dimension("Content").score, 0.0, places=2)
		self.assertAlmostEqual(result.dimension("Media").score, 0.0, places=2)
		self.assertAlmostEqual(result.overall_score, 33.33, places=2)
		self.assertFalse(result.is_complete)
		self.assertEqual(model.completeness_state, "Incomplete")
		self.assertEqual(model.base_publication_readiness, "Not Ready")
		self.assertEqual(group.group_code, "save_group")

	def test_structurally_invalid_value_still_fails(self):
		_group, voltage, horsepower, _flow, _head = self._pump_attributes("invalid")
		family = make_family(
			"invalid_pumps",
			"Invalid Pumps",
			[
				{"attribute": voltage.name, "required": 1},
				{"attribute": horsepower.name, "required": 1},
			],
		)
		with self.assertRaises(frappe.ValidationError):
			make_model(
				"bad_pump",
				"Bad Pump",
				family.name,
				[{"attribute": horsepower.name, "value_text": "not-a-number"}],
			)
		with self.assertRaises(frappe.ValidationError):
			make_model(
				"bad_option_pump",
				"Bad Option Pump",
				family.name,
				[
					{"attribute": voltage.name, "value_decimal": 240},
					{"attribute": "not_on_family", "value_text": "x"},
				],
			)

	def test_required_attribute_completeness(self):
		_group, voltage, horsepower, flow, _head = self._pump_attributes("score")
		family = make_family(
			"score_pumps",
			"Score Pumps",
			[
				{"attribute": voltage.name, "required": 1, "sort_order": 1},
				{"attribute": horsepower.name, "required": 1, "sort_order": 2},
				{"attribute": flow.name, "required": 1, "sort_order": 3},
			],
		)
		model = make_model(
			"score_pump",
			"Score Pump",
			family.name,
			[{"attribute": voltage.name, "value_decimal": 240}],
		)
		technical = evaluate_completeness(model).dimension("Technical")
		self.assertAlmostEqual(technical.score, 33.33, places=2)
		self.assertEqual(technical.missing, ("Horsepower", "Maximum Flow"))
		self.assertLess(technical.score, 100)

	def test_completeness_reaches_100(self):
		_group, voltage, horsepower, flow, head = self._pump_attributes("full")
		family = make_family(
			"full_pumps",
			"Full Pumps",
			[
				{"attribute": voltage.name, "required": 1},
				{"attribute": horsepower.name, "required": 1},
				{"attribute": flow.name, "required": 1},
				{"attribute": head.name, "required": 1},
			],
		)
		model = make_model(
			"full_pump",
			"Full Pump",
			family.name,
			[
				{"attribute": voltage.name, "value_decimal": 240},
				{"attribute": horsepower.name, "value_decimal": 1.5},
				{"attribute": flow.name, "value_decimal": 30},
				{"attribute": head.name, "value_decimal": 12},
			],
		)
		make_catalogue_complete(model)
		model.reload()
		result = evaluate_completeness(model)
		self.assertAlmostEqual(result.overall_score, 100.0, places=2)
		self.assertAlmostEqual(result.dimension("Technical").score, 100.0, places=2)
		self.assertTrue(result.is_complete)
		self.assertEqual(result.missing_requirements, ())
		self.assertEqual(model.completeness_state, "Complete")

	def test_zero_is_a_real_value(self):
		group = make_group("zero_group", "Zero")
		count = make_attribute("pack_count_zero", "Pack Count", group.name, "Integer")
		rating = make_attribute("rating_zero", "Rating", group.name, "Decimal")
		family = make_family(
			"zero_family",
			"Zero Family",
			[
				{"attribute": count.name, "required": 1},
				{"attribute": rating.name, "required": 1},
			],
		)
		model = make_model(
			"zero_product",
			"Zero Product",
			family.name,
			[
				{"attribute": count.name, "value_integer": 0},
				{"attribute": rating.name, "value_decimal": 0},
			],
		)
		stored = {row.attribute: row for row in model.attribute_values}
		self.assertEqual(stored[count.name].value_integer, 0)
		self.assertEqual(stored[rating.name].value_decimal, 0)
		technical = evaluate_completeness(model).dimension("Technical")
		self.assertAlmostEqual(technical.score, 100.0, places=2)
		self.assertEqual(technical.missing, ())
		self.assertFalse(self._open_issue(model.name, "required_family_attribute_missing", count.name))

	def test_false_is_a_real_value(self):
		group = make_group("false_group", "False")
		cordless = make_attribute("cordless_flag", "Cordless", group.name, "Boolean")
		family = make_family("false_family", "False Family", [{"attribute": cordless.name, "required": 1}])
		model = make_model(
			"false_product",
			"Corded Drill",
			family.name,
			[{"attribute": cordless.name, "value_boolean": 0}],
		)
		self.assertEqual(model.attribute_values[0].value_boolean, 0)
		self.assertEqual(model.attribute_values[0].display_value, "No")
		technical = evaluate_completeness(model).dimension("Technical")
		self.assertAlmostEqual(technical.score, 100.0, places=2)
		self.assertFalse(self._open_issue(model.name, "required_family_attribute_missing", cordless.name))

	def test_multi_select_requirement(self):
		group = make_group("multi_group", "Multi")
		finish = make_attribute("finish_multi", "Finish", group.name, "Multi Select")
		matte = make_option(finish.name, "matte", "Matte")
		family = make_family("multi_family", "Multi Family", [{"attribute": finish.name, "required": 1}])
		empty = make_model("multi_empty", "Bare Cable", family.name, [])
		empty_technical = evaluate_completeness(empty).dimension("Technical")
		self.assertAlmostEqual(empty_technical.score, 0.0, places=2)
		self.assertEqual(empty_technical.missing, ("Finish",))
		self.assertTrue(self._open_issue(empty.name, "required_family_attribute_missing", finish.name))

		filled = make_model(
			"multi_filled",
			"Matte Cable",
			family.name,
			[{"attribute": finish.name, "value_option": matte.name}],
		)
		self.assertAlmostEqual(evaluate_completeness(filled).dimension("Technical").score, 100.0, places=2)
		self.assertFalse(self._open_issue(filled.name, "required_family_attribute_missing", finish.name))

	def test_missing_required_attribute_quality_issue(self):
		_group, voltage, horsepower, _flow, _head = self._pump_attributes("issue")
		family = make_family(
			"issue_pumps",
			"Issue Pumps",
			[
				{"attribute": voltage.name, "required": 1},
				{"attribute": horsepower.name, "required": 1},
			],
		)
		model = make_model(
			"issue_pump",
			"Issue Pump",
			family.name,
			[{"attribute": voltage.name, "value_decimal": 240}],
			manufacturer_model="ISSUE-1",
		)
		rows = self._issues(model.name, "required_family_attribute_missing", status="Open")
		self.assertEqual(len(rows), 1)
		self.assertEqual(rows[0].finding_key, horsepower.name)
		self.assertEqual(rows[0].blocks_readiness, 1)
		self.assertIn("Horsepower", rows[0].message)
		self.assertTrue(rows[0].first_seen)
		self.assertTrue(rows[0].last_seen)

	def test_quality_evaluation_is_idempotent(self):
		_group, voltage, horsepower, _flow, _head = self._pump_attributes("idem")
		family = make_family(
			"idem_pumps",
			"Idem Pumps",
			[
				{"attribute": voltage.name, "required": 1},
				{"attribute": horsepower.name, "required": 1},
			],
		)
		model = make_model(
			"idem_pump",
			"Idem Pump",
			family.name,
			[{"attribute": voltage.name, "value_decimal": 240}],
		)
		before = self._issues(model.name)
		for _ in range(3):
			refresh_product(model.name)
		after = self._issues(model.name)
		self.assertEqual([row.name for row in before], [row.name for row in after])
		self.assertEqual(len(after), len(before))
		keys = [(row.quality_rule, row.finding_key) for row in after]
		self.assertEqual(len(keys), len(set(keys)))

	def test_issue_resolves_when_value_is_supplied(self):
		_group, voltage, horsepower, _flow, _head = self._pump_attributes("resolve")
		family = make_family(
			"resolve_pumps",
			"Resolve Pumps",
			[
				{"attribute": voltage.name, "required": 1},
				{"attribute": horsepower.name, "required": 1},
			],
		)
		model = make_model(
			"resolve_pump",
			"Resolve Pump",
			family.name,
			[{"attribute": voltage.name, "value_decimal": 240}],
			manufacturer_model="RES-1",
		)
		issue_name = self._issues(model.name, "required_family_attribute_missing", status="Open")[0].name
		model.append("attribute_values", {"attribute": horsepower.name, "value_decimal": 2})
		model.save()
		issue = frappe.get_doc("PIM Quality Issue", issue_name)
		self.assertEqual(issue.status, "Resolved")
		self.assertTrue(issue.resolved_on)
		self.assertEqual(issue.finding_key, horsepower.name)

	def test_issue_reopens_when_value_is_removed(self):
		_group, voltage, horsepower, _flow, _head = self._pump_attributes("reopen")
		family = make_family(
			"reopen_pumps",
			"Reopen Pumps",
			[
				{"attribute": voltage.name, "required": 1},
				{"attribute": horsepower.name, "required": 1},
			],
		)
		model = make_model(
			"reopen_pump",
			"Reopen Pump",
			family.name,
			[
				{"attribute": voltage.name, "value_decimal": 240},
				{"attribute": horsepower.name, "value_decimal": 2},
			],
			manufacturer_model="REOPEN-1",
		)
		self.assertFalse(self._open_issue(model.name, "required_family_attribute_missing", horsepower.name))
		self._remove_attribute(model, horsepower.name)
		opened = self._issues(model.name, "required_family_attribute_missing", status="Open")
		self.assertEqual(len(opened), 1)
		issue_name = opened[0].name
		first_seen = str(frappe.get_doc("PIM Quality Issue", issue_name).first_seen)
		model.reload()
		model.append("attribute_values", {"attribute": horsepower.name, "value_decimal": 2})
		model.save()
		resolved = frappe.get_doc("PIM Quality Issue", issue_name)
		self.assertEqual(resolved.status, "Resolved")
		model.reload()
		self._remove_attribute(model, horsepower.name)
		reopened = frappe.get_doc("PIM Quality Issue", issue_name)
		self.assertEqual(reopened.status, "Open")
		self.assertFalse(reopened.resolved_on)
		self.assertEqual(str(reopened.first_seen), first_seen)
		self.assertEqual(frappe.db.count("PIM Quality Issue", {"name": issue_name}), 1)

	def test_nonblocking_warning_does_not_block_readiness(self):
		group = make_group("warn_group", "Warn")
		voltage = make_attribute("warn_voltage", "Voltage", group.name, "Decimal")
		family = make_family("warn_family", "Warn Family", [{"attribute": voltage.name, "required": 1}])
		model = make_model(
			"warn_pump",
			"Warn Pump",
			family.name,
			[{"attribute": voltage.name, "value_decimal": 240}],
		)
		make_catalogue_complete(model)
		model.reload()
		warning = self._issues(model.name, "missing_manufacturer_model", status="Open")
		self.assertEqual(len(warning), 1)
		self.assertEqual(warning[0].blocks_readiness, 0)
		self.assertEqual(warning[0].severity, "Warning")
		self.assertEqual(model.blocking_quality_issue_count, 0)
		self.assertEqual(model.base_publication_readiness, "Ready")
		result = evaluate_base_readiness(model.name)
		self.assertTrue(result.ready)
		self.assertEqual(result.state, "Ready")

	def test_blocking_issue_marks_not_ready(self):
		_group, voltage, horsepower, _flow, _head = self._pump_attributes("block")
		family = make_family(
			"block_pumps",
			"Block Pumps",
			[
				{"attribute": voltage.name, "required": 1},
				{"attribute": horsepower.name, "required": 1},
			],
		)
		model = make_model(
			"block_pump",
			"Block Pump",
			family.name,
			[{"attribute": voltage.name, "value_decimal": 240}],
			manufacturer_model="BLOCK-1",
		)
		self.assertEqual(model.base_publication_readiness, "Not Ready")
		self.assertGreater(model.blocking_quality_issue_count, 0)
		result = evaluate_base_readiness(model)
		self.assertFalse(result.ready)
		self.assertTrue(result.reasons)
		with self.assertRaises(frappe.ValidationError):
			assert_base_publication_ready(model.name)

	def test_complete_product_is_base_ready(self):
		"""Base Ready is catalogue readiness, not a WooCommerce publish decision."""
		group = make_group("ready_group", "Ready")
		voltage = make_attribute("ready_voltage", "Voltage", group.name, "Decimal")
		family = make_family("ready_family", "Ready Family", [{"attribute": voltage.name, "required": 1}])
		model = make_model(
			"ready_pump",
			"Ready Pump",
			family.name,
			[{"attribute": voltage.name, "value_decimal": 240}],
			manufacturer_model="READY-1",
		)
		item = make_item("PIM-READY-001", item_name="Ready Pump Item")
		sku = make_sku(model.name, item.name)
		make_offer("READY-EACH", sku.name, "Single", quantity=1)
		make_catalogue_complete(model)
		model.reload()
		self.assertEqual(model.completeness_state, "Complete")
		self.assertEqual(model.open_quality_issue_count, 0)
		self.assertEqual(model.blocking_quality_issue_count, 0)
		self.assertEqual(model.base_publication_readiness, "Ready")
		result = assert_base_publication_ready(model.name)
		self.assertTrue(result.ready)
		self.assertEqual(result.reasons, ())

	def test_disabled_rule_stops_and_resolves_findings(self):
		group = make_group("rule_group", "Rule")
		voltage = make_attribute("rule_voltage", "Voltage", group.name, "Decimal")
		family = make_family("rule_family", "Rule Family", [{"attribute": voltage.name, "required": 1}])
		model = make_model(
			"rule_pump",
			"Rule Pump",
			family.name,
			[{"attribute": voltage.name, "value_decimal": 240}],
		)
		issue = self._issues(model.name, "missing_manufacturer_model", status="Open")[0]
		rule = frappe.get_doc("PIM Quality Rule", "missing_manufacturer_model")
		rule.enabled = 0
		rule.save()
		resolved = frappe.get_doc("PIM Quality Issue", issue.name)
		self.assertEqual(resolved.status, "Resolved")
		self.assertTrue(resolved.resolved_on)
		other = make_model(
			"rule_pump_2",
			"Rule Pump 2",
			family.name,
			[{"attribute": voltage.name, "value_decimal": 110}],
		)
		self.assertFalse(self._open_issue(other.name, "missing_manufacturer_model", "manufacturer_model"))
		rule.enabled = 1
		rule.save()
		reopened = frappe.get_doc("PIM Quality Issue", issue.name)
		self.assertEqual(reopened.status, "Open")
		self.assertFalse(reopened.resolved_on)
		self.assertEqual(reopened.entity_name, model.name)

	def test_family_requirement_change_refreshes_product_health(self):
		group = make_group("family_group", "Family")
		voltage = make_attribute("family_voltage", "Voltage", group.name, "Decimal")
		horsepower = make_attribute("family_horsepower", "Horsepower", group.name, "Decimal")
		family = make_family(
			"family_pumps",
			"Family Pumps",
			[{"attribute": voltage.name, "required": 1, "sort_order": 1}],
		)
		model = make_model(
			"family_pump",
			"Family Pump",
			family.name,
			[{"attribute": voltage.name, "value_decimal": 240}],
			manufacturer_model="FAM-1",
		)
		make_catalogue_complete(model)
		model.reload()
		self.assertAlmostEqual(evaluate_completeness(model).dimension("Technical").score, 100.0, places=2)
		family.append("family_attributes", {"attribute": horsepower.name, "required": 1, "sort_order": 2})
		family.save()
		model.reload()
		technical = evaluate_completeness(model).dimension("Technical")
		self.assertAlmostEqual(technical.score, 50.0, places=2)
		self.assertEqual(technical.missing, ("Horsepower",))
		self.assertEqual(model.base_publication_readiness, "Not Ready")
		self.assertTrue(self._open_issue(model.name, "required_family_attribute_missing", horsepower.name))

		for row in family.family_attributes:
			if row.attribute == horsepower.name:
				row.required = 0
		family.save()
		model.reload()
		self.assertAlmostEqual(evaluate_completeness(model).dimension("Technical").score, 100.0, places=2)
		self.assertEqual(model.base_publication_readiness, "Ready")
		self.assertFalse(self._open_issue(model.name, "required_family_attribute_missing", horsepower.name))

	def test_family_without_attributes_warns_and_does_not_block(self):
		family = make_family("bare_family", "Bare Family", [])
		model = make_model("bare_product", "Bare Product", family.name, manufacturer_model="BARE-1")
		rows = self._issues(model.name, "family_without_attributes", status="Open")
		self.assertEqual(len(rows), 1)
		self.assertEqual(rows[0].finding_key, "family_attributes")
		self.assertEqual(rows[0].severity, "Warning")
		self.assertEqual(rows[0].blocks_readiness, 0)
		self.assertIn("Bare Family", rows[0].message)
		self.assertIn("no attributes", rows[0].message)
		# The warning never makes an unfinished product ready, and never blocks a finished one.
		self.assertEqual(model.base_publication_readiness, "Not Ready")
		make_catalogue_complete(model)
		model.reload()
		self.assertEqual(model.blocking_quality_issue_count, 0)
		self.assertEqual(model.base_publication_readiness, "Ready")
		self.assertEqual(len(self._issues(model.name, "family_without_attributes", status="Open")), 1)

	def test_family_without_attributes_warning_clears_when_an_attribute_is_added(self):
		group = make_group("bare_group", "Bare")
		colour = make_attribute("bare_colour", "Colour", group.name, "Text")
		family = make_family("bare_then_filled", "Bare Then Filled", [])
		model = make_model("bare_then_filled_product", "Bare Then Filled Product", family.name)
		self.assertEqual(len(self._issues(model.name, "family_without_attributes", status="Open")), 1)
		family.append("family_attributes", {"attribute": colour.name, "required": 0, "sort_order": 1})
		family.save()
		self.assertEqual(self._issues(model.name, "family_without_attributes", status="Open"), [])
		other = make_family("has_attribute", "Has Attribute", [{"attribute": colour.name, "required": 0}])
		quiet = make_model("has_attribute_product", "Has Attribute Product", other.name)
		self.assertEqual(self._issues(quiet.name, "family_without_attributes"), [])

	def test_specification_guidance_reports_how_many_attributes_the_family_has(self):
		from cetech_pim.services.form_guidance import read_specification_guidance

		group = make_group("count_group", "Count")
		colour = make_attribute("count_colour", "Colour", group.name, "Text")
		bare = make_family("count_bare", "Count Bare", [])
		filled = make_family("count_filled", "Count Filled", [{"attribute": colour.name, "required": 0}])
		self.assertEqual(read_specification_guidance(bare.name)["family_attributes"], 0)
		self.assertEqual(read_specification_guidance(bare.name)["missing"], [])
		self.assertEqual(read_specification_guidance(filled.name)["family_attributes"], 1)

	def test_unregistered_evaluator_is_rejected(self):
		source = inspect.getsource(quality)
		self.assertNotIn("eval(", source)
		self.assertNotIn("exec(", source)
		with self.assertRaises(frappe.ValidationError):
			frappe.get_doc(
				{
					"doctype": "PIM Quality Rule",
					"rule_code": "custom_exec",
					"rule_name": "Custom Exec",
					"scope": "PIM Product Model",
					"evaluator_key": "os.system",
					"severity": "Warning",
					"blocks_readiness": 1,
				}
			).insert()
		with self.assertRaises(frappe.ValidationError):
			frappe.get_doc("PIM Quality Rule", "missing_active_sku").delete()

	def _pump_attributes(self, prefix):
		group = make_group(f"{prefix}_group", "Technical")
		voltage = make_attribute(f"{prefix}_voltage", "Voltage", group.name, "Decimal")
		horsepower = make_attribute(f"{prefix}_horsepower", "Horsepower", group.name, "Decimal")
		flow = make_attribute(f"{prefix}_flow", "Maximum Flow", group.name, "Decimal")
		head = make_attribute(f"{prefix}_head", "Maximum Head", group.name, "Decimal")
		return group, voltage, horsepower, flow, head

	def _issues(self, product, rule=None, status=None):
		filters = {"entity_doctype": "PIM Product Model", "entity_name": product}
		if rule:
			filters["quality_rule"] = rule
		if status:
			filters["status"] = status
		return frappe.get_all(
			"PIM Quality Issue",
			filters=filters,
			fields=[
				"name",
				"quality_rule",
				"finding_key",
				"status",
				"message",
				"severity",
				"blocks_readiness",
				"first_seen",
				"last_seen",
				"resolved_on",
			],
			order_by="finding_key asc",
		)

	def _open_issue(self, product, rule, finding_key):
		return bool(
			frappe.db.exists(
				"PIM Quality Issue",
				{
					"entity_name": product,
					"quality_rule": rule,
					"finding_key": finding_key,
					"status": "Open",
				},
			)
		)

	def _remove_attribute(self, model, attribute):
		for row in list(model.attribute_values):
			if row.attribute == attribute:
				model.remove(row)
		model.save()
