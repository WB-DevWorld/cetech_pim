"""Deleting a product or a listing that has been approved (decision D27), the way Frappe 16.60 asks.

Since Frappe 16.60 the Delete button of a form first asks the server which records are linked to
the one being deleted (`frappe.desk.form.linked_with.get_linked_docs_to_delete`) and, when there are
any, offers "Delete All": the linked records first, the record itself last, in one request. The
PIM's refusal sits in the record's `on_trash`, which runs only when the record itself is deleted, so
a Manager pressing Delete on an approved listing was shown Frappe's "Delete All Documents" box with
the listing's store plan, sealed copy and log in it (team 1's pilot, J3, 24 Nov 2026), where Frappe
16.52 had given the PIM's refusal at once.

The two routes are replaced, through `override_whitelisted_methods` in hooks.py, by the guards
below. They give the PIM's refusal before any list is shown or anything is deleted, both for the
record itself and for an approved product or listing among the records Frappe would delete with it.
Everyone else, and every record the rule does not cover, goes on to Frappe's own route unchanged.
"""

import frappe
from frappe import _

from cetech_pim.services.review import may_delete_approved, refuse_deleting_approved

GUARDED_DOCTYPES = ("PIM Product Model", "PIM Listing")
LINKED_DOCS_TO_DELETE = "frappe.desk.form.linked_with.get_linked_docs_to_delete"
DELETE_ALL_LINKED_DOCS = "frappe.desk.form.linked_with.delete_all_linked_docs"
TITLE_FIELD = {"PIM Product Model": "product_name", "PIM Listing": "listing_title"}


def _approved_label(doctype, name):
	"""The name staff know an approved product or listing by; None when it is not one."""
	if doctype not in GUARDED_DOCTYPES or not name:
		return None
	values = frappe.db.get_value(doctype, name, ["approved_on", TITLE_FIELD[doctype]], as_dict=True)
	if not values or not values.approved_on:
		return None
	return values.get(TITLE_FIELD[doctype]) or name


def _refuse_for_the_record(doctype, name):
	if doctype in GUARDED_DOCTYPES and name and frappe.db.exists(doctype, name):
		refuse_deleting_approved(frappe.get_doc(doctype, name))


def _refuse_for_linked_records(docs):
	if may_delete_approved():
		return
	for row in docs or []:
		row = frappe._dict(row)
		label = _approved_label(row.get("doctype"), row.get("name"))
		if not label:
			continue
		if row.doctype == "PIM Listing":
			message = _(
				"This cannot be deleted, because the listing {0} is built on it, has been approved and "
				"would be deleted with it. To take this out of use, untick Enabled on it instead."
			)
		else:
			message = _(
				"This cannot be deleted, because the product {0} is built on it, has been approved and "
				"would be deleted with it. To take this out of use, untick Enabled on it instead."
			)
		frappe.throw(message.format(frappe.bold(label)), frappe.ValidationError)


@frappe.whitelist()
def get_linked_docs_to_delete(doctype: str, name: str) -> dict:
	_refuse_for_the_record(doctype, name)
	result = frappe.call(frappe.get_attr(LINKED_DOCS_TO_DELETE), doctype=doctype, name=name)
	_refuse_for_linked_records((result or {}).get("docs"))
	return result


@frappe.whitelist()
def delete_all_linked_docs(docs=None, root_doctype: str | None = None, root_name: str | None = None):
	_refuse_for_the_record(root_doctype, root_name)
	if docs:
		_refuse_for_linked_records(frappe.parse_json(docs))
	return frappe.call(
		frappe.get_attr(DELETE_ALL_LINKED_DOCS), docs=docs, root_doctype=root_doctype, root_name=root_name
	)
