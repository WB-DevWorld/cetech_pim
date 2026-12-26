# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Selling units (D77): the pack a picture shows, who a pack is sold to, and whose a private paper is."""

import json
from unittest.mock import patch

import frappe

from cetech_pim import api
from cetech_pim.publication import snapshots
from cetech_pim.publication.contract import _walk
from cetech_pim.services import simple, unit_pictures, version_pictures
from cetech_pim.services.private_papers import DOCTYPE as PAPER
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
	make_option,
	make_private_file,
	make_product_media,
	make_sku,
	make_surface,
	make_system,
	make_user,
)
from cetech_pim.tests.test_company_skus import company
from cetech_pim.tests.test_private_papers import pdf

ELIGIBLE = frappe._dict(eligible=True, reasons=[])
PIECE, BOX, CARTON = "1", "12 box", "72 carton"


class SellingUnits(PIMTestCase):
	"""A toothbrush in red and blue, each sold by the piece, the box of 12 and the carton of 72."""

	def setUp(self):
		super().setUp()
		group = make_group("su_group", "Selling units")
		self.colour = make_attribute("su_colour", "Colour", group.name, "Select").name
		self.red = make_option(self.colour, "red", "Red").name
		self.blue = make_option(self.colour, "blue", "Blue").name
		family = make_family(
			"su_family",
			"Selling units",
			[{"attribute": self.colour, "variant_dimension": 1, "sort_order": 1}],
		)
		self.model = make_model("su_model", "Toothbrush", family.name, manufacturer_model="SU-1").name
		self.skus, self.offers = {}, {}
		for colour, option in (("red", self.red), ("blue", self.blue)):
			sku = make_sku(
				self.model,
				make_item(f"SU-{colour}", item_name=colour).name,
				variant_values=[{"attribute": self.colour, "value_option": option}],
			).name
			self.skus[colour] = sku
			self.offers[colour, PIECE] = make_offer(f"su-{colour}-1", sku, "1 piece").name
			self.offers[colour, BOX] = make_offer(
				f"su-{colour}-12", sku, "Box of 12", quantity=12, pack_unit="Box"
			).name
			self.offers[colour, CARTON] = make_offer(
				f"su-{colour}-72", sku, "Carton of 72", quantity=72, pack_unit="Carton"
			).name
		make_catalogue_complete(frappe.get_doc("PIM Product Model", self.model))
		self.main = frappe.db.get_value(
			"PIM Product Media", {"product_model": self.model, "media_role": "primary_image"}
		)
		self.box_picture = self._place("su_box", 10)
		self.carton_picture = self._place("su_carton", 20)
		self.side = self._place("su_side", 30)
		instance = make_instance(
			"su_store", "SU", make_system("woocommerce", "WooCommerce").name, base_url="https://s.example"
		)
		self.web = make_surface("su_web", "Web store", instance.name).name
		self.counter = make_surface("su_counter", "Shop counter", instance.name, surface_kind="POS").name

	def _place(self, code, order):
		asset = make_media_asset(
			code, code, source_type="External URL", external_url=f"https://p.example/{code}.jpg"
		)
		return make_product_media(self.model, asset.name, "alternate_image", sort_order=order).name

	def _mark(self, placement, *keys):
		return unit_pictures.mark(placement, json.dumps(list(keys)))

	def _listing(self, colour, key, surface=None):
		offer = self.offers[colour, key]
		surface = surface or self.web
		found = frappe.db.exists("PIM Listing", {"sellable_offer": offer, "sales_surface": surface})
		return found or make_listing(offer, surface).name

	def _sealed(self, colour, key):
		return _walk(self._listing(colour, key), require_content=False)

	def _asset(self, placement):
		return frappe.db.get_value("PIM Product Media", placement, "media_asset")


