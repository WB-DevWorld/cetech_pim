# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Every detail keeps who or what said it, and when (D68)."""

from unittest.mock import patch

import frappe
from frappe.utils import cint

from cetech_pim.publication.canonical import canonical_json
from cetech_pim.publication.contract import build_publication_contract
from cetech_pim.services import check_in, from_items, simple, value_source
from cetech_pim.services.ai import caller, decisions
from cetech_pim.tests.test_ai_writeups import StandIn, WriteUpCase, anthropic_ok, good_answer
from cetech_pim.tests.test_check_in import CheckInCase
from cetech_pim.tests.test_from_items import TestFromItems
from cetech_pim.tests.test_publication import TestPublicationContract
from cetech_pim.tests.test_sheet_changes import TestSheetChanges

VALUE = "PIM Product Attribute Value"
PRODUCT = "PIM Product Model"


def sources(parent, doctype=PRODUCT):
	return {
		row.attribute: (row.value_source, row.value_set_by)
		for row in frappe.get_all(
			VALUE,
			filters={"parent": parent, "parenttype": doctype},
			fields=["attribute", *value_source.FIELDS],
		)
	}


def as_before_d68(parent):
	"""The values as they lie on a site that is upgraded."""
	frappe.db.set_value(VALUE, {"parent": parent}, dict.fromkeys(value_source.FIELDS), update_modified=False)


