# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Give every existing product, version and pack its lasting id (D54).

Only the empty field is filled. `modified` is not touched, and running it again changes nothing.
"""


def execute():
	from cetech_pim.services.lasting_ids import DOCTYPES, give_missing_ids

	for doctype in DOCTYPES:
		give_missing_ids(doctype)
