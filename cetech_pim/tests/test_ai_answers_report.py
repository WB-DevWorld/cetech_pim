# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""What staff did with the AI's answers, counted (D59)."""

import frappe

from cetech_pim.pim.report.pim_ai_answers.pim_ai_answers import PHOTOS, SUGGESTED, execute
from cetech_pim.services import check_in, check_in_measures
from cetech_pim.services.ai import decisions
from cetech_pim.tests.test_ai_writeups import StandIn, anthropic_ok, good_answer
from cetech_pim.tests.test_check_in import CheckInCase, reading


class TestAIAnswersReport(CheckInCase):
	def rows(self, **filters):
		return {row["what"]: row for row in execute(filters)[1]}

	def counts(self, row):
		return tuple(row[key] for key in ("as_written", "changed", "left_out", "waiting", "no_answer"))

	def read_and_made(self, name, brand, scanned=None, **answer):
		photo, _page = self.taken("pack_front", "pack_label")
		if scanned:
			check_in_measures.save_barcode(photo, scanned)
		self.read(photo, reading(**answer))
		return check_in.make_product(photo, name, "aiw_family", brand=brand, manufacturer_model="hch0016")

	def test_what_was_read_is_compared_with_what_the_person_gave(self):
		self.assertEqual(execute({"work": PHOTOS})[1], [])
		frappe.db.set_single_value("PIM Settings", "measure_at_check_in", 1)
		if not frappe.db.exists("Brand", "Ingco"):
			frappe.get_doc({"doctype": "Brand", "brand": "Ingco"}).insert()
		# The same name in other capitals, and a barcode somebody scanned as well.
		self.read_and_made("16oz INGCO Claw Hammer", "", scanned="4006381333931")
		# Another name, and no model number to be read.
		self.read_and_made("Ingco hammer, small", "Ingco", model="")
		# Read, and not made into a product yet: nobody has decided anything.
		waiting, _page = self.taken("pack_front", "pack_label")
		self.read(waiting, reading())

		rows = self.rows(work=PHOTOS)
		self.assertEqual(self.counts(rows["Name"]), (1, 1, 0, 0, 0))
		self.assertEqual(self.counts(rows["Kind of product"]), (2, 0, 0, 0, 0))
		self.assertEqual(self.counts(rows["Brand"]), (1, 0, 1, 0, 0))
		self.assertEqual(self.counts(rows["Model number"]), (1, 0, 0, 0, 1))
		self.assertEqual(self.counts(rows["Barcode"]), (1, 0, 0, 1, 0))
		self.assertEqual((rows["Name"]["answers"], rows["Name"]["share"]), (2, 50))
		self.assertEqual(execute({"work": PHOTOS, "from_date": "2099-01-01"})[1], [])

	def test_suggestions_are_counted_by_their_decision(self):
		self.as_user(self.editor)
		proposal = self.proposal_of(self.run_with(StandIn(anthropic_ok(good_answer()))))
		plain = [row for row in proposal.get("values") if not row.risk]
		decisions.decide(proposal.name, plain[0].name, "accept")
		decisions.decide(proposal.name, plain[1].name, "refuse")
		rows = self.rows(work=SUGGESTED, product_family=self.family.name)
		self.assertEqual(rows[plain[0].label]["as_written"], 1)
		self.assertEqual(rows[plain[1].label]["left_out"], 1)
		self.assertEqual(sum(row["answers"] for row in rows.values()), len(proposal.get("values")))
		self.assertTrue(sum(row["no_answer"] for row in rows.values()))
		self.assertEqual(self.rows(product_family="no_such_family"), {})

	def test_only_people_with_a_pim_role_see_it(self):
		frappe.set_user("Guest")
		self.assertRaises(frappe.PermissionError, execute)