class TestAPersonAndTheAI(WriteUpCase):
	def said(self, attribute, user=None):
		self.as_user(user or self.reviewer)
		details = simple.product(self.product.name)["details"]
		return next(row["said_by"] for row in details if row["attribute"] == attribute)

	def test_what_a_person_types_is_theirs_and_an_old_value_is_never_guessed(self):
		self.as_user(self.editor)
		simple.save(self.product.name, {"details": {"aiw_material": "Steel", "aiw_weight": "2"}})
		as_before_d68(self.product.name)
		simple.save(self.product.name, {"details": {"aiw_weight": "2.5"}})
		self.assertEqual(
			sources(self.product.name),
			{"aiw_material": (None, None), "aiw_weight": ("A person", self.editor.name)},
		)
		# The same words sent again are no new answer.
		simple.save(self.product.name, {"details": {"aiw_material": "Steel"}})
		self.assertEqual(sources(self.product.name)["aiw_material"], (None, None))
		self.assertEqual(self.said("aiw_material"), "")
		self.assertRegex(self.said("aiw_weight"), r"^Filled in by PIM Editor on .+\.$")

	def test_a_value_that_stays_keeps_who_said_it_when_another_person_saves(self):
		self.as_user(self.editor)
		simple.save(self.product.name, {"details": {"aiw_material": "Steel"}})
		before = frappe.db.get_value(VALUE, {"parent": self.product.name}, "value_set_on")
		self.as_user(self.manager)
		simple.save(self.product.name, {"details": {"aiw_weight": "3", "aiw_material": "Steel"}})
		self.assertEqual(sources(self.product.name)["aiw_material"], ("A person", self.editor.name))
		self.assertEqual(
			frappe.db.get_value(
				VALUE, {"parent": self.product.name, "attribute": "aiw_material"}, "value_set_on"
			),
			before,
		)

	def test_the_full_form_and_a_call_cannot_say_something_else(self):
		self.as_user(self.editor)
		doc = frappe.get_doc(PRODUCT, self.product.name)
		doc.append(
			"attribute_values",
			{
				"attribute": "aiw_material",
				"value_text": "Steel",
				"value_source": "ERPNext Item",
				"value_set_by": self.manager.name,
			},
		)
		doc.save()
		self.assertEqual(sources(doc.name)["aiw_material"], ("A person", self.editor.name))
		doc.attribute_values[0].value_source = "Sheet"
		doc.save()
		self.assertEqual(sources(doc.name)["aiw_material"], ("A person", self.editor.name))

	def test_an_accepted_suggestion_says_so(self):
		proposal = self.proposal_of(self.run_with(StandIn(anthropic_ok(good_answer()))))
		self.as_user(self.editor)
		decisions.decide(proposal.name, self.value(proposal, "Colour").name, "accept")
		decisions.decide(
			proposal.name, self.value(proposal, "Material").name, "change", value="Steel, plastic grip"
		)
		self.assertEqual(
			sources(self.product.name),
			{
				"aiw_colour": ("AI proposal", self.editor.name),
				"aiw_material": ("AI proposal, changed", self.editor.name),
			},
		)
		self.assertRegex(self.said("aiw_colour"), r"^Suggested by the AI, accepted by PIM Editor on ")
		self.assertRegex(self.said("aiw_material"), r"^Suggested by the AI, changed and accepted by ")
		self.assertEqual(self.said("aiw_colour", self.editor), "", "It is for whoever checks.")
		# A person's own word later takes its place.
		self.as_user(self.manager)
		simple.save(self.product.name, {"details": {"aiw_colour": "aiw_colour-white"}})
		self.assertEqual(sources(self.product.name)["aiw_colour"], ("A person", self.manager.name))

	def test_a_suggestion_after_which_nothing_else_is_marked_as_the_ais(self):
		with self.assertRaises(ValueError), value_source.said_by(value_source.AI):
			raise ValueError
		self.assertFalse(frappe.flags.pim_value_source)

	def test_several_choices_name_each_source_once(self):
		rows = [
			frappe._dict(value_source=source, value_set_by=self.editor.name, value_set_on="2026-12-25 10:00")
			for source in ("Sheet", "Sheet", "A person")
		]
		self.as_user(self.reviewer)
		words = value_source.in_words(rows)
		self.assertEqual((words.count("From a sheet"), words.count("Filled in by")), (1, 1))
		self.assertEqual(value_source.in_words([*rows, frappe._dict(value_source=None)]), "")

	def test_a_line_whose_attribute_is_gone_can_still_be_taken_out(self):
		self.as_user(self.editor)
		simple.save(self.product.name, {"details": {"aiw_material": "Steel", "aiw_weight": "2"}})
		frappe.db.set_value(
			VALUE, {"parent": self.product.name, "attribute": "aiw_material"}, "attribute", "aiw_gone"
		)
		doc = frappe.get_doc(PRODUCT, self.product.name)
		doc.set("attribute_values", [row for row in doc.attribute_values if row.attribute != "aiw_gone"])
		doc.save()
		self.assertEqual(sources(doc.name), {"aiw_weight": ("A person", self.editor.name)})


class TestTheCheckInPhotos(CheckInCase):
	def test_a_value_read_from_the_photos_says_so(self):
		self.switch_on(enabled=0)
		name, _page = self.taken("pack_front", "item_front")
		product = check_in.make_product(name, "Value Source Drill", self.family.name)["name"]
		photo, note = (
			frappe.get_all(
				"PIM Product Evidence", filters={"product_model": product, "kind": kind}, pluck="name"
			)
			for kind in ("Picture", "Note")
		)
		self.assertTrue(photo)
		self.assertEqual(value_source.of_proposal(product, photo[0]), "Check-in photos")
		self.assertEqual(value_source.of_proposal(product, f"{self.note},{photo[0]}"), "Check-in photos")
		self.assertEqual(value_source.of_proposal(product, photo[0], changed=True), "AI proposal, changed")
		self.assertEqual(value_source.of_proposal(product, self.note), "AI proposal")
		self.assertEqual(value_source.of_proposal(product, ""), "AI proposal")
		self.assertEqual(note, [], "Nothing was read, so nothing was kept.")
		# The whole way: the AI reads the product's evidence, and a person accepts a value.
		self.switch_on()
		evidence = frappe.get_all(
			"PIM Product Evidence",
			filters={"product_model": product},
			pluck="name",
		)
		answer = good_answer()
		for row in answer["specifications"]:
			row["evidence"] = [f"E{number}" for number in range(1, len(evidence) + 1)]
		stand_in = StandIn(anthropic_ok(answer))
		self.as_user(self.manager)
		with patch.object(caller, "_post", stand_in), patch.object(caller, "_sleep", lambda seconds: None):
			proposal = self.proposal_of(decisions_start(product))
		decisions.decide(proposal.name, self.value(proposal, "Material").name, "accept")
		self.assertEqual(sources(product)["aiw_material"], ("Check-in photos", self.manager.name))


