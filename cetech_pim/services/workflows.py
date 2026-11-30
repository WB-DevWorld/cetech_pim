# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""App-owned Frappe Workflow definitions.

Migrate recreates these workflows from this module. They are not Desk
customizations. Email alerts stay off. Every state remains a draft document;
nothing is submitted and nothing is published.
"""

import frappe

STATES = (
	("Draft", "Warning"),
	("Enrichment", "Info"),
	("Ready for Review", "Primary"),
	("Reviewed", "Info"),
	("Approved", "Success"),
)
ACTIONS = (
	"Begin Enrichment",
	"Submit for Review",
	"Mark Reviewed",
	"Request Changes",
	"Approve",
	"Reopen",
)
# state, action, next state, role that may press the action, role that may edit in the *next* layout is separate
PRODUCT_TRANSITIONS = (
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
LISTING_TRANSITIONS = PRODUCT_TRANSITIONS
# The person who sent a record for review is not offered these two actions on it while the
# rule in PIM Settings is on. This only hides the button and the bulk action; the rule itself
# is enforced on save in services/review.py, whatever a workflow row says.
OTHER_PERSON_ACTIONS = frozenset({"Mark Reviewed", "Approve"})
OTHER_PERSON_CONDITION = (
	"doc.submitted_by != frappe.session.user or "
	'int(frappe.db.get_value("PIM Settings", "PIM Settings", "different_person_approval") or 0) == 0'
)
ALLOW_EDIT = {
	"Draft": "PIM Editor",
	"Enrichment": "PIM Editor",
	"Ready for Review": "PIM Reviewer",
	"Reviewed": "PIM Manager",
	"Approved": "PIM Manager",
}


def ensure_review_workflows():
	"""Create or replace the product and listing workflows."""
	if not frappe.db.exists("DocType", "Workflow"):
		return
	_ensure_states()
	_ensure_actions()
	_ensure_workflow(
		"PIM Product Review",
		"PIM Product Model",
		PRODUCT_TRANSITIONS,
	)
	_ensure_workflow(
		"PIM Listing Review",
		"PIM Listing",
		LISTING_TRANSITIONS,
	)
	frappe.clear_cache()


def _ensure_states():
	for name, style in STATES:
		if frappe.db.exists("Workflow State", name):
			continue
		frappe.get_doc(
			{
				"doctype": "Workflow State",
				"workflow_state_name": name,
				"style": style,
			}
		).insert(ignore_permissions=True)


def _ensure_actions():
	for name in ACTIONS:
		if frappe.db.exists("Workflow Action Master", name):
			continue
		frappe.get_doc({"doctype": "Workflow Action Master", "workflow_action_name": name}).insert(
			ignore_permissions=True
		)


def _ensure_workflow(name, document_type, transitions):
	if frappe.db.exists("Workflow", name):
		doc = frappe.get_doc("Workflow", name)
	else:
		doc = frappe.new_doc("Workflow")
		doc.workflow_name = name
	doc.document_type = document_type
	doc.is_active = 1
	# "Don't Override Status": the list Status column and the form header use the app's own
	# indicators (Approved, then changed; Product approval stale; Listing approved). With 0, Frappe
	# shows the workflow state there and never calls those indicators. The Editorial State
	# column still shows the workflow state.
	doc.override_status = 1
	doc.send_email_alert = 0
	if doc.meta.has_field("enable_action_confirmation"):
		doc.enable_action_confirmation = 0
	doc.workflow_state_field = "editorial_state"
	doc.states = []
	doc.transitions = []
	for state, _style in STATES:
		doc.append(
			"states",
			{
				"state": state,
				"doc_status": "0",
				"allow_edit": ALLOW_EDIT[state],
				"send_email": 0,
			},
		)
	for state, action, next_state, role in transitions:
		doc.append(
			"transitions",
			{
				"state": state,
				"action": action,
				"next_state": next_state,
				"allowed": role,
				"condition": OTHER_PERSON_CONDITION if action in OTHER_PERSON_ACTIONS else None,
				"allow_self_approval": 1,
				"send_email_to_creator": 0,
			},
		)
	doc.save(ignore_permissions=True)
