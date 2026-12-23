# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""What each shop shows of a product's pictures, videos and documents (D42)."""

from unittest.mock import patch

import frappe

from cetech_pim import api
from cetech_pim.publication import snapshots
from cetech_pim.publication.contract import product_media
from cetech_pim.services import shop_media
from cetech_pim.services.shop_media import KEPT, OWN, SHARED, USUAL
from cetech_pim.tests.base import PIMTestCase
from cetech_pim.tests.factories import (
	make_attribute,
	make_catalogue_complete,
	make_family,
	make_group,
	make_instance,
	make_item,
	make_listing,
	make_media_asset,
	make_model,
	make_offer,
	make_product_media,
	make_sku,
	make_surface,
	make_system,
	make_user,
)

ELIGIBLE = frappe._dict(eligible=True, reasons=[])


def keeps():
	"""As if a store app that leaves a shop's own pictures alone were installed."""
	return patch.object(shop_media, "may_keep", lambda kind: kind != "Product Feed")


class TestShopMedia(PIMTestCase):
	def setUp(self):
		super().setUp()
		group = make_group("sm_group", "Shop media")
		voltage = make_attribute("sm_voltage", "Voltage", group.name, "Decimal")
		family = make_family("sm_family", "Shop media", [{"attribute": voltage.name, "required": 1}])
		self.model = make_model(
			"sm_model",
			"Shop media",
			family.name,
			[{"attribute": voltage.name, "value_decimal": 240}],
			manufacturer_model="SM-1",
		)
		sku = make_sku(self.model.name, make_item("SM-ITEM", item_name="Shop media").name)
		self.offer = make_offer("sm-each", sku.name, "Each", quantity=1)
		make_catalogue_complete(self.model)
		self.main = frappe.db.get_value(
			"PIM Product Media", {"product_model": self.model.name, "media_role": "primary_image"}
		)
		self.side = self._place("sm_side", 10)
		self.back = self._place("sm_back", 20)
		self.video = make_product_media(
			self.model.name,
			make_media_asset(
				"sm_video", "Video", "Video", source_type="External URL", external_url="https://v.example/1"
			).name,
			"video",
		).name
		system = make_system("woocommerce", "WooCommerce")
		instance = make_instance("sm_store", "SM Store", system.name, base_url="https://store.example")
		self.web = make_surface("sm_web", "Web store", instance.name)
		self.app = make_surface("sm_app", "Matlao app", instance.name, surface_kind="Marketplace")
		self.feed = make_surface("sm_feed", "Google", instance.name, surface_kind="Product Feed")

	def _place(self, code, order):
		asset = make_media_asset(
			code, code, "Image", source_type="External URL", external_url=f"https://p.example/{code}.jpg"
		)
		return make_product_media(self.model.name, asset.name, "alternate_image", sort_order=order).name

	def _codes(self, surface):
		media, _words = product_media(self.model.name, surface.name)
		return [row["asset_code"] for row in media if row["asset_kind"] == "Image"]

	def _choose(self, surface, **values):
		if "chosen" in values:
			values["chosen"] = frappe.as_json(values["chosen"])
		return shop_media.choose(self.model.name, surface.name, **values)

	def test_every_shop_shows_the_shared_set_until_someone_chooses(self):
		shared, words = product_media(self.model.name, self.web.name)
		self.assertIsNone(words)
		self.assertEqual(shared, product_media(self.model.name, self.app.name)[0])
		self.assertEqual(len(shared), 4)

	def test_an_own_choice_starts_from_the_shared_set_and_has_its_own_order(self):
		self._choose(self.app, pictures=OWN)
		self.assertEqual(len(self._codes(self.app)), 3)
		self._choose(self.app, chosen=[self.back, self.main])
		media, words = product_media(self.model.name, self.app.name)
		self.assertEqual(words, {"pictures": "own", "videos_and_documents": "shared"})
		pictures = [row for row in media if row["asset_kind"] == "Image"]
		self.assertEqual(pictures[0]["asset_code"], "sm_back")
		self.assertEqual([row["media_role"] for row in pictures], ["primary_image", "alternate_image"])
		self.assertIn("sm_video", [row["asset_code"] for row in media])
		self.assertEqual(len(self._codes(self.web)), 3, "the other shop is as it was")

	def test_videos_can_be_left_out_of_one_shop(self):
		self._choose(self.app, videos_and_documents=OWN, chosen=[])
		self.assertIn(
			"sm_video", [row["asset_code"] for row in product_media(self.model.name, self.app.name)[0]]
		)
		self._choose(self.app, chosen=[])
		self.assertNotIn(
			"sm_video", [row["asset_code"] for row in product_media(self.model.name, self.app.name)[0]]
		)
		self.assertEqual(len(self._codes(self.app)), 3)

	def test_an_own_choice_has_at_least_one_picture_of_this_product(self):
		self._choose(self.app, pictures=OWN)
		with self.assertRaisesRegex(frappe.ValidationError, "at least one picture"):
			self._choose(self.app, chosen=[])
		other = make_model("sm_other", "Other", self.model.product_family)
		stray = make_product_media(
			other.name, frappe.db.get_value("PIM Product Media", self.side, "media_asset"), "alternate_image"
		)
		with self.assertRaisesRegex(frappe.ValidationError, "another product"):
			self._choose(self.app, chosen=[stray.name])

	def test_a_picture_can_be_kept_out_of_the_shared_set(self):
		shop_media.set_shared(self.back, 0)
		self.assertNotIn("sm_back", self._codes(self.web))
		self._choose(self.app, pictures=OWN)
		self._choose(self.app, chosen=[self.back])
		self.assertEqual(self._codes(self.app), ["sm_back"])
		shop_media.set_shared(self.main, 0)
		self.assertEqual(frappe.db.get_value("PIM Product Media", self.main, "only_where_chosen"), 0)

	def test_kept_in_the_shop_sends_nothing_and_says_so(self):
		with keeps():
			self._choose(self.web, pictures=KEPT)
		media, words = product_media(self.model.name, self.web.name)
		self.assertEqual([row["asset_code"] for row in media], ["sm_video"])
		self.assertEqual(words["pictures"], "kept")

	def test_kept_in_the_shop_needs_a_store_app_that_leaves_pictures_alone(self):
		with patch.object(frappe, "get_hooks", lambda *args, **kwargs: []):
			self.assertFalse(shop_media.may_keep("Webstore"))
		with patch.object(shop_media, "may_keep", lambda kind: False):
			with self.assertRaisesRegex(frappe.ValidationError, "newer version"):
				self._choose(self.web, pictures=KEPT)
		with keeps(), self.assertRaisesRegex(frappe.ValidationError, "nothing|no pictures of its own"):
			self._choose(self.feed, pictures=KEPT)

	def test_a_shop_has_a_usual_and_a_product_can_differ(self):
		self.web.reload()
		self.web.usual_pictures = KEPT
		with keeps():
			self.web.save()
		self.assertEqual(self._codes(self.web), [])
		self._choose(self.web, pictures=SHARED)
		self.assertEqual(len(self._codes(self.web)), 3)
		self._choose(self.web, pictures=USUAL)
		self.assertEqual(self._codes(self.web), [])

	def test_a_choice_changes_no_approval_and_a_shared_tick_does(self):
		before = frappe.db.get_value("PIM Product Model", self.model.name, "editorial_revision")
		self._choose(self.app, pictures=OWN)
		self.assertEqual(
			frappe.db.get_value("PIM Product Model", self.model.name, "editorial_revision"), before
		)
		shop_media.set_shared(self.side, 0)
		self.assertGreater(
			frappe.db.get_value("PIM Product Model", self.model.name, "editorial_revision"), before
		)

	def test_a_choice_that_is_changed_back_reaches_the_shop_again(self):
		listing = make_listing(self.offer.name, self.web.name).name
		with (
			patch.object(snapshots, "authorize_publication_sources"),
			patch.object(snapshots, "evaluate_publication_eligibility", lambda _name: ELIGIBLE),
		):
			first = snapshots.prepare_publication_snapshot(listing)
			self._choose(self.web, pictures=OWN, chosen=[self.back])
			self.assertFalse(snapshots.snapshot_is_current(first.name))
			second = snapshots.prepare_publication_snapshot(listing)
			self.assertEqual(snapshots.latest_snapshot(listing).name, second.name)
			self._choose(self.web, pictures=USUAL)
			again = snapshots.prepare_publication_snapshot(listing)
			self.assertEqual(again.name, first.name, "the same content is the same capture")
			latest = snapshots.latest_snapshot(listing)
			self.assertEqual(latest.name, first.name)
			self.assertTrue(snapshots.snapshot_is_current(latest))
			self.assertEqual(latest.canonical_payload, first.canonical_payload)

	def test_who_may_choose(self):
		editor = make_user("sm-editor@example.com", "PIM Editor")
		manager = make_user("sm-manager@example.com", "PIM Manager")
		viewer = make_user("sm-viewer@example.com", "PIM Viewer")
		with self.set_user(getattr(viewer, "name", viewer)):
			self.assertRaises(frappe.PermissionError, self._choose, self.app, pictures=SHARED)
		with self.set_user(getattr(editor, "name", editor)):
			self._choose(self.app, pictures=SHARED)
		frappe.db.set_value("PIM Product Model", self.model.name, "editorial_state", "Approved")
		with self.set_user(getattr(editor, "name", editor)):
			self.assertRaises(frappe.PermissionError, self._choose, self.app, pictures=OWN)
		with self.set_user(getattr(manager, "name", manager)):
			self._choose(self.app, pictures=OWN)

	def test_a_listing_says_when_its_chosen_pictures_are_gone(self):
		listing = make_listing(self.offer.name, self.app.name, audiences=["retail"])
		self._choose(self.app, pictures=OWN)
		self._choose(self.app, chosen=[self.back])
		self.assertEqual(frappe.db.get_value("PIM Listing", listing.name, "listing_readiness"), "Ready")
		from cetech_pim.services.media import remove_product_picture

		remove_product_picture(self.back)
		row = frappe.db.get_value(
			"PIM Listing", listing.name, ["listing_readiness", "readiness_summary"], as_dict=True
		)
		self.assertEqual(row.listing_readiness, "Not Ready")
		self.assertIn("no longer on the product", row.readiness_summary)
		self._choose(self.app, pictures=SHARED)
		self.assertEqual(frappe.db.get_value("PIM Listing", listing.name, "listing_readiness"), "Ready")

	def test_a_placement_that_is_deleted_leaves_the_choices(self):
		self._choose(self.app, pictures=OWN)
		frappe.delete_doc("PIM Product Media", self.back)
		self.assertNotIn("sm_back", self._codes(self.app))

	def test_the_page_lists_every_shop_with_what_it_shows(self):
		page = self._choose(self.app, pictures=OWN)["shops"]
		rows = {row["surface"]: row for row in page["rows"]}
		self.assertEqual(rows[self.app.name]["now"]["pictures"], OWN)
		self.assertEqual(rows[self.app.name]["shown"]["pictures"][0], self.main)
		self.assertEqual(rows[self.web.name]["picked"]["pictures"], USUAL)
		self.assertEqual(rows[self.web.name]["shown"]["videos_and_documents"], [self.video])
		self.assertEqual(len(page["files"]), 4)

	def test_the_till_has_no_choice_because_an_item_holds_one_picture(self):
		till = make_surface("sm_till", "Shop till", self.web.external_instance, surface_kind="POS")
		with self.assertRaisesRegex(frappe.ValidationError, "one picture"):
			self._choose(till, pictures=SHARED)
		page = self._choose(self.app, pictures=SHARED)["shops"]
		self.assertNotIn(till.name, [row["surface"] for row in page["rows"]])

	def test_the_same_choice_on_many_products(self):
		with keeps():
			result = shop_media.choose_for_products(
				frappe.as_json([self.model.name, "no-such"]), self.web.name, pictures=KEPT
			)
		self.assertEqual(result["changed"], 1)
		self.assertEqual(len(result["refused"]), 1)
		self.assertEqual(self._codes(self.web), [])
		self.assertRaises(
			frappe.ValidationError,
			shop_media.choose_for_products,
			frappe.as_json([self.model.name]),
			self.web.name,
			pictures=OWN,
		)

	def test_other_apps_ask_for_one_shop_of_an_approved_product(self):
		self.assertIsNone(api.media_for_shop(self.model.name, self.app.name))
		frappe.db.set_value("PIM Product Model", self.model.name, "approval_current", 1)
		found = api.media_for_shop(self.model.name, self.app.name)
		self.assertEqual(found["pictures"], "shared")
		self.assertEqual(len(found["media"]), 4)
