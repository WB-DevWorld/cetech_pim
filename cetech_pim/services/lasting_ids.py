# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""An id that lasts, beside the code people read, on the product, the version and the pack (D54).

The readable codes come from counters in this site's database, and a restored backup takes the
counters back with it: a code that is already on a label or in a shop could then be given again.
This id is a UUID version 7 (RFC 9562). It depends on no counter, says nothing about the goods,
and is given once. It is kept when a record is renamed, never copied to another record, and not in
the sealed copy, so nothing has to be sealed again. People never see it.
"""

import uuid

import frappe

FIELD = "lasting_id"
DOCTYPES = ("PIM Product Model", "PIM SKU", "PIM Sellable Offer")


def new_lasting_id():
	return str(uuid.uuid7())


def keep_lasting_id(doc):
	"""From validate: a new record gets its own id, and an existing one keeps the id it has.

	Whatever is sent for it is ignored, as with the PIM code: the id is given, not entered.
	"""
	before = None if doc.is_new() else doc.get_doc_before_save()
	doc.lasting_id = (before and before.get(FIELD)) or new_lasting_id()


def give_missing_ids(doctype, chunk_size=200):
	"""Give each record that has none its id, oldest first. Gives back how many. Not `modified`."""
	names = frappe.get_all(
		doctype, filters={FIELD: ["is", "not set"]}, pluck="name", order_by="creation asc, name asc"
	)
	frappe.db.bulk_update(
		doctype,
		{name: {FIELD: new_lasting_id()} for name in names},
		chunk_size=chunk_size,
		update_modified=False,
	)
	return len(names)


def lasting_ids(listings):
	"""``{listing: {"product", "version", "pack"}}``: the lasting id of each, or None where it has none.

	A listing that is not here gives None.
	"""
	found = dict.fromkeys(listings)
	if not found:
		return found
	listing, pack, version, product = (
		frappe.qb.DocType(name)
		for name in ("PIM Listing", "PIM Sellable Offer", "PIM SKU", "PIM Product Model")
	)
	rows = (
		frappe.qb.from_(listing)
		.left_join(pack)
		.on(pack.name == listing.sellable_offer)
		.left_join(version)
		.on(version.name == pack.sku)
		.left_join(product)
		.on(product.name == version.product_model)
		.select(
			listing.name,
			product.lasting_id.as_("product"),
			version.lasting_id.as_("version"),
			pack.lasting_id.as_("pack"),
		)
		.where(listing.name.isin(list(found)))
	).run(as_dict=True)
	for row in rows:
		found[row.name] = {level: row[level] for level in ("product", "version", "pack")}
	return found
