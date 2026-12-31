"""A product's page as four steps and a review (D81): which step a product has reached.

The owner described preparing a product as steps that follow each other: check photos and
documents, set up the product for sale, prepare a shop and market, choose and check pictures, and
after them review and publish. The page (`pim/page/pim_home/pim_home_path*.js`) shows one step at a
time, with what to do in it, one way back and one way on.

This file keeps only how far a person has taken a product, in `PIM Product Model.path_step`.
Nothing is refused because of it and no rule of the review, the readiness or the shops reads it:
the step is where the page opens, and what lists show. What each step still needs is worked out
on the page from the same answers the old page showed, so the two can never disagree.

In code the word "stage" was taken long ago by the pill of the review (`simple.stage_of`: Draft,
Being checked, Approved). That pill stays apart from the steps on every screen.
"""

import inspect

import frappe
from frappe import _
from frappe.utils import cint, get_datetime

FIELD = "path_step"
SWITCH = "old_product_page"

# In the owner's order: four numbered steps, then the review, which has no number.
STEPS = ("source", "general", "words", "pictures", "publish")
NUMBERED = 4
# What is kept on the record for each: a value, and what staff read in a list filter.
STORED = ("Step 1", "Step 2", "Step 3", "Step 4", "Review and publish")
OPEN_STATES = ("Draft", "Enrichment")
# Where whoever sent a product back said which step the reason is about (services/review.py).
ABOUT = "changes_requested_step"


def titles():
	return {
		"source": _("Check photos and documents"),
		"general": _("Set up the product for sale"),
		"words": _("Prepare a shop and market"),
		"pictures": _("Choose and check pictures"),
		"publish": _("Review and publish"),
	}


def switched_on():
	"""The steps are shown unless PIM Settings has Show the Old Product Page ticked."""
	return not cint(frappe.db.get_single_value("PIM Settings", SWITCH))


def stored(key):
	"""What is kept on the record for a step. Not translated: it is a value, and one list filter."""
	return STORED[STEPS.index(key)]


def _key(value):
	"""The step a stored value names; None for an empty or unknown one."""
	text = (value or "").strip()
	return STEPS[STORED.index(text)] if text in STORED else None


def reached(row):
	"""How far a product has been taken: the stored step, or what its records say.

	A product that is being checked or is approved is at the last step whatever was stored: the
	steps before it are closed until somebody opens it again. A product from before the steps
	has nothing stored: one that was sent for checking before is at the last step, one whose
	general details were pressed is at the words, and any other starts at the first step, where
	a person sees what was never done and goes on in one press.
	"""
	if (row.get("editorial_state") or "Draft") not in OPEN_STATES:
		return "publish"
	key = _key(row.get(FIELD))
	if key:
		at = STEPS.index(key)
		return "words" if row.get("details_done_on") and at < STEPS.index("words") else key
	if row.get("submitted_by"):
		# Sent for checking once, before the steps: what is left stands at the last step.
		return "publish"
	return "words" if row.get("details_done_on") else "source"


def about(row):
	"""The step a product was sent back about, where whoever sent it back said which: one of the
	four numbered steps. None where nobody said, and once it has been sent again (the record
	clears it then). It grants nothing: it only says where the page opens and what the lists say."""
	if (row.get("editorial_state") or "Draft") != "Enrichment" or not row.get("changes_requested_by"):
		return None
	key = _key(row.get(ABOUT))
	return key if key in STEPS[:NUMBERED] else None


def reopened(row):
	"""Whether an approved product was opened again to change it, and not sent for review since.

	Its page then asks what is to be changed, and the lists say why it is a draft once more. A word
	on the page: no rule reads it.
	"""
	if (row.get("editorial_state") or "Draft") != "Enrichment" or not row.get("approved_on"):
		return False
	return not row.get("submitted_on") or get_datetime(row.submitted_on) <= get_datetime(row.approved_on)


def for_page(doc):
	"""What the product's page needs to show the steps; None while the old page is switched on."""
	if not switched_on():
		return None
	return {"at": reached(doc), "steps": step_rows(), "paper_kinds": _paper_kinds()}


def _paper_kinds():
	"""The kinds of paper a person can add in the first stage; none where their login may not."""
	from cetech_pim.services import media

	if not media._may_change_documents():
		return []
	return [{"name": kind.name, "role_name": _(kind.role_name)} for kind in media.document_kinds()]


def step_rows():
	"""The steps as the page shows them. The review has no number: it comes after the four."""
	names = titles()
	return [
		{"key": key, "number": at + 1 if at < NUMBERED else 0, "of": NUMBERED, "title": names[key]}
		for at, key in enumerate(STEPS)
	]