class TestThePackAPictureShows(SellingUnits):
	def test_a_sealed_copy_says_nothing_of_it_until_a_picture_is_marked(self):
		offer = self._sealed("red", CARTON)["offer"]
		self.assertNotIn("pictures", offer)
		self.assertNotIn("pictures_of_others", offer)
		self.assertNotIn("sold_to", offer)

	def test_a_shop_is_told_the_pictures_of_each_way_of_selling(self):
		self._mark(self.carton_picture, CARTON)
		self._mark(self.box_picture, BOX)
		carton = self._sealed("red", CARTON)["offer"]
		self.assertEqual(carton["pictures"], ["su_carton"])
		self.assertEqual(carton["pictures_of_others"], ["su_box"])
		self.assertEqual(
			self._sealed("blue", CARTON)["offer"]["pictures"],
			["su_carton"],
			"the mark is on the pack, whatever the colour",
		)
		piece = self._sealed("red", PIECE)
		self.assertEqual(piece["offer"]["pictures"], [])
		self.assertEqual(piece["offer"]["pictures_of_others"], ["su_box", "su_carton"])
		self.assertEqual(len(piece["media"]), 4, "the product keeps all its pictures")

	def test_a_picture_of_one_colour_s_box_is_that_colour_s_only(self):
		self._mark(self.box_picture, BOX)
		version_pictures.mark(self.box_picture, json.dumps([{"attribute": self.colour, "key": self.red}]))
		self.assertEqual(self._sealed("red", BOX)["offer"]["pictures"], ["su_box"])
		blue = self._sealed("blue", BOX)
		self.assertEqual(blue["offer"]["pictures"], [])
		self.assertEqual(blue["offer"]["pictures_of_others"], [], "it is a box, of another colour")
		self.assertEqual(blue["variant"]["pictures_of_others"], ["su_box"])

	def test_the_pictures_of_each_offer_for_other_apps(self):
		self.assertEqual(api.selling_unit_pictures(), {})
		self._mark(self.carton_picture, CARTON)
		self._mark(self.side, CARTON, BOX)
		version_pictures.mark(self.side, json.dumps([{"attribute": self.colour, "key": self.blue}]))
		carton, side = self._asset(self.carton_picture), self._asset(self.side)
		found = api.selling_unit_pictures()
		self.assertEqual(found[self.offers["red", CARTON]], [carton])
		self.assertEqual(found[self.offers["blue", CARTON]], [carton, side], "in the shared order")
		self.assertEqual(found[self.offers["blue", BOX]], [side])
		self.assertNotIn(self.offers["red", BOX], found, "an offer without a picture of its own is left out")
		self.assertNotIn(self.offers["red", PIECE], found)
		frappe.db.set_value("PIM Product Media", self.carton_picture, "only_where_chosen", 1)
		self.assertNotIn(self.offers["red", CARTON], api.selling_unit_pictures())

	def test_the_product_page_offers_the_ways_it_is_sold_and_shows_the_marks(self):
		page = self._mark(self.carton_picture, CARTON)
		self.assertEqual(
			page["picture_units"],
			[
				{"key": PIECE, "label": "1 piece"},
				{"key": BOX, "label": "Box of 12"},
				{"key": CARTON, "label": "Carton of 72"},
			],
		)
		marked = {row["product_media"]: row["units"] for row in page["pictures"]}
		self.assertEqual(marked[self.carton_picture], [{"key": CARTON, "label": "Carton of 72"}])
		self.assertEqual(marked[self.side], [])
		page = self._mark(self.carton_picture)
		self.assertFalse(any(row["units"] for row in page["pictures"]))

	def test_a_product_sold_one_way_has_nothing_to_tick(self):
		for (_colour, key), offer in self.offers.items():
			if key != PIECE:
				frappe.db.set_value("PIM Sellable Offer", offer, "enabled", 0)
		self.assertEqual(simple.product(self.model)["picture_units"], [])

	def test_a_way_it_is_not_sold_is_refused_and_so_is_a_document(self):
		with self.assertRaises(frappe.ValidationError):
			self._mark(self.carton_picture, "500 pallet")
		paper = make_media_asset(
			"su_sheet",
			"Sheet",
			"Document",
			source_type="External URL",
			external_url="https://p.example/s.pdf",
		)
		sheet = make_product_media(self.model, paper.name, "datasheet").name
		with self.assertRaises(frappe.ValidationError):
			self._mark(sheet, CARTON)

	def test_a_mark_stays_after_the_pack_is_no_longer_sold(self):
		self._mark(self.carton_picture, CARTON)
		for colour in ("red", "blue"):
			frappe.db.set_value("PIM Sellable Offer", self.offers[colour, CARTON], "enabled", 0)
		doc = frappe.get_doc("PIM Product Media", self.carton_picture)
		doc.alt_text = "A carton of toothbrushes"
		doc.save()
		self.assertEqual(doc.shown_units[0].unit_label, "Carton of 72")
		self.assertEqual(unit_pictures.still_sold(doc), [], "a copy of the picture does not take it along")
		page = self._mark(self.carton_picture)
		self.assertFalse(any(row["units"] for row in page["pictures"]), "and it can be taken off")

	def test_who_may_change_it_and_when(self):
		editor = make_user("su-editor@example.com", "PIM Editor")
		reviewer = make_user("su-reviewer@example.com", "PIM Reviewer")
		frappe.set_user(reviewer.name)
		with self.assertRaises(frappe.PermissionError):
			self._mark(self.carton_picture, CARTON)
		frappe.set_user(editor.name)
		page = self._mark(self.carton_picture, CARTON)
		self.assertTrue(page["can_edit"])
		frappe.set_user("Administrator")
		frappe.db.set_value("PIM Product Model", self.model, "editorial_state", "Approved")
		with self.assertRaises(frappe.ValidationError):
			self._mark(self.carton_picture, BOX)

	def test_a_mark_is_a_change_to_check_and_reaches_the_sealed_copy(self):
		listing = self._listing("red", CARTON)
		before = frappe.db.get_value("PIM Product Model", self.model, "editorial_revision")
		with (
			patch.object(snapshots, "authorize_publication_sources"),
			patch.object(snapshots, "evaluate_publication_eligibility", lambda _name: ELIGIBLE),
		):
			first = snapshots.prepare_publication_snapshot(listing)
			self.assertTrue(snapshots.snapshot_is_current(first.name))
			self._mark(self.carton_picture, CARTON)
			self.assertFalse(snapshots.snapshot_is_current(first.name))
			self._mark(self.carton_picture)
			self.assertTrue(snapshots.snapshot_is_current(first.name), "unmarked, it is the copy it was")
		self.assertGreater(frappe.db.get_value("PIM Product Model", self.model, "editorial_revision"), before)


