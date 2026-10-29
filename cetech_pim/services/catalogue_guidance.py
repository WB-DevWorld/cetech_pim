# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Presentation rules for catalogue entry. This module does not import Frappe."""

PREFILL_DEFERRED = (
	"Required specifications are not added automatically. A stored row is an answer: "
	"integer, decimal, and boolean rows treat zero or false as a real value, and every "
	"other type rejects a blank value. There is no safe empty placeholder."
)


def missing_required(schema_rows, answered_names):
	"""Required family rows whose attribute is not in the answered set.

	``schema_rows`` are mappings with attribute, required, and display fields.
	The caller decides what "answered" means. This function does not invent values.
	"""
	answered = set(answered_names or [])
	missing = []
	seen = set()
	for row in schema_rows or []:
		attribute = row.get("attribute")
		if not attribute or not int(row.get("required") or 0):
			continue
		if attribute in seen:
			continue
		seen.add(attribute)
		if attribute in answered:
			continue
		missing.append(
			{
				"attribute": attribute,
				"attribute_name": row.get("attribute_name") or attribute,
				"data_type": row.get("data_type") or "",
				"enabled": int(row.get("enabled") or 0),
			}
		)
	return missing


def review_lines(editorial_state, roles):
	"""Explain the next review action for this state and these roles.

	Request Changes and Reopen are different transitions. The text follows the
	current workflow and does not grant an action.
	"""
	state = editorial_state or "Draft"
	held = set(roles or [])
	editor = bool(held.intersection({"PIM Editor", "PIM Manager", "System Manager", "Administrator"}))
	reviewer = bool(held.intersection({"PIM Reviewer", "System Manager", "Administrator"}))
	manager = bool(held.intersection({"PIM Manager", "System Manager", "Administrator"}))
	lines = [
		"Lifecycle Draft describes the catalogue life of the product. Editorial Draft is the review state. They are different fields.",
		"A normal save stores the working record. People who can read it can open that working copy. It is not a private draft, and it is not the currently approved revision.",
	]
	if state in ("Draft", "Enrichment"):
		if editor:
			lines.append(
				"You can keep editing this working copy. Submit for Review when a reviewer should see it."
			)
		else:
			lines.append("An editor continues this working copy. You do not Request Changes or Reopen from this state.")
		lines.append("Request Changes is for a record in review. Reopen is for an Approved record and is a PIM Manager action.")
	elif state == "Ready for Review":
		if reviewer:
			lines.append(
				"You can Mark Reviewed or Request Changes. Request Changes sends the working copy back to Enrichment."
			)
		else:
			lines.append("A reviewer can Mark Reviewed or Request Changes from this state.")
		lines.append("Reopen is not the action here. Reopen is only for an Approved record.")
		lines.append("Enrichment edits are blocked until the record returns to Draft or Enrichment.")
	elif state == "Reviewed":
		if manager:
			lines.append("You can Approve or Request Changes. Request Changes returns it to Enrichment.")
		else:
			lines.append("A PIM Manager can Approve or Request Changes from this state.")
		lines.append("Reopen is not available until the record is Approved.")
		lines.append("Enrichment edits are blocked until the record returns to Draft or Enrichment.")
	elif state == "Approved":
		if manager:
			lines.append(
				"Reopen sends this approved record back to Enrichment. Request Changes is not the action on an Approved record."
			)
		else:
			lines.append(
				"A PIM Manager has to Reopen this record before enrichment can change it. Request Changes does not reopen an Approved record."
			)
		lines.append("The approved revision stays the currently approved information until someone changes this record.")
	else:
		lines.append("This review state has no extra action in the current workflow.")
	return lines


def listing_status_lines(facts):
	"""Separate the listing's own approval from product freshness and combined eligibility."""
	facts = facts or {}
	state = facts.get("editorial_state") or "Draft"
	listing_current = bool(facts.get("listing_approval_current"))
	readiness = facts.get("listing_readiness") or "Not Ready"
	lines = [
		f"This is the working listing. Editorial state: {state}. Listing readiness: {readiness}.",
		"Listing readiness is this listing's own checks. It is not editorial approval and it is not a live website.",
		"An empty readiness summary, or a quality rule that is turned off, does not by itself prove this listing is ready.",
	]
	if listing_current:
		lines.append(
			"This listing's own approval is current. That does not mean the product approval is current, and it does not mean combined preparation is allowed."
		)
	elif state == "Approved":
		lines.append("This listing is Approved, and that approval is stale or the listing checks no longer pass.")
	else:
		lines.append("This listing does not have a current approval.")
	if facts.get("product_unreadable"):
		lines.append("Product approval could not be read with this account, so combined preparation is not stated.")
	elif facts.get("product_approval_current"):
		lines.append("The product approval is current.")
	else:
		lines.append("The product approval is missing or stale.")
	if facts.get("product_unreadable"):
		return lines
	if facts.get("eligible"):
		lines.append(
			"Combined preparation is allowed by the current local checks. This does not publish the listing or prove it exists on a remote site."
		)
	else:
		reasons = [reason for reason in (facts.get("reasons") or []) if reason]
		detail = "; ".join(reasons) if reasons else "The current checks do not allow it."
		lines.append(f"Combined preparation is not allowed. {detail}")
	return lines