def for_row(row):
	"""The step of one row of a list, as the lists show it. A product that came back about a step
	is listed with that step, and its row opens there: it is where the person puts it right."""
	return for_key(about(row) or reached(row))


def for_key(key):
	"""One step as the lists show it. A row about a shop's words names Step 3, where it opens."""
	at = STEPS.index(key)
	return {"key": key, "number": at + 1 if at < NUMBERED else 0, "of": NUMBERED, "title": titles()[key]}


def at_least(product, key):
	"""Note that a product has been taken as far as `key`. Never moves it back.

	Written without touching `modified`: going on to the next step is not a change to the
	product, so it does not bring a clash to somebody else who has the page open.
	"""
	row = frappe.db.get_value("PIM Product Model", product, [FIELD, "editorial_state"], as_dict=True)
	if not row:
		return None
	now = _key(row.get(FIELD))
	if now and STEPS.index(now) >= STEPS.index(key):
		return now
	frappe.db.set_value("PIM Product Model", product, FIELD, stored(key), update_modified=False)
	return key


@frappe.whitelist(methods=["POST"])
def go_on(product, step):
	"""A person has finished a step of the page and goes on to `step`.

	Only whoever may change the product, and only while it is open: the steps of a product that
	is being checked or is approved do not move.
	"""
	if step not in STEPS:
		frappe.throw(_("That step is not known."), frappe.ValidationError)
	from cetech_pim.services import simple

	doc = frappe.get_doc("PIM Product Model", product)
	doc.check_permission("write")
	# The same rule as the page's own boxes: a Reviewer's login may write the record, to take the
	# review's steps, and still edits no product.
	if not simple._roles() & simple.EDITING_ROLES:
		frappe.throw(
			_("Your login may not change this product. Ask a PIM Editor to take it on."),
			frappe.PermissionError,
		)
	if (doc.editorial_state or "Draft") not in OPEN_STATES:
		return {"at": "publish"}
	at_least(doc.name, step)
	fields = [FIELD, "editorial_state", "details_done_on", "submitted_by"]
	return {"at": reached(frappe.db.get_value("PIM Product Model", doc.name, fields, as_dict=True))}


@frappe.whitelist()
def delivery(product, surface, place=None):
	"""How this product is delivered at one shop, for Step 3 of its page.

	The PIM does not know delivery: the store app does, and says so through the hook
	`pim_product_delivery` (the PIM never imports it). Each function hooked there takes the product
	and the sales surface and gives ``{"state", "title", "lines", "holds", "who", "fix", ...}`` as
	the store app's page docs/FOR_THE_PIM.md describes. Where no app answers, or the answer fails,
	the page says "not known" rather than "ready": reading only, nothing is changed.

	``place``: the place of the market being prepared in Step 3, or nothing for every country the
	shop sells in. Its country, or else the country a PIM Manager gave the shop, is handed to the
	store app as ``country`` (the name of an ERPNext Country), so that the answer is for that
	destination. A store app whose function takes no country is asked as before. Where a country
	was asked for, the answer carries ``market``: the country, the place in words (empty where the
	country is the shop's own), and whether the store app answered for that country (it says so
	with its own key ``country``) or for the shop as a whole.
	"""
	doc = frappe.get_doc("PIM Product Model", product)
	doc.check_permission("read")
	if not frappe.db.exists("PIM Sales Surface", surface):
		frappe.throw(_("This shop is not in use. Reload the page."), frappe.ValidationError)
	country, where = _market(surface, place)
	for path in frappe.get_hooks("pim_product_delivery"):
		try:
			asked = frappe.get_attr(path)
			if country and _takes_a_country(asked):
				answer = asked(product=doc.name, surface=surface, country=country)
			else:
				answer = asked(product=doc.name, surface=surface)
		except Exception:
			frappe.log_error(title="Delivery for a product's page could not be read")
			return _delivery_unknown(
				_("The store app could not be asked just now. Reload the page to ask again.")
			)
		if answer:
			if country and isinstance(answer, dict):
				answer = {
					**answer,
					"market": {
						"country": country,
						"where": where,
						"answered": answer.get("country") == country,
					},
				}
			return answer
	return _delivery_unknown(
		_("Nothing here says how this shop delivers. Whoever looks after the shop's delivery knows.")
	)


