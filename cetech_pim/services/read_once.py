# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Reading each record once while one question is answered.

Whether an approved listing's sealed copy is still current is worked out afresh from every record it
is made of, and the same records were read several times over for one answer. Inside `one_reading`
a read that goes through `once` is made one time and its answer used again. The first read keeps
every check it had, permission included, and the person is part of the key.

Only for work that writes nothing: a record changed inside it would still be seen as it was.
Nothing outlives the block, so there is no cache that can grow old.
"""

from contextlib import contextmanager

import frappe

FLAG = "pim_one_reading"


@contextmanager
def one_reading():
	"""Everything read through `once` in this block is read one time. Blocks inside it share it."""
	if frappe.flags.get(FLAG) is not None:
		yield
		return
	frappe.flags[FLAG] = {}
	try:
		yield
	finally:
		frappe.flags[FLAG] = None


def once(key, read):
	"""The answer of ``read()``, kept under ``key`` for this person while a block is open."""
	kept = frappe.flags.get(FLAG)
	if kept is None:
		return read()
	key = (frappe.session.user, *key)
	if key not in kept:
		kept[key] = read()
	return kept[key]
