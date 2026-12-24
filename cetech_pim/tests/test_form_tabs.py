"""The long forms are split into tabs, and the first tab holds what a record cannot do without."""

import frappe
from frappe.tests.utils import FrappeTestCase

TABBED = {
	"PIM Product Model": ["Product", "Details", "Pictures and Items", "Selling", "Checking"],
	"PIM Listing": ["Listing", "Checking", "History"],
	"PIM SKU": ["Item", "Offers and Delivery"],
	"PIM Sellable Offer": ["Offer", "Listings and Delivery"],
	"PIM Localized Content": ["Words", "Google and Web Address"],
	"PIM Product Family": ["Family", "Pictures", "Stock and Delivery"],
	"PIM Sales Surface": ["Shop", "What It Shows"],
	"PIM Place": ["Place", "For Writers"],
	"PIM Offer Logistics": ["Size and Weight", "Handling"],
	"PIM Settings": ["Products", "Checking", "ERPNext Items"],
	"PIM AI Settings": ["Switch and Key", "Spending", "Pictures"],
}


class TestFormTabs(FrappeTestCase):
	def test_the_tabs_of_each_form(self):
		for doctype, labels in TABBED.items():
			with self.subTest(doctype=doctype):
				fields = frappe.get_meta(doctype).fields
				self.assertEqual(fields[0].fieldtype, "Tab Break")
				self.assertEqual([f.label for f in fields if f.fieldtype == "Tab Break"], labels)

	def test_what_must_be_filled_in_is_on_the_first_tab(self):
		for doctype in TABBED:
			tab = 0
			for field in frappe.get_meta(doctype).fields:
				tab += field.fieldtype == "Tab Break"
				if field.reqd and not field.read_only and not field.hidden and not field.default:
					with self.subTest(doctype=doctype, field=field.fieldname):
						self.assertEqual(tab, 1)
