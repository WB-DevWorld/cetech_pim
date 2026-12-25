# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Ready-made kinds of product (D52): the lists hold together, and one press makes a usable family."""

import hashlib
import json
import os
from unittest.mock import patch

import frappe

from cetech_pim.services import product_kinds
from cetech_pim.services.attributes import CODE_PATTERN, DATA_TYPES, OPTION_CODE_PATTERN, VALUE_FIELDS
from cetech_pim.services.completeness import build_context, family_attribute_requirements
from cetech_pim.services.google_categories import data_file, read_taxonomy_file
from cetech_pim.services.product_kinds import (
	add_kind,
	compare_with_newest,
	details,
	edition,
	kind_details,
	kind_for_google_path,
	kinds,
	preview_kind,
	search_kinds,
)
from cetech_pim.tests.base import PIMTestCase
from cetech_pim.tests.factories import (
	ensure_uom,
	make_attribute,
	make_family,
	make_group,
	make_item,
	make_model,
	make_option,
	make_sku,
	make_user,
)

# The edition in kinds.json, and the checksum of what its kinds ask.
LAST_EDITION = ("2026-12-25", "0ac189af5ca4c5b2")


def samples():
	with open(
		os.path.join(os.path.dirname(__file__), "product_kind_samples.json"), encoding="utf-8"
	) as handle:
		return json.load(handle)


def value_rows(code, value):
	"""The rows a product or an item keeps for one detail of a sample."""
	detail = details()[code]
	if detail["type"] == "Measurement":
		return [{"attribute": code, "measurement_value": value[0], "measurement_uom": value[1]}]
	if detail["type"] in ("Select", "Multi Select"):
		chosen = value if isinstance(value, list) else [value]
		return [{"attribute": code, "value_option": f"{code}-{option}"} for option in chosen]
	return [{"attribute": code, VALUE_FIELDS[detail["type"]][0]: value}]


