# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Rough spots left after the pilot walks, closed in 0.11.

Pictures: the main picture can be replaced or taken off in one step, and the
product page can list its pictures. Offers: one enabled offer for each pack
of an item.
"""

import frappe

from cetech_pim.services.media import (
	add_product_picture,
	has_main_picture,
	product_pictures,
	remove_product_picture,
	replace_main_picture,
)
from cetech_pim.tests.base import PIMTestCase
from cetech_pim.tests.factories import (
	make_attribute,
	make_family,
	make_group,
	make_item,
	make_model,
	make_offer,
	make_sku,
	make_user,
)


class TestPicturesInOneStep(PIMTestCase):
	def setUp(self):
		super().setUp()
		group = make_group("pol_group", "Polish")
		note = make_attribute("pol_note", "Note", group.name, "Text")
		family = make_family("pol_family", "Polish Family", [{"attribute": note.name}])
		self.model = make_model(
			"pol_drill", "Polish Drill", family.name, [{"attribute": note.name, "value_text": "x"}]
		)
		self.editor = make_user("pol.editor@example.com", "PIM Editor")
		self.reviewer = make_user("pol.reviewer@example.com", "PIM Reviewer")
		frappe.clear_cache()

	def _upload(self, file_name, attached=True):
		fields = {
			"doctype": "File",
			"file_name": file_name,
			"content": b"pim-test-picture-" + file_name.encode(),
			"is_private": 1,
			"decode": False,
		}
		if attached:
			fields["attached_to_doctype"] = "PIM Product Model"
			fields["attached_to_name"] = self.model.name
		return frappe.get_doc(fields).insert(ignore_permissions=True)

	def _as(self, user):
		frappe.set_user(user.name)
		self.addCleanup(frappe.set_user, "Administrator")

	def _main_placements(self, enabled):
		return frappe.get_all(
			"PIM Product Media",
			filters={"product_model": self.model.name, "media_role": "primary_image", "enabled": enabled},
			pluck="name",
		)

	def test_editor_replaces_the_main_picture_in_one_call(self):
		self._as(self.editor)
		first = add_product_picture(self.model.name, self._upload("first.png").name)
		result = replace_main_picture(self.model.name, self._upload("second.png").name)

		self.assertEqual(result["replaced"], [first["product_media"]])
		self.assertEqual(self._main_placements(1), [result["product_media"]])
		self.assertEqual(self._main_placements(0), [first["product_media"]])
		# The old picture is kept as a record; it is only no longer on the product.
		self.assertTrue(frappe.db.exists("PIM Media Asset", first["media_asset"]))
		self.assertTrue(has_main_picture(self.model.name))

	def test_replace_also_works_when_there_is_no_main_picture_yet(self):
		self._as(self.editor)
		result = replace_main_picture(self.model.name, self._upload("only.png").name)
		self.assertEqual(result["replaced"], [])
		self.assertEqual(self._main_placements(1), [result["product_media"]])

	def test_a_refused_file_leaves_the_current_main_picture_in_place(self):
		self._as(self.editor)
		first = add_product_picture(self.model.name, self._upload("first.png").name)
		with self.assertRaises(frappe.ValidationError):
			replace_main_picture(self.model.name, self._upload("notes.txt").name)
		with self.assertRaises(frappe.ValidationError):
			replace_main_picture(self.model.name, self._upload("loose.png", attached=False).name)
		self.assertEqual(self._main_placements(1), [first["product_media"]])

	def test_removing_the_main_picture_leaves_the_product_without_one(self):
		self._as(self.editor)
		first = add_product_picture(self.model.name, self._upload("first.png").name)
		result = remove_product_picture(first["product_media"])
		self.assertEqual(result["product_model"], self.model.name)
		self.assertFalse(has_main_picture(self.model.name))
		self.assertEqual(frappe.db.get_value("PIM Product Media", first["product_media"], "enabled"), 0)
		# Asking again changes nothing and is not an error.
		remove_product_picture(first["product_media"])
		# A new main picture can be added straight away.
		add_product_picture(self.model.name, self._upload("again.png").name)
		self.assertTrue(has_main_picture(self.model.name))

	def test_reviewer_sees_the_pictures_and_cannot_replace_or_remove(self):
		self._as(self.editor)
		main = add_product_picture(self.model.name, self._upload("main.png").name)
		add_product_picture(self.model.name, self._upload("side.png").name, "alternate_image")
		listed = product_pictures(self.model.name)
		self.assertTrue(listed["can_change"])
		self.assertEqual([p["is_main"] for p in listed["pictures"]], [True, False])
		self.assertTrue(listed["pictures"][0]["url"].startswith("/private/files/"))
		self.assertEqual(listed["pictures"][0]["product_media"], main["product_media"])

		self._as(self.reviewer)
		seen = product_pictures(self.model.name)
		self.assertFalse(seen["can_change"])
		self.assertEqual(len(seen["pictures"]), 2)
		with self.assertRaises(frappe.PermissionError):
			remove_product_picture(main["product_media"])
		with self.assertRaises(frappe.PermissionError):
			replace_main_picture(self.model.name, self._upload("other.png").name)
		self.assertEqual(self._main_placements(1), [main["product_media"]])

	def test_a_removed_picture_is_no_longer_listed(self):
		self._as(self.editor)
		side = add_product_picture(self.model.name, self._upload("side.png").name, "alternate_image")
		self.assertEqual(len(product_pictures(self.model.name)["pictures"]), 1)
		remove_product_picture(side["product_media"])
		self.assertEqual(product_pictures(self.model.name)["pictures"], [])

	def test_only_pictures_can_be_removed_this_way(self):
		with self.assertRaises(frappe.ValidationError):
			remove_product_picture("PIM-PMED-does-not-exist")


class TestOnePackOnce(PIMTestCase):
	def setUp(self):
		super().setUp()
		group = make_group("pack_group", "Pack")
		note = make_attribute("pack_note", "Note", group.name, "Text")
		family = make_family("pack_family", "Pack Family", [{"attribute": note.name}])
		model = make_model(
			"pack_screw", "Pack Screw", family.name, [{"attribute": note.name, "value_text": "x"}]
		)
		self.item = make_item("PACK-SCREW-1")
		self.sku = make_sku(model.name, self.item.name)

	def test_the_same_pack_under_another_name_is_refused_with_the_other_named(self):
		make_offer("pack-box", self.sku.name, "Box of 200", 200, pack_unit="Box")
		with self.assertRaises(frappe.ValidationError) as caught:
			make_offer("pack-box-again", self.sku.name, "200 pieces", 200, pack_unit="Box")
		message = str(caught.exception)
		self.assertIn("Box of 200", message)
		# The first offer is named with its own plain code. Nothing spells the pack in letters.
		self.assertIn(frappe.db.get_value("PIM Sellable Offer", "pack-box", "store_sku"), message)
		self.assertNotIn("BX200", message)

	def test_one_unit_twice_is_refused_too(self):
		make_offer("pack-one", self.sku.name, "1 piece")
		with self.assertRaises(frappe.ValidationError):
			make_offer("pack-one-again", self.sku.name, "Single")

	def test_another_quantity_or_unit_or_item_is_a_different_pack(self):
		make_offer("pack-box", self.sku.name, "Box of 200", 200, pack_unit="Box")
		make_offer("pack-box-100", self.sku.name, "Box of 100", 100, pack_unit="Box")
		make_offer("pack-carton", self.sku.name, "Carton of 200", 200, pack_unit="Carton")
		other_model = frappe.get_doc("PIM Product Model", "pack_screw")
		other_sku = make_sku(other_model.name, make_item("PACK-SCREW-2").name)
		make_offer("pack-box-other", other_sku.name, "Box of 200", 200, pack_unit="Box")

	def test_a_disabled_offer_does_not_stand_in_the_way_and_cannot_be_enabled_into_a_clash(self):
		old = make_offer("pack-old", self.sku.name, "Old box", 200, pack_unit="Box", enabled=0)
		make_offer("pack-new", self.sku.name, "Box of 200", 200, pack_unit="Box")
		old.reload()
		old.enabled = 1
		with self.assertRaises(frappe.ValidationError):
			old.save()

	def test_a_pair_made_before_the_rule_can_still_be_saved_for_other_reasons(self):
		first = make_offer("pack-a", self.sku.name, "Box of 200", 200, pack_unit="Box")
		second = make_offer("pack-b", self.sku.name, "Box of 100", 100, pack_unit="Box")
		# Stands for a pair created before the rule existed.
		frappe.db.set_value(
			"PIM Sellable Offer", second.name, {"quantity": 200, "store_sku": first.store_sku}
		)
		second.reload()
		second.display_label = "Two hundred"
		second.save()
		self.assertEqual(second.display_label, "Two hundred")
		# Changing what makes the pack is checked again.
		second.pack_unit = "Carton"
		second.save()
		second.pack_unit = "Box"
		with self.assertRaises(frappe.ValidationError):
			second.save()


class TestCatalogueStaffLandOnThePim(PIMTestCase):
	def test_a_user_with_only_pim_roles_gets_the_pim_as_default_app(self):
		editor = make_user("home.editor@example.com", "PIM Editor")
		self.assertEqual(editor.default_app, "cetech_pim")
		frappe.set_user(editor.name)
		self.addCleanup(frappe.set_user, "Administrator")
		from frappe.apps import get_default_path

		self.assertEqual(get_default_path(), "/desk/product-information-management")

	def test_a_user_with_a_role_from_another_app_is_left_alone(self):
		mixed = make_user("home.mixed@example.com", "PIM Editor")
		frappe.db.set_value("User", mixed.name, "default_app", None)
		mixed.reload()
		mixed.append("roles", {"role": "Stock User"})
		mixed.save(ignore_permissions=True)
		self.assertFalse(mixed.default_app)
		stock = make_user("home.stock@example.com", "Stock User")
		self.assertFalse(stock.default_app)

	def test_a_default_app_already_chosen_is_kept(self):
		user = frappe.get_doc(
			{
				"doctype": "User",
				"email": "home.chosen@example.com",
				"first_name": "Chosen",
				"send_welcome_email": 0,
				"user_type": "System User",
				"default_app": "erpnext",
				"roles": [{"doctype": "Has Role", "role": "PIM Manager"}],
			}
		).insert(ignore_permissions=True)
		self.assertEqual(user.default_app, "erpnext")