def decisions_start(product):
	from cetech_pim.services.ai import proposals

	return proposals.start_write_up(product)


class TestASheet(TestSheetChanges):
	def test_only_what_the_sheet_changes_is_the_sheets(self):
		as_before_d68(self.product.name)
		self._run(
			[self._changed()[0], self._line(name="Sheet Matt Paint", finish="Silk", coats="2")], save=True
		)
		found = sources(self.product.name)
		self.assertEqual(found["sc_finish"], ("Sheet", self.editor.name))
		self.assertEqual({found[key] for key in ("sc_coats", "sc_weight", "sc_grade")}, {(None, None)})

	def test_a_new_product_of_a_sheet(self):
		self._run([self._changed()[0], self._line(name="Sheet New Paint", finish="Matt")], save=True)
		name = frappe.db.get_value(PRODUCT, {"product_name": "Sheet New Paint"})
		self.assertEqual(sources(name), {"sc_finish": ("Sheet", self.editor.name)})
		self.assertFalse(frappe.flags.pim_value_source)


class TestAnERPNextItem(TestFromItems):
	def test_the_versions_come_from_the_item(self):
		frappe.set_user(self.editor)
		self.addCleanup(frappe.set_user, "Administrator")
		made = self.make(["FI-PAINT"], self.paint)["made"][0]
		skus = frappe.get_all("PIM SKU", filters={"product_model": made["name"]}, pluck="name")
		self.assertEqual(len(skus), 2)
		for sku in skus:
			self.assertEqual(sources(sku, "PIM SKU"), {"fi_colour": ("ERPNext Item", self.editor)})


class TestWhatIsApprovedStaysAsItIs(TestPublicationContract):
	def test_the_sealed_copy_and_the_approval_do_not_change(self):
		built = self._approved("source")
		listing, model = built["listing"].name, built["model"].name
		as_before_d68(model)
		approval = (
			"editorial_state",
			"editorial_revision",
			"approved_revision",
			"approval_current",
		)
		fields = [field for field in approval if frappe.get_meta(PRODUCT).has_field(field)]
		sealed = canonical_json(build_publication_contract(listing))
		before = frappe.db.get_value(PRODUCT, model, fields)
		frappe.db.set_value(
			VALUE,
			{"parent": model},
			{"value_source": "AI proposal", "value_set_by": "Administrator", "value_set_on": "2026-12-25"},
		)
		self.assertEqual(canonical_json(build_publication_contract(listing)), sealed)
		self.assertNotIn("AI proposal", sealed)
		frappe.get_doc(PRODUCT, model).save()
		self.assertEqual(frappe.db.get_value(PRODUCT, model, fields), before)
		self.assertTrue(cint(before[1]))
		self.assertEqual(canonical_json(build_publication_contract(listing)), sealed)


# The cases above borrow only the set-up of the classes they build on, not their tests.
for _case, _base in (
	(TestASheet, TestSheetChanges),
	(TestAnERPNextItem, TestFromItems),
	(TestWhatIsApprovedStaysAsItIs, TestPublicationContract),
):
	for _name in dir(_base):
		if _name.startswith("test"):
			setattr(_case, _name, None)
del TestSheetChanges, TestFromItems, TestPublicationContract, _case, _base, _name
