"""Offline contract checks for the read-only guidance endpoint, without a Frappe site."""

import ast
import unittest
from pathlib import Path
from types import SimpleNamespace

from cetech_pim.services.catalogue_guidance import actions_for, review_lines


class GuidancePermissionError(Exception):
	pass


def endpoint(roles, state="Draft", approval_current=False, readable=True, own_submission=False):
	path = Path(__file__).resolve().parents[1] / "services" / "form_guidance.py"
	tree = ast.parse(path.read_text())
	function = next(
		node
		for node in tree.body
		if isinstance(node, ast.FunctionDef) and node.name == "read_review_guidance"
	)
	function.decorator_list = []
	calls = []

	def read_doc(doctype, name):
		calls.append((doctype, name))
		return SimpleNamespace(
			editorial_state=state,
			approval_current=approval_current,
			meta=SimpleNamespace(has_field=lambda field: True),
		)

	def throw(message, error):
		raise error(message)

	frappe = SimpleNamespace(
		get_roles=lambda: list(roles),
		has_permission=lambda *args, **kwargs: readable,
		get_doc=read_doc,
		throw=throw,
		PermissionError=GuidancePermissionError,
	)
	namespace = {
		"frappe": frappe,
		"_": lambda value: value,
		"actions_for": actions_for,
		"review_lines": review_lines,
		# Whether the signed-in person sent the record for review is decided on the server
		# from the stored record and the setting. Here it is given.
		"_own_submission": lambda document: own_submission,
		# Who sent a record back and why, and a product's listings that wait, are read from
		# stored records; their own tests are in test_after_pilot_followups.
		"_change_request": lambda document, state: None,
		"_listings_waiting": lambda name: None,
		# Where an imported product came from is read from the stored record; its own test is in
		# test_imported_products.
		"_imported_note": lambda document: None,
	}
	exec(compile(ast.Module(body=[function], type_ignores=[]), str(path), "exec"), namespace)
	return namespace["read_review_guidance"], calls


class TestReviewGuidanceContract(unittest.TestCase):
	def test_new_editor_receives_structured_actions_and_legacy_help(self):
		read, calls = endpoint(["PIM Editor"])
		result = read(editorial_state="Draft", is_new=1)
		self.assertEqual(result["actions"], ["Begin Enrichment"])
		self.assertEqual(result["state"], "Draft")
		self.assertIsNone(result["approval_current"])
		self.assertIn("Your actions in Draft: Begin Enrichment.", result["lines"])
		self.assertEqual(calls, [])

	def test_manager_is_not_implicitly_given_editor_actions(self):
		read, _ = endpoint(["PIM Manager"])
		self.assertEqual(read(editorial_state="Draft", is_new=1)["actions"], [])

	def test_saved_state_comes_from_authorized_record_not_client_hint(self):
		read, calls = endpoint(["PIM Reviewer"], state="Ready for Review")
		result = read(editorial_state="Approved", name="saved-product")
		self.assertEqual(result["state"], "Ready for Review")
		self.assertEqual(result["actions"], ["Mark Reviewed", "Request Changes"])
		self.assertEqual(calls, [("PIM Product Model", "saved-product")])

	def test_the_person_who_submitted_is_not_offered_review_or_approval(self):
		read, _ = endpoint(["PIM Editor", "PIM Reviewer"], state="Ready for Review", own_submission=True)
		result = read(name="my-product")
		self.assertIs(result["own_submission"], True)
		self.assertEqual(result["actions"], ["Request Changes"])
		self.assertTrue(any("someone else has to" in line for line in result["lines"]))
		read, _ = endpoint(["PIM Manager"], state="Reviewed", own_submission=True)
		self.assertEqual(read(name="my-product")["actions"], ["Request Changes"])
		# In any other stage the question is not even asked.
		read, _ = endpoint(["PIM Manager"], state="Approved", own_submission=True)
		result = read(name="my-product")
		self.assertIs(result["own_submission"], False)
		self.assertEqual(result["actions"], ["Reopen"])
		read, _ = endpoint(["PIM Reviewer"], state="Ready for Review")
		result = read(name="someone-elses")
		self.assertIs(result["own_submission"], False)
		self.assertEqual(result["actions"], ["Mark Reviewed", "Request Changes"])

	def test_unreadable_saved_record_is_rejected_before_document_read(self):
		read, calls = endpoint(["PIM Viewer"], readable=False)
		with self.assertRaises(GuidancePermissionError):
			read(name="restricted-product")
		self.assertEqual(calls, [])

	def test_approval_flag_is_returned_only_from_an_approved_saved_record(self):
		read, _ = endpoint(["PIM Manager"], state="Approved", approval_current=False)
		result = read(name="approved-product")
		self.assertIs(result["approval_current"], False)
		self.assertEqual(result["actions"], ["Reopen"])
		read, _ = endpoint(["PIM Manager"], state="Reviewed", approval_current=True)
		self.assertIsNone(read(name="reviewed-product")["approval_current"])


if __name__ == "__main__":
	unittest.main()
