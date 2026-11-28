# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

import re
from pathlib import Path

import frappe

import cetech_pim.hooks as hooks
from cetech_pim.install import CATALOGUE_INDEXES
from cetech_pim.tests.base import PIMTestCase

# The one module that may make an outside call: to Anthropic or OpenAI, behind its switch and
# the spending limits (Frank, 28 Nov 2026, lane 4). Every other module still may not.
AI_CALLER = "services/ai/caller.py"
OUTSIDE_CALL = (
	r"(?m)^\s*(import (requests|httpx|urllib\.request|http\.client|socket|aiohttp)"
	r"|from (requests|httpx|urllib\.request|http\.client|socket|aiohttp))\b"
)


class TestPIMApp(PIMTestCase):
	def test_required_apps_are_erpnext_only(self):
		self.assertEqual(list(hooks.required_apps), ["erpnext"])
		self.assertNotIn("hrms", hooks.required_apps)

	def test_catalogue_indexes_exist(self):
		for spec in CATALOGUE_INDEXES:
			doctype, _columns, index_name = spec[0], spec[1], spec[2]
			table = f"tab{doctype}"
			found = frappe.db.sql(
				"""
				SELECT 1
				FROM information_schema.statistics
				WHERE table_schema = DATABASE()
					AND table_name = %s
					AND index_name = %s
				LIMIT 1
				""",
				(table, index_name),
			)
			self.assertTrue(found, index_name)

	def test_no_external_publication_client(self):
		root = Path(__file__).resolve().parents[1]
		for path in root.rglob("*.py"):
			if "tests" in path.parts:
				continue
			text = path.read_text(encoding="utf-8").lower()
			if path.relative_to(root).as_posix() != AI_CALLER:
				self.assertNotRegex(text, r"(?m)^\s*(import requests|from requests)\b", path.name)
			self.assertNotRegex(text, r"(?m)^\s*(import httpx|from httpx)\b", path.name)
			self.assertNotRegex(text, r"(?m)^\s*(import urllib\.request|from urllib\.request)\b", path.name)
			self.assertNotIn("wp-json", text, path.name)
			self.assertNotIn("wpml", text, path.name)
			self.assertNotIn("consumer_key", text, path.name)
			self.assertNotIn("consumer_secret", text, path.name)
			if "woocommerce" in text:
				self.assertNotIn("wp-json", text, path.name)
				self.assertNotRegex(text, r"(?m)^\s*(import requests|from requests)\b", path.name)

	def test_exactly_one_module_makes_an_outside_call(self):
		root = Path(__file__).resolve().parents[1]
		callers = []
		hosts = []
		for path in root.rglob("*.py"):
			if "tests" in path.parts:
				continue
			text = path.read_text(encoding="utf-8")
			relative = path.relative_to(root).as_posix()
			if re.search(OUTSIDE_CALL, text):
				callers.append(relative)
			if "api.anthropic.com" in text or "api.openai.com" in text:
				hosts.append(relative)
		self.assertEqual(callers, [AI_CALLER])
		self.assertEqual(hosts, [AI_CALLER])
		caller = (root / AI_CALLER).read_text(encoding="utf-8")
		# `requests` only, and one call, in one function.
		self.assertEqual(len(re.findall(r"requests\.post\(", caller)), 1)
		self.assertNotRegex(caller, r"requests\.(get|put|patch|delete|request|Session)\(")
		# The switch and the permit are checked before anything is sent.
		self.assertIn("raise NoPermit()", caller)
		self.assertIn("raise SwitchedOff()", caller)
