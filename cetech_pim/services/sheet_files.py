# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""The sheets staff download and upload, as Excel files.

A sheet that the PIM hands out is an Excel workbook whose cells are all text.
Excel changes what it takes for a number or a date: 000123 becomes 123, a size
written 10-12 becomes a date, and a text that begins with = is run as a
formula. In a text cell none of that happens, so what staff see is what the
PIM wrote, and what they type is what the PIM reads.

The lines are on the sheet called Products. A sheet for filling in carries a
second sheet with the notes on how to fill it; the import never reads that
one, whichever of the two was open when the file was saved.
"""

import base64
from io import BytesIO

from frappe import _
from frappe.utils import cstr
from openpyxl import Workbook, load_workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Alignment, Font
from openpyxl.utils import get_column_letter

PRODUCTS_SHEET = "Products"
TEXT_FORMAT = "@"
MIN_WIDTH, MAX_WIDTH = 12, 48


def workbook(headings, rows, notes=None):
	"""The bytes of an Excel file with these headings and lines, every cell as text."""
	book = Workbook()
	sheet = book.active
	sheet.title = PRODUCTS_SHEET
	widths = [len(cstr(heading)) for heading in headings]
	for position, heading in enumerate(headings, start=1):
		_write(sheet, 1, position, heading).font = Font(bold=True)
	for number, row in enumerate(rows or [], start=2):
		for position, value in enumerate(row, start=1):
			text = _write(sheet, number, position, value).value or ""
			if position <= len(widths):
				widths[position - 1] = max(widths[position - 1], len(text))
	for position, width in enumerate(widths, start=1):
		column = sheet.column_dimensions[get_column_letter(position)]
		# The format of the whole column, so a cell staff fill in later is text as well.
		column.number_format = TEXT_FORMAT
		column.width = min(max(width + 2, MIN_WIDTH), MAX_WIDTH)
	sheet.freeze_panes = "A2"
	if notes:
		page = book.create_sheet(_("How to fill it"))
		page.column_dimensions["A"].width = 110
		for number, note in enumerate(notes, start=1):
			_write(page, number, 1, note).alignment = Alignment(wrap_text=True, vertical="top")
	book.active = 0
	out = BytesIO()
	book.save(out)
	return out.getvalue()


def as_download(filename, content):
	"""What the browser needs to save the file: its name and its bytes as text."""
	return {"filename": filename, "content": base64.b64encode(content).decode("ascii")}


def rows_of(content):
	"""The lines of an uploaded Excel file: its Products sheet, or the sheet that was open."""
	if isinstance(content, str):
		content = content.encode()
	book = load_workbook(filename=BytesIO(content), data_only=True)
	sheet = book[PRODUCTS_SHEET] if PRODUCTS_SHEET in book.sheetnames else book.active
	return [[cell.value for cell in row] for row in sheet.iter_rows()]


def _write(sheet, row, column, value):
	text = ILLEGAL_CHARACTERS_RE.sub("", cstr(value))
	cell = sheet.cell(row=row, column=column, value=text)
	# A text that begins with = stays a text.
	cell.data_type = "s"
	cell.number_format = TEXT_FORMAT
	return cell