class TestAdviceOnAPackWithoutAPicture(SellingUnits):
	def _advice(self):
		return [row for row in simple.product(self.model)["worth"] if row["part"] == "pictures"]

	def test_a_pack_sold_online_without_a_picture_of_its_own_is_advice(self):
		self.assertEqual(self._advice(), [], "nothing is listed online yet")
		self._listing("red", PIECE)
		self._listing("red", BOX, self.counter)
		self.assertEqual(self._advice(), [], "one piece needs no mark, and the counter is not online")
		self._listing("red", BOX)
		self.assertEqual(
			self._advice(),
			[{"part": "pictures", "text": "Add a picture of Box of 12, and press Pack on it to say so"}],
		)
		self._listing("blue", CARTON)
		self.assertEqual(
			self._advice()[0]["text"],
			"Add a picture of each of these, and press Pack on each to say so: Box of 12, Carton of 72",
		)
		self._mark(self.box_picture, BOX)
		self._mark(self.carton_picture, CARTON)
		self.assertEqual(self._advice(), [])

	def test_it_holds_nothing_up(self):
		self._listing("red", BOX)
		page = simple.product(self.model)
		self.assertTrue(self._advice())
		self.assertFalse([row for row in page["left"] if row["part"] == "pictures"])
		self.assertEqual(
			frappe.db.get_value("PIM Product Model", self.model, "base_publication_readiness"), "Ready"
		)


