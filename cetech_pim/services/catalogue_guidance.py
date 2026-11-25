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


def specification_assessment(schema_rows, answered_names, family_attribute_names, readable_names):
	"""Missing visible requirements, without treating an unreadable definition as answered.

	``readable_names`` is the permission-filtered set. Names that are not in it are
	counted only. They are not copied into the result.
	"""
	readable = set(readable_names or [])
	hidden = 0
	for name in family_attribute_names or []:
		if name and name not in readable:
			hidden += 1
	return {
		"missing": missing_required(schema_rows, answered_names),
		"assessed": hidden == 0,
	}


# Same rows as workflows.PRODUCT_TRANSITIONS. Presentation only; it grants nothing.
WORKFLOW_ACTIONS = (
	("Draft", "Begin Enrichment", "Enrichment", "PIM Editor"),
	("Draft", "Begin Enrichment", "Enrichment", "System Manager"),
	("Enrichment", "Submit for Review", "Ready for Review", "PIM Editor"),
	("Enrichment", "Submit for Review", "Ready for Review", "System Manager"),
	("Ready for Review", "Mark Reviewed", "Reviewed", "PIM Reviewer"),
	("Ready for Review", "Mark Reviewed", "Reviewed", "System Manager"),
	("Ready for Review", "Request Changes", "Enrichment", "PIM Reviewer"),
	("Ready for Review", "Request Changes", "Enrichment", "System Manager"),
	("Reviewed", "Approve", "Approved", "PIM Manager"),
	("Reviewed", "Approve", "Approved", "System Manager"),
	("Reviewed", "Request Changes", "Enrichment", "PIM Manager"),
	("Reviewed", "Request Changes", "Enrichment", "System Manager"),
	("Approved", "Reopen", "Enrichment", "PIM Manager"),
	("Approved", "Reopen", "Enrichment", "System Manager"),
)


def offered_actions(editorial_state, roles):
	"""Workflow actions these roles hold in this state. Extra roles are not inferred."""
	state = editorial_state or "Draft"
	held = set(roles or [])
	offered = []
	for source, action, _next_state, role in WORKFLOW_ACTIONS:
		if source == state and role in held and action not in offered:
			offered.append(action)
	return offered


# What the person who sent a record for review may not do on it themselves.
OTHER_PERSON_ACTIONS = ("Mark Reviewed", "Approve")


def actions_for(editorial_state, roles, own_submission=False):
	"""Offered actions, without review and approval of one's own submission."""
	offered = offered_actions(editorial_state, roles)
	if own_submission:
		offered = [action for action in offered if action not in OTHER_PERSON_ACTIONS]
	return offered


def review_lines(
	editorial_state, roles, record_kind="product", is_new=False, approval_current=None, own_submission=False
):
	"""Explain the next review action for this state, these roles, and this record.

	The sentences follow WORKFLOW_ACTIONS. They do not grant a button.
	Currentness is stated only when a stored approval flag was supplied.
	"""
	state = editorial_state or "Draft"
	kind = record_kind if record_kind in {"product", "listing"} else "product"
	offered = actions_for(state, roles, own_submission)
	if kind == "listing":
		lines = [
			"A listing has its own editorial state, audiences, and listing readiness. It has no catalogue lifecycle field.",
		]
	else:
		lines = [
			"Lifecycle Draft describes the catalogue life of the product. Editorial Draft is the review state. They are different fields.",
		]
	if is_new:
		lines.append(
			"This record is not saved yet. Saving stores this working copy and does not itself approve it."
		)
	else:
		lines.append(
			"Saving stores this working copy. Saving does not itself approve it, and it is not a private draft."
		)
	if own_submission:
		lines.append(
			"You sent this record for review. The person who sends a record for review cannot also "
			"mark it reviewed or approve it; someone else has to."
		)
	if offered:
		lines.append(f"Your actions in {state}: {', '.join(offered)}.")
	else:
		lines.append(f"You have no workflow action in {state} with these roles.")
	known = []
	for _source, action, _next_state, _role in WORKFLOW_ACTIONS:
		if action not in known:
			known.append(action)
	for action in known:
		if action not in offered:
			lines.append(f"{action} is not your action from {state}.")
	if state == "Approved" and approval_current is True:
		lines.append(
			"The stored approval flag says this approval is current. A later change to related content can make it stale."
		)
	elif state == "Approved" and approval_current is False:
		lines.append("The stored approval flag says this approval is not current.")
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
		lines.append(
			"This listing is Approved, and that approval is stale or the listing checks no longer pass."
		)
	else:
		lines.append("This listing does not have a current approval.")
	if facts.get("product_unreadable"):
		lines.append(
			"Product approval could not be read with this account, so combined preparation is not stated."
		)
	elif facts.get("product_approval_current"):
		lines.append("The product approval is current.")
	else:
		lines.append(
			"The product is not approved, or it was changed after it was approved. Have the product reviewed and approved first."
		)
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
