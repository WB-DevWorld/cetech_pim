# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Products that customers asked for (D81 point 17): what a store app says, and what the PIM does with it.

The store app is played by the functions below, each under its own hook. The page's side is
`tests/js/test_pim_home_asked.js`.
"""

from unittest.mock import patch

import frappe

from cetech_pim.services import asked_for, product_path, simple
from cetech_pim.tests.base import PIMTestCase
from cetech_pim.tests.factories import (
	ensure_language,
	make_attribute,
	make_family,
	make_group,
	make_media_asset,
	make_private_file,
	make_product_media,
	make_user,
)

PRODUCT = "PIM Product Model"
HERE = "cetech_pim.tests.test_asked_for."
KEY = "REQ-1"
ROW = {
	"key": KEY,
	"words": "yellow rain boots, size 43",
	"line": "2 customers, 5 pieces",
	"mark": "Needed by 3 Jan 2027",
	"go": "/desk/customer-request/REQ-1",
}
CALLS = []


def asks():
	CALLS.append(("waiting", frappe.session.user))
	return [ROW, {"key": "REQ-2", "words": "  gas   hose ", "line": None}]


def asks_badly():
	return [
		None,
		"REQ-9",
		{"key": "REQ-3"},
		{"words": "no key"},
		{"key": "REQ-4", "words": "kettle", "go": "https://example.com/", "customer": "Somebody"},
	]


def asks_for_many():
	return [{"key": f"REQ-{number}", "words": f"thing {number}"} for number in range(30)]


def gives_no_list():
	return {"key": KEY, "words": "not a list"}


def fails(*args):
	frappe.throw("The store app's own trouble", frappe.PermissionError)


def waits_for(product):
	CALLS.append(("of", product))
	return {
		"line": "2 customers wait for this product",
		"why": "It needs a stock item.",
		"state": "needs_item",
		"go": "//example.com",
		"label": "Look at the request",
		"customer": "Somebody",
	}


def says_little(product):
	return {"line": "1 customer waits", "state": "something new"}


def says_nothing(*args):
	return None


def came(products):
	CALLS.append(("here", products))
	return [*products, "PIM-NOT-ASKED", None]


def takes(product, key):
	CALLS.append(("added", product, key))


def refuses(product, key):
	frappe.throw("This request was closed.", frappe.ValidationError)


def writes_and_fails(product, key):
	frappe.db.set_value(PRODUCT, product, "product_name", "Half done", update_modified=False)
	frappe.throw("No connection", frappe.PermissionError)


def store_app(**hooks):
	"""`frappe.get_hooks` that answers the four hooks with these functions, and others as the site does."""
	named = {
		asked_for.WAITING: hooks.get("waiting", []),
		asked_for.OF_PRODUCT: hooks.get("of_product", []),
		asked_for.GOODS_HERE: hooks.get("goods_here", []),
		asked_for.ADDED: hooks.get("added", []),
	}
	original = frappe.get_hooks

	def answer(name=None, *args, **kwargs):
		if name in named:
			return [HERE + path for path in named[name]]
		return original(name, *args, **kwargs)

	return patch("frappe.get_hooks", side_effect=answer)


class TestAskedFor(PIMTestCase):
	def setUp(self):
		super().setUp()
		ensure_language("en-GH")
		group = make_group("af_group", "Asked")
		make_attribute("af_material", "Material", group.name, "Text")
		make_family("af_tool", "Asked Tool", [{"attribute": "af_material", "required": 1}])
		self.editor = make_user("af.editor@example.test", "PIM Editor").name
		self.reviewer = make_user("af.reviewer@example.test", "PIM Reviewer").name
		self.viewer = make_user("af.viewer@example.test", "PIM Viewer").name
		self.outsider = make_user("af.sales@example.test", "Sales User").name
		frappe.db.set_single_value("PIM Settings", product_path.SWITCH, 0)
		CALLS.clear()
		frappe.set_user(self.editor)

	def tearDown(self):
		frappe.set_user("Administrator")
		super().tearDown()

	def groups(self):
		return {group["key"]: group for group in simple.home()["groups"]}

	def add(self, name="Rain boots", **more):
		return simple.add_product(name, "af_tool", **more)

	# ---- My Work

	def test_my_work_lists_them_after_what_was_sent_back_and_before_what_was_begun(self):
		self.add("Begun hammer")
		back = self.add("Returned hammer")["name"]
		frappe.db.set_value(
			PRODUCT, back, {"editorial_state": "Enrichment", "changes_requested_by": self.reviewer}
		)
		with store_app(waiting=["asks"]):
			home = simple.home()
		self.assertEqual([group["key"] for group in home["groups"]], ["sent_back", "asked_for", "mine"])
		asked = home["groups"][1]
		self.assertEqual((asked["count"], len(asked["rows"])), (2, 2))
		self.assertEqual(asked["rows"][0], ROW)
		self.assertEqual(
			asked["rows"][1], {"key": "REQ-2", "words": "gas hose", "line": "", "mark": "", "go": ""}
		)

	def test_it_is_asked_only_for_somebody_who_may_add_products(self):
		for user in (self.viewer, self.reviewer):
			frappe.set_user(user)
			with self.subTest(user=user), store_app(waiting=["asks"]):
				self.assertNotIn("asked_for", self.groups())
				self.assertIsNone(asked_for.one(KEY))
		self.assertEqual(CALLS, [])

	def test_without_a_store_app_or_with_one_that_fails_my_work_opens_as_before(self):
		before = simple.home()["groups"]
		for hooks in ([], ["says_nothing"], ["gives_no_list"]):
			with self.subTest(hooks=hooks), store_app(waiting=hooks):
				self.assertEqual(simple.home()["groups"], before)
		said = len(frappe.local.message_log or [])
		with store_app(waiting=["fails", "asks"]), patch.object(frappe, "log_error") as logged:
			self.assertEqual(self.groups()["asked_for"]["count"], 2)
		logged.assert_called_once()
		# Its own words stay out of this person's sight.
		self.assertEqual(len(frappe.local.message_log or []), said)

	def test_only_what_is_agreed_is_passed_on_and_no_link_leads_elsewhere(self):
		with store_app(waiting=["asks_badly"]):
			self.assertEqual(
				asked_for.waiting(), [{"key": "REQ-4", "words": "kettle", "line": "", "mark": "", "go": ""}]
			)
		for address in ("//example.com", "/\\example.com", "javascript:alert(1)", "desk/x", None, 7):
			with self.subTest(address=address):
				self.assertEqual(asked_for.address(address), "")
		self.assertEqual(asked_for.address("/desk/request/REQ-1"), "/desk/request/REQ-1")

	def test_a_long_list_is_counted_whole_and_shown_in_part(self):
		with store_app(waiting=["asks_for_many"]):
			part, whole = asked_for.group(6), asked_for.group(48)
		self.assertEqual((part["count"], len(part["rows"]), len(whole["rows"])), (30, 6, 30))

	# ---- adding the product

	def test_the_page_that_adds_it_gets_the_one_row(self):
		with store_app(waiting=["asks"]):
			self.assertEqual(asked_for.one(KEY), ROW)
			self.assertIsNone(asked_for.one("REQ-gone"))
			self.assertIsNone(asked_for.one(None))

	def test_the_store_app_is_told_which_product_it_is_and_the_page_goes_on_at_step_2(self):
		with store_app(added=["takes"]):
			made = self.add(asked=KEY)
		name = made["name"]
		self.assertEqual(made, {"name": name, "told": True, "route": ["product", name, "step-2"]})
		self.assertEqual(CALLS, [("added", name, KEY)])
		self.assertEqual(frappe.db.get_value(PRODUCT, name, product_path.FIELD), "Step 2")
		self.assertEqual(simple.product(name)["path"]["at"], "general")

	def test_a_product_nobody_asked_for_is_made_as_it_always_was(self):
		with store_app(added=["takes"]):
			made = self.add()
			self.assertEqual(set(made), {"name"})
			self.assertEqual(set(self.add("Other boots", asked="  ")), {"name"})
		self.assertEqual(CALLS, [])
		self.assertFalse(frappe.db.get_value(PRODUCT, made["name"], product_path.FIELD))

	def test_a_product_that_is_there_already_is_shown_before_anybody_is_told(self):
		first = self.add()["name"]
		with store_app(added=["takes"]):
			found = self.add(asked=KEY)
			self.assertIsNone(found["name"])
			self.assertEqual(found["twins"][0]["product"], first)
			self.assertEqual(CALLS, [])
			# Another name that looks like it is another product once the person says so.
			self.assertIsNone(self.add("Rain-Boots", asked=KEY)["name"])
			self.assertTrue(self.add("Rain-Boots", asked=KEY, different=1)["told"])

	def test_the_store_apps_refusal_reaches_the_person_in_its_own_words(self):
		with store_app(added=["refuses"]):
			with self.assertRaisesRegex(frappe.ValidationError, "This request was closed"):
				self.add(asked=KEY)

	def test_any_other_failure_leaves_the_product_and_takes_back_what_was_half_written(self):
		said = len(frappe.local.message_log or [])
		with store_app(added=["writes_and_fails", "takes"]), patch.object(frappe, "log_error") as logged:
			made = self.add(asked=KEY)
		self.assertFalse(made["told"])
		self.assertEqual(frappe.db.get_value(PRODUCT, made["name"], "product_name"), "Rain boots")
		self.assertEqual(CALLS, [("added", made["name"], KEY)])
		logged.assert_called_once()
		self.assertEqual(len(frappe.local.message_log or []), said)

	def test_with_no_store_app_to_tell_it_does_not_say_that_it_was_told(self):
		with store_app():
			self.assertFalse(self.add(asked=KEY)["told"])

	# ---- a product the PIM has already

	def test_a_product_the_pim_has_is_said_to_be_the_one(self):
		name = self.add()["name"]
		before = frappe.db.get_value(PRODUCT, name, ["modified", product_path.FIELD])
		with store_app(added=["takes"]):
			answer = asked_for.same(name, KEY)
		self.assertEqual(answer, {"name": name, "told": True, "route": ["product", name, "step-2"]})
		self.assertEqual(CALLS, [("added", name, KEY)])
		# The product itself is not changed by it.
		self.assertEqual(frappe.db.get_value(PRODUCT, name, ["modified", product_path.FIELD]), before)

	def test_who_may_say_so_is_whoever_adds_or_changes_products(self):
		name = self.add()["name"]
		for user in (self.viewer, self.outsider):
			frappe.set_user(user)
			with self.subTest(user=user), store_app(added=["takes"]):
				with self.assertRaises(frappe.PermissionError):
					asked_for.same(name, KEY)
		self.assertEqual(CALLS, [])

	def test_a_product_or_a_request_that_is_not_known_is_refused(self):
		with store_app(added=["takes"]):
			with self.assertRaises(frappe.DoesNotExistError):
				asked_for.same("no such product", KEY)
			with self.assertRaises(frappe.ValidationError):
				asked_for.same(self.add()["name"], " ")
		self.assertEqual(CALLS, [])

	# ---- the page of a product somebody waits for

	def test_the_products_page_says_who_waits_and_passes_on_only_what_is_agreed(self):
		name = self.add()["name"]
		with store_app(of_product=["says_nothing", "waits_for"]):
			told = simple.product(name)["asked_for"]
		self.assertEqual(
			told,
			{
				"line": "2 customers wait for this product",
				"why": "It needs a stock item.",
				"state": "needs_item",
				"go": "",
				"label": "Look at the request",
			},
		)
		self.assertEqual(CALLS, [("of", name)])
		with store_app(of_product=["says_little"]):
			self.assertEqual(simple.product(name)["asked_for"]["state"], "")

	def test_once_its_goods_came_the_row_leads_to_the_photos(self):
		"""The page opened at Step 1 by itself, but the row on My Work named the step reached before."""
		name = self.add()["name"]
		product_path.at_least(name, "general")

		def row():
			return next(row for row in simple.products()["rows"] if row["name"] == name)["step"]["key"]

		self.assertEqual(row(), "general")
		with store_app(goods_here=["says_nothing", "came"]):
			self.assertEqual(row(), "source")
			# One question for the whole list, and only about products without a main picture.
			self.assertEqual([what for what, _names in CALLS], ["here"])
			frappe.set_user("Administrator")
			file_doc = make_private_file("af_side.png")
			asset = make_media_asset("af_side", "The side", file=file_doc.name)
			make_product_media(name, asset.name, "packaging_image")
			frappe.set_user(self.editor)
			self.assertEqual(row(), "general")
		with store_app(goods_here=["fails"]), patch.object(frappe, "log_error") as logged:
			self.assertEqual(row(), "general")
		logged.assert_called_once()

	def test_the_products_page_opens_whatever_the_store_app_does(self):
		name = self.add()["name"]
		for hooks in ([], ["says_nothing"]):
			with self.subTest(hooks=hooks), store_app(of_product=hooks):
				self.assertIsNone(simple.product(name)["asked_for"])
		with store_app(of_product=["fails"]), patch.object(frappe, "log_error") as logged:
			self.assertIsNone(simple.product(name)["asked_for"])
		logged.assert_called_once()
