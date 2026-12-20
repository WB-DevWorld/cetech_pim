# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Every PIM SKU has one permanent code, PIM-000001 and up.

The code is given by the PIM, never typed, never changed and never given to a
second SKU. The last class saves SKUs from several database connections at
the same moment, which is the case a counter usually gets wrong.

What "at the same moment" means on the database the pilot uses (MariaDB 11.8):
the late save is either made to wait, or refused with the error Frappe shows
as "Another transaction is blocking this one. Please try again in a few
seconds." The tests press Save again the way a person would. What must never
happen is two SKUs with one code, or a save that is lost without a word.
"""

import random
import threading
import time
import traceback

import frappe

from cetech_pim.services.sku_codes import (
	CODE_PATTERN,
	HIGHEST_NUMBER,
	SERIES_KEY,
	allocate_sku_code,
	code_number,
	ensure_code_counter,
	format_sku_code,
	store_sku_for,
)
from cetech_pim.tests.base import PIMTestCase
from cetech_pim.tests.factories import (
	default_uom,
	make_attribute,
	make_family,
	make_group,
	make_item,
	make_model,
	make_sku,
)


def _counter():
	row = frappe.db.sql("select `current` from `tabSeries` where `name` = %s", (SERIES_KEY,))
	return int(row[0][0]) if row else None


def _set_counter(number):
	frappe.db.sql("update `tabSeries` set `current` = %s where `name` = %s", (number, SERIES_KEY))


def _number(code):
	return int(code.split("-")[1])


def _model(code="code_model"):
	group = make_group(f"{code}_group", f"{code} group")
	attribute = make_attribute(f"{code}_note", f"{code} note", group.name, "Text")
	family = make_family(f"{code}_family", f"{code} family", [{"attribute": attribute.name}])
	return make_model(
		code, f"{code} product", family.name, [{"attribute": attribute.name, "value_text": "x"}]
	)


class TestSKUCodes(PIMTestCase):
	def setUp(self):
		super().setUp()
		ensure_code_counter()
		self.model = _model()

	def _sku(self, item_code, **kwargs):
		item = make_item(item_code, stock_uom=default_uom())
		return make_sku(self.model.name, item.name, **kwargs)

	def test_the_format_is_pim_and_six_digits(self):
		self.assertEqual(format_sku_code(1), "PIM-000001")
		self.assertEqual(format_sku_code(123), "PIM-000123")
		self.assertEqual(format_sku_code(999999), "PIM-999999")
		self.assertTrue(CODE_PATTERN.match("PIM-000001"))
		for wrong in ("PIM-1", "PIM-0000001", "ct-000001", "PIM-00000A", " PIM-000001"):
			self.assertIsNone(CODE_PATTERN.match(wrong), wrong)

	def test_codes_given_with_ct_before_d32_stay_valid(self):
		# D32 (20 Dec 2026): one prefix for every company and product, PIM- instead of CT-.
		self.assertTrue(CODE_PATTERN.match("CT-000001"))
		self.assertEqual(code_number("CT-000123"), 123)
		self.assertEqual(code_number("PIM-000123"), 123)
		for wrong in ("PIM-PM-00001", "PIM-SKU-00001", "KS-000001", "pim-000001"):
			self.assertIsNone(CODE_PATTERN.match(wrong), wrong)

	def test_a_number_given_with_ct_is_never_given_again_with_pim(self):
		before = _counter()
		old = self._sku("PIM-CODE-090")
		old_code = f"CT-{before + 1:06d}"
		frappe.db.set_value("PIM SKU", old.name, "sku_code", old_code)
		_set_counter(0)
		ensure_code_counter()
		self.assertGreaterEqual(_counter(), before + 1)
		_set_counter(before)
		new = self._sku("PIM-CODE-091")
		self.assertEqual(new.sku_code, format_sku_code(before + 2))
		self.assertEqual(frappe.db.get_value("PIM SKU", old.name, "sku_code"), old_code)

	def test_a_new_sku_receives_the_next_code(self):
		before = _counter()
		first = self._sku("PIM-CODE-001")
		second = self._sku("PIM-CODE-002")
		self.assertEqual(first.sku_code, format_sku_code(before + 1))
		self.assertEqual(second.sku_code, format_sku_code(before + 2))
		self.assertEqual(frappe.db.get_value("PIM SKU", first.name, "sku_code"), first.sku_code)
		self.assertEqual(_counter(), before + 2)
		# The ERPNext Item is not given the code and is not changed.
		self.assertEqual(frappe.db.get_value("Item", first.erp_item, "item_code"), "PIM-CODE-001")

	def test_a_code_sent_with_a_new_sku_is_ignored(self):
		before = _counter()
		sku = self._sku("PIM-CODE-010", sku_code="PIM-999999")
		self.assertEqual(sku.sku_code, format_sku_code(before + 1))
		other = self._sku("PIM-CODE-011", sku_code="MY-OWN-CODE")
		self.assertEqual(other.sku_code, format_sku_code(before + 2))

	def test_the_code_never_changes(self):
		sku = self._sku("PIM-CODE-020")
		code = sku.sku_code
		before = _counter()
		sku.sku_code = "PIM-000001" if code != "PIM-000001" else "PIM-000002"
		sku.variant_label = "Renamed"
		sku.save()
		self.assertEqual(sku.sku_code, code)
		sku.sku_code = None
		sku.save()
		self.assertEqual(sku.sku_code, code)
		sku.enabled = 0
		sku.save()
		sku.enabled = 1
		sku.save()
		self.assertEqual(frappe.db.get_value("PIM SKU", sku.name, "sku_code"), code)
		# Saving again does not use up numbers.
		self.assertEqual(_counter(), before)

	def test_a_copy_gets_its_own_code(self):
		sku = self._sku("PIM-CODE-030")
		item = make_item("PIM-CODE-031", stock_uom=default_uom())
		# "Duplicate" on the form leaves the code out. A copy made in code may carry it along;
		# either way the new SKU is given its own.
		self.assertFalse(frappe.copy_doc(sku, ignore_no_copy=False).sku_code)
		copy = frappe.copy_doc(sku)
		copy.erp_item = item.name
		copy.insert()
		self.assertNotEqual(copy.sku_code, sku.sku_code)
		self.assertEqual(_number(copy.sku_code), _number(sku.sku_code) + 1)

	def test_a_code_is_not_given_again_after_its_sku_is_deleted_or_disabled(self):
		first = self._sku("PIM-CODE-040")
		gone = first.sku_code
		frappe.delete_doc("PIM SKU", first.name)
		second = self._sku("PIM-CODE-041")
		self.assertEqual(_number(second.sku_code), _number(gone) + 1)
		second.enabled = 0
		second.save()
		third = self._sku("PIM-CODE-042")
		self.assertEqual(_number(third.sku_code), _number(gone) + 2)
		# Setting the counter up again never brings it below a number already given out,
		# also when the SKU that held the highest number is gone.
		frappe.delete_doc("PIM SKU", third.name)
		ensure_code_counter()
		fourth = self._sku("PIM-CODE-043")
		self.assertEqual(_number(fourth.sku_code), _number(gone) + 3)

	def test_a_refused_save_does_not_take_a_number(self):
		before = _counter()
		with self.assertRaises(frappe.ValidationError):
			make_sku(self.model.name, "PIM-CODE-NO-SUCH-ITEM")
		self.assertEqual(_counter(), before)
		sku = self._sku("PIM-CODE-050")
		self.assertEqual(sku.sku_code, format_sku_code(before + 1))

	def test_the_database_refuses_the_same_code_on_two_skus(self):
		first = self._sku("PIM-CODE-060")
		second = self._sku("PIM-CODE-061")
		with self.assertRaises(Exception) as caught:
			frappe.db.sql(
				"update `tabPIM SKU` set sku_code = %s where name = %s", (first.sku_code, second.name)
			)
		self.assertIn("sku_code", str(caught.exception))
		self.assertEqual(frappe.db.count("PIM SKU", {"sku_code": first.sku_code}), 1)

	def test_a_counter_set_back_steps_over_codes_that_are_in_use(self):
		first = self._sku("PIM-CODE-070")
		second = self._sku("PIM-CODE-071")
		_set_counter(_number(first.sku_code) - 1)
		third = self._sku("PIM-CODE-072")
		self.assertEqual(_number(third.sku_code), _number(second.sku_code) + 1)
		self.assertEqual(_counter(), _number(third.sku_code))

	def test_the_database_has_the_last_word_and_the_message_is_plain(self):
		"""If the same code were ever offered twice, the save is refused and nothing is overwritten."""
		from unittest.mock import patch

		first = self._sku("PIM-CODE-075")
		item = make_item("PIM-CODE-076", stock_uom=default_uom())
		with patch("cetech_pim.services.sku_codes.allocate_sku_code", lambda: first.sku_code):
			with self.assertRaises(frappe.ValidationError) as caught:
				make_sku(self.model.name, item.name)
		self.assertIn(first.sku_code, str(caught.exception))
		self.assertIn("already on another SKU", str(caught.exception))
		self.assertEqual(frappe.db.count("PIM SKU", {"sku_code": first.sku_code}), 1)

	def test_setting_up_the_counter_never_lowers_it(self):
		sku = self._sku("PIM-CODE-080")
		highest = _number(sku.sku_code)
		_set_counter(0)
		ensure_code_counter()
		self.assertEqual(_counter(), highest)
		_set_counter(highest + 500)
		ensure_code_counter()
		ensure_code_counter()
		self.assertEqual(_counter(), highest + 500)
		frappe.db.sql("delete from `tabSeries` where `name` = %s", (SERIES_KEY,))
		ensure_code_counter()
		self.assertEqual(_counter(), highest)
		frappe.db.sql("delete from `tabSeries` where `name` = %s", (SERIES_KEY,))
		self.assertEqual(allocate_sku_code(), format_sku_code(highest + 1))

	def test_the_last_code_is_the_end_and_says_so(self):
		_set_counter(HIGHEST_NUMBER - 1)
		self.assertEqual(allocate_sku_code(), "PIM-999999")
		with self.assertRaises(frappe.ValidationError) as caught:
			allocate_sku_code()
		self.assertIn("PIM-999999", str(caught.exception))
		self.assertEqual(_counter(), HIGHEST_NUMBER)

	def test_existing_skus_are_given_codes_oldest_first(self):
		from cetech_pim.patches.v0_9.backfill_sku_codes import execute

		kept = self._sku("PIM-CODE-090")
		newest = self._sku("PIM-CODE-091")
		middle = self._sku("PIM-CODE-092")
		oldest = self._sku("PIM-CODE-093")
		for name, created in (
			(oldest.name, "2026-01-01 08:00:00"),
			(middle.name, "2026-02-01 08:00:00"),
			(newest.name, "2026-03-01 08:00:00"),
		):
			frappe.db.sql(
				"update `tabPIM SKU` set sku_code = null, creation = %s where name = %s", (created, name)
			)
		modified = frappe.db.get_value("PIM SKU", oldest.name, "modified")
		before = _counter()
		execute()
		codes = {
			name: frappe.db.get_value("PIM SKU", name, "sku_code")
			for name in (oldest.name, middle.name, newest.name)
		}
		self.assertEqual(codes[oldest.name], format_sku_code(before + 1))
		self.assertEqual(codes[middle.name], format_sku_code(before + 2))
		self.assertEqual(codes[newest.name], format_sku_code(before + 3))
		self.assertEqual(frappe.db.get_value("PIM SKU", kept.name, "sku_code"), kept.sku_code)
		self.assertEqual(frappe.db.get_value("PIM SKU", oldest.name, "modified"), modified)
		# Running it again changes nothing.
		execute()
		self.assertEqual(_counter(), before + 3)
		self.assertEqual(frappe.db.get_value("PIM SKU", oldest.name, "sku_code"), codes[oldest.name])

	def test_the_sku_can_be_found_by_its_code(self):
		sku = self._sku("PIM-CODE-100")
		meta = frappe.get_meta("PIM SKU")
		field = meta.get_field("sku_code")
		self.assertTrue(field.read_only)
		self.assertTrue(field.unique)
		self.assertTrue(field.no_copy)
		self.assertTrue(field.in_list_view)
		self.assertIn("sku_code", [part.strip() for part in meta.search_fields.split(",")])
		from frappe.desk.search import search_link

		found = search_link("PIM SKU", sku.sku_code)
		self.assertEqual([row["value"] for row in found], [sku.name])

	def test_the_store_sku_is_the_code(self):
		self.assertEqual(store_sku_for("PIM-000123"), "PIM-000123")
		self.assertEqual(store_sku_for("PIM-000123", offer={"quantity": 1}), "PIM-000123")
		self.assertIsNone(store_sku_for(None))
		self.assertIsNone(store_sku_for(""))


class TestSKUCodesAtTheSameMoment(PIMTestCase):
	"""Several people saving at once, each on a database connection of their own.

	These tests commit, because a second connection cannot see or wait for work
	that is not committed. Everything they create is deleted again at the end.
	"""

	WORKERS = 8
	TRIES = 60

	def setUp(self):
		super().setUp()
		ensure_code_counter()
		frappe.db.commit()
		self.site = frappe.local.site
		self.sites_path = frappe.local.sites_path

	def _as_another_person(self, work, results, errors, refusals, started=None):
		"""Run `work` on a new connection, pressing Save again when told to try again."""
		frappe.init(self.site, sites_path=self.sites_path)
		frappe.connect()
		frappe.flags.in_test = True
		try:
			if started is not None:
				started()
			for _attempt in range(self.TRIES):
				frappe.db.rollback()
				try:
					value = work()
					frappe.db.commit()
				except frappe.QueryDeadlockError:
					frappe.db.rollback()
					refusals.append(1)
					time.sleep(random.uniform(0.01, 0.05))
					continue
				results.append(value)
				return
			errors.append("still told to try again after every try")
		except Exception:
			frappe.db.rollback()
			errors.append(traceback.format_exc())
		finally:
			frappe.destroy()

	def _run(self, jobs):
		results, errors, refusals = [], [], []
		barrier = threading.Barrier(len(jobs))
		threads = [
			threading.Thread(
				target=self._as_another_person,
				args=(job, results, errors, refusals, lambda: barrier.wait(timeout=30)),
			)
			for job in jobs
		]
		for thread in threads:
			thread.start()
		for thread in threads:
			thread.join(timeout=180)
		self.assertFalse([thread for thread in threads if thread.is_alive()], "a save never finished")
		self.assertEqual(errors, [])
		return results, len(refusals)

	def test_codes_taken_at_the_same_moment_are_all_different(self):
		before = _counter()
		total = self.WORKERS * 3
		codes, _refusals = self._run([allocate_sku_code] * total)
		self.assertEqual(len(codes), total)
		self.assertEqual(len(set(codes)), total)
		# A refused try gives its number back, so there are no holes either.
		self.assertEqual(sorted(codes), [format_sku_code(before + n) for n in range(1, total + 1)])
		frappe.db.rollback()
		self.assertEqual(_counter(), before + total)

	def test_a_second_save_cannot_pass_the_first(self):
		"""The first save holds the counter until it is committed. The second gets the next code."""
		before = _counter()
		first = allocate_sku_code()
		reached = threading.Event()
		results, errors, refusals = [], [], []
		thread = threading.Thread(
			target=self._as_another_person,
			args=(allocate_sku_code, results, errors, refusals, reached.set),
		)
		thread.start()
		self.assertTrue(reached.wait(timeout=30))
		thread.join(timeout=2)
		self.assertTrue(thread.is_alive(), "the second save did not wait for the first")
		self.assertEqual(results, [])
		frappe.db.commit()
		thread.join(timeout=120)
		self.assertFalse(thread.is_alive())
		self.assertEqual(errors, [])
		self.assertEqual(first, format_sku_code(before + 1))
		self.assertEqual(results, [format_sku_code(before + 2)])

	def test_skus_saved_at_the_same_moment_all_get_different_codes(self):
		stamp = frappe.generate_hash(length=6).lower()
		model = _model(f"race_{stamp}")
		items = [
			make_item(f"PIM-RACE-{stamp}-{index}", stock_uom=default_uom()) for index in range(self.WORKERS)
		]
		frappe.db.commit()
		self.addCleanup(self._remove, model, items)
		before = _counter()

		def save(item_name):
			def work():
				doc = frappe.get_doc(
					{"doctype": "PIM SKU", "product_model": model.name, "erp_item": item_name, "enabled": 1}
				).insert()
				return doc.name, doc.sku_code

			return work

		results, _refusals = self._run([save(item.name) for item in items])
		self.assertEqual(len(results), self.WORKERS)
		frappe.db.rollback()
		stored = dict(
			frappe.db.sql("select name, sku_code from `tabPIM SKU` where product_model = %s", (model.name,))
		)
		self.assertEqual(stored, dict(results))
		codes = sorted(stored.values())
		self.assertEqual(len(set(codes)), self.WORKERS)
		self.assertEqual(codes, [format_sku_code(before + n) for n in range(1, self.WORKERS + 1)])

	def _remove(self, model, items):
		frappe.db.rollback()
		frappe.set_user("Administrator")
		family = model.product_family
		for name in frappe.get_all("PIM SKU", filters={"product_model": model.name}, pluck="name"):
			frappe.delete_doc("PIM SKU", name, force=True, ignore_permissions=True)
		# The product's quality findings point at it by name and are not removed with it.
		frappe.db.delete(
			"PIM Quality Issue", {"entity_doctype": "PIM Product Model", "entity_name": model.name}
		)
		frappe.delete_doc("PIM Product Model", model.name, force=True, ignore_permissions=True)
		for item in items:
			frappe.delete_doc("Item", item.name, force=True, ignore_permissions=True)
		attributes = [row.attribute for row in frappe.get_doc("PIM Product Family", family).family_attributes]
		frappe.delete_doc("PIM Product Family", family, force=True, ignore_permissions=True)
		for attribute in attributes:
			group = frappe.db.get_value("PIM Attribute", attribute, "attribute_group")
			frappe.delete_doc("PIM Attribute", attribute, force=True, ignore_permissions=True)
			if group:
				frappe.delete_doc("PIM Attribute Group", group, force=True, ignore_permissions=True)
		frappe.db.commit()