class TestWhoAPackIsSoldTo(SellingUnits):
	def test_a_way_of_selling_is_for_everyone_until_somebody_says_otherwise(self):
		offer = frappe.get_doc("PIM Sellable Offer", self.offers["red", CARTON])
		self.assertEqual(offer.sold_to, "Everyone")
		sold = simple.product(self.model)["versions"][0]["sold_as"]
		self.assertEqual({row["sold_to"] for row in sold}, {""})

	def test_the_page_says_it_beside_the_pack(self):
		frappe.db.set_value("PIM Sellable Offer", self.offers["red", CARTON], "sold_to", "Trade customers")
		red, blue = simple.product(self.model)["versions"]
		self.assertEqual(
			[(row["label"], row["sold_to"]) for row in red["sold_as"]],
			[("1 piece", ""), ("Box of 12", ""), ("Carton of 72", "Trade customers")],
		)
		self.assertEqual({row["sold_to"] for row in blue["sold_as"]}, {""})

	def test_the_sealed_copy_says_it_only_where_it_is_not_everyone(self):
		listing = self._listing("red", CARTON)
		with (
			patch.object(snapshots, "authorize_publication_sources"),
			patch.object(snapshots, "evaluate_publication_eligibility", lambda _name: ELIGIBLE),
		):
			first = snapshots.prepare_publication_snapshot(listing)
			offer = frappe.get_doc("PIM Sellable Offer", self.offers["red", CARTON])
			# An offer from before D77 holds nothing in the box.
			offer.db_set("sold_to", None)
			self.assertTrue(snapshots.snapshot_is_current(first.name))
			revision = frappe.db.get_value("PIM Listing", listing, "editorial_revision")
			offer.reload()
			offer.save()
			self.assertEqual(offer.sold_to, "Everyone")
			self.assertEqual(
				frappe.db.get_value("PIM Listing", listing, "editorial_revision"),
				revision,
				"saving an older offer is no change to check",
			)
			self.assertTrue(snapshots.snapshot_is_current(first.name))
			offer.sold_to = "Trade customers"
			offer.save()
			self.assertFalse(snapshots.snapshot_is_current(first.name))
		self.assertEqual(self._sealed("red", CARTON)["offer"]["sold_to"], "Trade customers")
		self.assertGreater(frappe.db.get_value("PIM Listing", listing, "editorial_revision"), revision)

	def test_an_editor_says_it_when_adding_a_pack(self):
		editor = make_user("su-pack-editor@example.com", "PIM Editor")
		frappe.set_user(editor.name)
		answer = simple.add_pack(self.model, "Pallet of 720", 720, "Pallet", "Trade customers")
		self.assertEqual((answer["added"], answer["failed"]), (2, []))
		for version in answer["product"]["versions"]:
			self.assertEqual(
				(version["sold_as"][-1]["label"], version["sold_as"][-1]["sold_to"]),
				("Pallet of 720", "Trade customers"),
			)
		with self.assertRaises(frappe.ValidationError):
			simple.add_pack(self.model, "Bag of 3", 3, "Bag", "Friends")

	def test_another_answer_is_refused_in_plain_words(self):
		offer = frappe.get_doc("PIM Sellable Offer", self.offers["red", BOX])
		offer.sold_to = "Wholesale"
		with self.assertRaises(frappe.ValidationError) as refused:
			offer.save()
		self.assertIn("Choose one of them", str(refused.exception))