class TestTheLists(PIMTestCase):
	def test_every_google_category_belongs_to_a_kind(self):
		_version, rows = read_taxonomy_file(data_file("en"))
		ids = {path: google_id for google_id, path in rows.items()}
		self.assertEqual([path for path in ids if not kind_for_google_path(path, ids)], [])

	def test_a_google_category_is_named_by_one_kind_only(self):
		_version, rows = read_taxonomy_file(data_file("en"))
		named = [google_id for kind in kinds().values() for google_id in kind["google"]]
		self.assertEqual(len(named), len(set(named)))
		self.assertEqual([google_id for google_id in named if google_id not in rows], [])

	def test_the_nearest_category_above_decides(self):
		_version, rows = read_taxonomy_file(data_file("en"))
		ids = {path: google_id for google_id, path in rows.items()}
		self.assertEqual(
			kind_for_google_path("Hardware > Tools > Drills > Hammer Drills", ids), "power_tools_cordless"
		)
		self.assertEqual(kind_for_google_path("Hardware > Tools > Grinders", ids), "power_tools_corded")

	def test_a_tool_is_never_asked_for_what_only_a_substance_has(self):
		"""Matlao's team found nail clippers asked for a registration number (24 Dec 2026)."""
		_version, rows = read_taxonomy_file(data_file("en"))
		ids = {path: google_id for google_id, path in rows.items()}
		of_substances = {"net_amount", "net_volume", "ingredients", "regulator_number", "shade"}
		for name in (
			"Nail Clippers",
			"Makeup Brushes",
			"Toothbrushes",
			"Hair Shears",
			"Travel Pillows",
			"Brooms",
			"Buckets",
			"Ironing Boards",
			"Fly Swatters",
		):
			path = next(path for path in ids if path.endswith(f" > {name}"))
			with self.subTest(path):
				kind = kinds()[kind_for_google_path(path, ids)]
				self.assertEqual(of_substances & set(kind["required"]), set())

	def test_what_goes_on_the_body_is_asked_for_its_ingredients(self):
		_version, rows = read_taxonomy_file(data_file("en"))
		ids = {path: google_id for google_id, path in rows.items()}
		for name in ("Depilatories", "Shaving Cream", "Aftershave", "Lipstick", "Hair Color", "Bar Soap"):
			path = next(path for path in ids if path.endswith(f" > {name}"))
			with self.subTest(path):
				kind = kinds()[kind_for_google_path(path, ids)]
				self.assertLessEqual({"ingredients", "regulator_number"}, set(kind["required"]))

	def test_a_gap_that_can_hurt_somebody_stops_the_product(self):
		"""Found by the AccessLobby and Tool Tracker teams (24 Dec 2026)."""
		_version, rows = read_taxonomy_file(data_file("en"))
		ids = {path: google_id for google_id, path in rows.items()}
		for name, must in {
			"Gas Hoses": {"made_for", "pressure", "standards_mark", "safety_words"},
			"Plumbing Regulators": {"made_for", "pressure", "standards_mark", "safety_words"},
			"Portable Cooking Stoves": {"fuel_type", "safety_words"},
			"Milk": {"allergens"},
			"Non-Dairy Milk": {"allergens"},
			"Emergency Food Kits": {"allergens", "best_before_on_pack"},
			"Hair Dryers": {"mains_voltage"},
			"Coffee Grinders": {"mains_voltage"},
			"Power Strips & Surge Suppressors": {"mains_voltage", "rated_current", "standards_mark"},
			"Laptop Batteries": {"works_with", "battery_volts"},
			"Motor Vehicle Power & Electrical Systems": {"hazards"},
			"Fire Extinguishers": {"standards_mark"},
			"Carbon Monoxide Detectors": {"standards_mark"},
			"Equestrian Helmets": {"standards_mark"},
			"Cricket Helmets": {"standards_mark"},
			"HIV Tests": {"regulator_number", "best_before_on_pack"},
			"Condoms": {"regulator_number", "best_before_on_pack"},
			"Collectible Swords": {"age_limit"},
			"Extension Cords": {"mains_voltage", "rated_current", "standards_mark"},
			"Diving Regulators": {"standards_mark"},
			"Pool Heaters": {"mains_voltage", "power"},
			"Sauna Heaters": {"mains_voltage", "power"},
			"Electric Knives": {"mains_voltage"},
			"Wood Stoves": {"fuel_type", "safety_words"},
			"Lighters & Matches": {"hazards", "safety_words"},
			"Rugby Headgear": {"standards_mark"},
			"Paintball & Airsoft Goggles & Masks": {"standards_mark"},
			"Cooktops": {"fuel_type", "mains_voltage", "safety_words"},
			"Water Heaters": {"fuel_type", "mains_voltage", "safety_words"},
			"Contact Lenses": {"how_to_use", "best_before_on_pack", "safety_words"},
			"Ammunition": {"age_limit", "safety_words"},
			"Paintball Guns": {"age_limit", "safety_words"},
		}.items():
			path = next(path for path in ids if path.endswith(f" > {name}"))
			with self.subTest(path):
				kind = kinds()[kind_for_google_path(path, ids)]
				self.assertLessEqual(must, set(kind["required"]))

	def test_nothing_is_asked_that_the_goods_do_not_have(self):
		"""Counted by Matlao's team (CETECH-ERPNext issue 157, 25 Dec 2026)."""
		_version, rows = read_taxonomy_file(data_file("en"))
		ids = {path: google_id for google_id, path in rows.items()}
		for name, never in {
			"Gun Cleaning Cloths & Swabs": {"age_limit", "safety_words"},
			"Archery Gloves & Releases": {"age_limit", "safety_words"},
			"Shooting Targets": {"age_limit", "safety_words"},
			"Hunting & Shooting Jackets": {"age_limit", "safety_words"},
			"Contact Lens Cases": {"how_to_use", "best_before_on_pack"},
			"Compressed Skin Care Mask Sheets": {"ingredients"},
			"Wig Caps": {"gender", "age_group"},
			"Cooktops": {"power"},
			"Patio Heaters": {"power"},
			"Wigs": {"net_weight"},
			"Hair Extensions": {"cap_type"},
		}.items():
			path = next(path for path in ids if path.endswith(f" > {name}"))
			with self.subTest(path):
				kind = kinds()[kind_for_google_path(path, ids)]
				self.assertFalse(never & set(kind["required"]))

	def test_only_parts_must_say_what_they_fit(self):
		"""A drill bit or a car polish has no make and model it fits (found in the rehearsal, 24 Dec 2026)."""
		self.assertEqual(
			{code for code, kind in kinds().items() if "fits" in kind["required"]},
			{"hvac_parts", "ink_toner", "car_batteries", "vehicle_parts"},
		)
		self.assertIn("works_on", kinds()["tool_accessories"]["required"])

	def test_the_battery_box_is_ticked_only_where_the_whole_kind_has_one(self):
		"""A tick on the family counts for every product of it, and a pack cannot take it off."""
		ticked = {code for code, kind in kinds().items() if kind.get("contains_battery")}
		self.assertEqual(
			ticked, {"power_tools_cordless", "phones", "tablets", "computers", "cameras", "device_batteries"}
		)
		for code, kind in kinds().items():
			with self.subTest(code):
				self.assertNotIn("off the pack", kind.get("note") or "")

	def test_colours_can_be_filtered_and_a_chassis_number_is_never_asked_in_full(self):
		for code, kind in kinds().items():
			with self.subTest(code):
				named = {*kind["required"], *kind["recommended"], *kind["versions"]}
				self.assertEqual("colour" in named, "colour_family" in named)
		self.assertIn("last 6", details()["vin"]["name"])

	def test_details_are_well_formed(self):
		groups = {group["code"] for group in product_kinds.detail_groups()}
		with open(
			frappe.get_app_path("erpnext", "setup", "setup_wizard", "data", "uom_data.json"), encoding="utf-8"
		) as handle:
			units = {unit["uom_name"] for unit in json.load(handle)}
		names = [detail["name"].casefold() for detail in details().values()]
		self.assertEqual(sorted({name for name in names if names.count(name) > 1}), [])
		for code, detail in details().items():
			with self.subTest(code):
				self.assertTrue(CODE_PATTERN.match(code))
				self.assertIn(detail["type"], DATA_TYPES)
				self.assertIn(detail["group"], groups)
				self.assertTrue(detail["help"].endswith("."))
				self.assertEqual(bool(detail.get("options")), detail["type"] in ("Select", "Multi Select"))
				self.assertEqual(bool(detail.get("units")), detail["type"] == "Measurement")
				self.assertLessEqual(set(detail.get("units") or []), units)
				for option, _label in detail.get("options") or []:
					self.assertTrue(OPTION_CODE_PATTERN.match(option), option)

	def test_kinds_name_only_known_details_and_media(self):
		roles = {"dimension_diagram", "datasheet", "manual", "sds", "certificate", "installation_guide"}
		for code, kind in kinds().items():
			with self.subTest(code):
				self.assertTrue(CODE_PATTERN.match(code))
				named = [
					*kind["required"],
					*kind["recommended"],
					*kind["versions"],
					*(kind.get("used") or []),
				]
				self.assertEqual([name for name in named if name not in details()], [])
				self.assertLessEqual(set(kind.get("documents") or []), roles)
				for name in kind["versions"]:
					# One item has one value for what tells it from the others.
					self.assertNotIn(details()[name]["type"], ("Multi Select", "Long Text"))

	def test_the_edition_is_raised_when_a_kind_asks_something_else(self):
		"""A family remembers the edition it came from, so another list needs another edition (D56)."""
		asked = {
			code: [kind["required"], kind["recommended"], kind["versions"], kind.get("used") or []]
			for code, kind in kinds().items()
		}
		checksum = hashlib.sha256(json.dumps(asked, sort_keys=True).encode()).hexdigest()[:16]
		self.assertRegex(edition(), r"^\d{4}-\d{2}-\d{2}(\.\d+)?$")
		self.assertEqual(
			(edition(), checksum),
			LAST_EDITION,
			"What a kind asks has changed. Give kinds.json a new edition (today's date, or .2 after it "
			"for a second one on the same day), and put it here with the new checksum.",
		)


