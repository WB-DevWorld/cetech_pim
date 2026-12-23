# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Adding a picture to a product in one step.

The product page uploads a file as an attachment of the product, then calls
`add_product_picture`. Each check runs as the role named in it.
"""

import frappe

from cetech_pim.services.media import (
	add_product_picture,
	has_main_picture,
	product_pictures,
	remove_product_picture,
)
from cetech_pim.services.quality_presentation import destination_for
from cetech_pim.tests.base import PIMTestCase
from cetech_pim.tests.factories import (
	make_attribute,
	make_family,
	make_group,
	make_media_asset,
	make_model,
	make_product_media,
	make_user,
)


class TestProductPicture(PIMTestCase):
	def setUp(self):
		super().setUp()
		group = make_group("pic_group", "Picture")
		note = make_attribute("pic_note", "Note", group.name, "Text")
		family = make_family("pic_family", "Picture Family", [{"attribute": note.name}])
		self.model = make_model(
			"pic_drill", "Picture Drill", family.name, [{"attribute": note.name, "value_text": "x"}]
		)
		self.other = make_model(
			"pic_saw", "Picture Saw", family.name, [{"attribute": note.name, "value_text": "y"}]
		)
		self.family, self.note = family, note
		self.editor = make_user("pic.editor@example.com", "PIM Editor")
		self.reviewer = make_user("pic.reviewer@example.com", "PIM Reviewer")
		self.viewer = make_user("pic.viewer@example.com", "PIM Viewer")
		self.manager = make_user("pic.manager@example.com", "PIM Manager")
		frappe.clear_cache()

	def _upload(self, file_name="drill.png", product=None, attached=True, owner=None):
		"""Stands for the upload box: a private file attached to the product, owned by the person adding it."""
		fields = {
			"doctype": "File",
			"file_name": file_name,
			"content": b"pim-test-picture-" + file_name.encode(),
			"is_private": 1,
			"decode": False,
		}
		if attached:
			fields["attached_to_doctype"] = "PIM Product Model"
			fields["attached_to_name"] = (product or self.model).name
		file_doc = frappe.get_doc(fields)
		file_doc.insert(ignore_permissions=True)
		if owner:
			frappe.db.set_value("File", file_doc.name, "owner", owner, update_modified=False)
		return file_doc

	def _as(self, user):
		frappe.set_user(user.name)
		self.addCleanup(frappe.set_user, "Administrator")

	def test_a_product_with_a_code_from_the_pim_takes_pictures(self):
		"""Found on screen on 20 Nov 2026: the picture's own code was built from the product's
		code as it stands, and a code the PIM gives (PIM-PM-00002) has letters it may not have."""
		product = frappe.get_doc(
			{
				"doctype": "PIM Product Model",
				"product_name": "Picture Grinder",
				"product_family": self.family.name,
				"lifecycle_status": "Active",
				"enabled": 1,
				"attribute_values": [{"attribute": self.note.name, "value_text": "z"}],
			}
		).insert()
		self.assertTrue(product.name.startswith("PIM-PM-"), product.name)
		main = self._upload("grinder.png", product=product, owner=self.editor.name)
		side = self._upload("grinder-side.png", product=product, owner=self.editor.name)
		top = self._upload("grinder-top.png", product=product, owner=self.editor.name)
		self._as(self.editor)
		stem = product.name.lower().replace("-", "_")
		self.assertEqual(add_product_picture(product.name, main.name)["media_asset"], f"{stem}_main")
		self.assertEqual(
			add_product_picture(product.name, side.name, "alternate_image")["media_asset"], f"{stem}_picture"
		)
		self.assertEqual(
			add_product_picture(product.name, top.name, "alternate_image")["media_asset"], f"{stem}_picture_2"
		)

	def test_the_product_is_held_while_a_picture_is_placed(self):
		"""Two placements on one product at the same moment must wait their turn, not collide."""
		from unittest.mock import patch

		picture = self._upload(owner=self.editor.name)
		self._as(self.editor)
		with patch.object(frappe.db, "get_value", wraps=frappe.db.get_value) as read:
			add_product_picture(self.model.name, picture.name)
		held = [
			call
			for call in read.call_args_list
			if call.kwargs.get("for_update") and call.args[:2] == ("PIM Product Model", self.model.name)
		]
		self.assertEqual(len(held), 1)

	def test_editor_adds_the_main_picture_in_one_call(self):
		picture = self._upload(owner=self.editor.name)
		self.assertTrue(self._open_media_issue())
		self._as(self.editor)
		result = add_product_picture(self.model.name, picture.name)
		frappe.set_user("Administrator")

		asset = frappe.get_doc("PIM Media Asset", result["media_asset"])
		self.assertEqual(asset.asset_code, "pic_drill_main")
		self.assertEqual(asset.asset_name, "Picture Drill (Primary Image)")
		self.assertEqual(asset.asset_kind, "Image")
		self.assertEqual(asset.source_type, "Frappe File")
		self.assertEqual(asset.file, picture.name)
		self.assertEqual(asset.owner, self.editor.name)
		placement = frappe.get_doc("PIM Product Media", result["product_media"])
		self.assertEqual(placement.product_model, self.model.name)
		self.assertEqual(placement.media_asset, asset.name)
		self.assertEqual(placement.media_role, "primary_image")
		self.assertEqual(placement.enabled, 1)
		self.assertEqual(result["media_role"], "primary_image")
		self.assertTrue(has_main_picture(self.model.name))
		# The product's own check for a missing primary image is satisfied by it.
		self.assertFalse(self._open_media_issue())
		# The file was not adopted, moved, or made public.
		row = frappe.db.get_value(
			"File",
			picture.name,
			["is_private", "attached_to_doctype", "attached_to_name", "owner"],
			as_dict=True,
		)
		self.assertEqual(row.is_private, 1)
		self.assertEqual(row.attached_to_doctype, "PIM Product Model")
		self.assertEqual(row.attached_to_name, self.model.name)
		self.assertEqual(row.owner, self.editor.name)

	def test_a_second_main_picture_is_refused_and_leaves_nothing_behind(self):
		self._as(self.editor)
		add_product_picture(self.model.name, self._upload("first.png").name)
		assets = frappe.db.count("PIM Media Asset")
		placements = frappe.db.count("PIM Product Media")
		with self.assertRaises(frappe.ValidationError) as caught:
			add_product_picture(self.model.name, self._upload("second.png").name)
		self.assertIn("already has a main picture", str(caught.exception))
		self.assertEqual(frappe.db.count("PIM Media Asset"), assets)
		self.assertEqual(frappe.db.count("PIM Product Media"), placements)

	def test_more_pictures_get_their_own_codes(self):
		self._as(self.editor)
		first = add_product_picture(self.model.name, self._upload("a.png").name, "alternate_image")
		second = add_product_picture(self.model.name, self._upload("b.gif").name, "alternate_image")
		self.assertEqual(first["media_asset"], "pic_drill_picture")
		self.assertEqual(second["media_asset"], "pic_drill_picture_2")
		self.assertFalse(has_main_picture(self.model.name))
		roles = frappe.get_all(
			"PIM Product Media", filters={"product_model": self.model.name}, pluck="media_role"
		)
		self.assertEqual(roles, ["alternate_image", "alternate_image"])

	def test_a_picture_of_another_kind_says_what_it_shows(self):
		"""The packaging, the product in use, a drawing: each in one step, as its own kind."""
		self._as(self.editor)
		add_product_picture(self.model.name, self._upload("front.png").name)
		drawing = add_product_picture(self.model.name, self._upload("sizes.png").name, "dimension_diagram")
		box = add_product_picture(self.model.name, self._upload("box.png").name, "packaging_image")
		add_product_picture(self.model.name, self._upload("side.png").name, "alternate_image")
		self.assertEqual(box["media_asset"], "pic_drill_packaging_image")
		self.assertEqual(drawing["media_asset"], "pic_drill_dimension_diagram")
		self.assertEqual(frappe.db.get_value("PIM Media Asset", box["media_asset"], "asset_kind"), "Image")
		told = product_pictures(self.model.name)
		# Main picture first, then in the order of the kinds, whatever order they were added in.
		self.assertEqual(
			[(picture["media_role"], picture["kind"]) for picture in told["pictures"]],
			[
				("primary_image", ""),
				("alternate_image", ""),
				("packaging_image", "Packaging Image"),
				("dimension_diagram", "Dimension Diagram"),
			],
		)
		offered = [kind["media_role"] for kind in told["kinds"]]
		for role in ("packaging_image", "in_use_image", "dimension_diagram", "technical_image", "swatch"):
			self.assertIn(role, offered)
		# The main picture and just another picture have buttons of their own; a flyer and a
		# datasheet are documents.
		for role in ("primary_image", "alternate_image", "flyer", "datasheet", "video"):
			self.assertNotIn(role, offered)
		# It is removed like any picture.
		remove_product_picture(box["product_media"])
		self.assertEqual(frappe.db.get_value("PIM Product Media", box["product_media"], "enabled"), 0)
		self.assertEqual(len(product_pictures(self.model.name)["pictures"]), 3)
		# A kind a PIM Manager has switched off is not offered and not taken.
		frappe.set_user("Administrator")
		frappe.db.set_value("PIM Media Role", "swatch", "enabled", 0)
		frappe.set_user(self.editor.name)
		self.assertNotIn(
			"swatch", [kind["media_role"] for kind in product_pictures(self.model.name)["kinds"]]
		)
		with self.assertRaises(frappe.ValidationError) as caught:
			add_product_picture(self.model.name, self._upload("colour.png").name, "swatch")
		self.assertIn("Choose what kind of picture this is", str(caught.exception))

	def test_only_a_picture_attached_to_this_product_is_accepted(self):
		loose = self._upload("loose.png", attached=False)
		elsewhere = self._upload("elsewhere.png", product=self.other)
		document = self._upload("notes.txt")
		self._as(self.editor)
		before = frappe.db.count("PIM Media Asset")
		for file_name, words in (
			(loose.name, "this product's own page"),
			(elsewhere.name, "this product's own page"),
			(document.name, "Choose a picture file"),
			("no-such-file", "was not uploaded"),
		):
			with self.subTest(file=file_name):
				with self.assertRaises(frappe.ValidationError) as caught:
					add_product_picture(self.model.name, file_name)
				self.assertIn(words, str(caught.exception))
		with self.assertRaises(frappe.ValidationError):
			add_product_picture(self.model.name, self._upload("role.png").name, "datasheet")
		with self.assertRaises(frappe.ValidationError):
			add_product_picture("no-such-product", self._upload("ghost.png").name)
		self.assertEqual(frappe.db.count("PIM Media Asset"), before)

	def test_viewer_and_reviewer_cannot_add_a_picture_and_manager_can(self):
		picture = self._upload("refused.png")
		for user in (self.viewer, self.reviewer):
			frappe.set_user(user.name)
			try:
				with self.subTest(user=user.name):
					with self.assertRaises(frappe.PermissionError):
						add_product_picture(self.model.name, picture.name)
			finally:
				frappe.set_user("Administrator")
		self.assertEqual(frappe.db.count("PIM Product Media", {"product_model": self.model.name}), 0)
		self._as(self.manager)
		result = add_product_picture(self.model.name, picture.name)
		self.assertEqual(result["media_asset"], "pic_drill_main")

	def test_the_missing_picture_finding_points_at_the_one_step_route(self):
		context = {
			"product_model": self.model.name,
			"creatable": {"PIM Product Media", "PIM Media Asset"},
			"readable": {"PIM Product Media"},
		}
		main = destination_for({"fieldname": "media", "finding_key": "media:primary_image"}, context)
		self.assertEqual(main["kind"], "here")
		self.assertIn("Add main picture", main["label"])
		# Other media roles keep the full form, and a reader who cannot create is not sent to a button they lack.
		sheet = destination_for({"fieldname": "media", "finding_key": "media:datasheet"}, context)
		self.assertEqual(sheet["kind"], "new")
		self.assertEqual(sheet["label"], "Add Product Media")
		# Someone who may place media but not create an asset cannot use the one-step route.
		placer = destination_for(
			{"fieldname": "media", "finding_key": "media:primary_image"},
			{"product_model": self.model.name, "creatable": {"PIM Product Media"}, "readable": set()},
		)
		self.assertEqual(placer["kind"], "new")
		reader = destination_for(
			{"fieldname": "media", "finding_key": "media:primary_image"},
			{"product_model": self.model.name, "creatable": set(), "readable": {"PIM Product Media"}},
		)
		self.assertEqual(reader["kind"], "list")

	def test_a_picture_is_described_and_the_words_go_out_once_approved(self):
		from cetech_pim.api import picture_descriptions
		from cetech_pim.services.media import describe_picture, product_pictures

		asset = make_media_asset(
			"pic_words", "Words", source_type="External URL", external_url="https://example.com/words.jpg"
		)
		placed = make_product_media(self.model.name, asset.name, "primary_image").name
		frappe.set_user(self.editor.name)
		describe_picture(placed, " Red <b>drill</b>  in its case ")
		self.assertEqual(
			product_pictures(self.model.name)["pictures"][0]["alt_text"], "Red drill in its case"
		)
		self.assertEqual(picture_descriptions(self.model.name), {})
		with self.assertRaises(frappe.ValidationError):
			describe_picture(placed, "x" * 251)
		frappe.set_user(self.viewer.name)
		with self.assertRaises(frappe.PermissionError):
			describe_picture(placed, "Something else")
		frappe.set_user("Administrator")
		frappe.db.set_value(
			"PIM Product Model", self.model.name, {"approval_current": 1, "editorial_state": "Approved"}
		)
		self.assertEqual(picture_descriptions(self.model.name), {"pic_words": "Red drill in its case"})
		frappe.set_user(self.editor.name)
		with self.assertRaises(frappe.ValidationError):
			describe_picture(placed, "Changed after approval")

	def _open_media_issue(self):
		return bool(
			frappe.db.exists(
				"PIM Quality Issue",
				{
					"entity_doctype": "PIM Product Model",
					"entity_name": self.model.name,
					"quality_rule": "missing_required_media",
					"status": "Open",
				},
			)
		)
