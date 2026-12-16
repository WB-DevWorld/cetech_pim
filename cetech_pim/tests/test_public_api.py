# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""The PIM's public surface for other apps (ADR-0005): `cetech_pim.api`.

Holds that every promised name is there, and that the surface is only re-exports: it defines no
logic of its own, so the PIM's rules (rule 1, the review locks, D14) stay where they are tested.
"""

import ast
import importlib
import inspect
import unittest

from cetech_pim import api


class TestPublicApi(unittest.TestCase):
	def test_every_promised_name_is_there(self):
		missing = [name for name in api.__all__ if not hasattr(api, name)]
		self.assertEqual(missing, [])

	def test_names_are_unique(self):
		self.assertEqual(len(api.__all__), len(set(api.__all__)))

	def test_the_surface_only_re_exports(self):
		tree = ast.parse(inspect.getsource(api))
		defined = [
			n for n in tree.body if isinstance(n, ast.FunctionDef | ast.ClassDef | ast.AsyncFunctionDef)
		]
		self.assertEqual(defined, [], "cetech_pim.api must only re-export; put logic in its own module")

	def test_each_name_comes_from_a_pim_module(self):
		for name in api.__all__:
			value = getattr(api, name)
			module = getattr(value, "__module__", None) or getattr(value, "__name__", "")
			if isinstance(value, str | int | float | tuple | frozenset | set | list | dict):
				continue
			self.assertTrue(str(module).startswith("cetech_pim."), f"{name} comes from {module}")
			importlib.import_module(str(module))