class TestAddingAKind(PIMTestCase):
	def setUp(self):
		super().setUp()
		for detail in details().values():
			for unit in detail.get("units") or []:
				ensure_uom(unit)

	def test_samples_of_many_kinds_are_complete(self):
		"""A drill, a screw, a generator, food, a phone and so on: each kind asks enough and not too much."""
		for number, sample in enumerate(samples()):
			with self.subTest(sample["product"]):
				frappe.db.savepoint("kind_sample")
				self._check_sample(f"KIND-{number}", sample)
				frappe.db.rollback(save_point="kind_sample")

	def _check_sample(self, code, sample):
		family = add_kind(sample["kind"], used=sample["used"])["family"]
		asked = kind_details(kinds()[family], sample["used"])
		given = {*sample["values"], *sample["versions"]}
		self.assertEqual([row["code"] for row in asked if row["required"] and row["code"] not in given], [])
		product = make_model(
			code.lower().replace("-", "_"),
			sample["product"],
			family,
			values=[row for name, value in sample["values"].items() for row in value_rows(name, value)],
		)
		count = max((len(values) for values in sample["versions"].values()), default=1)
		for index in range(count):
			make_sku(
				product.name,
				make_item(f"{code}-{index}").name,
				variant_values=[
					row
					for name, values in sample["versions"].items()
					for row in value_rows(name, values[index])
				],
			)
		requirements = family_attribute_requirements(product, build_context(product))
		self.assertEqual([row.label for row in requirements if not row.is_satisfied], [])

	def test_the_family_carries_what_the_list_says(self):
		result = add_kind("paint")
		family = frappe.get_doc("PIM Product Family", result["family"])
		rows = {row.attribute: row for row in family.family_attributes}
		self.assertEqual(family.sent_abroad, "Ask First")
		self.assertTrue(rows["colour"].required and rows["colour"].variant_dimension)
		self.assertTrue(rows["coverage"].required and not rows["coverage"].variant_dimension)
		self.assertFalse(rows["touch_dry"].required)
		self.assertIn("flammable", family.description)
		self.assertNotIn("condition", rows)

	def test_what_the_list_ticks_is_yes_and_the_rest_is_not_answered(self):
		"""No is never guessed: a person says it (D55)."""
		marks = ("fragile", "contains_battery", "flammable")
		self.assertTrue(any(kind.get(mark) for kind in kinds().values() for mark in marks))
		for code in ("paint", "phones", "shoes"):
			family = frappe.get_doc("PIM Product Family", add_kind(code)["family"])
			self.assertEqual(
				[family.get(f"{mark}_answer") or "" for mark in marks],
				["Yes" if kinds()[code].get(mark) else "" for mark in marks],
			)

	def test_goods_sold_used_must_say_their_condition(self):
		add_kind("phones", used=1)
		rows = {
			row.attribute: row for row in frappe.get_doc("PIM Product Family", "phones").family_attributes
		}
		self.assertTrue(rows["condition"].required)
		self.assertIn("battery_health", rows)

	def test_used_is_ignored_where_goods_are_never_sold_used(self):
		self.assertFalse(preview_kind("medicines", used=1)["can_be_used"])
		self.assertNotIn("Condition", [row["label"] for row in preview_kind("medicines", used=1)["details"]])

	def test_a_second_kind_shares_the_details_of_the_first(self):
		add_kind("shoes")
		before = frappe.db.count("PIM Attribute", {"attribute_code": "colour"})
		result = add_kind("clothing")
		self.assertEqual((before, frappe.db.count("PIM Attribute", {"attribute_code": "colour"})), (1, 1))
		self.assertLess(result["made"], result["details"])

	def test_the_same_kind_is_not_made_twice(self):
		add_kind("shoes")
		self.assertTrue(preview_kind("shoes")["added"])
		with self.assertRaises(frappe.ValidationError):
			add_kind("shoes")

	def test_what_is_here_is_kept_and_only_added_to(self):
		group = make_group("own_group", "Own").name
		make_attribute("net_volume", "Contents", group, "Measurement", allowed_units=[{"uom": "Litre"}])
		make_attribute("finish", "Finish", group, "Select")
		make_option("finish", "shiny", "Gloss")
		row = {row["label"]: row for row in preview_kind("paint")["details"]}["Contents"]
		self.assertEqual(row["state"], "used")
		self.assertIn("Millilitre", row["adds"])
		add_kind("paint")
		kept = frappe.get_doc("PIM Attribute", "net_volume")
		self.assertEqual((kept.attribute_name, kept.attribute_group), ("Contents", group))
		self.assertEqual(kept.allowed_units[0].uom, "Litre")
		self.assertIn("Millilitre", [unit.uom for unit in kept.allowed_units])
		labels = frappe.get_all("PIM Attribute Option", {"attribute": "finish"}, pluck="option_label")
		self.assertEqual(labels.count("Gloss"), 1)
		self.assertIn("Matt", labels)

	def test_a_detail_set_up_another_way_is_left_out_and_named(self):
		make_attribute("coverage", "Coverage", make_group("own_group", "Own").name, "Decimal")
		self.assertEqual([row["label"] for row in preview_kind("paint")["left_out"]], ["Coverage"])
		result = add_kind("paint")
		self.assertEqual([row["label"] for row in result["left_out"]], ["Coverage"])
		self.assertEqual(frappe.db.get_value("PIM Attribute", "coverage", "data_type"), "Decimal")
		family = frappe.get_doc("PIM Product Family", "paint")
		self.assertNotIn("coverage", [row.attribute for row in family.family_attributes])

	def test_a_unit_erpnext_does_not_have_is_named_and_not_made(self):
		frappe.db.set_value("UOM", "Centilitre", "enabled", 0)
		self.assertEqual(preview_kind("paint")["missing_units"], ["Centilitre"])
		add_kind("paint")
		units = [unit.uom for unit in frappe.get_doc("PIM Attribute", "net_volume").allowed_units]
		self.assertNotIn("Centilitre", units)
		self.assertIn("Litre", units)

	def test_looking_saves_nothing(self):
		before = frappe.db.count("PIM Attribute"), frappe.db.count("PIM Product Family")
		search_kinds("paint")
		preview_kind("paint")
		self.assertEqual(before, (frappe.db.count("PIM Attribute"), frappe.db.count("PIM Product Family")))

	def test_a_failure_leaves_nothing_behind(self):
		before = frappe.db.count("PIM Attribute")
		make = product_kinds._make_family
		product_kinds._make_family = lambda *args: frappe.throw("stop")
		try:
			with self.assertRaises(frappe.ValidationError):
				add_kind("paint")
		finally:
			product_kinds._make_family = make
		self.assertEqual(frappe.db.count("PIM Attribute"), before)

	def test_search_finds_a_kind_by_its_name_its_words_and_googles(self):
		self.assertEqual(search_kinds("generators")[0]["code"], "generators")
		self.assertIn("phones", [row["code"] for row in search_kinds("tecno")])
		self.assertIn("musical_instruments", [row["code"] for row in search_kinds("saxophones")])
		self.assertEqual(search_kinds("zzzz"), [])
		self.assertEqual(len(search_kinds()), len(kinds()))

	def test_only_a_manager_may(self):
		editor = make_user("kinds-editor@example.com", "PIM Editor").name
		frappe.set_user(editor)
		for call in (search_kinds, lambda: preview_kind("paint"), lambda: add_kind("paint")):
			with self.assertRaises(frappe.PermissionError):
				call()

	def test_a_manager_may(self):
		frappe.set_user(make_user("kinds-manager@example.com", "PIM Manager").name)
		self.assertEqual(add_kind("paint")["family"], "paint")

	def test_an_own_family_with_the_code_is_not_touched(self):
		own = make_attribute("own_detail", "Own", make_group("own_group", "Own").name, "Text").name
		make_family("paint", "Our Paint", [{"attribute": own}])
		with self.assertRaises(frappe.ValidationError):
			add_kind("paint")
		self.assertEqual(len(frappe.get_doc("PIM Product Family", "paint").family_attributes), 1)


