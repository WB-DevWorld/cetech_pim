# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""What stopped the first two staff members who tried the PIM (D62), each as the role that met it."""

import json
from unittest.mock import patch

import frappe

from cetech_pim.services import from_items, kind_setup, simple
from cetech_pim.services.attributes import attribute_requirement_met
from cetech_pim.services.health import refresh_product
from cetech_pim.tests.base import PIMTestCase
from cetech_pim.tests.factories import (
	ensure_language,
	make_attribute,
	make_category,
	make_family,
	make_group,
	make_instance,
	make_item,
	make_model,
	make_option,
	make_surface,
	make_system,
	make_user,
)


class TestStaffTrial(PIMTestCase):
	def setUp(self):
		super().setUp()
		ensure_language("en-GH")
		group = make_group("st_group", "Staff trial").name
		make_attribute("st_pieces", "Trial pieces", group, "Integer")
		make_attribute("st_weight", "Trial weight", group, "Decimal")
		make_attribute("st_close", "Trial soft close", group, "Text")
		make_attribute("st_colour", "Trial colour", group, "Select")
		self.red = make_option("st_colour", "red", "Red").name
		make_family("st_hinge", "Trial hinges", [{"attribute": "st_close"}, {"attribute": "st_pieces"}])
		make_family("st_nail", "Trial nails", [{"attribute": "st_pieces", "required": 1}])
		make_family("st_glove", "Trial gloves", [{"attribute": "st_colour", "variant_dimension": 1}])
		self.nails = self.item_group("Trial Nails")
		self.item = make_item("ST-NAIL", item_name="Trial steel nails", item_group=self.nails).name
		self.editor = make_user("st.editor@example.com", "PIM Editor").name
		self.reviewer = make_user("st.reviewer@example.com", "PIM Reviewer").name
		self.manager = make_user("st.manager@example.com", "PIM Manager").name

	def item_group(self, name):
		if not frappe.db.exists("Item Group", name):
			root = frappe.db.get_value("Item Group", {"is_group": 1, "parent_item_group": ["in", ["", None]]})
			frappe.get_doc(
				{"doctype": "Item Group", "item_group_name": name, "parent_item_group": root}
			).insert()
		return name

	def plunger(self):
		if not frappe.db.exists("Item Attribute", "Trial Handle"):
			frappe.get_doc(
				{
					"doctype": "Item Attribute",
					"attribute_name": "Trial Handle",
					"item_attribute_values": [
						{"attribute_value": "Metal Handle", "abbr": "MH"},
						{"attribute_value": "Plastic Handle", "abbr": "PH"},
					],
				}
			).insert()
		make_item(
			"ST-PLUNGER",
			item_name="Trial toilet plunger",
			has_variants=1,
			variant_based_on="Item Attribute",
			attributes=[{"attribute": "Trial Handle"}],
		)
		for value in ("Metal Handle", "Plastic Handle"):
			make_item(
				f"ST-PLUNGER-{value[:1]}",
				item_name=f"Trial toilet plunger {value}",
				variant_of="ST-PLUNGER",
				attributes=[{"attribute": "Trial Handle", "attribute_value": value}],
			)
		return "ST-PLUNGER"

	def start(self, family="st_hinge", name="Trial product"):
		frappe.set_user(self.editor)
		return simple.add_product(name, family)["name"]

	# ---- a number nobody typed

	def test_a_number_nobody_typed_is_refused_and_a_typed_zero_is_taken(self):
		for attribute, field in (("st_pieces", "value_integer"), ("st_weight", "value_decimal")):
			family = make_family(f"st_only_{field}", f"Trial {field}", [{"attribute": attribute}]).name
			with self.assertRaisesRegex(frappe.ValidationError, "has no value"):
				make_model(f"st_{field}_none", f"Trial {field}", family, [{"attribute": attribute}])
			doc = make_model(
				f"st_{field}_zero", f"Trial zero {field}", family, [{"attribute": attribute, field: 0}]
			)
			self.assertIn(doc.attribute_values[0].display_value, ("0", "0.0"))

	def test_a_line_saved_empty_before_the_rule_is_missing_until_it_is_answered(self):
		doc = make_model("st_old", "Trial old", "st_nail", [{"attribute": "st_pieces", "value_integer": 0}])
		frappe.db.set_value(
			"PIM Product Attribute Value", doc.attribute_values[0].name, "display_value", "None"
		)
		# It stops nobody from saving the product, nor the counting of every product.
		refresh_product(doc.name)
		doc.reload()
		doc.product_name = "Trial old, renamed"
		doc.save()
		self.assertEqual(doc.attribute_values[0].display_value, "None")
		page = simple.product(doc.name)
		self.assertEqual((page["details"][0]["value"], page["details"][0]["shown"]), (None, ""))
		self.assertIn("Fill in Trial pieces", [row["text"] for row in page["left"]])
		page = simple.save(doc.name, {"details": {"st_pieces": "0"}})
		self.assertNotIn("Fill in Trial pieces", [row["text"] for row in page["left"]])
		self.assertFalse(attribute_requirement_met("Integer", [frappe._dict(value_integer=None)]))

	# ---- another kind

	def test_another_kind_says_what_it_takes_away_and_does_it_only_on_a_yes(self):
		name = self.start()
		simple.save(name, {"details": {"st_close": "Yes", "st_pieces": 4}})
		change = simple.kind_change(name, "st_nail")
		self.assertEqual(
			change["lost"], [{"attribute": "st_close", "label": "Trial soft close", "value": "Yes"}]
		)
		with self.assertRaises(frappe.ValidationError):
			simple.save(name, {"product": {"product_family": "st_nail"}})
		page = simple.save(name, {"product": {"product_family": "st_nail"}, "lose_details": {"yes": 1}})
		self.assertEqual(page["product_family"], "st_nail")
		self.assertEqual([row["value"] for row in page["details"]], [4])

	def test_a_kind_without_versions_is_refused_while_the_product_has_some(self):
		name = self.start("st_glove")
		simple.add_versions(name, [{"values": {"st_colour": self.red}, "erp_item": self.item}])
		self.assertIn("Trial colour", simple.kind_change(name, "st_nail")["refused"])
		with self.assertRaisesRegex(frappe.ValidationError, "Remove the versions first"):
			simple.save(name, {"product": {"product_family": "st_nail"}})

	# ---- the category is offered

	def test_a_category_is_offered_from_the_item_group_and_nothing_is_filled_in(self):
		category = make_category("st_nails", "Trial Nails").name
		name = self.start("st_nail")
		self.assertFalse(simple.product(name)["primary_category"])
		self.assertIsNone(simple.product(name)["category_idea"])
		page = simple.add_versions(name, [{"values": {}, "erp_item": self.item}])["product"]
		self.assertEqual(page["primary_category"], "")
		self.assertEqual(page["category_idea"]["value"], category)
		page = simple.save(name, {"product": {"primary_category": category}})
		self.assertIsNone(page["category_idea"])
		frappe.set_user("Administrator")
		self.assertEqual(frappe.db.get_value("Item", self.item, "item_group"), self.nails)

	def test_only_approved_products_say_what_is_usual(self):
		category = make_category("st_usual", "Trial usual").name
		model = make_model("st_first", "Trial first", "st_hinge", primary_category=category)
		self.assertIsNone(simple.usual_category("st_hinge", "Trial second"))
		frappe.db.set_value("PIM Product Model", model.name, "editorial_state", "Approved")
		self.assertEqual(simple.usual_category("st_hinge", "Trial second"), category)
		self.assertIsNone(simple.usual_category("st_hinge", "Brass hinge"))

	# ---- a wrong stock item

	def test_a_wrong_stock_item_is_changed_and_a_version_is_taken_off(self):
		wrong = make_item("ST-SOAP", item_name="Trial soap").name
		system = make_system("st_system", "Trial system").name
		shop = make_surface("st_shop", "Trial shop", make_instance("st_in", "Trial shop", system).name).name
		name = self.start("st_glove")
		page = simple.add_versions(name, [{"values": {"st_colour": self.red}, "erp_item": wrong}])["product"]
		simple.set_place(name, shop, 1)
		sku = page["versions"][0]["sku"]
		page = simple.change_item(name, sku, self.item)
		self.assertEqual(page["versions"][0]["item"], self.item)
		self.assertEqual(simple.choices("item", "ST-SOAP")[0]["disabled"], False)
		page = simple.remove_version(name, sku)
		self.assertEqual(page["versions"], [])
		self.assertFalse(frappe.db.count("PIM Listing", {"product_model": name, "enabled": 1}))
		self.assertFalse(frappe.db.count("PIM Sellable Offer", {"sku": sku, "enabled": 1}))
		# The same version can be added again, with the same stock item.
		again = simple.add_versions(name, [{"values": {"st_colour": self.red}, "erp_item": self.item}])
		self.assertEqual((again["added"], again["failed"]), (1, []))

	def test_a_version_that_was_passed_on_or_is_of_another_product_stays(self):
		name = self.start("st_glove")
		page = simple.add_versions(name, [{"values": {"st_colour": self.red}, "erp_item": self.item}])[
			"product"
		]
		sku = page["versions"][0]["sku"]
		other = self.start("st_glove", "Trial other")
		with self.assertRaises(frappe.DoesNotExistError):
			simple.remove_version(other, sku)
		frappe.set_user(self.reviewer)
		with self.assertRaises(frappe.PermissionError):
			simple.remove_version(name, sku)
		frappe.db.set_value("PIM Product Model", name, "editorial_state", "Ready for Review")
		frappe.set_user(self.editor)
		with self.assertRaisesRegex(frappe.ValidationError, "no longer a draft"):
			simple.change_item(name, sku, self.item)

	# ---- bringing in stock items

	def test_an_item_offers_the_kind_its_group_points_to(self):
		frappe.set_user(self.editor)
		row = from_items.waiting(search="ST-NAIL")["rows"][0]
		self.assertIsNone(row["kind"])
		frappe.set_user("Administrator")
		frappe.db.set_value("PIM Product Family", "st_nail", "erp_item_group", self.nails)
		frappe.set_user(self.editor)
		row = from_items.waiting(search="ST-NAIL")["rows"][0]
		self.assertEqual(row["kind"], {"value": "st_nail", "label": "Trial nails"})
		frappe.set_user("Administrator")
		frappe.db.set_value("PIM Product Family", "st_hinge", "erp_item_group", self.nails)
		self.assertEqual(kind_setup.kinds_for_groups([self.nails]), {})

	def test_a_search_for_one_version_counts_all_that_come_in(self):
		self.plunger()
		frappe.set_user(self.editor)
		rows = from_items.waiting(search="Trial toilet plunger Metal")["rows"]
		self.assertEqual([(row["code"], row["versions"]) for row in rows], [("ST-PLUNGER", 2)])

	def test_a_manager_sets_the_kind_up_for_the_versions_and_they_come_in(self):
		code = self.plunger()
		frappe.set_user(self.editor)
		refused = from_items.make(json.dumps([code]), "st_nail")["failed"][0]
		for word in ("Trial Handle", "Trial nails", "Variant Dimension"):
			self.assertIn(word, refused["message"])
		self.assertFalse(refused["set_up"])
		with self.assertRaises(frappe.PermissionError):
			kind_setup.set_up_versions(code, "st_nail")
		frappe.set_user(self.manager)
		self.assertTrue(from_items.make(json.dumps([code]), "st_nail")["failed"][0]["set_up"])
		plan = kind_setup.plan_versions(code, "st_nail")
		self.assertTrue(plan["possible"])
		self.assertIn("Metal Handle, Plastic Handle", " ".join(plan["lines"]))
		self.assertFalse(frappe.db.exists("PIM Attribute", "trial_handle"))
		kind_setup.set_up_versions(code, "st_nail")
		self.assertEqual(kind_setup.lacking(code, "st_nail"), [])
		frappe.set_user(self.editor)
		result = from_items.make(json.dumps([code]), "st_nail")
		self.assertEqual(result["failed"], [])
		page = simple.product(result["made"][0]["name"])
		self.assertEqual(sorted(row["label"] for row in page["versions"]), ["Metal Handle", "Plastic Handle"])

	def test_a_detail_that_products_already_answer_is_not_turned_into_a_version(self):
		code = self.plunger()
		make_attribute("st_handle", "Trial Handle", "st_group", "Text")
		make_family("st_plain", "Trial plain", [{"attribute": "st_handle"}])
		make_model(
			"st_plain_one", "Trial plain one", "st_plain", [{"attribute": "st_handle", "value_text": "Wood"}]
		)
		frappe.set_user(self.manager)
		self.assertFalse(kind_setup.plan_versions(code, "st_plain")["possible"])
		with self.assertRaises(frappe.ValidationError):
			kind_setup.set_up_versions(code, "st_plain")

	# ---- choices

	def test_a_manager_adds_choices_and_none_is_there_twice(self):
		frappe.set_user(self.editor)
		with self.assertRaises(frappe.PermissionError):
			kind_setup.add_choices("st_colour", "Yellow")
		frappe.set_user(self.manager)
		answer = kind_setup.add_choices("st_colour", "Yellow\nred\n\nLight  Blue\nyellow")
		self.assertEqual(answer["added"], ["Yellow", "Light Blue"])
		self.assertEqual(
			[row.option_label for row in kind_setup.read_choices("st_colour")],
			["Red", "Yellow", "Light Blue"],
		)
		frappe.db.set_value("PIM Attribute Option", answer["names"][0], "enabled", 0)
		self.assertEqual(kind_setup.add_choices("st_colour", "Yellow")["names"], [answer["names"][0]])
		with self.assertRaises(frappe.ValidationError):
			kind_setup.add_choices("st_close", "Yes")

	# ---- a kind or a choice that is missing

	def test_what_only_a_manager_may_add_is_asked_for_from_where_it_is_missing(self):
		sent = []
		where = "frappe.desk.doctype.notification_log.notification_log.enqueue_create_notification"
		frappe.set_user(self.editor)
		with patch(where, side_effect=lambda users, doc: sent.append((users, doc))):
			answer = kind_setup.ask_manager("  Electric <b>toothbrushes</b>\n")
			choice = kind_setup.ask_manager("Light blue", "st_colour")
			with self.assertRaises(frappe.ValidationError):
				kind_setup.ask_manager("  ")
			with self.assertRaises(frappe.ValidationError):
				kind_setup.ask_manager("Light blue", "no_such_detail")
			# Whoever may not add products has nothing to ask a kind for.
			frappe.set_user(self.reviewer)
			with self.assertRaises(frappe.PermissionError):
				kind_setup.ask_manager("Toothbrushes")
		self.assertEqual(len(sent), 2)
		editor = frappe.utils.get_fullname(self.editor)
		self.assertIn(frappe.utils.get_fullname(self.manager), answer["asked"])
		self.assertEqual(choice["asked"], answer["asked"])
		self.assertIn(self.manager, sent[0][0])
		self.assertNotIn(self.editor, sent[0][0])
		self.assertEqual(sent[0][1]["subject"], f"{editor} asks for a kind of product: Electric toothbrushes")
		self.assertEqual(sent[0][1]["link"], "/desk/pim-product-family")
		self.assertEqual(sent[1][1]["subject"], f"{editor} asks for a choice of Trial colour: Light blue")

	# ---- who checks

	def test_the_names_begin_with_whose_work_it_is_and_say_how_many_others(self):
		"""Named by the alphabet alone, the same administrators stood for checking and for approving."""
		name = self.start()
		held = {
			"a": {"Aaron Admin": ["PIM Reviewer", "PIM Manager", "System Manager"]},
			"b": {"Abena Admin": ["PIM Reviewer", "PIM Manager", "System Manager"]},
			"m": {"Mansa Manager": ["PIM Manager"]},
			"r": {"Rita Reviewer": ["PIM Reviewer"]},
		}
		rows, people = [], []
		for user, who in held.items():
			for full_name, roles in who.items():
				people.append(frappe._dict(name=user, full_name=full_name))
				rows += [frappe._dict(parent=user, role=role) for role in roles]

		def get_all(doctype, **asked):
			wanted = asked["filters"]
			if doctype == "Has Role":
				return [row for row in rows if row.role in wanted["role"][1]]
			return [row for row in people if row.name in wanted["name"][1]]

		doc = frappe.get_doc("PIM Product Model", name)
		with patch.object(simple.frappe, "get_all", get_all):
			self.assertEqual(
				simple._named("PIM Reviewer", doc), ["Rita Reviewer", "Aaron Admin", "Abena Admin"]
			)
			self.assertEqual(
				simple._named("PIM Manager", doc), ["Mansa Manager", "Aaron Admin", "Abena Admin"]
			)
			for user in ("c", "d"):
				people.append(frappe._dict(name=user, full_name=f"Admin {user}"))
				rows += [frappe._dict(parent=user, role=role) for role in ("PIM Reviewer", "System Manager")]
			# More than three: whose work it is, and how many others may do it.
			self.assertEqual(simple._named("PIM Reviewer", doc), ["Rita Reviewer", "4 others"])
			rows[:] = [row for row in rows if row.parent != "r"]
			self.assertEqual(simple._named("PIM Reviewer", doc), ["Aaron Admin", "Abena Admin", "2 others"])

	def test_the_page_names_who_checks_and_never_the_sender(self):
		name = self.start()
		frappe.db.set_value("User", self.reviewer, "full_name", "Trial Reviewer")
		frappe.get_doc("User", self.editor).append("roles", {"role": "PIM Reviewer"})
		checkers = simple.product(name)["checkers"]
		self.assertLessEqual(len(checkers), 3)
		self.assertNotIn(frappe.db.get_value("User", self.editor, "full_name"), checkers)

	def test_whoever_checks_is_told_who_approves_next(self):
		"""Found by walking a review as a Reviewer: before "Pass on for approval" the page named the
		people who check, the Reviewer among them, as the people it would go to."""
		name = self.start()
		frappe.db.set_value("User", self.reviewer, "full_name", "Trial Reviewer")
		frappe.db.set_value("User", self.manager, "full_name", "Trial Manager")
		# While the editor still has it, approval is not the step after this one.
		self.assertEqual(simple.product(name)["approvers"], [])
		frappe.db.set_value(
			"PIM Product Model", name, {"editorial_state": "Ready for Review", "submitted_by": self.editor}
		)
		frappe.set_user(self.reviewer)
		page = simple.product(name)
		self.assertIn("Trial Manager", page["approvers"])
		self.assertNotIn("Trial Reviewer", page["approvers"])
		self.assertLessEqual(len(page["approvers"]), 3)
		self.assertIn("Trial Reviewer", page["checkers"])
		# Once it waits for approval, the people it is with are the checkers, and nobody comes after.
		frappe.set_user("Administrator")
		frappe.db.set_value("PIM Product Model", name, "editorial_state", "Reviewed")
		frappe.set_user(self.reviewer)
		self.assertEqual(simple.product(name)["approvers"], [])