def _market(surface, place):
	"""The country of the market being prepared, and the place in staff words: ``(country, where)``.

	A place is in one country. With no place the words are for every country the shop sells in:
	then the country a PIM Manager gave the shop (D74), where there is one, and no place is named.
	Else no country, and delivery is asked for the shop as a whole.
	"""
	from cetech_pim.services import places

	place = (place or "").strip() if isinstance(place, str) else ""
	if place:
		found = next((row for row in places.enabled_places() if row.name == place), None)
		if not found:
			frappe.throw(_("This market is not in use. Reload the page."), frappe.ValidationError)
		return found.country or "", found.label
	return frappe.db.get_value("PIM Sales Surface", surface, "sells_in_country") or "", ""


def _takes_a_country(asked):
	"""Whether a store app's function can be told the country: an older one takes two arguments."""
	try:
		parameters = inspect.signature(asked).parameters
	except (TypeError, ValueError):
		return False
	return "country" in parameters or any(
		parameter.kind is parameter.VAR_KEYWORD for parameter in parameters.values()
	)


def _delivery_unknown(line):
	return {
		"state": "unknown",
		"title": _("How this shop delivers is not known here"),
		"lines": [line],
		"holds": False,
		"who": "",
		"fix": None,
	}


@frappe.whitelist()
def destinations(product):
	"""Every shop a product can be prepared for, each with the texts written for it (D81).

	Steps 3 and 4 of the page ask "which shop are you preparing?" first. This is what they list:
	each shop whose customers read words (not a till, not a catalogue for staff), whether the
	product is sold there, the country and language its words start in, and every text of its own
	with how far it is and how many search phrases it has. Reading only: nothing is changed.
	"""
	from cetech_pim.services import local_text, simple
	from cetech_pim.services import places as place_rules
	from cetech_pim.services.content import text_present
	from cetech_pim.services.where_sold import IN_PERSON_KINDS

	doc = frappe.get_doc("PIM Product Model", product)
	doc.check_permission("read")
	sold = {row["surface"]: row for row in simple._places(doc)}
	names = {row.name: row.label for row in place_rules.enabled_places()}
	texts = {}
	for row in frappe.get_all(
		local_text.DOCTYPE,
		filters={"product_model": doc.name, "sales_surface": ["is", "set"]},
		fields=[
			"sales_surface",
			"place",
			"locale",
			"check_state",
			"owner",
			"submitted_by",
			"sent_back_reason",
			"sent_back_box",
			"sent_back_by",
			"sent_back_marks",
			"product_model",
			"approved_base",
			"approved_main",
			"approved_copy",
			"enabled",
			*local_text.BOXES,
		],
		order_by="modified desc",
	):
		where = names.get(row.place) or row.place or _("Everywhere it sells")
		writer = row.submitted_by or row.owner
		stale = local_text.main_text_changed(row)
		texts.setdefault(row.sales_surface, []).append(
			{
				"place": row.place or "",
				"locale": row.locale,
				"label": f"{where}, {place_rules.language_name(row.locale)}",
				"stage": local_text._stage(row.check_state),
				"phrases": len(local_text.phrases(row.get(local_text.KEYWORDS))),
				# Something a customer reads. Search phrases alone go to be checked too, and the shop
				# shows the main words with them.
				"own_words": any(
					text_present(row.get(box)) for box in local_text.BOXES if box != local_text.KEYWORDS
				),
				# These words wait for the person who is reading: approving the product did not approve them.
				"yours": local_text.waits_for_me(row, doc, stale),
				# Approved, and the main text was changed since (D81 point 18).
				"look_again": stale,
				# Customers read these words now, or the last ones of this text that were approved.
				"live": bool(row.enabled and row.approved_copy),
				# Whoever wrote or sent them is led on with them; anybody else is told who has them.
				"mine": writer == frappe.session.user,
				"with": frappe.utils.get_fullname(writer),
				# Why they came back, and whether that was changed since (D81 point 18).
				"back": local_text.came_back(row) if row.check_state == local_text.SENT_BACK else None,
			}
		)
	shops = []
	for surface in frappe.get_all(
		"PIM Sales Surface",
		filters={"enabled": 1, "surface_kind": ["not in", IN_PERSON_KINDS]},
		fields=["name", "surface_name", "sells_in_country", "shop_language"],
		order_by="surface_name asc",
	):
		place = sold.get(surface.name) or {}
		shops.append(
			{
				"value": surface.name,
				"label": surface.surface_name,
				"on": bool(place.get("on")),
				"fixed": bool(place.get("fixed")),
				"not_here": place.get("not_here") or "",
				"start": local_text._start(surface).get("label", ""),
				"texts": texts.get(surface.name, []),
			}
		)
	return {
		"shops": shops,
		"fewest": local_text.FEWEST_PHRASES,
		"may_write": bool(local_text._may_write()),
	}