class TestComparingWithTheNewestList(PIMTestCase):
	"""A family remembers its kind and edition, and a Manager can see what a newer list asks (D56)."""

	def setUp(self):
		super().setUp()
		for unit in {unit for detail in details().values() for unit in detail.get("units") or []}:
			ensure_uom(unit)

	def newer(self, **changes):
		"""The lists as a later release would have them."""
		later = {code: {**kind} for code, kind in kinds().items()}
		later["paint"].update(changes)
		self.enterContext(patch.object(product_kinds, "edition", lambda: "2027-01-31"))
		self.enterContext(patch.object(product_kinds, "kinds", lambda: later))
		return later

	def test_the_family_remembers_where_it_came_from_and_a_copy_does_not(self):
		add_kind("paint")
		family = frappe.get_doc("PIM Product Family", "paint")
		self.assertEqual((family.ready_made_kind, family.ready_made_edition), ("paint", edition()))
		for field in ("ready_made_kind", "ready_made_edition"):
			self.assertTrue(family.meta.get_field(field).no_copy)
		self.assertEqual(
			compare_with_newest("paint"),
			{"added_from": edition(), "newest": edition(), "state": "same"},
		)

	def test_a_newer_list_is_shown_and_changes_nothing(self):
		add_kind("paint")
		own = make_attribute("own_detail", "Our Own", make_group("own_group", "Own").name, "Text").name
		family = frappe.get_doc("PIM Product Family", "paint")
		family.append("family_attributes", {"attribute": own})
		family.save()
		paint = kinds()["paint"]
		self.newer(
			required=[code for code in paint["required"] if code not in ("coverage", "finish")]
			+ ["touch_dry", "alcohol_percent"],
			recommended=[code for code in paint["recommended"] if code != "touch_dry"]
			+ ["finish", "vehicle_make"],
		)
		before = frappe.get_doc("PIM Product Family", "paint").as_dict()
		names = {code: detail["name"] for code, detail in details().items()}
		result = compare_with_newest("paint")
		self.assertEqual((result["state"], result["newest"]), ("newer", "2027-01-31"))
		self.assertEqual(result["must_have"], [names["alcohol_percent"]])
		self.assertEqual(result["good_to_have"], [names["vehicle_make"]])
		self.assertEqual(result["now_must_have"], [names["touch_dry"]])
		self.assertEqual(result["now_good_to_have"], [names["finish"]])
		self.assertEqual(result["not_asked"], [names["coverage"], "Our Own"])
		self.assertEqual(frappe.get_doc("PIM Product Family", "paint").as_dict(), before)
		self.assertFalse(frappe.db.exists("PIM Attribute", "vehicle_make"))

	def test_used_goods_are_compared_with_what_used_goods_are_asked(self):
		add_kind("phones", used=1)
		self.newer()
		result = compare_with_newest("phones")
		self.assertEqual([result[key] for key in result if isinstance(result[key], list)], [[]] * 5)

	def test_a_kind_that_left_the_list_is_said_to_be_gone(self):
		add_kind("paint")
		del self.newer()["paint"]
		self.assertEqual(compare_with_newest("paint")["state"], "gone")

	def test_a_family_whose_kind_is_not_known_is_not_guessed(self):
		own = make_attribute("own_detail", "Own", make_group("own_group", "Own").name, "Text").name
		make_family("paint", "Our Paint", [{"attribute": own}])
		with self.assertRaises(frappe.ValidationError):
			compare_with_newest("paint")

	def test_only_a_manager_compares(self):
		add_kind("paint")
		frappe.set_user(make_user("compare-editor@example.com", "PIM Editor").name)
		with self.assertRaises(frappe.PermissionError):
			compare_with_newest("paint")
		frappe.set_user(make_user("compare-manager@example.com", "PIM Manager").name)
		self.assertEqual(compare_with_newest("paint")["state"], "same")
