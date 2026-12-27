# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Starting a product from photos, and the AI's suggestions on the simple page (D37).

No test calls a provider: a stand-in answers in its place, as in `test_ai_writeups`.
"""

import io
import json

import frappe

from cetech_pim.services import check_in, local_text, simple
from cetech_pim.services.ai import page as ai_page
from cetech_pim.tests.factories import make_family, make_item, make_sku
from cetech_pim.tests.many import copies
from cetech_pim.tests.test_ai_writeups import (
	StandIn,
	WriteUpCase,
	anthropic_error,
	anthropic_ok,
	caller,
	openai_ok,
	patch,
	settings,
)

BARCODE = "4006381333931"


def png(shade):
	from PIL import Image

	buffer = io.BytesIO()
	Image.new("RGB", (40, 40), (shade, shade, shade)).save(buffer, format="PNG")
	return buffer.getvalue()


def reading(**changes):
	answer = {
		"photos": [
			{"photo": "P1", "text": "INGCO CLAW HAMER 16oz", "take_again": ""},
			{"photo": "P2", "text": "[unclear]", "take_again": "Hold the phone closer."},
		],
		"name": "16oz Ingco Claw Hammer",
		"brand": "Ingco",
		"model": "HCH0016",
		"barcode": BARCODE,
		"quantity": "1 piece",
		"kind": "aiw_family",
		"versions": [],
	}
	return answer | changes


class CheckInCase(WriteUpCase):
	def setUp(self):
		super().setUp()
		self.shade = 0

	def photo(self, name, slot):
		self.shade += 1
		file = frappe.get_doc(
			{
				"doctype": "File",
				"file_name": f"ci-{slot}-{self.shade}.png",
				"content": png(self.shade),
				"is_private": 1,
				"attached_to_doctype": "PIM Check In",
				"attached_to_name": name,
			}
		).insert()
		return check_in.add_photo(name, slot, file.name)

	def taken(self, *slots):
		self.as_user(self.editor)
		name = check_in.start()["name"]
		for slot in slots:
			page = self.photo(name, slot)
		return name, page

	def read(self, name, *responses):
		stand_in = StandIn(*(anthropic_ok(row) if isinstance(row, dict) else row for row in responses))
		with patch.object(caller, "_post", stand_in), patch.object(caller, "_sleep", lambda seconds: None):
			page = check_in.read(name)
		return page, stand_in


class TestPhotos(CheckInCase):
	def test_a_busy_provider_keeps_the_photos_waiting_and_the_page_says_so(self):
		name, _page = self.taken("pack_front")
		busy = [anthropic_error(529, "overloaded_error", "Overloaded") for _ in range(caller.TRIES)]
		page, _calls = self.read(name, *busy)
		self.assertEqual(page["read_state"], "Reading")
		self.assertIn("tries again by itself", page["read_message"])

	def test_photos_are_kept_in_order_and_a_new_one_replaces_the_old(self):
		name, page = self.taken("item_front", "pack_front", "pack_more", "pack_more")
		self.assertEqual(
			[row["slot"] for row in page["photos"]], ["pack_front", "pack_more", "pack_more", "item_front"]
		)
		before = page["photos"][0]["url"]
		page = self.photo(name, "pack_front")
		self.assertEqual(len(page["photos"]), 4)
		self.assertNotEqual(page["photos"][0]["url"], before)

	def test_looking_at_the_page_makes_nothing(self):
		self.as_user(self.editor)
		before = frappe.db.count("PIM Check In")
		self.assertEqual(check_in.state()["photos"], [])
		self.assertEqual(frappe.db.count("PIM Check In"), before)

	def test_only_who_may_add_products_takes_photos(self):
		self.as_user(self.viewer)
		with self.assertRaises(frappe.PermissionError):
			check_in.start()
		self.assertEqual(check_in.waiting(), [])

	def test_a_file_of_another_record_is_refused(self):
		name, _page = self.taken("pack_front")
		other = frappe.get_doc(
			{"doctype": "File", "file_name": "x.png", "content": png(200), "is_private": 1}
		).insert()
		with self.assertRaises(frappe.ValidationError):
			check_in.add_photo(name, "pack_back", other.name)

	def test_my_own_photos_come_first_and_empty_check_ins_take_no_place(self):
		"""The oldest fifty of everybody were read: whoever began one behind them never saw it again."""
		self.as_user(self.manager)
		theirs = check_in.start()["name"]
		self.photo(theirs, "pack_front")
		photo = frappe.db.get_value("PIM Check In Photo", {"parent": theirs})
		self.as_user(self.editor)
		copies("PIM Check In", theirs, 55, creation="2026-01-01")
		self.assertNotIn(f"{theirs}-1", [row["name"] for row in check_in.waiting()])
		copies("PIM Check In Photo", photo, 55, unique=("parent",))
		mine, _page = self.taken("pack_front")
		rows = [row["name"] for row in check_in.waiting()]
		self.assertEqual((rows[0], len(rows)), (mine, 50))
		# My Work shows six of them, says how many there are, and every one is one press away.
		page = simple.home()
		self.assertEqual((len(page["photos"]), page["photos_count"]), (6, 57))
		self.assertEqual(len(simple.group("photos", most=72)["rows"]), 57)

	def test_the_record_is_not_changed_from_a_form(self):
		name, _page = self.taken("pack_front")
		doc = frappe.get_doc("PIM Check In", name)
		doc.read_name = "Typed over"
		with self.assertRaises(frappe.ValidationError):
			doc.save()

	def test_photos_wait_for_whoever_finishes_them(self):
		name, _page = self.taken("pack_front")
		self.as_user(self.manager)
		row = next(row for row in check_in.waiting() if row["name"] == name)
		self.assertEqual(row["count"], 1)
		self.as_user(self.reviewer)
		with self.assertRaises(frappe.PermissionError):
			check_in.throw_away(name)
		self.as_user(self.editor)
		check_in.throw_away(name)
		self.assertFalse(frappe.db.exists("PIM Check In", name))


class TestMakingTheProduct(CheckInCase):
	def test_with_the_ai_off_the_person_types_and_the_photos_find_their_place(self):
		self.switch_on(enabled=0)
		name, page = self.taken("pack_front", "pack_label", "item_front", "item_side", "item_measure")
		self.assertFalse(page["reads"])
		made = check_in.make_product(name, "Claw Hammer 16oz", self.family.name, manufacturer_model="HCH0016")
		self.assertFalse(made["suggesting"])
		product = simple.product(made["name"])
		self.assertEqual(product["manufacturer_model"], "HCH0016")
		self.assertEqual([row["is_main"] for row in product["pictures"]].count(True), 1)
		self.assertEqual(len(product["pictures"]), 2)
		sources = frappe.get_all(
			"PIM Product Evidence", filters={"product_model": made["name"]}, pluck="source"
		)
		self.assertEqual(len(sources), 5)
		self.assertIn("Beside a ruler or tape", sources)
		with self.assertRaises(frappe.ValidationError):
			check_in.make_product(name, "Again", self.family.name)

	def test_a_stock_item_that_was_recognised_becomes_the_products_item(self):
		self.switch_on(enabled=0)
		make_item("CI-NAILS", item_name="Check in steel nails")
		nails = make_family("ci_nails", "Check in nails", []).name
		name, _page = self.taken("item_front")
		row = check_in.same("Check in steel nails")[0]
		self.assertEqual((row["item"], row["product"]), ("CI-NAILS", ""))
		made = check_in.make_product(name, "Check in steel nails", nails, erp_item="CI-NAILS")
		self.assertEqual(made["note"], "")
		self.assertEqual([row["item"] for row in simple.product(made["name"])["versions"]], ["CI-NAILS"])
		# An item that went to another product meanwhile does not cost the person the product.
		name, _page = self.taken("item_front")
		again = check_in.make_product(name, "Check in other nails", nails, erp_item="CI-NAILS")
		self.assertIn("CI-NAILS", again["note"])
		self.assertEqual(simple.product(again["name"])["versions"], [])

	def test_goods_never_taken_out_of_the_pack_show_the_pack(self):
		self.switch_on(enabled=0)
		name, _page = self.taken("pack_front", "pack_back", "carton")
		made = check_in.make_product(name, "Sealed Bulb", self.family.name)
		self.assertEqual(len(simple.product(made["name"])["pictures"]), 2)

	def test_a_pallet_is_photographed_with_the_pack_and_kept_as_evidence(self):
		"""D77: goods sold by the pallet. Like the carton, it is not a picture for customers by itself."""
		self.switch_on(enabled=0)
		name, page = self.taken("item_front", "pallet", "carton")
		self.assertIn({"slot": "pallet", "group": "pack", "label": "The pallet it came on"}, page["slots"])
		self.assertEqual([row["slot"] for row in page["photos"]], ["carton", "pallet", "item_front"])
		made = check_in.make_product(name, "Bulbs by the pallet", self.family.name)
		self.assertEqual(len(simple.product(made["name"])["pictures"]), 1)
		kept = frappe.get_all("PIM Product Evidence", filters={"product_model": made["name"]}, pluck="source")
		self.assertIn("The pallet it came on", kept)

	def test_what_is_printed_is_kept_and_suggestions_follow(self):
		name, _page = self.taken("pack_front", "pack_label")
		page, sent = self.read(name, reading())
		self.assertEqual(page["read_state"], "Read", page["read_message"])
		self.assertEqual(page["read"]["product_name"], "16oz Ingco Claw Hammer")
		self.assertEqual(page["read"]["family"], self.family.name)
		self.assertEqual(page["read"]["brand_as_printed"], "Ingco")
		self.assertEqual(page["photos"][1]["take_again"], "Hold the phone closer.")
		pictures = [
			part for part in sent.calls[0]["body"]["messages"][0]["content"] if part["type"] == "image"
		]
		self.assertEqual(len(pictures), 2)
		answer = {
			"texts": [
				{
					"field": "title",
					"value": "16oz Ingco Claw Hammer - For Nails",
					"evidence": ["E1"],
					"risk": "none",
				},
				{"field": "seo_title", "value": "Ingco Hammer", "evidence": ["E1"], "risk": "none"},
			],
			"specifications": [
				{
					"attribute": "aiw_material",
					"value": "Steel",
					"unit": "",
					"evidence": ["E1"],
					"risk": "none",
				}
			],
			"google_category": {"id": "", "evidence": []},
			"questions": [],
		}
		with patch.object(caller, "_post", StandIn(anthropic_ok(answer))):
			made = check_in.make_product(name, page["read"]["product_name"], self.family.name)
		self.assertTrue(made["suggesting"])
		note = frappe.db.get_value(
			"PIM Product Evidence", {"product_model": made["name"], "kind": "Note"}, "text"
		)
		self.assertIn("INGCO CLAW HAMER 16oz", note)
		self.assertIn(BARCODE, note)
		held = ai_page.suggestions(made["name"])
		self.assertEqual(
			{row["box"] for row in held["rows"]},
			{"text.title", "text.seo_title", f"details.{'aiw_material'}"},
		)
		self.assertEqual(held["rows"][0]["read_from"][0]["label"], "Front of the pack")
		# Nothing is filled in until someone says so.
		self.assertEqual(simple.product(made["name"])["text"]["title"], "16oz Ingco Claw Hammer")
		row = next(row for row in held["rows"] if row["box"] == "text.title")
		after = ai_page.answer(made["name"], held["proposal"], row["row"], 1)
		self.assertEqual(after["product"]["text"]["title"], "16oz Ingco Claw Hammer - For Nails")
		row = next(row for row in after["suggestions"]["rows"] if row["part"] == "details")
		after = ai_page.answer(made["name"], held["proposal"], row["row"], 0)
		self.assertEqual(len(after["suggestions"]["rows"]), 1)
		material = next(row for row in after["product"]["details"] if row["attribute"] == "aiw_material")
		self.assertIsNone(material["value"])

	def test_a_wrong_barcode_and_an_unknown_kind_are_not_kept(self):
		name, _page = self.taken("pack_front")
		page, _sent = self.read(name, reading(barcode="4006381333932", kind="no_such_kind"))
		self.assertEqual((page["read"]["barcode"], page["read"]["family"]), ("", ""))

	def test_a_reading_that_fails_says_why_and_the_person_goes_on(self):
		name, _page = self.taken("pack_front")
		page, _sent = self.read(name, anthropic_ok({}, text="not json"))
		self.assertEqual(page["read_state"], "Could not read")
		self.assertTrue(page["read_message"])

	def test_openai_reads_the_photos_the_same_way(self):
		self.switch_on(provider=settings.OPENAI)
		name, _page = self.taken("pack_front", "item_front")
		page, sent = self.read(name, openai_ok(reading()))
		self.assertEqual((page["read_state"], page["read"]["brand_as_printed"]), ("Read", "Ingco"))
		body = sent.calls[0]["body"]
		pictures = [part for part in body["input"][0]["content"] if part["type"] == "input_image"]
		self.assertEqual(len(pictures), 2)
		self.assertTrue(pictures[0]["image_url"].startswith("data:image/"))
		self.assertEqual(body["text"]["format"]["name"], "photo_reading")

	def test_the_limits_hold_for_reading_too(self):
		self.switch_on(monthly_limit=0.0001)
		name, _page = self.taken("pack_front")
		page, sent = self.read(name)
		self.assertEqual((page["read_state"], sent.calls), ("Could not read", []))
		self.assertIn("limit", page["read_message"])


class TestSameGoods(CheckInCase):
	def test_goods_that_came_before_are_found(self):
		item = make_item("CI-HAMMER", item_name="Ingco Claw Hammer 16oz", barcodes=[{"barcode": BARCODE}])
		# An Editor cannot list Items in ERPNext, and is still told.
		self.as_user(self.editor)
		self.assertEqual(check_in.same_goods(barcode=BARCODE)[0]["item"], item.name)
		self.assertEqual(check_in.same(product_name="ingco hammer")[0]["item"], item.name)
		frappe.set_user("Administrator")
		make_sku(self.product.name, item.name, variant_values=[{"attribute": "aiw_size", "value_integer": 1}])
		self.assertEqual(check_in.same_goods(barcode=BARCODE)[0]["product"], self.product.name)
		self.assertEqual(
			check_in.same_goods(product_name="hammer 16oz ingco")[0]["product"], self.product.name
		)
		self.assertEqual(check_in.same_goods(product_name="hammer"), [])

	def test_the_photos_go_to_the_product_that_is_there(self):
		name, _page = self.taken("pack_front")
		self.assertEqual(check_in.use_known_product(name, self.product.name)["name"], self.product.name)
		self.assertEqual(simple.product(self.product.name)["pictures"], [])
		self.assertEqual(
			frappe.db.count("PIM Product Evidence", {"product_model": self.product.name, "kind": "Picture"}),
			1,
		)

	def test_check_digits(self):
		for code, whole in ((BARCODE, True), ("4006381333932", False), ("96385074", True), ("123", False)):
			self.assertEqual(check_in.barcode_is_whole(code), whole, code)


class TestWordsForAPlace(CheckInCase):
	def setUp(self):
		super().setUp()
		if not frappe.db.exists("Country", "Togo"):
			frappe.get_doc({"doctype": "Country", "country_name": "Togo", "code": "tg"}).insert()
		self.place = (
			frappe.get_doc(
				{
					"doctype": "PIM Place",
					"place_name": "CI Togo",
					"place_kind": "Country",
					"country": "Togo",
					"languages": [{"locale": "fr"}],
					"local_facts": "Mains voltage is 220 V. A drill costs 25000 CFA.",
				}
			)
			.insert()
			.name
		)

	def test_words_are_suggested_from_the_places_facts_and_never_filled_in(self):
		self.as_user(self.editor)
		self.assertEqual(local_text.text(self.product.name, "fr", self.place)["suggest_state"], "ask")
		answer = {
			"title": "Perceuse Total",
			"short_description": "",
			"long_description": "",
			"note": "Le reste suffit.",
		}
		stand_in = StandIn(anthropic_ok(answer))
		with patch.object(caller, "_post", stand_in):
			page = local_text.suggest(self.product.name, "fr", self.place)
		sent = json.dumps(stand_in.calls[0]["body"]["messages"], ensure_ascii=False)
		self.assertIn("220 V", sent)
		self.assertNotIn("25000", sent)
		self.assertEqual(page["suggested"], {"title": "Perceuse Total"})
		self.assertEqual(page["boxes"]["title"], "")
		page = local_text.answer(self.product.name, "fr", "title", 1, self.place)
		self.assertEqual((page["boxes"]["title"], page["suggested"]), ("Perceuse Total", {}))
		with self.assertRaises(frappe.ValidationError):
			local_text.answer(self.product.name, "fr", "title", 1, self.place)

	def test_with_the_ai_off_nothing_is_offered(self):
		self.switch_on(enabled=0)
		self.as_user(self.editor)
		self.assertEqual(local_text.text(self.product.name, "fr", self.place)["suggest_state"], "")
		with self.assertRaises(frappe.ValidationError):
			local_text.suggest(self.product.name, "fr", self.place)