class TestAPrivatePaperBelongsToACompany(SellingUnits):
	def setUp(self):
		super().setUp()
		self.ours = company("Selling Units One", "SU1")
		self.theirs = company("Selling Units Two", "SU2")
		self.editor = make_user("su-paper-editor@example.com", "PIM Editor").name
		self.reviewer = make_user("su-paper-reviewer@example.com", "PIM Reviewer").name
		self.manager = make_user("su-paper-manager@example.com", "PIM Manager").name

	def _keep_to(self, user, company):
		frappe.get_doc(
			{"doctype": "User Permission", "user": user, "allow": "Company", "for_value": company}
		).insert()

	def _paper(self, user=None, **values):
		code = frappe.generate_hash(length=8)
		file = make_private_file(f"su-paper-{code}.pdf", content=pdf(f"An invoice, {code}"))
		file.db_set("owner", user or self.editor)
		frappe.set_user(user or self.editor)
		try:
			return frappe.get_doc(
				{
					"doctype": PAPER,
					"product_model": self.model,
					"kind": "Supplier's invoice",
					"paper_file": file.file_url,
					**values,
				}
			).insert()
		finally:
			frappe.set_user("Administrator")

	def test_a_new_paper_gets_the_business_that_owns_the_goods(self):
		frappe.db.set_single_value("PIM Settings", "default_owning_business", None)
		self.assertNotIn(self._paper().company, (self.ours, self.theirs), "nobody owns the goods yet")
		frappe.db.set_single_value("PIM Settings", "default_owning_business", self.theirs)
		self.assertEqual(self._paper().company, self.theirs, "the one of PIM Settings")
		frappe.db.set_value("PIM Product Model", self.model, "owning_business", self.ours)
		self.assertEqual(self._paper().company, self.ours, "the product's own comes first")
		# Frappe fills a box called Company with the site's own company; the goods decide instead.
		paper = self._paper(self.manager, company=self.theirs)
		self.assertEqual(paper.company, self.ours)
		frappe.set_user(self.manager)
		paper.company = self.theirs
		paper.save()
		frappe.set_user("Administrator")
		self.assertEqual(
			frappe.db.get_value(PAPER, paper.name, "company"), self.theirs, "a Manager changes it afterwards"
		)

	def test_a_paper_from_before_stays_as_it_is(self):
		frappe.db.set_single_value("PIM Settings", "default_owning_business", None)
		paper = self._paper()
		paper.db_set("company", None)
		frappe.db.set_value("PIM Product Model", self.model, "owning_business", self.ours)
		paper.reload()
		paper.note = "Looked at by the manager"
		frappe.set_user(self.editor)
		paper.save()
		frappe.set_user("Administrator")
		self.assertFalse(frappe.db.get_value(PAPER, paper.name, "company"))

	def test_a_login_kept_to_one_company_does_not_see_another_company_s_papers(self):
		frappe.db.set_single_value("PIM Settings", "default_owning_business", None)
		old = self._paper()
		old.db_set("company", None)
		mine = self._paper(self.manager, company=self.ours)
		other = self._paper(self.manager, company=self.theirs)
		everything = {old.name, mine.name, other.name}
		for user in (self.reviewer, self.manager):
			with self.subTest(user=user):
				frappe.set_user(user)
				self.assertEqual(set(frappe.get_list(PAPER, pluck="name")) & everything, everything)
				frappe.set_user("Administrator")
				self._keep_to(user, self.ours)
				frappe.set_user(user)
				seen = set(frappe.get_list(PAPER, pluck="name")) & everything
				self.assertEqual(seen, {old.name, mine.name}, "its own company's, and those with none")
				self.assertTrue(frappe.has_permission(PAPER, "read", doc=mine.name))
				self.assertFalse(frappe.has_permission(PAPER, "read", doc=other.name))
				kept = frappe.get_doc("File", {"attached_to_doctype": PAPER, "attached_to_name": other.name})
				# Whoever uploaded a file still opens it: Frappe's own rule for a file's owner.
				self.assertEqual(kept.has_permission("read"), user == kept.owner, "nor its file")
				frappe.set_user("Administrator")

	def test_a_paper_for_another_company_s_goods_is_refused_before_it_is_lost_from_sight(self):
		frappe.db.set_single_value("PIM Settings", "default_owning_business", self.theirs)
		self._keep_to(self.editor, self.ours)
		with self.assertRaises(frappe.PermissionError) as refused:
			self._paper()
		self.assertIn("ask a PIM Manager", str(refused.exception))
		self.assertNotIn(self.theirs, str(refused.exception))
